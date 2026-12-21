"""Tests for forward-only date refresh and the public/prompt voice split."""

from __future__ import annotations

from unittest.mock import patch

import pytest

from portfolio.cli import main
from portfolio.config import GH_API, PortfolioPaths
from portfolio.data import (
    advance_month,
    load_projects,
    save_projects,
)
from portfolio.gemini_client import build_system_instruction


def test_advance_month_never_moves_backwards() -> None:
    assert advance_month("2026-10", "2026-12-03T10:00:00Z") == "2026-12"
    assert advance_month("2026-12", "2026-10-01T00:00:00Z") == "2026-12"
    assert advance_month("2026-10", "") == "2026-10"
    assert advance_month("", "2026-11-01T00:00:00Z") == "2026-11"


def test_weekly_advances_manual_dates_but_respects_pin(
    tmp_portfolio: PortfolioPaths,
) -> None:
    projects = load_projects(tmp_portfolio)
    projects.append(
        {
            "slug": "pinned-proj",
            "title": "Pinned Project",
            "visibility": "public",
            "repo_url": "https://github.com/babaolu/pinned-proj",
            "summary": "A pinned project whose dates must stay exactly as written by hand in the catalog.",
            "highlights": ["One", "Two"],
            "stack": ["Python"],
            "category": "Systems",
            "started": "2026-01",
            "last_active": "2026-05",
            "featured": False,
            "hidden": False,
            "source": "manual",
            "approved": True,
            "pin_dates": True,
        }
    )
    save_projects(tmp_portfolio, projects)

    def fake_gh_get(self, url: str):
        if url.startswith(f"{GH_API}/users/babaolu/repos"):
            if url.endswith("page=1"):
                return [
                    {
                        "name": name,
                        "full_name": f"babaolu/{name}",
                        "html_url": f"https://github.com/babaolu/{name}",
                        "private": False,
                        "fork": False,
                        "created_at": "2026-01-01T00:00:00Z",
                        "pushed_at": pushed,
                    }
                    for name, pushed in (
                        ("manual-proj", "2026-12-03T00:00:00Z"),
                        ("pinned-proj", "2026-12-03T00:00:00Z"),
                    )
                ]
            return []
        return []

    with (
        patch("portfolio.github_client.GitHubClient.gh_get", fake_gh_get),
        patch("portfolio.cli.draft_project_entry") as mock_gemini,
    ):
        assert main(["weekly"], paths=tmp_portfolio) == 0

    mock_gemini.assert_not_called()
    by_slug = {p["slug"]: p for p in load_projects(tmp_portfolio)}
    assert by_slug["manual-proj"]["last_active"] == "2026-12"
    assert by_slug["manual-proj"]["summary"].startswith("A manually maintained project")
    assert by_slug["pinned-proj"]["last_active"] == "2026-05"


def test_writing_rules_reach_the_prompt_but_authorship_stays_public_text() -> None:
    prompt = build_system_instruction(
        voice={
            "authorship": "I act as architect and technical lead.",
            "writing_rules": "Never say I built code myself.",
        },
        private=False,
    )
    assert "I act as architect and technical lead." in prompt
    assert "Never say I built code myself." in prompt

    fallback = build_system_instruction(
        voice={"authorship": "I act as architect."}, private=False
    )
    assert "Never say I built, implemented" in fallback
