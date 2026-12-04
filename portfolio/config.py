"""Configuration, paths, and credential helpers for the portfolio pipeline."""

from __future__ import annotations

import os
import subprocess
from dataclasses import dataclass
from pathlib import Path

GH_API = "https" + "://api.github.com"
GEMINI_API = "https" + "://generativelanguage.googleapis.com"

GEMINI_MODEL = "gemini-4-neon"
FALLBACK_MODELS = ["gemini-3.8-flash", "gemini-2.5-flash"]

TOP_N_SPOTLIGHT = 6
README_CHARS = 1500
COMMITS_LIMIT = 10

PUBLIC_START_MARKER = "<!-- PORTFOLIO:PUBLIC:START -->"
PUBLIC_END_MARKER = "<!-- PORTFOLIO:PUBLIC:END -->"
PRIVATE_START_MARKER = "<!-- PORTFOLIO:PRIVATE:START -->"
PRIVATE_END_MARKER = "<!-- PORTFOLIO:PRIVATE:END -->"


@dataclass(frozen=True)
class PortfolioPaths:
    """Resolved filesystem paths for a portfolio workspace."""

    root: Path

    @classmethod
    def default(cls) -> "PortfolioPaths":
        return cls(root=Path(__file__).resolve().parent.parent)

    @property
    def portfolio_dir(self) -> Path:
        return self.root / "portfolio"

    @property
    def profile_path(self) -> Path:
        return self.portfolio_dir / "profile.yaml"

    @property
    def projects_path(self) -> Path:
        return self.portfolio_dir / "projects.yaml"

    @property
    def readme_path(self) -> Path:
        return self.root / "README.md"

    @property
    def templates_dir(self) -> Path:
        return self.portfolio_dir / "templates"

    @property
    def local_dir(self) -> Path:
        return self.portfolio_dir / "local"

    @property
    def private_sources_path(self) -> Path:
        return self.local_dir / "private_sources.yaml"

    @property
    def cache_dir(self) -> Path:
        return self.local_dir / "cache"

    @property
    def drafts_dir(self) -> Path:
        return self.local_dir / "drafts"


def is_github_actions() -> bool:
    """Return True when running inside GitHub Actions."""
    return bool(os.environ.get("GITHUB_ACTIONS", "").strip())


def load_dotenv(env_path: Path | None = None) -> None:
    """Load simple KEY=value entries from a local .env file without overriding existing env vars."""
    if is_github_actions():
        return

    target = env_path or (PortfolioPaths.default().root / ".env")
    if not target.is_file():
        return

    for raw_line in target.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[7:].lstrip()
        if "=" not in line:
            continue
        key, val = line.split("=", 1)
        key = key.strip()
        val = val.strip()
        if not key:
            continue
        if len(val) >= 2 and val[0] == val[-1] and val[0] in ("'", '"'):
            val = val[1:-1]
        if key not in os.environ:
            os.environ[key] = val


def require_local_run(command: str) -> None:
    """Abort if a local-only command is invoked inside GitHub Actions."""
    if is_github_actions():
        raise RuntimeError(
            f"Command '{command}' is local-only and cannot run when GITHUB_ACTIONS is set."
        )


def get_github_token(allow_gh_cli: bool = True) -> str:
    """Read GITHUB_TOKEN from env, falling back locally to `gh auth token`."""
    token = os.environ.get("GITHUB_TOKEN", "").strip()
    if token:
        return token

    if allow_gh_cli and not is_github_actions():
        try:
            res = subprocess.run(
                ["gh", "auth", "token"],
                capture_output=True,
                text=True,
                timeout=10,
                check=False,
            )
            cli_token = (res.stdout or "").strip()
            if res.returncode == 0 and cli_token:
                return cli_token
        except FileNotFoundError:
            pass
        except subprocess.SubprocessError:
            pass

    raise RuntimeError(
        "GitHub token unavailable: set GITHUB_TOKEN or authenticate with `gh auth login`."
    )


def get_github_user(profile: dict | None = None) -> str:
    """Resolve the GitHub username from env, profile.yaml, or default."""
    env_user = os.environ.get("GITHUB_USER", "").strip()
    if env_user:
        return env_user
    if profile and isinstance(profile.get("github_user"), str) and profile["github_user"].strip():
        return profile["github_user"].strip()
    return "babaolu"


def get_gemini_api_key() -> str:
    """Read GEMINI_API_KEY from env."""
    key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not key:
        raise RuntimeError("GEMINI_API_KEY environment variable is not set.")
    return key
