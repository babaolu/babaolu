"""CLI commands for the data-first portfolio pipeline."""

from __future__ import annotations

import argparse
import copy
import difflib
import json
import os
import sys
from pathlib import Path
from typing import Any, Sequence

from .check import run_leak_check
from .config import (
    GH_API,
    PUBLIC_END_MARKER,
    PUBLIC_START_MARKER,
    PortfolioPaths,
    get_gemini_api_key,
    get_github_token,
    get_github_user,
    is_github_actions,
    load_dotenv,
    require_local_run,
)
from .data import (
    advance_month,
    dump_yaml,
    extract_github_owner_repo,
    find_matching_project,
    load_private_sources,
    load_profile,
    load_projects,
    load_yaml,
    save_projects,
    slugify,
)
from .gemini_client import draft_project_entry
from .github_client import GitHubClient, is_public_repo
from .private_sync import (
    build_group_gemini_context,
    send_telegram,
    sync_private_projects,
)
from .render import (
    render_full_readme,
    render_private_block,
    render_public_block,
    replace_private_block_in_readme,
    replace_public_block_in_readme,
)


def _refresh_auto_stack(existing_stack: list[str], top_langs: list[str]) -> list[str]:
    """Refresh stack on an auto entry by updating languages while preserving extra tools."""
    if not top_langs:
        return list(existing_stack)
    top_lower = {lang.lower() for lang in top_langs}
    extras = [item for item in existing_stack if item.lower() not in top_lower]
    return list(top_langs) + extras


def _unique_slug(base_slug: str, existing_slugs: set[str]) -> str:
    """Return a unique slug, appending numeric suffix on collision."""
    if base_slug not in existing_slugs:
        return base_slug
    idx = 2
    while f"{base_slug}-{idx}" in existing_slugs:
        idx += 1
    return f"{base_slug}-{idx}"


def _print_leak_errors(errors: list[str]) -> None:
    print("❌ Leak check failed:", file=sys.stderr)
    for err in errors:
        print(f"  - {err}", file=sys.stderr)


