"""Gemini structured-JSON client for drafting public and redacted private project entries."""

from __future__ import annotations

import json
import re
from typing import Any

import requests

from .config import FALLBACK_MODELS, GEMINI_API, GEMINI_MODEL
from .data import ONE_LINER_MAX_WORDS, clean_one_liner

DEFAULT_AUTHORSHIP_VOICE = (
    "I act as architect and technical lead: I specify, review and test the systems, and "
    "AI coding agents I direct carry out the implementation. Describe my part with verbs "
    "like designed, directed, specified, led, evaluated, integrated or operated. Never say "
    "I built, implemented, coded, wrote or shipped code myself; describe what the system "
    "does instead. Never claim production use, user numbers or results the telemetry does "
    "not show."
)

PROJECT_DRAFT_SCHEMA: dict[str, Any] = {
    "type": "OBJECT",
    "properties": {
        "title": {"type": "STRING"},
        "status": {"type": "STRING"},
        "one_liner": {"type": "STRING"},
        "summary": {"type": "STRING"},
        "modules": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "name": {"type": "STRING"},
                    "description": {"type": "STRING"},
                },
                "required": ["name", "description"],
            },
        },
        "highlights": {
            "type": "ARRAY",
            "items": {"type": "STRING"},
        },
        "stack": {
            "type": "ARRAY",
            "items": {"type": "STRING"},
        },
        "category": {"type": "STRING"},
        "role": {"type": "STRING"},
        "live_url": {"type": "STRING"},
    },
    "required": ["title", "one_liner", "summary", "highlights", "stack", "category"],
}


def build_system_instruction(
    voice: dict[str, Any] | None,
    private: bool,
    allow_names: list[str] | None = None,
) -> str:
    """Build the Gemini system instruction for structured project entry drafting."""
    voice = voice or {}
    authorship = voice.get("authorship") or DEFAULT_AUTHORSHIP_VOICE
    writing_rules = str(voice.get("writing_rules") or "").strip()
    if writing_rules:
        authorship = f"{authorship}\n• {writing_rules}"
    elif voice.get("authorship"):
        authorship = f"{authorship}\n• {DEFAULT_AUTHORSHIP_VOICE}"

    base_rules = f"""You are drafting a structured portfolio project entry from repository telemetry.
Output valid JSON matching the requested schema.

── WRITING & EVIDENCE RULES ──
• Tone: Empirical, specific, systems-focused, and human; zero buzzwords or vague superlatives.
• Ground every claim in the provided metadata, languages, README extract, docs/ADRs, schema/migration paths, and commit messages.
• `title`: Clean project title (for private projects, use a generic descriptive title unless covered by allowed names).
• `status`: Optional lifecycle status (`active`, `ongoing`, `prototype`, `completed`), or empty string "" if omitted.
• `one_liner`: Required. Exactly one plain sentence of at most {ONE_LINER_MAX_WORDS} words saying what the project is or does. It follows the same writing, authorship and redaction rules as `summary`.
• `summary`: 30–80 words explaining what the system does, the problem it solves, and the technical approach. Synthesize README and commits; never just echo a one-line description.
• `modules`: Optional list of `{{"name", "description"}}` entries ONLY for multi-component case studies; otherwise empty list [].
• `highlights`: 2–4 concise, concrete engineering bullet points (up to 6 when `modules` is empty; no leading bullet symbols).
• `stack`: Ordered list of languages, frameworks, protocols, and infrastructure actually evidenced.
• `category`: Concise domain category (e.g., "LLM Pipelines & Evaluation", "AI Systems & Automation", "Full-Stack Web & Mobile", "Backend & Infrastructure").
• `role`: Optional short role phrase if distinct from default authorship; otherwise empty string "".

── AUTHORSHIP RULE ──
• {authorship}
• If `role` is set for this project, that role overrides the default authorship framing."""

    if private:
        allowed_block = ""
        if allow_names:
            joined = ", ".join(f'"{name}"' for name in allow_names)
            allowed_block = (
                f"\n• EXCEPTION — Allowed public names that MAY appear verbatim: {joined}."
            )
        base_rules += f"""

── STRICT PRIVATE REDACTION RULES ──
This is a PRIVATE repository or multi-repo private platform. Your output will be reviewed for public portfolio publication.
• Describe what the system does, the problem, the technical approach, and the stack.
• Do NOT include client or company names, people's names, repository names, or internal project codenames.{allowed_block}
• Do NOT include URLs, domains, hostnames, IP addresses, Supabase/cloud project identifiers, file paths, environment variable names, credentials, API keys, prices, revenue, user/member counts, or business-internal details.
• Use generic descriptors (e.g., "a church administration platform", "an invoicing system for a catering business").
• Set `live_url` to empty string "" unless a verified public marketing URL is explicitly warranted."""

    return base_rules


