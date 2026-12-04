"""Tests for extended schema fields, extra_links matching, grouped private sources, and layout."""

from __future__ import annotations

import base64
from unittest.mock import patch

from portfolio.check import run_leak_check
from portfolio.cli import main
from portfolio.config import GH_API, PortfolioPaths
from portfolio.data import find_matching_project, load_private_sources, load_projects, save_projects
from portfolio.render import render_full_readme


def test_find_matching_project_matches_extra_links_and_weekly_skips_merged_repo(
    tmp_portfolio: PortfolioPaths,
) -> None:
    projects = load_projects(tmp_portfolio)
    projects[0]["extra_links"] = [
        {"label": "Mobile Client", "url": "https://github.com/babaolu/merged-companion"}
    ]
    save_projects(tmp_portfolio, projects)

    matched = find_matching_project(
        projects,
        {
            "name": "merged-companion",
            "full_name": "babaolu/merged-companion",
            "html_url": "https://github.com/babaolu/merged-companion",
        },
    )
    assert matched is not None
    assert matched["slug"] == "manual-proj"

    # Leak check treats GitHub URLs in extra_links of public entries as known-public
    assert run_leak_check(tmp_portfolio) == []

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
                        "name": "merged-companion",
                        "full_name": "babaolu/merged-companion",
                        "html_url": "https://github.com/babaolu/merged-companion",
                        "private": False,
                        "fork": False,
                        "created_at": "2026-02-01T00:00:00Z",
                        "pushed_at": "2026-10-05T00:00:00Z",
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
        rc = main(["weekly"], paths=tmp_portfolio)

    assert rc == 0
    mock_gemini.assert_not_called()
    assert [p["slug"] for p in load_projects(tmp_portfolio)] == ["manual-proj"]


def test_grouped_private_sources_draft_and_allow_names_leak_check(
    tmp_portfolio: PortfolioPaths,
) -> None:
    tmp_portfolio.local_dir.mkdir(parents=True, exist_ok=True)
    tmp_portfolio.private_sources_path.write_text(
        """graceplace:
  repos:
    - babaolu/graceplace-reporting
    - graceplace/graceplace-platform-kit
  allow_names:
    - "GracePlace Ibadan"
babaolu/secret-single: single-slug
""",
        encoding="utf-8",
    )

    groups = load_private_sources(tmp_portfolio)
    assert [g.slug for g in groups] == ["graceplace", "single-slug"]
    assert groups[0].repos == [
        "babaolu/graceplace-reporting",
        "graceplace/graceplace-platform-kit",
    ]
    assert groups[0].allow_names == ["GracePlace Ibadan"]

    readme_b64 = base64.b64encode(b"# Component\nInternal docs.").decode("ascii")

    def fake_gh_get(self, url: str):
        if url == f"{GH_API}/repos/babaolu/graceplace-reporting":
            return {
                "name": "graceplace-reporting",
                "full_name": "babaolu/graceplace-reporting",
                "private": True,
                "language": "TypeScript",
                "created_at": "2026-06-18T00:00:00Z",
                "pushed_at": "2026-11-28T00:00:00Z",
            }
        if url == f"{GH_API}/repos/graceplace/graceplace-platform-kit":
            return {
                "name": "graceplace-platform-kit",
                "full_name": "graceplace/graceplace-platform-kit",
                "private": True,
                "language": "TypeScript",
                "created_at": "2026-07-20T00:00:00Z",
                "pushed_at": "2026-11-30T00:00:00Z",
            }
        if url.endswith("/languages"):
            return {"TypeScript": 10000}
        if url.endswith("/readme"):
            return {"content": readme_b64}
        if "/git/trees/HEAD" in url:
            return {"tree": [{"path": "supabase/migrations/001_init.sql"}]}
        if "/commits" in url:
            return [{"commit": {"message": "feat: RBAC"}}]
        return {}

    gemini_calls: list[dict] = []

    def fake_gemini(repo_context, voice, api_key, private=False, allow_names=None, session=None):
        gemini_calls.append({"context": repo_context, "allow_names": allow_names})
        return {
            "title": "GracePlace Ibadan Church Platform",
            "status": "active",
            "summary": "Built a unified church administration platform for GracePlace Ibadan spanning multi-provider LLM report parsing, congregation follow-up workflows, and a role-gated CMS backend.",
            "modules": [
                {"name": "Reporting & AI", "description": "Multi-provider LLM summaries and exports."},
                {"name": "Platform Kit", "description": "Shared cookie SSO and RBAC packages."},
            ],
            "highlights": ["Unified multi-subdomain Supabase backend."],
            "stack": ["TypeScript", "React", "Supabase"],
            "category": "AI Systems & Full-Stack",
        }

    with (
        patch("portfolio.github_client.GitHubClient.gh_get", fake_gh_get),
        patch("portfolio.cli.draft_project_entry", fake_gemini),
    ):
        rc = main(["draft-private", "--slug", "graceplace"], paths=tmp_portfolio)

    assert rc == 0
    assert len(gemini_calls) == 1
    assert gemini_calls[0]["context"]["repo_count"] == 2
    assert gemini_calls[0]["allow_names"] == ["GracePlace Ibadan"]

    assert main(["approve", "graceplace"], paths=tmp_portfolio) == 0

    # Allowing "GracePlace Ibadan" passes leak check, while mentioning "graceplace-reporting" still fails
    assert run_leak_check(tmp_portfolio) == []
    bad_errors = run_leak_check(
        tmp_portfolio, readme_text_override="Contains graceplace-reporting leak"
    )
    assert any("graceplace-reporting" in e for e in bad_errors)