def cmd_weekly(paths: PortfolioPaths) -> int:
    """Run the public-only weekly update: sync public repos and update PUBLIC block."""
    if not paths.readme_path.exists():
        print(f"❌ README.md not found at {paths.readme_path}", file=sys.stderr)
        return 1

    current_readme = paths.readme_path.read_text(encoding="utf-8")
    start_idx = current_readme.find(PUBLIC_START_MARKER)
    end_idx = current_readme.find(PUBLIC_END_MARKER)
    if start_idx == -1 or end_idx == -1 or end_idx < start_idx:
        print(
            f"❌ Missing or invalid markers ({PUBLIC_START_MARKER} / {PUBLIC_END_MARKER}) in README.md. Aborting without writing.",
            file=sys.stderr,
        )
        return 1

    profile = load_profile(paths) if paths.profile_path.exists() else {}
    github_user = get_github_user(profile)
    github_token = get_github_token(allow_gh_cli=not is_github_actions())
    client = GitHubClient(token=github_token, github_user=github_user)

    print(f"📡  Fetching public personal repos for: {github_user}")
    personal_repos = client.fetch_all_public_repos()
    personal_names = {r["full_name"] for r in personal_repos if r.get("full_name")}

    print("📡  Checking public events for external contributions...")
    external_repos = client.fetch_external_public_contributions(personal_names)

    all_repos = [
        repo
        for repo in (personal_repos + external_repos)
        if is_public_repo(repo)
    ]

    projects = copy.deepcopy(load_projects(paths))
    existing_slugs = {str(p.get("slug") or "") for p in projects}
    new_repos: list[dict[str, Any]] = []

    for repo in all_repos:
        matched = find_matching_project(projects, repo)
        if matched is None:
            new_repos.append(repo)
            continue

        # Never touch private entries.
        if matched.get("visibility") == "private":
            continue

        # Manual entries: copy is never touched, but `last_active` is a fact taken from
        # GitHub, so it may move forward (never back) unless the entry pins its dates.
        if matched.get("source") == "manual":
            if matched.get("pin_dates") is not True and matched.get("last_active"):
                newer = advance_month(matched.get("last_active"), repo.get("pushed_at"))
                if newer and newer != str(matched.get("last_active")):
                    matched["last_active"] = newer
            continue

        if matched.get("source") == "auto" and matched.get("visibility") == "public":
            created_at = (repo.get("created_at") or "")[:7]
            pushed_at = (repo.get("pushed_at") or "")[:7]
            if created_at:
                matched["started"] = created_at
            if pushed_at:
                matched["last_active"] = pushed_at
            langs = client.fetch_languages(repo["full_name"])
            top_langs = sorted(langs, key=langs.get, reverse=True)[:5]
            matched["stack"] = _refresh_auto_stack(
                list(matched.get("stack") or []), top_langs
            )

    if new_repos:
        print(f"🤖  Drafting {len(new_repos)} new public repo(s) via Gemini...")
        api_key = get_gemini_api_key()
        details = client.collect_public_repo_details(new_repos)
        for detail in details:
            draft = draft_project_entry(
                repo_context=detail,
                voice=profile.get("voice"),
                api_key=api_key,
                private=False,
            )
            slug = _unique_slug(slugify(detail["name"]), existing_slugs)
            existing_slugs.add(slug)

            entry: dict[str, Any] = {
                "slug": slug,
                "title": draft.get("title") or detail["name"],
                "visibility": "public",
                "repo_url": detail["url"],
            }
            live_url = draft.get("live_url") or (
                detail.get("homepage")
                if str(detail.get("homepage") or "").startswith(("http://", "https://"))
                else ""
            )
            if live_url:
                entry["live_url"] = live_url
            if draft.get("status"):
                entry["status"] = draft["status"]
            if draft.get("one_liner"):
                entry["one_liner"] = draft["one_liner"]
            entry["summary"] = draft["summary"]
            if draft.get("modules"):
                entry["modules"] = draft["modules"]
            entry["highlights"] = draft["highlights"]
            entry["stack"] = draft["stack"] or detail.get("all_languages") or []
            if draft.get("role"):
                entry["role"] = draft["role"]
            entry["category"] = draft.get("category") or "Software Engineering"
            entry["started"] = (detail.get("created_at") or "")[:7]
            entry["last_active"] = (detail.get("pushed_at") or "")[:7]
            entry["featured"] = False
            entry["hidden"] = True
            entry["needs_review"] = True
            entry["source"] = "auto"
            entry["approved"] = True
            projects.append(entry)

    # ── Private repos (automatic; needs the PORTFOLIO_READ_TOKEN secret) ──
    # Logs here are public in CI: never print a private repository name.
    private_synced = False
    private_token = os.environ.get("PORTFOLIO_READ_TOKEN", "").strip()
    if private_token:
        print("🔒  Private sync: checking private repositories (names are never logged)...")
        try:
            result = sync_private_projects(
                projects,
                client=GitHubClient(token=private_token, github_user=github_user),
                github_user=github_user,
                profile=profile,
                get_api_key=get_gemini_api_key,
                allow_bulk=os.environ.get("ALLOW_BULK_PRIVATE", "").strip().lower() == "true",
            )
            private_synced = True
            print(result.log_line())
            if result.telegram_lines or result.held:
                send_telegram(result.telegram_text())
        except Exception as exc:
            print(
                "⚠️  Private sync failed; details sent to Telegram. Public update continues."
            )
            send_telegram(
                "Portfolio private sync failed (check that PORTFOLIO_READ_TOKEN has not "
                f"expired): {type(exc).__name__}: {str(exc)[:500]}"
            )
    else:
        print("ℹ️  PORTFOLIO_READ_TOKEN not set: private repositories are not synced.")

    public_block = render_public_block(projects, paths)
    new_readme = replace_public_block_in_readme(current_readme, public_block)
    if private_synced:
        new_readme = replace_private_block_in_readme(
            new_readme, render_private_block(projects, paths)
        )

    verified_public_names = {
        r["full_name"]
        for r in all_repos
        if r.get("full_name") and is_public_repo(r)
    }

    # Weekly must NEVER read portfolio/local/.
    errors = run_leak_check(
        paths,
        include_private_sources=False,
        profile_override=profile,
        projects_override=projects,
        readme_text_override=new_readme,
        extra_public_repos=verified_public_names,
    )
    if errors:
        _print_leak_errors(errors)
        return 1

    save_projects(paths, projects)
    with paths.readme_path.open("w", encoding="utf-8", newline="") as f:
        f.write(new_readme)

    pending_slugs = [
        str(p.get("slug")) for p in projects if p.get("needs_review") is True
    ]
    if pending_slugs:
        print(f"🕵️  Pending review ({len(pending_slugs)}): {', '.join(pending_slugs)}")

    summary_path = os.environ.get("GITHUB_STEP_SUMMARY", "").strip()
    if summary_path:
        lines = ["### Portfolio Weekly Sync\n"]
        if pending_slugs:
            lines.append("Pending `needs_review` entries:\n")
            for slug in pending_slugs:
                lines.append(f"- `{slug}`\n")
        else:
            lines.append("No entries pending review.\n")
        with Path(summary_path).open("a", encoding="utf-8") as sf:
            sf.writelines(lines)

    print("✅  Weekly public update complete.")
    return 0


