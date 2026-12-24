"""Automatic private-repository sync for the weekly run.

How it works (no local files involved, so it behaves the same from any machine):
  * A read-only token in the PORTFOLIO_READ_TOKEN secret lists every private repo.
  * Repos owned by the profile user are included by default. Repos owned by anyone
    else (client or organisation work) are included only with the `portfolio-include`
    topic. The `portfolio-ignore` topic keeps any repo off.
  * `portfolio-group-<slug>` topics merge several repos into one project.
  * Existing private entries are linked by repo id, then by slug (exact match, or the
    repo slug starting with "<entry slug>-"). Linked entries only get dates and ids
    refreshed; their copy is never touched.
  * Unlinked groups get a redacted Gemini entry, a private-name leak check, and are
    published straight away (source: auto). More than BULK_LIMIT new projects in one
    run are held until a manual run with allow_bulk_private.

The repository is public, so its Actions logs are public: nothing in this module
prints a private repository name. Names and errors only go to Telegram.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Any, Callable

import requests

from .check import _scan_text_for_leaks
from .data import advance_month, dump_yaml, slugify
from .gemini_client import draft_project_entry
from .github_client import GitHubClient

IGNORE_TOPIC = "portfolio-ignore"
INCLUDE_TOPIC = "portfolio-include"
GROUP_TOPIC_PREFIX = "portfolio-group-"
BULK_LIMIT = 3
TELEGRAM_API = "https" + "://api.telegram.org"


def build_group_gemini_context(
    slug: str, allow_names: list[str], bundles: list[dict[str, Any]]
) -> tuple[dict[str, Any], list[str], str, str]:
    """Assemble capped per-repo context for a private repo group into one Gemini payload."""
    per_repo_readme_cap = 1500 if len(bundles) > 1 else 2500
    all_langs: list[str] = []
    created_dates: list[str] = []
    pushed_dates: list[str] = []
    repo_summaries: list[dict[str, Any]] = []

    for idx, bundle in enumerate(bundles, start=1):
        meta = bundle.get("repo_metadata") or {}
        top_langs = bundle.get("top_languages") or []
        for lang in top_langs:
            if lang not in all_langs:
                all_langs.append(lang)
        if meta.get("created_at"):
            created_dates.append(str(meta["created_at"])[:7])
        if meta.get("pushed_at"):
            pushed_dates.append(str(meta["pushed_at"])[:7])

        repo_summaries.append(
            {
                "component_index": idx,
                "description": meta.get("description") or "",
                "topics": meta.get("topics") or [],
                "primary_language": meta.get("language") or "",
                "languages": top_langs,
                "created_at": str(meta.get("created_at") or "")[:10],
                "pushed_at": str(meta.get("pushed_at") or "")[:10],
                "readme_extract": str(bundle.get("readme_extract") or "")[:per_repo_readme_cap],
                "doc_extracts": bundle.get("doc_extracts") or {},
                "schema_and_arch_paths": (bundle.get("schema_and_arch_paths") or [])[:25],
                "recent_commits": (bundle.get("recent_commits") or [])[:10],
            }
        )

    started = min(created_dates) if created_dates else ""
    last_active = max(pushed_dates) if pushed_dates else ""
    context = {
        "slug": slug,
        "allow_names": allow_names,
        "repo_count": len(bundles),
        "all_languages": all_langs,
        "repositories": repo_summaries,
    }
    return context, all_langs, started, last_active


def send_telegram(text: str) -> bool:
    """Send a private Telegram message if TELEGRAM_BOT_TOKEN/CHAT_ID are set. Never raises."""
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if not token or not chat_id:
        return False
    try:
        resp = requests.post(
            f"{TELEGRAM_API}/bot{token}/sendMessage",
            json={
                "chat_id": chat_id,
                "text": text[:4000],
                "disable_web_page_preview": True,
            },
            timeout=20,
        )
        return bool(resp.ok)
    except Exception:
        return False


def _topics(repo: dict[str, Any]) -> list[str]:
    return [str(t).lower() for t in (repo.get("topics") or [])]


def _owner(repo: dict[str, Any]) -> str:
    owner = repo.get("owner") or {}
    if isinstance(owner, dict) and owner.get("login"):
        return str(owner["login"])
    return str(repo.get("full_name") or "").split("/")[0]


def _is_personal(repo: dict[str, Any], github_user: str) -> bool:
    return _owner(repo).lower() == github_user.lower()


def split_private_repos(
    repos: list[dict[str, Any]], github_user: str
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Return (eligible, ignored). Non-personal repos without the include topic are neither."""
    eligible: list[dict[str, Any]] = []
    ignored: list[dict[str, Any]] = []
    for repo in repos:
        if repo.get("private") is not True:
            continue
        topics = _topics(repo)
        if IGNORE_TOPIC in topics:
            ignored.append(repo)
            continue
        included = INCLUDE_TOPIC in topics
        if not _is_personal(repo, github_user) and not included:
            continue
        if repo.get("fork") and not included:
            continue
        if int(repo.get("size") or 0) == 0 and not included:
            continue  # empty repository, nothing to describe yet
        eligible.append(repo)
    return eligible, ignored


