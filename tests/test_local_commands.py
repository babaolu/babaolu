"""Tests for local-only commands: draft-private, approve, and render."""

from __future__ import annotations

import base64
from unittest.mock import patch

import pytest

from portfolio.cli import main
from portfolio.config import GH_API, PortfolioPaths
from portfolio.data import dump_yaml, load_projects, load_yaml


@pytest.mark.parametrize(
    "argv",
    [
        ["draft-private"],
        ["approve", "catering-invoicing"],
        ["render"],
        ["render", "--dry-run"],
    ],
)
def test_local_commands_refuse_in_github_actions(
    tmp_portfolio: PortfolioPaths,
    monkeypatch: pytest.MonkeyPatch,
    argv: list[str],
) -> None:
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    rc = main(argv, paths=tmp_portfolio)
    assert rc != 0


def test_draft_private_caches_and_writes_draft_without_touching_projects(
    tmp_portfolio: PortfolioPaths,
) -> None:
    tmp_portfolio.local_dir.mkdir(parents=True, exist_ok=True)
    tmp_portfolio.private_sources_path.write_text(
        "acme-corp/catering-ops: catering-invoicing\n",
        encoding="utf-8",
    )
    projects_before = tmp_portfolio.projects_path.read_text(encoding="utf-8")
    readme_b64 = base64.b64encode(b"# Catering Ops\nInvoicing backend.").decode("ascii")

    def fake_gh_get(self, url: str):
        if url == f"{GH_API}/repos/acme-corp/catering-ops":
            return {
                "name": "catering-ops",
                "full_name": "acme-corp/catering-ops",
                "private": True,
                "description": "Private invoicing system",
                "language": "Python",
                "topics": ["invoicing"],
                "created_at": "2026-02-01T00:00:00Z",
                "pushed_at": "2026-10-15T00:00:00Z",
            }
        if url == f"{GH_API}/repos/acme-corp/catering-ops/languages":
            return {"Python": 12000, "TypeScript": 4000}
        if url == f"{GH_API}/repos/acme-corp/catering-ops/readme":
            return {"content": readme_b64}
        if url.startswith(f"{GH_API}/repos/acme-corp/catering-ops/commits"):
            return [{"commit": {"message": "feat: PDF invoice export"}}]
        return {}

    def fake_gemini(repo_context, voice, api_key, private=False, allow_names=None, session=None):
        assert private is True
        return {
            "title": "Catering Invoicing Platform",
            "summary": "Built an automated invoicing and order tracking system for a catering business, replacing manual spreadsheets with structured quote generation and payment status workflows.",
            "highlights": [
                "Automated multi-tier quote and PDF invoice generation.",
                "Built role-based order reconciliation and status tracking.",
            ],
            "stack": ["Python", "TypeScript"],
            "category": "Business Systems",
            "role": "Architect & Lead Developer",
        }

    with (
        patch("portfolio.github_client.GitHubClient.gh_get", fake_gh_get),
        patch("portfolio.cli.draft_project_entry", fake_gemini),
    ):
        rc = main(["draft-private", "--slug", "catering-invoicing"], paths=tmp_portfolio)

    assert rc == 0
    assert (tmp_portfolio.cache_dir / "catering-invoicing.json").exists()
    draft_path = tmp_portfolio.drafts_dir / "catering-invoicing.yaml"
    assert draft_path.exists()

    draft = load_yaml(draft_path)
    assert draft["slug"] == "catering-invoicing"
    assert draft["visibility"] == "private"
    assert draft["approved"] is False
    assert "repo_url" not in draft
    assert tmp_portfolio.projects_path.read_text(encoding="utf-8") == projects_before


def test_approve_blocks_leaks_and_merges_clean_draft_with_diff(
    tmp_portfolio: PortfolioPaths, capsys: pytest.CaptureFixture[str]
) -> None:
    tmp_portfolio.local_dir.mkdir(parents=True, exist_ok=True)
    tmp_portfolio.private_sources_path.write_text(
        "acme-corp/catering-ops: catering-invoicing\n",
        encoding="utf-8",
    )
    tmp_portfolio.drafts_dir.mkdir(parents=True, exist_ok=True)

    # First: a leaky draft mentioning the private repo name must fail without modifying projects.yaml
    leaky_draft = {
        "slug": "catering-invoicing",
        "title": "Catering Invoicing Platform",
        "visibility": "private",
        "summary": "Built catering-ops for a catering business with automated PDF invoicing and reconciliation workflows.",
        "highlights": ["Built automated PDF invoicing.", "Added order tracking."],
        "stack": ["Python", "TypeScript"],
        "category": "Business Systems",
        "started": "2026-02",
        "last_active": "2026-10",
        "featured": False,
        "hidden": False,
        "source": "manual",
        "approved": False,
    }
    draft_path = tmp_portfolio.drafts_dir / "catering-invoicing.yaml"
    draft_path.write_text(dump_yaml(leaky_draft), encoding="utf-8")
    before = tmp_portfolio.projects_path.read_text(encoding="utf-8")

    rc_fail = main(["approve", "catering-invoicing"], paths=tmp_portfolio)
    assert rc_fail != 0
    assert tmp_portfolio.projects_path.read_text(encoding="utf-8") == before

    # Fix leak and approve cleanly
    clean_draft = dict(leaky_draft)
    clean_draft["summary"] = (
        "Built an invoicing system for a catering business with automated PDF generation, "
        "line-item tax calculations, and payment reconciliation."
    )
    clean_draft["role"] = "Architect & Technical Lead"
    draft_path.write_text(dump_yaml(clean_draft), encoding="utf-8")

    rc_ok = main(["approve", "catering-invoicing"], paths=tmp_portfolio)
    assert rc_ok == 0

    out = capsys.readouterr().out
    assert "+++" in out  # unified diff printed
    assert "catering-invoicing" in out

    projects = load_projects(tmp_portfolio)
    approved_entry = next(p for p in projects if p["slug"] == "catering-invoicing")
    assert approved_entry["visibility"] == "private"
    assert approved_entry["approved"] is True
    assert approved_entry["source"] == "manual"
    assert "repo_url" not in approved_entry

    # Dry-run render must show private details with no repo link and must not write README.md
    readme_before = tmp_portfolio.readme_path.read_text(encoding="utf-8")
    rc_dry = main(["render", "--dry-run"], paths=tmp_portfolio)
    assert rc_dry == 0
    dry_out = capsys.readouterr().out
    assert "Private repository — details on request" in dry_out
    assert "Catering Invoicing Platform" in dry_out
    assert "Architect & Technical Lead" in dry_out
    assert "[Catering Invoicing Platform](" not in dry_out
    assert tmp_portfolio.readme_path.read_text(encoding="utf-8") == readme_before
