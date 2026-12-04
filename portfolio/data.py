"""YAML loading, saving, project selection, and normalization helpers."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from .config import PortfolioPaths

PROJECTS_HEADER = (
    "# Portfolio project entries — source of truth for README.md and babaolu.github.io.\n"
    "# Automated runs (`python -m portfolio weekly`) MUST NEVER overwrite entries with\n"
    "# `source: manual` or `visibility: private`.\n"
    "# Optional fields: `priority` (int, lower = earlier; omitted = last),\n"
    "# `status` (active|ongoing|prototype|completed), `extra_links` ([{label, url}]),\n"
    "# `modules` ([{name, description}]); `highlights` supports 2-4 items (up to 6 without modules).\n"
)


@dataclass(frozen=True)
class PrivateSourceGroup:
    """One logical private project entry backed by one or more private repos."""

    slug: str
    repos: list[str]
    allow_names: list[str] = field(default_factory=list)


def load_yaml(path: Path) -> Any:
    """Load YAML from path, returning None if file is empty."""
    with path.open("r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def dump_yaml(data: Any) -> str:
    """Serialize Python data to clean, readable YAML."""
    return yaml.safe_dump(
        data,
        sort_keys=False,
        allow_unicode=True,
        default_flow_style=False,
        width=100,
    )


def load_profile(paths: PortfolioPaths) -> dict[str, Any]:
    """Load portfolio/profile.yaml."""
    if not paths.profile_path.exists():
        raise FileNotFoundError(f"Profile file not found: {paths.profile_path}")
    data = load_yaml(paths.profile_path)
    if not isinstance(data, dict):
        raise ValueError(f"Invalid profile YAML in {paths.profile_path}")
    return data


def load_projects(paths: PortfolioPaths) -> list[dict[str, Any]]:
    """Load portfolio/projects.yaml as a list of project dicts."""
    if not paths.projects_path.exists():
        return []
    data = load_yaml(paths.projects_path)
    if data is None:
        return []
    if isinstance(data, dict) and isinstance(data.get("projects"), list):
        return [dict(item) for item in data["projects"]]
    if isinstance(data, list):
        return [dict(item) for item in data]
    raise ValueError(f"Invalid projects YAML structure in {paths.projects_path}")


def save_projects(paths: PortfolioPaths, projects: list[dict[str, Any]]) -> None:
    """Write portfolio/projects.yaml preserving the file header."""
    paths.projects_path.parent.mkdir(parents=True, exist_ok=True)
    body = dump_yaml(projects)
    with paths.projects_path.open("w", encoding="utf-8") as f:
        f.write(PROJECTS_HEADER + "\n" + body)


def _validate_full_name(full_name: str) -> str:
    cleaned = full_name.strip()
    if "/" not in cleaned:
        raise ValueError(f"Invalid repo full_name '{full_name}' (expected 'owner/repo')")
    return cleaned


def load_private_sources(paths: PortfolioPaths) -> list[PrivateSourceGroup]:
    """Load portfolio/local/private_sources.yaml supporting single and grouped repo forms."""
    if not paths.private_sources_path.exists():
        raise FileNotFoundError(
            f"Private sources file not found: {paths.private_sources_path}"
        )
    raw = load_yaml(paths.private_sources_path)
    if raw is None:
        return []
    if not isinstance(raw, dict):
        raise ValueError(
            f"Invalid private_sources.yaml format in {paths.private_sources_path}"
        )

    # Legacy wrapped mapping: {"repos": {"owner/repo": "slug", ...}}
    if (
        len(raw) == 1
        and "repos" in raw
        and isinstance(raw["repos"], dict)
    ):
        raw = raw["repos"]

    groups_by_slug: dict[str, list[str]] = {}
    allow_by_slug: dict[str, list[str]] = {}

    for key, value in raw.items():
        if not isinstance(key, str):
            raise ValueError("private_sources.yaml keys must be strings")

        if isinstance(value, str):
            full_name = _validate_full_name(key)
            slug = value.strip()
            if not slug:
                raise ValueError(f"Empty slug for private repo '{full_name}'")
            groups_by_slug.setdefault(slug, [])
            if full_name not in groups_by_slug[slug]:
                groups_by_slug[slug].append(full_name)
            allow_by_slug.setdefault(slug, [])
        elif isinstance(value, dict):
            slug = key.strip()
            repos_raw = value.get("repos")
            if not isinstance(repos_raw, list) or not repos_raw:
                raise ValueError(
                    f"Grouped private_sources entry '{slug}' must define a non-empty 'repos' list"
                )
            repos_list = [
                _validate_full_name(str(item))
                for item in repos_raw
                if isinstance(item, str) and item.strip()
            ]
            if not repos_list:
                raise ValueError(
                    f"Grouped private_sources entry '{slug}' must define valid 'owner/repo' strings"
                )
            allow_raw = value.get("allow_names") or []
            if not isinstance(allow_raw, list):
                raise ValueError(
                    f"Grouped private_sources entry '{slug}' field 'allow_names' must be a list"
                )
            allow_list = [str(name).strip() for name in allow_raw if str(name).strip()]
            existing_repos = groups_by_slug.setdefault(slug, [])
            for repo_name in repos_list:
                if repo_name not in existing_repos:
                    existing_repos.append(repo_name)
            existing_allow = allow_by_slug.setdefault(slug, [])
            for allowed in allow_list:
                if allowed not in existing_allow:
                    existing_allow.append(allowed)
        else:
            raise ValueError(
                f"Invalid private_sources.yaml entry for '{key}': expected slug string or group mapping"
            )

    return [
        PrivateSourceGroup(
            slug=slug,
            repos=repos,
            allow_names=allow_by_slug.get(slug, []),
        )
        for slug, repos in groups_by_slug.items()
    ]


def slugify(value: str) -> str:
    """Convert a repository or project name into a clean lowercase slug."""
    cleaned = re.sub(r"[^a-zA-Z0-9]+", "-", value.strip().lower()).strip("-")
    return cleaned or "project"


def normalize_repo_url(url: str | None) -> str:
    """Normalize a GitHub repository URL for comparison."""
    if not url:
        return ""
    cleaned = url.strip().rstrip("/")
    if cleaned.endswith(".git"):
        cleaned = cleaned[:-4]
    return cleaned.lower()


def extract_github_owner_repo(url: str | None) -> str | None:
    """Extract lowercase 'owner/repo' from a github.com URL, if applicable."""
    if not url:
        return None
    m = re.match(
        r"^https?://(?:www\.)?github\.com/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+?)(?:\.git)?/?(?:[#?].*)?$",
        url.strip(),
        re.IGNORECASE,
    )
    if not m:
        return None
    return f"{m.group(1)}/{m.group(2)}".lower()


def _project_sort_key(project: dict[str, Any]) -> tuple[int, int, int, str]:
    """Sort key (used with reverse=True): priority asc (missing last), featured, last_active desc."""
    raw_priority = project.get("priority")
    has_priority = isinstance(raw_priority, int) and not isinstance(raw_priority, bool)
    priority_val = -raw_priority if has_priority else 0
    return (
        1 if has_priority else 0,
        priority_val,
        1 if project.get("featured") else 0,
        str(project.get("last_active") or ""),
    )


def select_public_projects(
    projects: list[dict[str, Any]], limit: int = 6
) -> list[dict[str, Any]]:
    """Return approved, visible public projects: priority asc (missing last), featured, then most recent."""
    eligible = [
        p
        for p in projects
        if p.get("visibility") == "public"
        and p.get("approved") is True
        and not p.get("hidden", False)
    ]
    eligible.sort(key=_project_sort_key, reverse=True)
    return eligible[:limit]


def select_private_projects(projects: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Return approved, visible private projects: priority asc (missing last), featured, then most recent."""
    eligible = [
        p
        for p in projects
        if p.get("visibility") == "private"
        and p.get("approved") is True
        and not p.get("hidden", False)
    ]
    eligible.sort(key=_project_sort_key, reverse=True)
    return eligible


def find_matching_project(
    projects: list[dict[str, Any]], repo: dict[str, Any]
) -> dict[str, Any] | None:
    """Find an existing project entry matching a public GitHub repo via repo_url, extra_links, or slug."""
    target_url = normalize_repo_url(repo.get("html_url"))
    target_slug = slugify(repo.get("name", ""))

    if target_url:
        for proj in projects:
            if normalize_repo_url(proj.get("repo_url")) == target_url:
                return proj
            for link in proj.get("extra_links") or []:
                if isinstance(link, dict) and normalize_repo_url(link.get("url")) == target_url:
                    return proj

    for proj in projects:
        if proj.get("visibility") == "public" and slugify(proj.get("slug", "")) == target_slug:
            return proj

    return None
