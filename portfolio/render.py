"""Deterministic Jinja2 rendering for README.md and marker-bounded blocks."""

from __future__ import annotations

import re
from typing import Any

from jinja2 import Environment, FileSystemLoader

from .config import (
    PRIVATE_END_MARKER,
    PRIVATE_START_MARKER,
    PUBLIC_END_MARKER,
    PUBLIC_START_MARKER,
    PortfolioPaths,
)
from .data import select_private_projects, select_public_projects

_MONTH_ABBR = {
    "01": "Jan",
    "02": "Feb",
    "03": "Mar",
    "04": "Apr",
    "05": "May",
    "06": "Jun",
    "07": "Jul",
    "08": "Aug",
    "09": "Sep",
    "10": "Oct",
    "11": "Nov",
    "12": "Dec",
}


def format_ym(value: Any) -> str:
    """Format 'YYYY-MM' dates as 'Mon YYYY', leaving values like 'Present' unchanged."""
    text = str(value or "").strip()
    match = re.match(r"^(\d{4})-(\d{2})$", text)
    if not match:
        return text
    month = _MONTH_ABBR.get(match.group(2))
    return f"{month} {match.group(1)}" if month else text


def _make_env(paths: PortfolioPaths) -> Environment:
    env = Environment(
        loader=FileSystemLoader(str(paths.templates_dir)),
        autoescape=False,
        trim_blocks=True,
        lstrip_blocks=True,
        keep_trailing_newline=True,
    )
    env.filters["format_ym"] = format_ym
    return env


def render_public_block(projects: list[dict[str, Any]], paths: PortfolioPaths) -> str:
    """Render the public projects block using the Jinja2 template."""
    env = _make_env(paths)
    template = env.get_template("public_block.md.j2")
    selected = select_public_projects(projects, limit=6)
    return template.render(projects=selected).strip()


def render_private_block(projects: list[dict[str, Any]], paths: PortfolioPaths) -> str:
    """Render the private projects block using the Jinja2 template."""
    env = _make_env(paths)
    template = env.get_template("private_block.md.j2")
    selected = select_private_projects(projects)
    return template.render(projects=selected).strip()


def render_full_readme(
    profile: dict[str, Any], projects: list[dict[str, Any]], paths: PortfolioPaths
) -> str:
    """Render the complete README.md from profile.yaml and approved projects."""
    env = _make_env(paths)
    template = env.get_template("readme.md.j2")
    public_block = render_public_block(projects, paths)
    private_block = render_private_block(projects, paths)
    rendered = template.render(
        profile=profile,
        public_block=public_block,
        private_block=private_block,
        public_start_marker=PUBLIC_START_MARKER,
        public_end_marker=PUBLIC_END_MARKER,
        private_start_marker=PRIVATE_START_MARKER,
        private_end_marker=PRIVATE_END_MARKER,
    )
    return rendered.rstrip() + "\n"


def _replace_marked_block(readme_text: str, start: str, end: str, block: str) -> str:
    start_idx = readme_text.find(start)
    end_idx = readme_text.find(end)

    if start_idx == -1 or end_idx == -1 or end_idx < start_idx:
        raise ValueError(f"Missing or malformed markers ({start} / {end}) in README.md.")

    before = readme_text[: start_idx + len(start)]
    after = readme_text[end_idx:]
    inner = f"\n{block.strip()}\n" if block.strip() else "\n"
    return f"{before}{inner}{after}"


def replace_public_block_in_readme(readme_text: str, public_block: str) -> str:
    """Replace only the text between PORTFOLIO:PUBLIC markers, leaving all outer bytes unchanged."""
    return _replace_marked_block(
        readme_text, PUBLIC_START_MARKER, PUBLIC_END_MARKER, public_block
    )


def replace_private_block_in_readme(readme_text: str, private_block: str) -> str:
    """Replace only the text between PORTFOLIO:PRIVATE markers, leaving all outer bytes unchanged."""
    return _replace_marked_block(
        readme_text, PRIVATE_START_MARKER, PRIVATE_END_MARKER, private_block
    )