@dataclass
class RepoGroup:
    slug: str
    repos: list[dict[str, Any]] = field(default_factory=list)

    @property
    def ids(self) -> list[int]:
        return sorted(int(r["id"]) for r in self.repos if r.get("id") is not None)

    @property
    def full_names(self) -> list[str]:
        return [str(r["full_name"]) for r in self.repos]

    @property
    def latest_push(self) -> str:
        return max((str(r.get("pushed_at") or "")[:7] for r in self.repos), default="")


def group_repos(repos: list[dict[str, Any]]) -> dict[str, RepoGroup]:
    groups: dict[str, RepoGroup] = {}
    for repo in repos:
        slug = ""
        for topic in _topics(repo):
            if topic.startswith(GROUP_TOPIC_PREFIX) and len(topic) > len(GROUP_TOPIC_PREFIX):
                slug = slugify(topic[len(GROUP_TOPIC_PREFIX):])
                break
        if not slug:
            slug = slugify(str(repo.get("name") or ""))
        groups.setdefault(slug, RepoGroup(slug=slug)).repos.append(repo)
    return groups


def match_private_entry(
    group: RepoGroup, projects: list[dict[str, Any]]
) -> dict[str, Any] | None:
    private_entries = [p for p in projects if p.get("visibility") == "private"]
    ids = set(group.ids)
    for entry in private_entries:
        if ids & {int(i) for i in (entry.get("private_repo_ids") or [])}:
            return entry
    for entry in private_entries:
        if str(entry.get("slug") or "") == group.slug:
            return entry
    for entry in private_entries:
        slug = str(entry.get("slug") or "")
        if slug and group.slug.startswith(f"{slug}-"):
            return entry
    return None


@dataclass
class PrivateSyncResult:
    published: list[str] = field(default_factory=list)  # public titles
    linked: int = 0
    dates_advanced: int = 0
    removed: list[str] = field(default_factory=list)  # public titles
    held: list[str] = field(default_factory=list)  # private detail, Telegram only
    telegram_lines: list[str] = field(default_factory=list)  # private detail

    @property
    def changed(self) -> bool:
        return bool(self.published or self.linked or self.dates_advanced or self.removed)

    def log_line(self) -> str:
        return (
            f"🔒  Private sync: {len(self.published)} published, {self.linked} linked, "
            f"{self.dates_advanced} date(s) advanced, {len(self.removed)} removed, "
            f"{len(self.held)} held (details on Telegram)."
        )

    def telegram_text(self) -> str:
        lines = ["Portfolio private sync"]
        lines.extend(self.telegram_lines)
        if self.held:
            lines.append("Needs your attention:")
            lines.extend(f"- {item}" for item in self.held)
        return "\n".join(lines)