def cmd_draft_private(paths: PortfolioPaths, slug_filter: str | None = None) -> int:
    """Fetch private repo telemetry locally, cache it, and generate redacted Gemini drafts."""
    require_local_run("draft-private")

    groups = load_private_sources(paths)
    if not groups:
        print("No repositories configured in portfolio/local/private_sources.yaml.")
        return 0

    targets = groups
    if slug_filter:
        targets = [grp for grp in groups if grp.slug == slug_filter]
        if not targets:
            print(
                f"❌ Slug '{slug_filter}' not found in {paths.private_sources_path}.",
                file=sys.stderr,
            )
            return 1

    profile = load_profile(paths)
    github_user = get_github_user(profile)
    github_token = get_github_token(allow_gh_cli=True)
    api_key = get_gemini_api_key()

    client = GitHubClient(token=github_token, github_user=github_user)
    paths.cache_dir.mkdir(parents=True, exist_ok=True)
    paths.drafts_dir.mkdir(parents=True, exist_ok=True)

    for group in targets:
        print(
            f"🔒  Fetching private telemetry for slug '{group.slug}' ({len(group.repos)} repo(s))..."
        )
        bundles = [
            client.fetch_private_repo_bundle(full_name)
            for full_name in group.repos
        ]

        cache_path = paths.cache_dir / f"{group.slug}.json"
        cache_payload = (
            bundles[0]
            if len(bundles) == 1
            else {"slug": group.slug, "repositories": bundles}
        )
        cache_path.write_text(json.dumps(cache_payload, indent=2), encoding="utf-8")

        repo_context, all_langs, started, last_active = build_group_gemini_context(
            group.slug, group.allow_names, bundles
        )

        draft_kwargs: dict[str, Any] = {
            "repo_context": repo_context,
            "voice": profile.get("voice"),
            "api_key": api_key,
            "private": True,
        }
        if group.allow_names:
            draft_kwargs["allow_names"] = group.allow_names
        draft_fields = draft_project_entry(**draft_kwargs)

        draft_entry: dict[str, Any] = {
            "slug": group.slug,
            "title": draft_fields["title"],
            "visibility": "private",
        }
        if draft_fields.get("status"):
            draft_entry["status"] = draft_fields["status"]
        if draft_fields.get("one_liner"):
            draft_entry["one_liner"] = draft_fields["one_liner"]
        draft_entry["summary"] = draft_fields["summary"]
        if draft_fields.get("modules"):
            draft_entry["modules"] = draft_fields["modules"]
        draft_entry["highlights"] = draft_fields["highlights"]
        draft_entry["stack"] = draft_fields["stack"] or all_langs
        if draft_fields.get("role"):
            draft_entry["role"] = draft_fields["role"]
        draft_entry["category"] = draft_fields.get("category") or "Software Engineering"
        draft_entry["started"] = started
        draft_entry["last_active"] = last_active
        draft_entry["featured"] = False
        draft_entry["hidden"] = False
        draft_entry["source"] = "manual"
        draft_entry["approved"] = False

        draft_path = paths.drafts_dir / f"{group.slug}.yaml"
        draft_path.write_text(dump_yaml(draft_entry), encoding="utf-8")
        print(f"📝  Wrote private draft to {draft_path}")

    return 0


