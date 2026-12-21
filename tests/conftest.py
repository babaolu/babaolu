"""Shared fixtures for portfolio pipeline tests."""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from portfolio.config import PortfolioPaths
from portfolio.data import save_projects


@pytest.fixture()
def tmp_portfolio(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> PortfolioPaths:
    """Create an isolated temporary portfolio workspace with templates and base files."""
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    for var in ("PORTFOLIO_READ_TOKEN", "TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID", "ALLOW_BULK_PRIVATE"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("GITHUB_TOKEN", "test-gh-token")
    monkeypatch.setenv("GITHUB_USER", "babaolu")
    monkeypatch.setenv("GEMINI_API_KEY", "test-gemini-key")

    paths = PortfolioPaths(root=tmp_path)
    paths.portfolio_dir.mkdir(parents=True, exist_ok=True)
    shutil.copytree(REPO_ROOT / "portfolio" / "templates", paths.templates_dir)

    (paths.profile_path).write_text(
        """name: babaolu
github_user: babaolu
tagline: Test tagline.
intro: Test intro.
focus_areas:
  - title: Systems
    bullets:
      - Built systems.
skills:
  - category: Languages
    items:
      - Python
contact:
  email: babaolu98@gmail.com
  linkedin: https://www.linkedin.com/in/babatunde-adeoti-1614b2b9/
voice:
  authorship: >-
    I act as architect and technical lead — I specify, review and test the systems;
    implementation is largely done by AI coding agents I direct.
""",
        encoding="utf-8",
    )

    save_projects(
        paths,
        [
            {
                "slug": "manual-proj",
                "title": "Manual Project",
                "visibility": "public",
                "repo_url": "https://github.com/babaolu/manual-proj",
                "summary": "A manually maintained project description with sufficient detail about architecture and behavior for testing.",
                "highlights": ["Highlight one", "Highlight two"],
                "stack": ["Python", "C++"],
                "category": "Systems",
                "started": "2026-01",
                "last_active": "2026-10",
                "featured": True,
                "hidden": False,
                "source": "manual",
                "approved": True,
            }
        ],
    )

    paths.readme_path.write_text(
        "# babaolu\n\n"
        "OUTSIDE TOP SENTINEL\n\n"
        "<!-- PORTFOLIO:PUBLIC:START -->\n"
        "OLD PUBLIC CONTENT\n"
        "<!-- PORTFOLIO:PUBLIC:END -->\n\n"
        "<!-- PORTFOLIO:PRIVATE:START -->\n"
        "PRIVATE SENTINEL\n"
        "<!-- PORTFOLIO:PRIVATE:END -->\n\n"
        "OUTSIDE BOTTOM SENTINEL\n",
        encoding="utf-8",
    )
    return paths
