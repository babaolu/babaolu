"""Tests that `one_liner` reaches new entries and curated fields survive weekly runs."""

from __future__ import annotations

import copy
from typing import Any
from unittest.mock import patch

import pytest

from portfolio.cli import main
from portfolio.config import GH_API, PortfolioPaths
from portfolio.data import load_projects, load_yaml, save_projects
from portfolio.private_sync import sync_private_projects

CURATED: dict[str, Any] = {
    "one_liner": "A curated sentence that automation must keep.",
    "on_cv": False,
    "priority": 4,
    "architecture": {
        "direction": "LR",
        "nodes": [{"id": "a", "label": "A", "detail": "Does A.", "kind": "service"}],
        "edges": [],
    },
    "media": [{"type": "image", "src": "shot.png", "alt": "Screenshot"}],
}


def _entry(slug: str, visibility: str, source: str, **extra: Any) -> dict[str, Any]:
    entry: dict[str, Any] = {
        "slug": slug,
        "title": slug,
        "visibility": visibility,
        "summary": "A summary.",
        "highlights": ["One", "Two"],
        "stack": ["Python"],
        "category": "Systems",
        "started": "2026-01",
        "last_active": "2026-02",
        "featured": False,
        "hidden": False,
        "source": source,
        "approved": True,
        **extra,
    }
    if visibility == "public":
        entry["repo_url"] = f"https://github.com/babaolu/{slug}"
    return entry


def _repo(name: str, rid: int, private: bool) -> dict[str, Any]:
    return {
        "id": rid,
        "name": name,
        "full_name": f"babaolu/{name}",
        "html_url": f"https://github.com/babaolu/{name}",
        "owner": {"login": "babaolu"},
        "private": private,
        "fork": False,
        "size": 50,
        "topics": [],
        "created_at": "2026-01-01T00:00:00Z",
        "pushed_at": "2026-12-20T00:00:00Z",
    }


def _draft(**extra: Any) -> dict[str, Any]:
    return {
        "title": "Drafted Project",
        "summary": "A drafted summary.",
        "highlights": ["One", "Two"],
        "stack": ["Python"],
        "category": "Systems",
        **extra,
    }


def _fake_gh_get(self: Any, url: str) -> Any:
    if url.startswith(f"{GH_API}/users/babaolu/repos"):
        names = ["pub-manual", "pub-auto", "pub-new"]
        repos = [_repo(n, i, False) for i, n in enumerate(names, start=1)]
        return repos if url.endswith("page=1") else []
    if url.startswith(f"{GH_API}/user/repos"):
        return [_repo("priv-manual", 11, True), _repo("priv-auto", 12, True)]
    if url.endswith("/languages"):
        return {"Rust": 10}
    if "/events/public" in url or "/commits" in url:
        return []
    return {}


def test_weekly_preserves_curated_fields_and_adds_one_liner_to_new_entry(
    tmp_portfolio: PortfolioPaths, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PORTFOLIO_READ_TOKEN", "read-token")
    slugs = {
        "pub-manual": ("public", "manual"),
        "pub-auto": ("public", "auto"),
        "priv-manual": ("private", "manual"),
        "priv-auto": ("private", "auto"),
    }
    save_projects(
        tmp_portfolio,
        [_entry(s, vis, src, **copy.deepcopy(CURATED)) for s, (vis, src) in slugs.items()],
    )

    with tmp_portfolio.profile_path.open("a", encoding="utf-8") as f:
        f.write("job_title: Engineer\ncv_exclude_skills:\n  - C++\n")
    profile_before = tmp_portfolio.profile_path.read_bytes()

    with (
        patch("portfolio.github_client.GitHubClient.gh_get", _fake_gh_get),
        patch(
            "portfolio.cli.draft_project_entry",
            lambda **_: _draft(one_liner="A short drafted sentence."),
        ),
    ):
        assert main(["weekly"], paths=tmp_portfolio) == 0

    by_slug = {p["slug"]: p for p in load_projects(tmp_portfolio)}
    for slug in slugs:
        # The run did refresh each entry, and left the curated fields alone.
        assert by_slug[slug]["last_active"] == "2026-12"
        assert {key: by_slug[slug].get(key) for key in CURATED} == CURATED
    assert tmp_portfolio.profile_path.read_bytes() == profile_before
    # A new project is allowed on the CV: the field is simply absent.
    assert "on_cv" not in by_slug["pub-new"]
    assert by_slug["pub-new"]["one_liner"] == "A short drafted sentence."


class _Client:
    def __init__(self, *repos: dict[str, Any]) -> None:
        self.repos = list(repos)

    def fetch_accessible_private_repos(self) -> list[dict[str, Any]]:
        return self.repos

    def fetch_private_repo_bundle(self, full_name: str) -> dict[str, Any]:
        return {"full_name": full_name, "repo_metadata": {}, "top_languages": ["Python"]}


def _sync(one_liner: str | None) -> tuple[list[dict[str, Any]], Any]:
    projects: list[dict[str, Any]] = []
    extra = {"one_liner": one_liner} if one_liner else {}
    result = sync_private_projects(
        projects,
        _Client(_repo("scoring", 1, True), _repo("secret-client", 2, True)),
        "babaolu",
        {"contact": {"email": "babaolu98@gmail.com"}},
        get_api_key=lambda: "k",
        draft_fn=lambda **k: _draft(**(extra if k["allow_names"] == ["scoring"] else {})),
    )
    return projects, result


def test_private_sync_sets_one_liner_and_omits_it_when_missing() -> None:
    by_slug = {p["slug"]: p for p in _sync("Scores league matches.")[0]}
    assert by_slug["scoring"]["one_liner"] == "Scores league matches."
    assert "one_liner" not in by_slug["secret-client"]


def test_private_one_liner_goes_through_the_leak_check() -> None:
    projects, result = _sync("Scores matches for secret-client.")
    assert "scoring" not in {p["slug"] for p in projects}
    assert any("leak check blocked" in item for item in result.held)


def test_draft_private_writes_one_liner(tmp_portfolio: PortfolioPaths) -> None:
    tmp_portfolio.local_dir.mkdir(parents=True, exist_ok=True)
    tmp_portfolio.private_sources_path.write_text("acme/ops: ops-tool\n", encoding="utf-8")
    with (
        patch("portfolio.github_client.GitHubClient.gh_get", lambda self, url: {}),
        patch(
            "portfolio.cli.draft_project_entry",
            lambda **_: _draft(one_liner="Tracks orders."),
        ),
    ):
        assert main(["draft-private"], paths=tmp_portfolio) == 0
    assert load_yaml(tmp_portfolio.drafts_dir / "ops-tool.yaml")["one_liner"] == "Tracks orders."