def cmd_approve(paths: PortfolioPaths, slug: str) -> int:
    """Review, leak-check, and merge a private draft into portfolio/projects.yaml."""
    require_local_run("approve")

    draft_path = paths.drafts_dir / f"{slug}.yaml"
    if not draft_path.exists():
        print(f"❌ Draft not found: {draft_path}", file=sys.stderr)
        return 1

    draft_raw_text = draft_path.read_text(encoding="utf-8")
    draft_data = load_yaml(draft_path)
    if not isinstance(draft_data, dict):
        print(f"❌ Invalid draft YAML in {draft_path}", file=sys.stderr)
        return 1

    print(f"--- Draft: {draft_path} ---")
    print(draft_raw_text.rstrip())
    print("----------------------------")

    candidate = copy.deepcopy(draft_data)
    candidate["slug"] = candidate.get("slug") or slug
    candidate["visibility"] = "private"
    candidate["approved"] = True
    candidate["source"] = "manual"

    old_projects_text = (
        paths.projects_path.read_text(encoding="utf-8")
        if paths.projects_path.exists()
        else ""
    )
    projects = copy.deepcopy(load_projects(paths))
    replaced = False
    for idx, existing in enumerate(projects):
        if existing.get("slug") == candidate["slug"]:
            projects[idx] = candidate
            replaced = True
            break
    if not replaced:
        projects.append(candidate)

    errors = run_leak_check(
        paths,
        include_private_sources=True,
        projects_override=projects,
        extra_texts={f"drafts/{slug}.yaml": draft_raw_text},
    )
    if errors:
        _print_leak_errors(errors)
        return 1

    save_projects(paths, projects)
    new_projects_text = paths.projects_path.read_text(encoding="utf-8")

    diff = difflib.unified_diff(
        old_projects_text.splitlines(keepends=True),
        new_projects_text.splitlines(keepends=True),
        fromfile="a/portfolio/projects.yaml",
        tofile="b/portfolio/projects.yaml",
    )
    sys.stdout.writelines(diff)
    print(f"✅  Approved '{candidate['slug']}' into {paths.projects_path}")
    return 0


def cmd_render(paths: PortfolioPaths, dry_run: bool = False) -> int:
    """Re-render the full README.md locally from profile.yaml + approved projects."""
    require_local_run("render")

    profile = load_profile(paths)
    projects = load_projects(paths)
    rendered = render_full_readme(profile, projects, paths)

    errors = run_leak_check(
        paths,
        include_private_sources=True,
        profile_override=profile,
        projects_override=projects,
        readme_text_override=rendered,
    )
    if errors:
        _print_leak_errors(errors)
        return 1

    if dry_run:
        sys.stdout.write(rendered)
        return 0

    with paths.readme_path.open("w", encoding="utf-8", newline="") as f:
        f.write(rendered)
    print(f"✅  Rendered full README.md to {paths.readme_path}")
    return 0


def cmd_review(paths: PortfolioPaths) -> int:
    """List pending `needs_review` entries alongside repository README, description, and topics."""
    require_local_run("review")

    projects = load_projects(paths)
    pending = [p for p in projects if p.get("needs_review") is True]
    if not pending:
        print("No entries pending review.")
        return 0

    profile = load_profile(paths) if paths.profile_path.exists() else {}
    github_user = get_github_user(profile)
    github_token = get_github_token(allow_gh_cli=True)
    client = GitHubClient(token=github_token, github_user=github_user)

    for entry in pending:
        slug = str(entry.get("slug") or "")
        repo_url = entry.get("repo_url")
        owner_repo = extract_github_owner_repo(repo_url)
        repo_meta: dict[str, Any] = {}
        readme_extract = ""
        if owner_repo:
            try:
                fetched = client.gh_get(f"{GH_API}/repos/{owner_repo}")
                if isinstance(fetched, dict):
                    repo_meta = fetched
            except Exception:
                repo_meta = {}
            _, readme_extract = client.fetch_readme_raw_and_extract(owner_repo)

        print(f"=== Pending Review: {slug} ===")
        print(f"Title: {entry.get('title')}")
        print(f"Repo URL: {repo_url or '(none)'}")
        print(f"Description: {repo_meta.get('description') or '(none)'}")
        topics = repo_meta.get("topics") or []
        print(f"Topics: {', '.join(topics) if topics else '(none)'}")
        print(f"README extract: {readme_extract or '(empty)'}")
        print("Draft entry:")
        print(dump_yaml(entry).rstrip())
        print("")

    return 0