def test_render_layout_sections_status_modules_and_experience(
    tmp_portfolio: PortfolioPaths,
) -> None:
    profile = {
        "name": "Babatunde Adeoti",
        "github_user": "babaolu",
        "tagline": "Test tagline.",
        "intro": "Test intro.",
        "focus_areas": [{"title": "LLM Pipelines", "bullets": ["Built pipelines."]}],
        "experience": [
            {
                "title": "Lead Platform Engineer",
                "org": "GracePlace Ibadan",
                "start": "2026-06",
                "end": "Present",
                "summary": "Led architecture and deployment.",
                "highlights": ["Shipped multi-subdomain platform."],
            }
        ],
        "education": [
            {
                "degree": "BSc Chemical Engineering",
                "institution": "Obafemi Awolowo University",
                "period": "2014–2019",
            }
        ],
        "skills": [{"category": "LLM", "items": ["LangGraph"]}],
        "contact": {"email": "babaolu98@gmail.com"},
    }
    projects = [
        {
            "slug": "flagship",
            "title": "Flagship Platform",
            "visibility": "private",
            "status": "active",
            "summary": "Unified platform summary.",
            "modules": [{"name": "Core API", "description": "Shared REST + RLS layer."}],
            "highlights": ["Multi-provider AI summaries."],
            "stack": ["TypeScript"],
            "category": "Platform",
            "started": "2026-06",
            "last_active": "2026-11",
            "featured": True,
            "hidden": False,
            "source": "manual",
            "approved": True,
        },
        {
            "slug": "open-tool",
            "title": "Open Tool",
            "visibility": "public",
            "status": "ongoing",
            "repo_url": "https://github.com/babaolu/open-tool",
            "extra_links": [
                {"label": "Companion", "url": "https://github.com/babaolu/open-tool-cli"}
            ],
            "summary": "Public tool summary.",
            "highlights": ["Highlight one.", "Highlight two."],
            "stack": ["Python"],
            "category": "AI",
            "started": "2026-10",
            "last_active": "2026-11",
            "featured": True,
            "hidden": False,
            "source": "manual",
            "approved": True,
        },
    ]

    rendered = render_full_readme(profile, projects, tmp_portfolio)
    idx_flagship = rendered.index("## Flagship & Private Work")
    idx_open = rendered.index("## Open-Source Projects")
    idx_exp = rendered.index("## Experience")
    idx_edu = rendered.index("### Education")
    idx_skills = rendered.index("## Technical Skills")

    assert idx_flagship < idx_open < idx_exp < idx_edu < idx_skills
    assert "Flagship Platform · _Active_" in rendered
    assert "* **Core API:** Shared REST + RLS layer." in rendered
    assert "[Open Tool](https://github.com/babaolu/open-tool) · _Ongoing_ · [Companion](https://github.com/babaolu/open-tool-cli)" in rendered
    assert "### Lead Platform Engineer — GracePlace Ibadan (Jun 2026 – Present)" in rendered
    assert "* **BSc Chemical Engineering**, Obafemi Awolowo University (2014–2019)" in rendered

    from portfolio.render import format_ym

    assert format_ym("2026-04") == "Apr 2026"
    assert format_ym("2026-11") == "Nov 2026"
    assert format_ym("Present") == "Present"
