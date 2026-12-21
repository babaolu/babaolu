"""GitHub REST API client with strict public-only enforcement for weekly runs."""

from __future__ import annotations

import base64
import re
from concurrent.futures import ThreadPoolExecutor
from typing import Any

import requests

from .config import COMMITS_LIMIT, GH_API, README_CHARS


def is_public_repo(repo: dict[str, Any]) -> bool:
    """Return True only if the repository metadata does not mark it private."""
    if not isinstance(repo, dict):
        return False
    if repo.get("private") is True or bool(repo.get("private")):
        return False
    if str(repo.get("visibility") or "").lower() == "private":
        return False
    return True


def clean_readme_text(raw_markdown: str, limit: int = README_CHARS) -> str:
    """Strip HTML tags, markdown badges, and headings from README text."""
    content = re.sub(r"<[^>]+>", "", raw_markdown)
    content = re.sub(r"!\[[^\]]*\]\([^)]+\)", "", content)
    lines = [
        line.strip()
        for line in content.splitlines()
        if line.strip() and not line.strip().startswith("#")
    ]
    return " ".join(lines)[:limit]


class GitHubClient:
    """Thin GitHub REST API v3 wrapper."""

    def __init__(
        self,
        token: str,
        github_user: str,
        session: requests.Session | None = None,
    ) -> None:
        self.github_user = github_user
        self.session = session or requests.Session()
        self.session.headers.update(
            {
                "Authorization": f"Bearer {token}",
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": "2022-11-28",
            }
        )

    def gh_get(self, url: str) -> Any:
        """Execute a GET request against the GitHub API and return decoded JSON."""
        resp = self.session.get(url, timeout=15)
        resp.raise_for_status()
        return resp.json()

    def fetch_all_public_repos(self) -> list[dict[str, Any]]:
        """Fetch owned public repositories, skipping untouched forks and any private entries."""
        repos: list[dict[str, Any]] = []
        page = 1
        while True:
            batch = self.gh_get(
                f"{GH_API}/users/{self.github_user}/repos"
                f"?type=public&per_page=100&page={page}"
            )
            if not batch:
                break
            for repo in batch:
                if not is_public_repo(repo):
                    continue
                if repo.get("fork") and (repo.get("pushed_at") or "") <= (
                    repo.get("created_at") or ""
                ):
                    continue
                repos.append(repo)
            page += 1
        return repos

    def fetch_accessible_private_repos(self) -> list[dict[str, Any]]:
        """List private repos the token can see (owned, collaborator, org member).

        Needs a user token or a fine-grained PAT (PORTFOLIO_READ_TOKEN in CI); the Actions
        GITHUB_TOKEN cannot list them.
        """
        repos: list[dict[str, Any]] = []
        page = 1
        while True:
            batch = self.gh_get(
                f"{GH_API}/user/repos?visibility=private"
                f"&affiliation=owner,collaborator,organization_member"
                f"&per_page=100&page={page}"
            )
            if not batch:
                break
            for repo in batch:
                if isinstance(repo, dict) and repo.get("private") is True:
                    repos.append(repo)
            if len(batch) < 100:
                break
            page += 1
        return repos

    def fetch_external_public_contributions(
        self, existing_repo_names: set[str]
    ) -> list[dict[str, Any]]:
        """Scan public user events for external repos pushed to, filtering out private repos."""
        external_repos: list[dict[str, Any]] = []
        seen = {name.lower() for name in existing_repo_names}
        user_prefix = f"{self.github_user.lower()}/"

        for page in range(1, 4):
            try:
                events = self.gh_get(
                    f"{GH_API}/users/{self.github_user}/events/public"
                    f"?per_page=100&page={page}"
                )
                if not events:
                    break
            except Exception:
                break

            for event in events:
                if event.get("public") is False:
                    continue
                if event.get("type") != "PushEvent":
                    continue
                repo_name = event.get("repo", {}).get("name", "")
                repo_lower = repo_name.lower()

                if (
                    repo_name
                    and repo_lower not in seen
                    and not repo_lower.startswith(user_prefix)
                ):
                    seen.add(repo_lower)
                    try:
                        repo_data = self.gh_get(f"{GH_API}/repos/{repo_name}")
                        if not is_public_repo(repo_data):
                            continue
                        repo_data["pushed_at"] = event.get("created_at") or repo_data.get(
                            "pushed_at"
                        )
                        external_repos.append(repo_data)
                    except Exception:
                        continue
        return external_repos

    def fetch_languages(self, full_name: str) -> dict[str, int]:
        """Fetch language byte counts for a repository."""
        try:
            data = self.gh_get(f"{GH_API}/repos/{full_name}/languages")
            return data if isinstance(data, dict) else {}
        except Exception:
            return {}

    def fetch_readme_raw_and_extract(
        self, full_name: str, limit: int = README_CHARS
    ) -> tuple[str, str]:
        """Fetch raw README markdown and a cleaned extract."""
        try:
            data = self.gh_get(f"{GH_API}/repos/{full_name}/readme")
            raw = base64.b64decode(data["content"]).decode("utf-8", errors="ignore")
            return raw, clean_readme_text(raw, limit=limit)
        except Exception:
            return "", ""

    def fetch_file_text(self, full_name: str, path: str, limit: int = 1200) -> str:
        """Fetch a single text file from a repository."""
        try:
            data = self.gh_get(f"{GH_API}/repos/{full_name}/contents/{path}")
            if isinstance(data, dict) and data.get("content"):
                raw = base64.b64decode(data["content"]).decode("utf-8", errors="ignore")
                return clean_readme_text(raw, limit=limit)
        except Exception:
            pass
        return ""

    def fetch_tree_paths(self, full_name: str) -> list[str]:
        """Fetch repository file paths from the HEAD tree."""
        try:
            data = self.gh_get(f"{GH_API}/repos/{full_name}/git/trees/HEAD?recursive=1")
            if isinstance(data, dict) and isinstance(data.get("tree"), list):
                return [
                    str(item["path"])
                    for item in data["tree"]
                    if isinstance(item, dict) and item.get("path")
                ]
        except Exception:
            pass
        return []

    def fetch_recent_commits(
        self, full_name: str, fallback_unfiltered: bool = False
    ) -> list[str]:
        """Return recent commit summary lines authored by the user."""
        try:
            commits = self.gh_get(
                f"{GH_API}/repos/{full_name}/commits"
                f"?author={self.github_user}&per_page={COMMITS_LIMIT}"
            )
            if not commits and fallback_unfiltered:
                commits = self.gh_get(
                    f"{GH_API}/repos/{full_name}/commits?per_page={COMMITS_LIMIT}"
                )
            return [
                c["commit"]["message"].splitlines()[0]
                for c in (commits or [])
                if c.get("commit", {}).get("message")
            ]
        except Exception:
            return []

    def build_public_repo_detail(self, repo: dict[str, Any]) -> dict[str, Any] | None:
        """Build a rich detail dict for a public repo, dropping private repos."""
        if not is_public_repo(repo):
            return None

        full_name = repo["full_name"]
        langs = self.fetch_languages(full_name)
        top_langs = sorted(langs, key=langs.get, reverse=True)[:5]
        _, readme_extract = self.fetch_readme_raw_and_extract(full_name)

        return {
            "name": repo["name"],
            "full_name": full_name,
            "url": repo.get("html_url", ""),
            "homepage": repo.get("homepage") or "",
            "description": repo.get("description") or "",
            "topics": repo.get("topics") or [],
            "stars": repo.get("stargazers_count", 0),
            "forks": repo.get("forks_count", 0),
            "primary_language": repo.get("language") or "",
            "all_languages": top_langs,
            "pushed_at": repo.get("pushed_at") or "",
            "created_at": repo.get("created_at") or "",
            "readme_extract": readme_extract,
            "recent_commits": self.fetch_recent_commits(full_name),
        }

    def collect_public_repo_details(
        self, repos: list[dict[str, Any]], max_workers: int = 6
    ) -> list[dict[str, Any]]:
        """Filter private repos and collect rich details concurrently."""
        public_repos = [r for r in repos if is_public_repo(r)]
        if not public_repos:
            return []
        workers = max(1, min(max_workers, len(public_repos)))
        with ThreadPoolExecutor(max_workers=workers) as executor:
            results = list(executor.map(self.build_public_repo_detail, public_repos))
        return [item for item in results if item is not None]

    def fetch_private_repo_bundle(
        self, full_name: str, *, include_docs: bool = True, readme_limit: int = 2000
    ) -> dict[str, Any]:
        """Fetch metadata, languages, README, doc/ADR excerpts, schema paths, and commits."""
        repo = self.gh_get(f"{GH_API}/repos/{full_name}")
        langs = self.fetch_languages(full_name)
        top_langs = sorted(langs, key=langs.get, reverse=True)[:8]
        raw_readme, readme_extract = self.fetch_readme_raw_and_extract(
            full_name, limit=readme_limit
        )
        commits = self.fetch_recent_commits(full_name, fallback_unfiltered=True)

        doc_extracts: dict[str, str] = {}
        schema_and_arch_paths: list[str] = []

        if include_docs:
            tree_paths = self.fetch_tree_paths(full_name)
            doc_candidates = [
                p
                for p in tree_paths
                if p.lower().endswith(".md")
                and (
                    p.lower().startswith("docs/")
                    or p.lower().startswith("decisions/")
                )
            ][:4]
            for doc_path in doc_candidates:
                excerpt = self.fetch_file_text(full_name, doc_path, limit=700)
                if excerpt:
                    doc_extracts[doc_path] = excerpt

            schema_and_arch_paths = [
                p
                for p in tree_paths
                if re.search(
                    r"(?:migrat|schema|alembic|drizzle|supabase|rbac|ai|llm|route|service|package\.json)",
                    p,
                    re.IGNORECASE,
                )
            ][:40]

        return {
            "full_name": full_name,
            "repo_metadata": repo,
            "languages": langs,
            "top_languages": top_langs,
            "raw_readme": raw_readme,
            "readme_extract": readme_extract,
            "doc_extracts": doc_extracts,
            "schema_and_arch_paths": schema_and_arch_paths,
            "recent_commits": commits,
        }
