"""Tests for automatic private-repo sync in the weekly run."""

from __future__ import annotations

from typing import Any
from unittest.mock import patch

import pytest

from portfolio.cli import main
from portfolio.config import GH_API, PortfolioPaths
from portfolio.data import load_projects, save_projects
from portfolio.private_sync import (
    BULK_LIMIT,
    group_repos,
    match_private_entry,
    split_private_repos,
    sync_private_projects,
)


def _repo(name: str, rid: int, owner: str = "babaolu", topics: list[str] | None = None,
          pushed: str = "2026-12-20T00:00:00Z", size: int = 50) -> dict[str, Any]:
    return {
        "id": rid,
        "name": name,
        "full_name": f"{owner}/{name}",
        "owner": {"login": owner},
        "private": True,
        "fork": False,
        "size": size,
        "topics": topics or [],
        "created_at": "2026-12-01T00:00:00Z",
        "pushed_at": pushed,
    }


def _private_entry(slug: str, title: str, last_active: str = "2026-06", **extra: Any) -> dict[str, Any]:
    entry = {
        "slug": slug,
        "title": title,
        "visibility": "private",
        "summary": "A hand-written private project summary that must never be rewritten by automation.",
        "highlights": ["One", "Two"],
        "stack": ["Python"],
        "category": "Systems",
        "started": "2026-05",
        "last_active": last_active,
        "featured": True,
        "hidden": False,
        "source": "manual",
        "approved": True,
    }
    entry.update(extra)
    return entry


class FakeClient:
    def __init__(self, repos: list[dict[str, Any]]):
        self.repos = repos

    def fetch_accessible_private_repos(self) -> list[dict[str, Any]]:
        return self.repos

    def fetch_private_repo_bundle(self, full_name: str) -> dict[str, Any]:
        repo = next(r for r in self.repos if r["full_name"] == full_name)
        return {
            "full_name": full_name,
            "repo_metadata": repo,
            "top_languages": ["Python"],
            "readme_extract": "A tool.",
            "recent_commits": ["feat: start"],
        }


def _fake_draft(**kwargs: Any) -> dict[str, Any]:
    assert kwargs["private"] is True
    return {
        "title": "Billiards Scoring Service",
        "summary": "A scoring service for billiards leagues that records frames, computes standings and publishes weekly tables.",
        "highlights": ["Frame-by-frame scoring.", "Automatic standings."],
        "stack": ["Python"],
        "category": "Backend & Infrastructure",
    }


PROFILE = {"contact": {"email": "babaolu98@gmail.com"}, "voice": {"authorship": "I direct agents."}}


def test_split_includes_personal_skips_ignored_and_unflagged_org_repos() -> None:
    repos = [
        _repo("JobMe", 1),
        _repo("old", 2, topics=["portfolio-ignore"]),
        _repo("client-app", 3, owner="acme"),
        _repo("org-tool", 4, owner="acme", topics=["portfolio-include"]),
        _repo("empty", 5, size=0),
    ]
    eligible, ignored = split_private_repos(repos, "babaolu")
    assert [r["name"] for r in eligible] == ["JobMe", "org-tool"]
    assert [r["name"] for r in ignored] == ["old"]


def test_grouping_and_linking_by_id_slug_and_prefix() -> None:
    groups = group_repos(
        [
            _repo("AI_Trader", 10, topics=["portfolio-group-neurotrade"]),
            _repo("graceplace-reporting", 11),
            _repo("JobMe", 12),
        ]
    )
    projects = [
        _private_entry("neurotrade", "NeuroTrade"),
        _private_entry("graceplace", "GracePlace"),
        _private_entry("jobme", "JobMe"),
    ]
    assert match_private_entry(groups["neurotrade"], projects)["slug"] == "neurotrade"
    assert match_private_entry(groups["graceplace-reporting"], projects)["slug"] == "graceplace"
    assert match_private_entry(groups["jobme"], projects)["slug"] == "jobme"

    projects[2]["private_repo_ids"] = [99, 12]
    renamed = group_repos([_repo("totally-renamed", 12)])
    assert match_private_entry(renamed["totally-renamed"], projects)["slug"] == "jobme"


def test_sync_links_refreshes_dates_and_publishes_new_repo_without_touching_copy() -> None:
    projects = [_private_entry("jobme", "JobMe", last_active="2026-11")]
    original_summary = projects[0]["summary"]
    client = FakeClient([_repo("JobMe", 12), _repo("billard", 13)])

    result = sync_private_projects(
        projects, client, "babaolu", PROFILE, get_api_key=lambda: "k", draft_fn=_fake_draft
    )

    by_slug = {p["slug"]: p for p in projects}
    assert by_slug["jobme"]["private_repo_ids"] == [12]
    assert by_slug["jobme"]["last_active"] == "2026-12"
    assert by_slug["jobme"]["summary"] == original_summary
    new = by_slug["billard"]
    assert new["source"] == "auto" and new["approved"] is True and new["hidden"] is False
    assert new["private_repo_ids"] == [13]
    assert "repo_url" not in new
    assert result.published == ["Billiards Scoring Service"]
    # Log line must never contain repo names
    assert "billard" not in result.log_line()
    assert "billard/" not in result.log_line()


