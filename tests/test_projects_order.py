"""Tests for project ordering via optional `priority` field."""

from __future__ import annotations

from portfolio.data import select_public_projects


def _entry(
    slug: str,
    *,
    priority: int | None = None,
    featured: bool = False,
    last_active: str = "2026-10",
) -> dict:
    item = {
        "slug": slug,
        "title": slug,
        "visibility": "public",
        "repo_url": f"https://github.com/babaolu/{slug}",
        "summary": "Summary text.",
        "highlights": ["One", "Two"],
        "stack": ["Python"],
        "category": "AI",
        "started": "2026-01",
        "last_active": last_active,
        "featured": featured,
        "hidden": False,
        "source": "manual",
        "approved": True,
    }
    if priority is not None:
        item["priority"] = priority
    return item


def test_select_public_projects_sorts_by_priority_then_featured_then_recent() -> None:
    projects = [
        _entry("no-prio-recent-unfeatured", featured=False, last_active="2026-11"),
        _entry("prio-3", priority=3, featured=False, last_active="2026-01"),
        _entry("no-prio-featured", featured=True, last_active="2026-09"),
        _entry("prio-1", priority=1, featured=False, last_active="2026-02"),
        _entry("prio-0", priority=0, featured=False, last_active="2026-01"),
        _entry("no-prio-older-unfeatured", featured=False, last_active="2026-05"),
    ]

    ordered = [p["slug"] for p in select_public_projects(projects, limit=10)]
    assert ordered == [
        "prio-0",
        "prio-1",
        "prio-3",
        "no-prio-featured",
        "no-prio-recent-unfeatured",
        "no-prio-older-unfeatured",
    ]
