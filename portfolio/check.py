"""Leak check engine for portfolio data, drafts, and rendered README content."""

from __future__ import annotations

import re
from typing import Any

from .config import PortfolioPaths
from .data import (
    dump_yaml,
    extract_github_owner_repo,
    load_private_sources,
    load_profile,
    load_projects,
    validate_project_architecture,
    validate_project_media,
)

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
GITHUB_URL_RE = re.compile(
    r"(?:https?://(?:www\.)?)?github\.com/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+)",
    re.IGNORECASE,
)

GITHUB_NON_REPO_PREFIXES = {
    "about",
    "explore",
    "features",
    "issues",
    "login",
    "marketplace",
    "notifications",
    "orgs",
    "pulls",
    "settings",
    "sponsors",
    "topics",
    "users",
}

SECRET_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("GitHub token", re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9_]{20,}|github_pat_[A-Za-z0-9_]{20,})\b")),
    ("Google/Gemini API key", re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b")),
    ("AWS access key", re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")),
    ("API secret key", re.compile(r"\b(?:sk-(?:proj-|live-|test-)?[A-Za-z0-9_-]{20,}|sk_(?:live|test)_[A-Za-z0-9]{16,})\b")),
    ("Slack token", re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}\b")),
    ("JWT token", re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b")),
    ("Bearer token", re.compile(r"\bBearer\s+[A-Za-z0-9._-]{20,}")),
    ("Private key block", re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----")),
    (
        "Database/broker connection string",
        re.compile(
            r"(?:postgres|postgresql|mysql|mongodb(?:\+srv)?|redis|rediss|amqp|amqps|mssql|cockroachdb)://[^\s'\"`<>)]+",
            re.IGNORECASE,
        ),
    ),
]

IPV4_RE = re.compile(
    r"\b(?:(?:25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)\.){3}(?:25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)\b"
)
IPV6_RE = re.compile(
    r"(?<![A-Za-z0-9:])(?:(?:[0-9a-fA-F]{1,4}:){7}[0-9a-fA-F]{1,4}|fe80:[0-9a-fA-F:]+)(?![A-Za-z0-9:])"
)
LOCALHOST_RE = re.compile(
    r"(?:https?://(?:localhost|127\.0\.0\.1|0\.0\.0\.0|\[::1\])(?::\d+)?(?:/[^\s'\"<>)]*)?|\blocalhost:\d+\b)",
    re.IGNORECASE,
)
ENV_LINE_RE = re.compile(
    r"(?m)^\s*(?:-\s*)?(?:export\s+)?[A-Z][A-Z0-9_]{1,}\s*=\s*\S+"
)


def _scan_text_for_leaks(
    label: str,
    text: str,
    contact_email: str | None,
    known_public_repos: set[str],
    private_repo_full_names: list[str],
    private_repo_short_names: list[str],
) -> list[str]:
    """Scan a text blob for any disallowed patterns and return error messages."""
    errors: list[str] = []
    if not text:
        return errors

    lowered = text.lower()

    for full_name in private_repo_full_names:
        if full_name.lower() in lowered:
            errors.append(
                f"{label}: contains private repository full_name '{full_name}'"
            )

    for repo_name in private_repo_short_names:
        pattern = re.compile(
            r"(?<![A-Za-z0-9_-])" + re.escape(repo_name) + r"(?![A-Za-z0-9_-])",
            re.IGNORECASE,
        )
        if pattern.search(text):
            errors.append(
                f"{label}: contains private repository name '{repo_name}'"
            )

    for match in GITHUB_URL_RE.finditer(text):
        owner = match.group(1)
        repo = match.group(2).rstrip(".")
        if repo.endswith(".git"):
            repo = repo[:-4]
        if owner.lower() in GITHUB_NON_REPO_PREFIXES:
            continue
        owner_repo = f"{owner}/{repo}".lower()
        if owner_repo not in known_public_repos:
            errors.append(
                f"{label}: contains GitHub URL to repo not known to be public: 'github.com/{owner}/{repo}'"
            )

    allowed_email = (contact_email or "").strip().lower()
    for match in EMAIL_RE.finditer(text):
        found_email = match.group(0).strip()
        if found_email.lower() != allowed_email:
            errors.append(
                f"{label}: contains email address '{found_email}' other than contact email"
            )

    for pattern_name, pattern in SECRET_PATTERNS:
        if pattern.search(text):
            errors.append(f"{label}: contains potential secret ({pattern_name})")

    for match in IPV4_RE.finditer(text):
        errors.append(f"{label}: contains IP address '{match.group(0)}'")

    for match in IPV6_RE.finditer(text):
        errors.append(f"{label}: contains IPv6 address '{match.group(0)}'")

    for match in LOCALHOST_RE.finditer(text):
        errors.append(f"{label}: contains localhost URL '{match.group(0)}'")

    for match in ENV_LINE_RE.finditer(text):
        errors.append(f"{label}: contains .env-style KEY=value line")

    return errors


def _validate_project_entries(projects: list[dict[str, Any]]) -> list[str]:
    """Verify structural invariants on private entries, architecture, and media fields."""
    errors: list[str] = []
    for idx, entry in enumerate(projects):
        slug = str(entry.get("slug") or f"entry[{idx}]")
        if entry.get("visibility") == "private":
            if "repo_url" in entry and entry["repo_url"] is not None:
                errors.append(
                    f"projects.yaml ({slug}): private entry must not have repo_url set"
                )
            if entry.get("approved") is not True:
                errors.append(
                    f"projects.yaml ({slug}): private entry must have approved: true"
                )
        if "architecture" in entry and entry["architecture"] is not None:
            errors.extend(validate_project_architecture(entry["architecture"], slug))
        if "media" in entry and entry["media"] is not None:
            errors.extend(validate_project_media(entry["media"], slug))
    return errors


def run_leak_check(
    paths: PortfolioPaths,
    *,
    include_private_sources: bool = True,
    profile_override: dict[str, Any] | None = None,
    projects_override: list[dict[str, Any]] | None = None,
    readme_text_override: str | None = None,
    extra_texts: dict[str, str] | None = None,
    extra_public_repos: set[str] | None = None,
) -> list[str]:
    """Run all leak and invariant checks across portfolio data and rendered output."""
    errors: list[str] = []

    profile = (
        profile_override
        if profile_override is not None
        else (load_profile(paths) if paths.profile_path.exists() else {})
    )
    projects = (
        projects_override
        if projects_override is not None
        else load_projects(paths)
    )

    errors.extend(_validate_project_entries(projects))

    contact_email = None
    if isinstance(profile.get("contact"), dict):
        contact_email = profile["contact"].get("email")

    known_public_repos: set[str] = {r.lower() for r in (extra_public_repos or set())}
    for proj in projects:
        if proj.get("visibility") == "public":
            owner_repo = extract_github_owner_repo(proj.get("repo_url"))
            if owner_repo:
                known_public_repos.add(owner_repo)
            for link in proj.get("extra_links") or []:
                if isinstance(link, dict):
                    extra_repo = extract_github_owner_repo(link.get("url"))
                    if extra_repo:
                        known_public_repos.add(extra_repo)

    private_full_names: list[str] = []
    private_short_names: list[str] = []
    if include_private_sources and paths.private_sources_path.exists():
        groups = load_private_sources(paths)
        allow_names_lower = {
            allowed.lower()
            for group in groups
            for allowed in group.allow_names
        }
        for group in groups:
            for full_name in group.repos:
                if full_name not in private_full_names:
                    private_full_names.append(full_name)
                short_name = full_name.split("/")[-1].strip()
                if (
                    short_name
                    and short_name.lower() not in allow_names_lower
                    and short_name not in private_short_names
                ):
                    private_short_names.append(short_name)

    texts_to_scan: dict[str, str] = {}
    if profile_override is not None:
        texts_to_scan["profile.yaml"] = dump_yaml(profile_override)
    elif paths.profile_path.exists():
        texts_to_scan["profile.yaml"] = paths.profile_path.read_text(encoding="utf-8")

    if projects_override is not None:
        texts_to_scan["projects.yaml"] = dump_yaml(projects_override)
    elif paths.projects_path.exists():
        texts_to_scan["projects.yaml"] = paths.projects_path.read_text(encoding="utf-8")

    if readme_text_override is not None:
        texts_to_scan["README.md"] = readme_text_override
    elif paths.readme_path.exists():
        texts_to_scan["README.md"] = paths.readme_path.read_text(encoding="utf-8")

    if extra_texts:
        texts_to_scan.update(extra_texts)

    for label, text in texts_to_scan.items():
        errors.extend(
            _scan_text_for_leaks(
                label=label,
                text=text,
                contact_email=contact_email,
                known_public_repos=known_public_repos,
                private_repo_full_names=private_full_names,
                private_repo_short_names=private_short_names,
            )
        )

    return errors