def cmd_publish(paths: PortfolioPaths, slug: str) -> int:
    """Verify and publish a pending `needs_review` entry into public portfolio rotation."""
    require_local_run("publish")

    projects = copy.deepcopy(load_projects(paths))
    target: dict[str, Any] | None = None
    for entry in projects:
        if entry.get("slug") == slug:
            target = entry
            break

    if target is None:
        print(f"❌ Project '{slug}' not found in {paths.projects_path}.", file=sys.stderr)
        return 1

    if target.get("needs_review") is not True:
        print(
            f"❌ Refusing to publish '{slug}': entry does not have needs_review: true.",
            file=sys.stderr,
        )
        return 1

    target["hidden"] = False
    target["needs_review"] = False
    target["source"] = "manual"

    errors = run_leak_check(
        paths,
        include_private_sources=True,
        projects_override=projects,
    )
    if errors:
        _print_leak_errors(errors)
        return 1

    save_projects(paths, projects)
    print(f"✅  Published '{slug}' (hidden: false, needs_review: false, source: manual).")
    return 0


def cmd_check(paths: PortfolioPaths) -> int:
    """Run leak checks across committed portfolio data, README.md, and local sources if present."""
    errors = run_leak_check(paths, include_private_sources=True)
    if errors:
        _print_leak_errors(errors)
        return 1
    print("✅  Leak check passed.")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m portfolio",
        description="Data-first portfolio pipeline for babaolu.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("weekly", help="Update public projects and README PUBLIC block.")

    draft_p = sub.add_parser(
        "draft-private", help="Locally fetch private repos and draft redacted entries."
    )
    draft_p.add_argument("--slug", default=None, help="Draft only a single configured slug.")

    approve_p = sub.add_parser(
        "approve", help="Review, leak-check, and approve a private draft into projects.yaml."
    )
    approve_p.add_argument("slug", help="Slug of the draft in portfolio/local/drafts/<slug>.yaml.")

    render_p = sub.add_parser(
        "render", help="Locally render the complete README.md from YAML data."
    )
    render_p.add_argument(
        "--dry-run",
        action="store_true",
        help="Print rendered README.md to stdout without writing.",
    )

    sub.add_parser("review", help="Locally inspect pending `needs_review` entries.")

    publish_p = sub.add_parser(
        "publish", help="Leak-check and publish a pending `needs_review` entry."
    )
    publish_p.add_argument("slug", help="Slug of the pending entry in portfolio/projects.yaml.")

    sub.add_parser("check", help="Run leak checks against portfolio data and README.md.")
    return parser


def main(argv: Sequence[str] | None = None, paths: PortfolioPaths | None = None) -> int:
    """CLI entrypoint."""
    parser = build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)
    resolved_paths = paths or PortfolioPaths.default()
    load_dotenv(resolved_paths.root / ".env")

    try:
        if args.command == "weekly":
            return cmd_weekly(resolved_paths)
        if args.command == "draft-private":
            return cmd_draft_private(resolved_paths, slug_filter=args.slug)
        if args.command == "approve":
            return cmd_approve(resolved_paths, slug=args.slug)
        if args.command == "render":
            return cmd_render(resolved_paths, dry_run=args.dry_run)
        if args.command == "review":
            return cmd_review(resolved_paths)
        if args.command == "publish":
            return cmd_publish(resolved_paths, slug=args.slug)
        if args.command == "check":
            return cmd_check(resolved_paths)
    except Exception as exc:
        print(f"❌ Error: {exc}", file=sys.stderr)
        return 1

    return 1