def sync_private_projects(
    projects: list[dict[str, Any]],
    client: GitHubClient,
    github_user: str,
    profile: dict[str, Any],
    get_api_key: Callable[[], str],
    allow_bulk: bool = False,
    draft_fn: Callable[..., dict[str, Any]] = draft_project_entry,
) -> PrivateSyncResult:
    """Mutate `projects` in place with linked, refreshed, removed and new private entries."""
    result = PrivateSyncResult()
    repos = client.fetch_accessible_private_repos()
    eligible, ignored = split_private_repos(repos, github_user)
    ignored_ids = {int(r["id"]) for r in ignored if r.get("id") is not None}
    all_full_names = [str(r.get("full_name") or "") for r in repos if r.get("full_name")]

    new_groups: list[RepoGroup] = []
    for group in group_repos(eligible).values():
        entry = match_private_entry(group, projects)
        if entry is None:
            new_groups.append(group)
            continue
        merged_ids = sorted(
            {int(i) for i in (entry.get("private_repo_ids") or [])} | set(group.ids)
        )
        if merged_ids != list(entry.get("private_repo_ids") or []):
            entry["private_repo_ids"] = merged_ids
            result.linked += 1
            result.telegram_lines.append(
                f"Linked {', '.join(group.full_names)} to '{entry.get('title')}'."
            )
        if entry.get("pin_dates") is not True:
            current = str(entry.get("last_active") or "")
            newer = advance_month(current, group.latest_push)
            if newer and newer != current:
                entry["last_active"] = newer
                result.dates_advanced += 1

    # Remove auto-published entries once every repo behind them is tagged portfolio-ignore.
    for entry in list(projects):
        if entry.get("visibility") != "private" or entry.get("source") != "auto":
            continue
        entry_ids = {int(i) for i in (entry.get("private_repo_ids") or [])}
        if entry_ids and entry_ids <= ignored_ids:
            projects.remove(entry)
            result.removed.append(str(entry.get("title") or entry.get("slug")))
            result.telegram_lines.append(
                f"Removed '{entry.get('title')}' (its repos are tagged {IGNORE_TOPIC})."
            )

    if not new_groups:
        return result

    if len(new_groups) > BULK_LIMIT and not allow_bulk:
        result.held.append(
            f"{len(new_groups)} new private projects found (limit {BULK_LIMIT} per run): "
            + "; ".join(", ".join(g.full_names) for g in new_groups)
        )
        result.held.append(
            f"Tag any to skip with: gh repo edit OWNER/REPO --add-topic {IGNORE_TOPIC}"
        )
        result.held.append(
            "Then publish the rest with: gh workflow run update-profile.yml "
            "-R babaolu/babaolu -f allow_bulk_private=true"
        )
        return result

    contact_email = None
    if isinstance(profile.get("contact"), dict):
        contact_email = profile["contact"].get("email")

    api_key = get_api_key()
    existing_slugs = {str(p.get("slug") or "") for p in projects}

    for group in new_groups:
        try:
            personal_names = [
                str(r["name"]) for r in group.repos if _is_personal(r, github_user)
            ]
            bundles = [client.fetch_private_repo_bundle(n) for n in group.full_names]
            context, all_langs, started, last_active = build_group_gemini_context(
                group.slug, personal_names, bundles
            )
            draft = draft_fn(
                repo_context=context,
                voice=profile.get("voice"),
                api_key=api_key,
                private=True,
                allow_names=personal_names or None,
            )

            slug = group.slug
            idx = 2
            while slug in existing_slugs:
                slug = f"{group.slug}-{idx}"
                idx += 1

            entry: dict[str, Any] = {
                "slug": slug,
                "title": draft.get("title") or (personal_names[0] if personal_names else slug),
                "visibility": "private",
            }
            if draft.get("status"):
                entry["status"] = draft["status"]
            if draft.get("one_liner"):
                entry["one_liner"] = draft["one_liner"]
            entry["summary"] = draft["summary"]
            if draft.get("modules"):
                entry["modules"] = draft["modules"]
            entry["highlights"] = draft["highlights"]
            entry["stack"] = draft.get("stack") or all_langs
            if draft.get("role"):
                entry["role"] = draft["role"]
            entry["category"] = draft.get("category") or "Software Engineering"
            entry["started"] = started
            entry["last_active"] = last_active
            entry["featured"] = False
            entry["hidden"] = False
            entry["source"] = "auto"
            entry["approved"] = True
            entry["private_repo_ids"] = group.ids

            if not entry["summary"] or not entry["highlights"]:
                result.held.append(f"{', '.join(group.full_names)}: draft came back empty; skipped.")
                continue

            allowed_lower = {n.lower() for n in personal_names}
            banned_short = sorted(
                {
                    n.split("/")[-1]
                    for n in all_full_names
                    if n.split("/")[-1].lower() not in allowed_lower
                }
            )
            errors = _scan_text_for_leaks(
                label=f"new entry for {', '.join(group.full_names)}",
                text=dump_yaml(entry),
                contact_email=contact_email,
                known_public_repos=set(),
                private_repo_full_names=all_full_names,
                private_repo_short_names=banned_short,
            )
            if errors:
                result.held.append(
                    f"{', '.join(group.full_names)}: leak check blocked publishing: "
                    + "; ".join(errors[:4])
                )
                continue

            projects.append(entry)
            existing_slugs.add(slug)
            result.published.append(str(entry["title"]))
            result.telegram_lines.append(
                f"Published '{entry['title']}' from {', '.join(group.full_names)}. "
                f"To take it down: gh repo edit {group.full_names[0]} --add-topic {IGNORE_TOPIC} "
                "(removed on the next run), or set hidden: true in portfolio/projects.yaml."
            )
        except Exception as exc:  # keep going; report privately
            result.held.append(
                f"{', '.join(group.full_names)}: {type(exc).__name__}: {str(exc)[:300]}"
            )

    return result