def test_leaky_draft_is_held_not_published() -> None:
    projects: list[dict[str, Any]] = []
    client = FakeClient([_repo("billard", 13), _repo("secret-client", 14)])

    def leaky(**kwargs: Any) -> dict[str, Any]:
        d = _fake_draft(**kwargs)
        d["summary"] = "Reuses code from secret-client to score billiards frames and publish standings weekly."
        return d

    result = sync_private_projects(
        projects, client, "babaolu", PROFILE, get_api_key=lambda: "k", draft_fn=leaky
    )
    published_slugs = {p["slug"] for p in projects}
    assert "billard" not in published_slugs
    assert any("leak check blocked" in h for h in result.held)


def test_bulk_guard_holds_when_too_many_new_projects() -> None:
    repos = [_repo(f"proj{i}", 100 + i) for i in range(BULK_LIMIT + 1)]
    projects: list[dict[str, Any]] = []
    result = sync_private_projects(
        projects, FakeClient(repos), "babaolu", PROFILE, get_api_key=lambda: "k", draft_fn=_fake_draft
    )
    assert projects == []
    assert result.held and "limit" in result.held[0]

    result2 = sync_private_projects(
        projects, FakeClient(repos), "babaolu", PROFILE, get_api_key=lambda: "k",
        allow_bulk=True, draft_fn=_fake_draft,
    )
    assert len(projects) == BULK_LIMIT + 1
    assert len(result2.published) == BULK_LIMIT + 1


def test_ignore_topic_removes_auto_entry_but_never_manual() -> None:
    projects = [
        _private_entry("billard", "Billiards", source="auto", private_repo_ids=[13]),
        _private_entry("jobme", "JobMe", private_repo_ids=[12]),
    ]
    client = FakeClient(
        [_repo("billard", 13, topics=["portfolio-ignore"]), _repo("JobMe", 12, topics=["portfolio-ignore"])]
    )
    result = sync_private_projects(
        projects, client, "babaolu", PROFILE, get_api_key=lambda: "k", draft_fn=_fake_draft
    )
    assert [p["slug"] for p in projects] == ["jobme"]
    assert result.removed == ["Billiards"]


def test_weekly_runs_private_sync_updates_private_block_and_never_logs_names(
    tmp_portfolio: PortfolioPaths,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setenv("PORTFOLIO_READ_TOKEN", "read-token")
    projects = load_projects(tmp_portfolio)
    projects.append(_private_entry("jobme", "JobMe"))
    save_projects(tmp_portfolio, projects)
    sent: list[str] = []

    def fake_gh_get(self, url: str):
        if url.startswith(f"{GH_API}/user/repos"):
            return [_repo("JobMe", 12), _repo("billard", 13)]
        if url.startswith(f"{GH_API}/users/babaolu/repos"):
            return []
        if url.startswith(f"{GH_API}/users/babaolu/events/public"):
            return []
        if url == f"{GH_API}/repos/babaolu/billard":
            return _repo("billard", 13)
        return {}

    with (
        patch("portfolio.github_client.GitHubClient.gh_get", fake_gh_get),
        patch("portfolio.private_sync.draft_project_entry", side_effect=lambda **k: _fake_draft(**k)),
        patch("portfolio.cli.send_telegram", side_effect=lambda text: sent.append(text) or True),
    ):
        # draft_fn default is bound at import; patch the module-level default too
        import portfolio.private_sync as ps

        orig = ps.sync_private_projects

        def wrapped(*a: Any, **k: Any):
            k.setdefault("draft_fn", _fake_draft)
            return orig(*a, **k)

        with patch("portfolio.cli.sync_private_projects", wrapped):
            rc = main(["weekly"], paths=tmp_portfolio)

    out = capsys.readouterr().out
    assert rc == 0
    assert "billard" not in out and "babaolu/JobMe" not in out
    readme = tmp_portfolio.readme_path.read_text(encoding="utf-8")
    assert "PRIVATE SENTINEL" not in readme
    assert "Billiards Scoring Service" in readme
    assert "JobMe" in readme
    assert sent and "babaolu/billard" in sent[0]


def test_weekly_private_failure_is_reported_privately_and_public_update_continues(
    tmp_portfolio: PortfolioPaths,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setenv("PORTFOLIO_READ_TOKEN", "expired")
    sent: list[str] = []

    def fake_gh_get(self, url: str):
        if url.startswith(f"{GH_API}/user/repos"):
            raise RuntimeError("401 for url https://api.github.com/repos/babaolu/secret-thing")
        return []

    with (
        patch("portfolio.github_client.GitHubClient.gh_get", fake_gh_get),
        patch("portfolio.cli.send_telegram", side_effect=lambda text: sent.append(text) or True),
    ):
        rc = main(["weekly"], paths=tmp_portfolio)

    out = capsys.readouterr().out
    assert rc == 0
    assert "secret-thing" not in out
    assert sent and "secret-thing" in sent[0]
    assert "PRIVATE SENTINEL" in tmp_portfolio.readme_path.read_text(encoding="utf-8")
