"""Tests for minimal stdlib .env loader in portfolio.config."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from portfolio.config import load_dotenv


def test_load_dotenv_parses_quotes_comments_and_never_overrides(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    monkeypatch.delenv("DOTENV_PLAIN", raising=False)
    monkeypatch.delenv("DOTENV_DQUOTED", raising=False)
    monkeypatch.delenv("DOTENV_SQUOTED", raising=False)
    monkeypatch.setenv("DOTENV_EXISTING", "from-env")

    env_file = tmp_path / ".env"
    env_file.write_text(
        "# Comment line\n"
        "\n"
        "DOTENV_PLAIN=abc123\n"
        'DOTENV_DQUOTED="quoted value"\n'
        "export DOTENV_SQUOTED='single quoted'\n"
        "DOTENV_EXISTING=from-file\n",
        encoding="utf-8",
    )

    load_dotenv(env_file)

    assert os.environ["DOTENV_PLAIN"] == "abc123"
    assert os.environ["DOTENV_DQUOTED"] == "quoted value"
    assert os.environ["DOTENV_SQUOTED"] == "single quoted"
    assert os.environ["DOTENV_EXISTING"] == "from-env"


def test_load_dotenv_skips_in_github_actions(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    monkeypatch.delenv("DOTENV_CI_SKIP", raising=False)

    env_file = tmp_path / ".env"
    env_file.write_text("DOTENV_CI_SKIP=should-not-load\n", encoding="utf-8")

    load_dotenv(env_file)

    assert "DOTENV_CI_SKIP" not in os.environ
