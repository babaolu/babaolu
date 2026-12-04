"""Tests for the review gate, CLI review/publish commands, Gemini fallback removal, and architecture/media schemas."""

from __future__ import annotations

import base64
import json
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
import requests

from portfolio.cli import main
from portfolio.config import FALLBACK_MODELS, GH_API, PortfolioPaths
from portfolio.data import load_projects, save_projects


def _mock_response(payload: object, status_code: int = 200) -> MagicMock:
    resp = MagicMock()
    resp.status_code = status_code
    resp.ok = status_code < 400
    resp.json.return_value = payload
    resp.text = json.dumps(payload)
    if not resp.ok:
        resp.raise_for_status.side_effect = requests.exceptions.HTTPError(
            f"{status_code} Error", response=resp
        )
    else:
        resp.raise_for_status.return_value = None
    return resp


def test_fallback_models_exclude_gemini_25_flash() -> None:
    assert "gemini-2.5-flash" not in FALLBACK_MODELS
    assert FALLBACK_MODELS == ["gemini-3.8-flash"]


def test_weekly_writes_github_step_summary_and_fails_cleanly_on_429(
    tmp_portfolio: PortfolioPaths,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    summary_file = tmp_portfolio.root / "step_summary.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary_file))

    def fake_gh_get(self, url: str):
        if url.startswith(f"{GH_API}/users/babaolu/repos"):
            if url.endswith("page=1"):
                return [
                    {
                        "name": "draft-candidate",
                        "full_name": "babaolu/draft-candidate",
                        "html_url": "https://github.com/babaolu/draft-candidate",
                        "private": False,
                        "fork": False,
                        "description": "Candidate tool",
                        "topics": ["python", "cli"],
                        "created_at": "2026-04-01T00:00:00Z",
                        "pushed_at": "2026-11-15T00:00:00Z",
                    }
                ]
            return []
        if url.startswith(f"{GH_API}/users/babaolu/events/public"):
            return []
        if url.endswith("/readme"):
            return {"content": base64.b64encode(b"# Candidate\nDoes stuff.").decode("ascii")}
        if url.endswith("/languages"):
            return {"Python": 5000}
        return {}

    # 1) When all Gemini models fail (429), weekly must fail and leave files untouched.
    original_projects = tmp_portfolio.projects_path.read_text(encoding="utf-8")
    original_readme = tmp_portfolio.readme_path.read_text(encoding="utf-8")

    with (
        patch("portfolio.github_client.GitHubClient.gh_get", fake_gh_get),
        patch(
            "portfolio.gemini_client.requests.post",
            return_value=_mock_response({"error": "rate limit"}, status_code=429),
        ) as mock_post,
    ):
        rc_fail = main(["weekly"], paths=tmp_portfolio)

    assert rc_fail != 0
    # Primary (gemini-4-neon) + 1 fallback (gemini-3.8-flash), never gemini-2.5-flash
    urls_called = [call.args[0] for call in mock_post.call_args_list]
    assert len(urls_called) == 2
    assert "gemini-4-neon" in urls_called[0]
    assert "gemini-3.8-flash" in urls_called[1]
    assert all("gemini-2.5-flash" not in u for u in urls_called)
    assert tmp_portfolio.projects_path.read_text(encoding="utf-8") == original_projects
    assert tmp_portfolio.readme_path.read_text(encoding="utf-8") == original_readme

    # 2) When Gemini succeeds, weekly writes hidden + needs_review and $GITHUB_STEP_SUMMARY.
    draft_payload = {
        "title": "Draft Candidate",
        "summary": "Built a Python CLI candidate tool for checking YAML schemas.",
        "highlights": ["Validates YAML schemas cleanly", "Outputs JSON diagnostics"],
        "stack": ["Python"],
        "category": "Developer Tooling",
    }
    with (
        patch("portfolio.github_client.GitHubClient.gh_get", fake_gh_get),
        patch("portfolio.cli.draft_project_entry", return_value=draft_payload),
    ):
        rc = main(["weekly"], paths=tmp_portfolio)

    assert rc == 0
    captured = capsys.readouterr().out
    assert "draft-candidate" in captured
    assert summary_file.exists()
    summary_text = summary_file.read_text(encoding="utf-8")
    assert "draft-candidate" in summary_text
    assert "Pending `needs_review` entries:" in summary_text

    by_slug = {p["slug"]: p for p in load_projects(tmp_portfolio)}
    assert by_slug["draft-candidate"]["hidden"] is True
    assert by_slug["draft-candidate"]["needs_review"] is True
    assert by_slug["draft-candidate"]["approved"] is True


def test_review_and_publish_refuse_in_ci(
    tmp_portfolio: PortfolioPaths, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    assert main(["review"], paths=tmp_portfolio) != 0
    assert main(["publish", "manual-proj"], paths=tmp_portfolio) != 0


def test_review_shows_repo_context_and_publish_flow(
    tmp_portfolio: PortfolioPaths, capsys: pytest.CaptureFixture[str]
) -> None:
    projects = load_projects(tmp_portfolio)
    projects.append(
        {
            "slug": "pending-tool",
            "title": "Pending Tool",
            "visibility": "public",
            "repo_url": "https://github.com/babaolu/pending-tool",
            "summary": "A pending auto-drafted tool ready for maintainer review before publication.",
            "highlights": ["Parses inputs cleanly", "Validates output fields"],
            "stack": ["Python"],
            "category": "Developer Tooling",
            "started": "2026-08",
            "last_active": "2026-10",
            "featured": False,
            "hidden": True,
            "needs_review": True,
            "source": "auto",
            "approved": True,
        }
    )
    save_projects(tmp_portfolio, projects)

    # Publish refuses entries without needs_review: true
    assert main(["publish", "manual-proj"], paths=tmp_portfolio) == 1
    capsys.readouterr()

    # Review prints README extract, description, and topics alongside draft
    def fake_gh_get(self, url: str):
        if url == f"{GH_API}/repos/babaolu/pending-tool":
            return {
                "description": "Fast CLI inspector",
                "topics": ["python", "validation"],
            }
        if url == f"{GH_API}/repos/babaolu/pending-tool/readme":
            return {
                "content": base64.b64encode(
                    b"# Pending Tool\nInspects structured configs quickly."
                ).decode("ascii")
            }
        return {}

    with patch("portfolio.github_client.GitHubClient.gh_get", fake_gh_get):
        rc = main(["review"], paths=tmp_portfolio)
    assert rc == 0
    out = capsys.readouterr().out
    assert "Pending Review: pending-tool" in out
    assert "Description: Fast CLI inspector" in out
    assert "Topics: python, validation" in out
    assert "Inspects structured configs quickly." in out

    # Publish pending entry succeeds
    rc_pub = main(["publish", "pending-tool"], paths=tmp_portfolio)
    assert rc_pub == 0
    by_slug = {p["slug"]: p for p in load_projects(tmp_portfolio)}
    assert by_slug["pending-tool"]["hidden"] is False
    assert by_slug["pending-tool"]["needs_review"] is False
    assert by_slug["pending-tool"]["source"] == "manual"


def test_architecture_and_media_validation_in_check(
    tmp_portfolio: PortfolioPaths,
) -> None:
    def _set_arch_and_media(arch, media):
        projects = load_projects(tmp_portfolio)
        projects[0]["architecture"] = arch
        projects[0]["media"] = media
        save_projects(tmp_portfolio, projects)

    valid_arch = {
        "direction": "LR",
        "nodes": [
            {"id": "ingest", "label": "Ingest", "detail": "Reads inputs.", "kind": "input"},
            {"id": "core", "label": "Core", "detail": "Processes data.", "kind": "service"},
            {
                "id": "ui",
                "label": "UI",
                "detail": "Planned dashboard integration.",
                "kind": "ui",
                "planned": True,
            },
        ],
        "edges": [
            {"from": "ingest", "to": "core", "label": "parsed"},
            {"from": "core", "to": "ui"},
        ],
    }
    valid_media = [
        {
            "type": "video",
            "src": "demo.mp4",
            "poster": "demo-poster.jpg",
            "alt": "Interactive workflow demo",
            "caption": "Local test run.",
        }
    ]
    _set_arch_and_media(valid_arch, valid_media)
    assert main(["check"], paths=tmp_portfolio) == 0

    # Non-boolean node.planned rejected
    bad_planned = {
        "direction": "LR",
        "nodes": [
            {
                "id": "ingest",
                "label": "Ingest",
                "detail": "Reads inputs.",
                "kind": "input",
                "planned": "yes",
            }
        ],
        "edges": [],
    }
    _set_arch_and_media(bad_planned, valid_media)
    assert main(["check"], paths=tmp_portfolio) == 1

    # >12 nodes rejected
    too_many_nodes = {
        "direction": "TB",
        "nodes": [
            {"id": f"n{i}", "label": f"Node {i}", "detail": "Step.", "kind": "process"}
            for i in range(13)
        ],
        "edges": [],
    }
    _set_arch_and_media(too_many_nodes, valid_media)
    assert main(["check"], paths=tmp_portfolio) == 1

    # Duplicate ids rejected
    dup_ids = {
        "direction": "LR",
        "nodes": [
            {"id": "dup", "label": "One", "detail": "First.", "kind": "input"},
            {"id": "dup", "label": "Two", "detail": "Second.", "kind": "service"},
        ],
        "edges": [],
    }
    _set_arch_and_media(dup_ids, valid_media)
    assert main(["check"], paths=tmp_portfolio) == 1

    # Missing edge target rejected
    bad_edge = {
        "direction": "LR",
        "nodes": [{"id": "a", "label": "A", "detail": "Start.", "kind": "input"}],
        "edges": [{"from": "a", "to": "missing"}],
    }
    _set_arch_and_media(bad_edge, valid_media)
    assert main(["check"], paths=tmp_portfolio) == 1

    # Cycle rejected unless allow_cycles: true
    cyclic = {
        "direction": "LR",
        "nodes": [
            {"id": "a", "label": "A", "detail": "Step A.", "kind": "process"},
            {"id": "b", "label": "B", "detail": "Step B.", "kind": "process"},
        ],
        "edges": [{"from": "a", "to": "b"}, {"from": "b", "to": "a"}],
    }
    _set_arch_and_media(cyclic, valid_media)
    assert main(["check"], paths=tmp_portfolio) == 1

    cyclic["allow_cycles"] = True
    _set_arch_and_media(cyclic, valid_media)
    assert main(["check"], paths=tmp_portfolio) == 0

    # Invalid media: traversal / absolute / empty alt / bad type
    for bad_media in (
        [{"type": "gif", "src": "demo.gif", "alt": "Animated"}],
        [{"type": "image", "src": "../leak.png", "alt": "Leak"}],
        [{"type": "image", "src": "/media/manual-proj/a.png", "alt": "Absolute"}],
        [{"type": "video", "src": "demo.mp4", "poster": "../x.jpg", "alt": "Demo"}],
        [{"type": "image", "src": "shot.png", "alt": ""}],
    ):
        _set_arch_and_media(valid_arch, bad_media)
        assert main(["check"], paths=tmp_portfolio) == 1
