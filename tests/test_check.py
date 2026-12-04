"""Tests for every pattern enforced by `portfolio check`."""

from __future__ import annotations

import pytest

from portfolio.check import run_leak_check
from portfolio.cli import main
from portfolio.config import PortfolioPaths
from portfolio.data import load_projects, save_projects


def test_check_passes_clean_workspace(tmp_portfolio: PortfolioPaths) -> None:
    assert run_leak_check(tmp_portfolio) == []
    assert main(["check"], paths=tmp_portfolio) == 0


def test_check_catches_private_repo_name_and_full_name(
    tmp_portfolio: PortfolioPaths,
) -> None:
    tmp_portfolio.local_dir.mkdir(parents=True, exist_ok=True)
    tmp_portfolio.private_sources_path.write_text(
        "acme-corp/top-secret-ledger: invoicing-platform\n",
        encoding="utf-8",
    )

    bad_readme = tmp_portfolio.readme_path.read_text(encoding="utf-8").replace(
        "OLD PUBLIC CONTENT", "Built acme-corp/top-secret-ledger and top-secret-ledger."
    )
    errors = run_leak_check(tmp_portfolio, readme_text_override=bad_readme)
    assert any("acme-corp/top-secret-ledger" in e for e in errors)
    assert any("top-secret-ledger" in e for e in errors)


def test_check_catches_unknown_github_url(tmp_portfolio: PortfolioPaths) -> None:
    bad_readme = tmp_portfolio.readme_path.read_text(encoding="utf-8").replace(
        "OLD PUBLIC CONTENT", "See https://github.com/someone/unknown-private-repo for details."
    )
    errors = run_leak_check(tmp_portfolio, readme_text_override=bad_readme)
    assert any("unknown-private-repo" in e for e in errors)


def test_check_catches_non_contact_email(tmp_portfolio: PortfolioPaths) -> None:
    bad_readme = tmp_portfolio.readme_path.read_text(encoding="utf-8").replace(
        "OLD PUBLIC CONTENT", "Reach client at ceo@secret-client.com or babaolu98@gmail.com."
    )
    errors = run_leak_check(tmp_portfolio, readme_text_override=bad_readme)
    assert len(errors) == 1
    assert "ceo@secret-client.com" in errors[0]


@pytest.mark.parametrize(
    "snippet",
    [
        "ghp_" + "A" * 24,
        "AIza" + "B" * 35,
        "AKIA" + "C" * 16,
        "sk-" + "D" * 28,
        "-----BEGIN RSA PRIVATE KEY-----",
        "postgres://admin:supersecret@db.internal:5432/prod",
        "Connect to 192.168.10.42 for admin panel",
        "Dev server at http://localhost:3000/api",
        "Dev socket at localhost:5173",
        "DATABASE_URL=postgres://user:pass@host/db",
        "export SECRET_KEY=mysecretvalue",
    ],
)
def test_check_catches_secrets_ips_localhost_and_env_lines(
    tmp_portfolio: PortfolioPaths, snippet: str
) -> None:
    bad_readme = tmp_portfolio.readme_path.read_text(encoding="utf-8").replace(
        "OLD PUBLIC CONTENT", snippet
    )
    errors = run_leak_check(tmp_portfolio, readme_text_override=bad_readme)
    assert errors, f"Expected leak check to fail for snippet: {snippet!r}"


def test_check_catches_private_entry_with_repo_url_or_unapproved(
    tmp_portfolio: PortfolioPaths,
) -> None:
    projects = load_projects(tmp_portfolio)
    projects.append(
        {
            "slug": "bad-private",
            "title": "Bad Private",
            "visibility": "private",
            "repo_url": "https://github.com/babaolu/manual-proj",
            "summary": "A private system whose repo_url should never be set and approval is false.",
            "highlights": ["One", "Two"],
            "stack": ["Python"],
            "category": "Backend",
            "started": "2026-01",
            "last_active": "2026-02",
            "featured": False,
            "hidden": False,
            "source": "manual",
            "approved": False,
        }
    )
    save_projects(tmp_portfolio, projects)

    errors = run_leak_check(tmp_portfolio)
    assert any("must not have repo_url set" in e for e in errors)
    assert any("must have approved: true" in e for e in errors)
