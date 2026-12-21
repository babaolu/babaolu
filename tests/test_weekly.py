"""Tests for the weekly public-only command and update_profile.py wrapper."""

from __future__ import annotations

import base64
from pathlib import Path
from unittest.mock import patch

import pytest

from portfolio.cli import main
from portfolio.config import GH_API, PortfolioPaths
from portfolio.data import load_projects, save_projects


def test_weekly_preserves_outer_bytes_filters_private_and_never_touches_manual(
    tmp_portfolio: PortfolioPaths, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Put a secret-named private_sources.yaml in portfolio/local/ — weekly MUST NOT read it.
    tmp_portfolio.local_dir.mkdir(parents=True, exist_ok=True)
    (tmp_portfolio.private_sources_path).write_text(
        "secret-org/manual-proj: should-be-ignored-by-weekly\n",
        encoding="utf-8",
    )

    # Add an existing auto entry and an existing private entry to verify refresh vs non-touch.
    projects = load_projects(tmp_portfolio)
    projects.append(
        {
            "slug": "auto-proj",
            "title": "Auto Project",
            "visibility": "public",
            "repo_url": "https://github.com/babaolu/auto-proj",
            "summary": "An automatically tracked public project whose dates and stack refresh cleanly on weekly updates.",
            "highlights": ["Existing highlight", "Second highlight"],
            "stack": ["Python", "FastAPI"],
            "category": "Backend",
            "started": "2026-01",
            "last_active": "2026-02",
            "featured": False,
            "hidden": False,
            "source": "auto",
            "approved": True,
        }
    )
    projects.append(
        {
            "slug": "client-platform",
            "title": "Client Platform",
            "visibility": "private",
            "summary": "A private platform built for operations scheduling and automated billing workflows with role-based permissions.",
            "highlights": ["Private highlight one", "Private highlight two"],
            "stack": ["TypeScript", "PostgreSQL"],
            "category": "Web Systems",
            "started": "2025-11",
            "last_active": "2026-09",
            "featured": True,
            "hidden": False,
            "source": "manual",
            "approved": True,
        }
    )
    save_projects(tmp_portfolio, projects)

    readme_b64 = base64.b64encode(b"# New Repo\nA new public tool.").decode("ascii")
    called_urls: list[str] = []

    def fake_gh_get(self, url: str):
        called_urls.append(url)
        if url.startswith(f"{GH_API}/users/babaolu/repos"):
            if url.endswith("page=1"):
                return [
                    {
                        "name": "manual-proj",
                        "full_name": "babaolu/manual-proj",
                        "html_url": "https://github.com/babaolu/manual-proj",
                        "private": False,
                        "fork": False,
                        "created_at": "2026-01-01T00:00:00Z",
                        "pushed_at": "2026-11-15T00:00:00Z",
                    },
                    {
                        "name": "auto-proj",
                        "full_name": "babaolu/auto-proj",
                        "html_url": "https://github.com/babaolu/auto-proj",
                        "private": False,
                        "fork": False,
                        "created_at": "2026-01-10T00:00:00Z",
                        "pushed_at": "2026-11-20T00:00:00Z",
                    },
                    {
                        "name": "new-public-repo",
                        "full_name": "babaolu/new-public-repo",
                        "html_url": "https://github.com/babaolu/new-public-repo",
                        "private": False,
                        "fork": False,
                        "description": "New CLI utility",
                        "created_at": "2026-11-01T00:00:00Z",
                        "pushed_at": "2026-11-25T00:00:00Z",
                    },
                    {
                        "name": "sneaky-private",
                        "full_name": "babaolu/sneaky-private",
                        "html_url": "https://github.com/babaolu/sneaky-private",
                        "private": True,
                        "fork": False,
                        "created_at": "2026-11-01T00:00:00Z",
                        "pushed_at": "2026-11-26T00:00:00Z",
                    },
                ]
            return []
        if url.startswith(f"{GH_API}/users/babaolu/events/public"):
            if url.endswith("page=1"):
                return [
                    {
                        "type": "PushEvent",
                        "public": True,
                        "created_at": "2026-11-22T00:00:00Z",
                        "repo": {"name": "private-org/hidden-repo"},
                    }
                ]
            return []
        if url == f"{GH_API}/repos/private-org/hidden-repo":
            return {
                "name": "hidden-repo",
                "full_name": "private-org/hidden-repo",
                "html_url": "https://github.com/private-org/hidden-repo",
                "private": True,
            }
        if url == f"{GH_API}/repos/babaolu/auto-proj/languages":
            return {"Rust": 9000, "Python": 3000}
        if url == f"{GH_API}/repos/babaolu/new-public-repo/languages":
            return {"Go": 5000}
        if url == f"{GH_API}/repos/babaolu/new-public-repo/readme":
            return {"content": readme_b64}
        if url.startswith(f"{GH_API}/repos/babaolu/new-public-repo/commits"):
            return [{"commit": {"message": "feat: initial CLI"}}]
        return {}

    gemini_drafts: list[str] = []

    def fake_gemini(repo_context, voice, api_key, private=False, session=None):
        gemini_drafts.append(repo_context["full_name"])
        return {
            "title": "New Public Repo",
            "summary": "Designed and shipped a compact Go CLI utility that validates configuration schemas and produces deterministic diff reports for automated workflows.",
            "highlights": ["Built schema validation engine", "Added deterministic diff output"],
            "stack": ["Go"],
            "category": "Developer Tooling",
        }

    with (
        patch("portfolio.github_client.GitHubClient.gh_get", fake_gh_get),
        patch("portfolio.cli.draft_project_entry", fake_gemini),
        patch("portfolio.cli.load_private_sources") as mock_load_priv,
    ):
        rc = main(["weekly"], paths=tmp_portfolio)

    assert rc == 0
    # Weekly must NEVER read portfolio/local/private_sources.yaml
    mock_load_priv.assert_not_called()
    # Only /events/public was called
    assert any("/events/public" in u for u in called_urls)
    assert not any(
        u.endswith("/events") or "/events?" in u for u in called_urls
    )
    # Private repos never reached Gemini
    assert gemini_drafts == ["babaolu/new-public-repo"]

    updated_projects = load_projects(tmp_portfolio)
    by_slug = {p["slug"]: p for p in updated_projects}

    # Manual entry copy untouched; only last_active moves forward from the push date
    assert by_slug["manual-proj"]["last_active"] == "2026-11"
    assert by_slug["manual-proj"]["source"] == "manual"
    assert by_slug["manual-proj"]["stack"] == ["Python", "C++"]
    assert by_slug["manual-proj"]["summary"].startswith("A manually maintained project")

    # Private entry untouched
    assert by_slug["client-platform"]["visibility"] == "private"
    assert by_slug["client-platform"]["approved"] is True

    # Auto entry refreshed
    assert by_slug["auto-proj"]["last_active"] == "2026-11"
    assert by_slug["auto-proj"]["stack"][:2] == ["Rust", "Python"]
    assert "FastAPI" in by_slug["auto-proj"]["stack"]

    # New public entry added as auto + approved + hidden + needs_review (review gate)
    assert by_slug["new-public-repo"]["source"] == "auto"
    assert by_slug["new-public-repo"]["approved"] is True
    assert by_slug["new-public-repo"]["visibility"] == "public"
    assert by_slug["new-public-repo"]["hidden"] is True
    assert by_slug["new-public-repo"]["needs_review"] is True

    # Private repos excluded
    assert "sneaky-private" not in by_slug
    assert "hidden-repo" not in by_slug

    # Verify exact bytes outside PUBLIC markers stayed unchanged
    readme_after = tmp_portfolio.readme_path.read_text(encoding="utf-8")
    assert readme_after.startswith("# babaolu\n\nOUTSIDE TOP SENTINEL\n\n<!-- PORTFOLIO:PUBLIC:START -->\n")
    assert readme_after.endswith(
        "\n<!-- PORTFOLIO:PUBLIC:END -->\n\n"
        "<!-- PORTFOLIO:PRIVATE:START -->\n"
        "PRIVATE SENTINEL\n"
        "<!-- PORTFOLIO:PRIVATE:END -->\n\n"
        "OUTSIDE BOTTOM SENTINEL\n"
    )
    # Pending draft must stay hidden from README until published
    assert "New Public Repo" not in readme_after
    assert "Auto Project" in readme_after
    assert "Manual Project" in readme_after
    # Featured manual project comes before non-featured auto projects
    assert readme_after.index("Manual Project") < readme_after.index("Auto Project")


def test_weekly_aborts_when_markers_missing(tmp_portfolio: PortfolioPaths) -> None:
    original_readme = "# babaolu\n\nNo markers here.\n"
    tmp_portfolio.readme_path.write_text(original_readme, encoding="utf-8")
    original_projects = tmp_portfolio.projects_path.read_text(encoding="utf-8")

    rc = main(["weekly"], paths=tmp_portfolio)

    assert rc != 0
    assert tmp_portfolio.readme_path.read_text(encoding="utf-8") == original_readme
    assert tmp_portfolio.projects_path.read_text(encoding="utf-8") == original_projects


def test_update_profile_wrapper_calls_weekly() -> None:
    import runpy

    with patch("portfolio.cli.main", return_value=0) as mock_main:
        with pytest.raises(SystemExit) as exc:
            runpy.run_path(
                str(Path(__file__).resolve().parent.parent / "update_profile.py"),
                run_name="__main__",
            )
    assert exc.value.code == 0
    mock_main.assert_called_once_with(["weekly"])


def test_hidden_manual_stub_never_redrafted_checked_or_rendered(
    tmp_portfolio: PortfolioPaths,
) -> None:
    projects = load_projects(tmp_portfolio)
    stub = {
        "slug": "hidden-stub",
        "title": "Hidden Stub Repo",
        "visibility": "public",
        "repo_url": "https://github.com/babaolu/hidden-stub",
        "hidden": True,
        "source": "manual",
        "approved": True,
    }
    projects.append(stub)
    save_projects(tmp_portfolio, projects)

    def fake_gh_get(self, url: str):
        if url.startswith(f"{GH_API}/users/babaolu/repos"):
            if url.endswith("page=1"):
                return [
                    {
                        "name": "manual-proj",
                        "full_name": "babaolu/manual-proj",
                        "html_url": "https://github.com/babaolu/manual-proj",
                        "private": False,
                        "fork": False,
                        "created_at": "2026-01-01T00:00:00Z",
                        "pushed_at": "2026-10-01T00:00:00Z",
                    },
                    {
                        "name": "hidden-stub",
                        "full_name": "babaolu/hidden-stub",
                        "html_url": "https://github.com/babaolu/hidden-stub",
                        "private": False,
                        "fork": False,
                        "created_at": "2026-01-01T00:00:00Z",
                        "pushed_at": "2026-11-30T00:00:00Z",
                    },
                ]
            return []
        if url.startswith(f"{GH_API}/users/babaolu/events/public"):
            return []
        return {}

    with (
        patch("portfolio.github_client.GitHubClient.gh_get", fake_gh_get),
        patch("portfolio.cli.draft_project_entry") as mock_gemini,
    ):
        assert main(["weekly"], paths=tmp_portfolio) == 0

    mock_gemini.assert_not_called()

    after_projects = load_projects(tmp_portfolio)
    saved_stub = next(p for p in after_projects if p["slug"] == "hidden-stub")
    assert saved_stub == stub

    assert main(["check"], paths=tmp_portfolio) == 0
    assert main(["render"], paths=tmp_portfolio) == 0

    rendered = tmp_portfolio.readme_path.read_text(encoding="utf-8")
    assert "Hidden Stub Repo" not in rendered
    assert "hidden-stub" not in rendered

