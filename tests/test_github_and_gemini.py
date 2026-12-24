"""Tests for GitHub client public-only filtering and Gemini structured JSON client."""

from __future__ import annotations

import json
from unittest.mock import MagicMock

import pytest
import requests

from portfolio.config import GH_API
from portfolio.gemini_client import draft_project_entry
from portfolio.github_client import GitHubClient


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


def test_events_public_endpoint_used_and_private_repos_filtered() -> None:
    called_urls: list[str] = []

    def fake_get(url: str, timeout: int = 15) -> MagicMock:
        called_urls.append(url)
        if url.startswith(f"{GH_API}/users/babaolu/repos"):
            if url.endswith("page=1"):
                return _mock_response(
                    [
                        {
                            "name": "public-owned",
                            "full_name": "babaolu/public-owned",
                            "html_url": "https://github.com/babaolu/public-owned",
                            "private": False,
                            "fork": False,
                            "created_at": "2026-01-01T00:00:00Z",
                            "pushed_at": "2026-10-01T00:00:00Z",
                        },
                        {
                            "name": "leaked-private-owned",
                            "full_name": "babaolu/leaked-private-owned",
                            "html_url": "https://github.com/babaolu/leaked-private-owned",
                            "private": True,
                            "fork": False,
                            "created_at": "2026-01-01T00:00:00Z",
                            "pushed_at": "2026-10-02T00:00:00Z",
                        },
                        {
                            "name": "untouched-fork",
                            "full_name": "babaolu/untouched-fork",
                            "html_url": "https://github.com/babaolu/untouched-fork",
                            "private": False,
                            "fork": True,
                            "created_at": "2026-05-01T00:00:00Z",
                            "pushed_at": "2026-05-01T00:00:00Z",
                        },
                    ]
                )
            return _mock_response([])

        if url.startswith(f"{GH_API}/users/babaolu/events/public"):
            if url.endswith("page=1"):
                return _mock_response(
                    [
                        {
                            "type": "PushEvent",
                            "public": True,
                            "created_at": "2026-11-01T00:00:00Z",
                            "repo": {"name": "acme-org/secret-org-repo"},
                        },
                        {
                            "type": "PushEvent",
                            "public": True,
                            "created_at": "2026-11-02T00:00:00Z",
                            "repo": {"name": "oss-org/public-oss"},
                        },
                    ]
                )
            return _mock_response([])

        if url == f"{GH_API}/repos/acme-org/secret-org-repo":
            return _mock_response(
                {
                    "name": "secret-org-repo",
                    "full_name": "acme-org/secret-org-repo",
                    "html_url": "https://github.com/acme-org/secret-org-repo",
                    "private": True,
                }
            )

        if url == f"{GH_API}/repos/oss-org/public-oss":
            return _mock_response(
                {
                    "name": "public-oss",
                    "full_name": "oss-org/public-oss",
                    "html_url": "https://github.com/oss-org/public-oss",
                    "private": False,
                    "created_at": "2026-02-01T00:00:00Z",
                    "pushed_at": "2026-03-01T00:00:00Z",
                }
            )

        return _mock_response({})

    session = MagicMock(spec=requests.Session)
    session.headers = {}
    session.get.side_effect = fake_get

    client = GitHubClient(token="tok", github_user="babaolu", session=session)
    owned = client.fetch_all_public_repos()
    external = client.fetch_external_public_contributions(
        {r["full_name"] for r in owned}
    )

    assert [r["full_name"] for r in owned] == ["babaolu/public-owned"]
    assert [r["full_name"] for r in external] == ["oss-org/public-oss"]
    assert external[0]["pushed_at"] == "2026-11-01T00:00:00Z" or external[0]["pushed_at"] == "2026-11-02T00:00:00Z"

    # Must use /events/public, never /events
    assert any("/users/babaolu/events/public" in u for u in called_urls)
    assert not any(
        u.endswith("/users/babaolu/events") or "/users/babaolu/events?" in u
        for u in called_urls
    )

    # Direct detail collector must also drop private repos
    assert client.build_public_repo_detail({"name": "priv", "full_name": "a/b", "private": True}) is None
    assert client.collect_public_repo_details([{"name": "priv", "full_name": "a/b", "private": True}]) == []


def test_gemini_structured_json_with_model_fallback() -> None:
    calls: list[tuple[str, dict]] = []

    def fake_post(url: str, headers: dict, json: dict, timeout: tuple) -> MagicMock:
        calls.append((url, json))
        if "gemini-4-neon" in url:
            return _mock_response({"error": "rate limit"}, status_code=429)
        return _mock_response(
            {
                "candidates": [
                    {
                        "finishReason": "STOP",
                        "content": {
                            "parts": [
                                {
                                    "text": '{"title": "Mesh Tool", "summary": "Built a compact geometry processing pipeline for validating and repairing triangular meshes with deterministic topological checks across mobile and desktop targets.", "highlights": ["Implemented manifold verification", "Added OBJ/STL export"], "stack": ["C++", "CMake"], "category": "Graphics", "role": ""}'
                                }
                            ]
                        },
                    }
                ]
            }
        )

    session = MagicMock(spec=requests.Session)
    session.post.side_effect = fake_post

    result = draft_project_entry(
        repo_context={"name": "mesh-tool"},
        voice={"authorship": "I act as architect and technical lead."},
        api_key="test-key",
        private=False,
        session=session,
    )

    assert len(calls) == 2
    assert "gemini-4-neon" in calls[0][0]
    assert "gemini-3.8-flash" in calls[1][0]
    assert calls[1][1]["generationConfig"]["responseMimeType"] == "application/json"
    assert "responseSchema" in calls[1][1]["generationConfig"]
    assert result["title"] == "Mesh Tool"
    assert result["highlights"] == ["Implemented manifold verification", "Added OBJ/STL export"]
    assert "role" not in result  # empty string omitted


def _draft_with(one_liner: object, private: bool = False) -> tuple[dict, dict]:
    """Run draft_project_entry against a canned response; return (result, sent payload)."""
    body = {"title": "T", "summary": "S.", "highlights": ["H"], "stack": ["C"], "category": "X"}
    if one_liner is not None:
        body["one_liner"] = one_liner
    session = MagicMock(spec=requests.Session)
    session.post.return_value = _mock_response(
        {"candidates": [{"finishReason": "STOP", "content": {"parts": [{"text": json.dumps(body)}]}}]}
    )
    result = draft_project_entry(
        repo_context={"name": "t"},
        voice={"authorship": "Lead.", "writing_rules": "Never say I built it."},
        api_key="k",
        private=private,
        session=session,
    )
    return result, session.post.call_args.kwargs["json"]


@pytest.mark.parametrize("private", [False, True])
def test_gemini_is_asked_for_one_liner_under_the_writing_rules(private: bool) -> None:
    result, payload = _draft_with("  Checks meshes\nfor holes. ", private=private)
    assert result["one_liner"] == "Checks meshes for holes."
    assert "one_liner" in payload["generationConfig"]["responseSchema"]["required"]
    prompt = payload["systemInstruction"]["parts"][0]["text"]
    assert "`one_liner`" in prompt and "at most 22 words" in prompt
    assert "Never say I built it." in prompt


@pytest.mark.parametrize("value", [None, "", "   ", " ".join(["word"] * 23)])
def test_missing_or_too_long_one_liner_is_omitted(value: object) -> None:
    assert "one_liner" not in _draft_with(value)[0]


def test_one_liner_of_exactly_22_words_is_kept() -> None:
    text = " ".join(["word"] * 22)
    assert _draft_with(text)[0]["one_liner"] == text