def call_gemini_json(
    system_instruction: str,
    user_content: str,
    api_key: str,
    response_schema: dict[str, Any] = PROJECT_DRAFT_SCHEMA,
    session: requests.Session | None = None,
) -> dict[str, Any]:
    """Call Gemini generateContent with model fallbacks, timeouts, and structured JSON output."""
    payload = {
        "systemInstruction": {"parts": [{"text": system_instruction}]},
        "contents": [{"role": "user", "parts": [{"text": user_content}]}],
        "generationConfig": {
            "temperature": 0.3,
            "maxOutputTokens": 8192,
            "responseMimeType": "application/json",
            "responseSchema": response_schema,
        },
    }

    models_to_try = list(dict.fromkeys([GEMINI_MODEL] + FALLBACK_MODELS))
    response: requests.Response | None = None
    post_fn = session.post if session is not None else requests.post

    for model_name in models_to_try:
        url = f"{GEMINI_API}/v1beta/models/{model_name}:generateContent"
        try:
            print(f"🤖  Attempting generateContent with model '{model_name}'...")
            response = post_fn(
                url,
                headers={
                    "Content-Type": "application/json",
                    "x-goog-api-key": api_key,
                },
                json=payload,
                timeout=(15, 180),
            )
            response.raise_for_status()
            break
        except requests.exceptions.Timeout:
            print(f"⏳  Model '{model_name}' timed out. Trying next fallback...")
        except requests.exceptions.HTTPError as exc:
            err_body = response.text[:300] if response is not None else ""
            print(f"⚠️  Model '{model_name}' failed ({exc}): {err_body}")

    if response is None or not response.ok:
        raise RuntimeError("All Gemini model attempts failed.")

    response_data = response.json()
    candidate = response_data.get("candidates", [{}])[0]

    finish_reason = candidate.get("finishReason", "UNKNOWN")
    if finish_reason != "STOP":
        print(f"⚠️ WARNING: Gemini stopped generating early. Reason: {finish_reason}")

    try:
        text = candidate["content"]["parts"][0]["text"].strip()
    except (KeyError, IndexError, TypeError) as exc:
        raise RuntimeError(
            f"Could not extract JSON text from Gemini response: {json.dumps(response_data)}"
        ) from exc

    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*\n", "", text)
        text = re.sub(r"\n```\s*$", "", text)

    parsed = json.loads(text.strip())
    if not isinstance(parsed, dict):
        raise RuntimeError("Gemini JSON response was not an object.")
    return parsed


def draft_project_entry(
    repo_context: dict[str, Any],
    voice: dict[str, Any] | None,
    api_key: str,
    private: bool = False,
    allow_names: list[str] | None = None,
    session: requests.Session | None = None,
) -> dict[str, Any]:
    """Generate a structured project draft via Gemini."""
    system_instruction = build_system_instruction(
        voice=voice, private=private, allow_names=allow_names
    )
    label = (
        "PRIVATE REPOSITORY GROUP (REDACT ALL IDENTIFYING DETAILS)"
        if private
        else "PUBLIC REPOSITORY"
    )
    user_content = (
        f"Context type: {label}\n"
        f"Repository telemetry:\n"
        f"{json.dumps(repo_context, indent=2)}"
    )
    raw = call_gemini_json(
        system_instruction=system_instruction,
        user_content=user_content,
        api_key=api_key,
        session=session,
    )

    modules: list[dict[str, str]] = []
    for mod in raw.get("modules") or []:
        if isinstance(mod, dict):
            name = str(mod.get("name") or "").strip()
            desc = str(mod.get("description") or "").strip()
            if name and desc:
                modules.append({"name": name, "description": desc})

    max_highlights = 4 if modules else 6
    highlights = [
        str(item).strip()
        for item in (raw.get("highlights") or [])
        if str(item).strip()
    ][:max_highlights]
    stack = [
        str(item).strip()
        for item in (raw.get("stack") or [])
        if str(item).strip()
    ]

    result: dict[str, Any] = {
        "title": str(raw.get("title") or "").strip(),
        "summary": str(raw.get("summary") or "").strip(),
        "highlights": highlights,
        "stack": stack,
        "category": str(raw.get("category") or "Software Engineering").strip(),
    }

    status = str(raw.get("status") or "").strip().lower()
    if status in {"active", "ongoing", "prototype", "completed"}:
        result["status"] = status

    one_liner = clean_one_liner(raw.get("one_liner"))
    if one_liner:
        result["one_liner"] = one_liner

    if modules:
        result["modules"] = modules

    role = str(raw.get("role") or "").strip()
    if role:
        result["role"] = role

    if not private:
        live_url = str(raw.get("live_url") or "").strip()
        if live_url.startswith(("http://", "https://")):
            result["live_url"] = live_url

    return result
