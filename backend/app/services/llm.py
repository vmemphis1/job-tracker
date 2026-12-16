"""Optional AI fit check for a posting against your profile. Off unless you configure a provider."""

from __future__ import annotations

import json
import os
import re
from typing import Any

import httpx

from app.schemas import LlmConfig, Profile

DEFAULT_MODELS = {
    "openai": "gpt-4o-mini",
    "anthropic": "claude-haiku-4-5",
    "gemini": "gemini-2.5-flash",
    "openai_compatible": "llama3.1",
}
_ENV_KEYS = {
    "openai": "OPENAI_API_KEY",
    "openai_compatible": "OPENAI_API_KEY",
    "anthropic": "ANTHROPIC_API_KEY",
    "gemini": "GEMINI_API_KEY",
}


def _api_key(cfg: LlmConfig) -> str:
    return cfg.api_key.strip() or os.environ.get(_ENV_KEYS.get(cfg.provider, ""), "").strip()


def _extract_json(text: str) -> dict[str, Any]:
    cleaned = text.strip()
    fence = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", cleaned, re.S)
    if fence:
        cleaned = fence.group(1)
    else:
        brace = re.search(r"\{.*\}", cleaned, re.S)
        if brace:
            cleaned = brace.group(0)
    return json.loads(cleaned)


def call_llm(cfg: LlmConfig, system_prompt: str, user_prompt: str) -> str:
    key = _api_key(cfg)
    if cfg.provider != "openai_compatible" and not key:
        raise ValueError("No API key is set for this provider. Add one in Settings.")
    model = cfg.model.strip() or DEFAULT_MODELS[cfg.provider]
    with httpx.Client(timeout=60.0) as client:
        if cfg.provider in ("openai", "openai_compatible"):
            base = (cfg.base_url or "https://api.openai.com/v1").rstrip("/")
            headers = {"Authorization": f"Bearer {key}"} if key else {}
            resp = client.post(
                f"{base}/chat/completions",
                headers=headers,
                json={
                    "model": model,
                    "temperature": 0.2,
                    "messages": [{"role": "system", "content": system_prompt}, {"role": "user", "content": user_prompt}],
                },
            )
            resp.raise_for_status()
            return resp.json()["choices"][0]["message"]["content"]
        if cfg.provider == "anthropic":
            base = (cfg.base_url or "https://api.anthropic.com").rstrip("/")
            resp = client.post(
                f"{base}/v1/messages",
                headers={"x-api-key": key, "anthropic-version": "2023-06-01"},
                json={
                    "model": model,
                    "max_tokens": 700,
                    "temperature": 0.2,
                    "system": system_prompt,
                    "messages": [{"role": "user", "content": user_prompt}],
                },
            )
            resp.raise_for_status()
            return "\n".join(b.get("text", "") for b in resp.json().get("content", []) if b.get("type") == "text")
        if cfg.provider == "gemini":
            base = (cfg.base_url or "https://generativelanguage.googleapis.com/v1beta").rstrip("/")
            # The key goes in a header, not the URL, so it never appears in error messages or logs.
            resp = client.post(
                f"{base}/models/{model}:generateContent",
                headers={"x-goog-api-key": key},
                json={
                    "systemInstruction": {"parts": [{"text": system_prompt}]},
                    "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
                    "generationConfig": {"temperature": 0.2, "responseMimeType": "application/json"},
                },
            )
            resp.raise_for_status()
            candidates = resp.json().get("candidates") or []
            parts = ((candidates[0].get("content") or {}).get("parts") or []) if candidates else []
            return "".join(p.get("text", "") for p in parts)
    raise ValueError(f"Unsupported provider: {cfg.provider}")


def assess_fit(posting: dict[str, Any], profile: Profile, cfg: LlmConfig) -> dict[str, Any]:
    system_prompt = (
        "You are a candid, practical career adviser. Judge how well a job posting fits the candidate. "
        "Reply ONLY with JSON: {\"fit\": 1-5, \"summary\": \"one sentence verdict\", "
        "\"why_fits\": \"1-3 short sentences\", \"watch_outs\": \"1-3 short sentences on gaps, experience asked, "
        "location or visa constraints\"}."
    )
    user_prompt = (
        "Candidate:\n"
        f"- About me: {profile.summary or 'Not provided'}\n"
        f"- Looking for: {profile.looking_for or 'Not provided'}\n"
        f"- Skills: {', '.join(profile.skills) or 'Not provided'}\n\n"
        "Job posting:\n"
        f"- Title: {posting.get('title')}\n"
        f"- Company: {posting.get('company')}\n"
        f"- Location: {posting.get('location')} ({posting.get('workplace')})\n"
        f"- Pay: {posting.get('salary') or 'Not stated'}\n"
        f"- Description:\n{(posting.get('description') or 'No description available.')[:6000]}"
    )
    parsed = _extract_json(call_llm(cfg, system_prompt, user_prompt))
    try:
        fit = max(1, min(5, int(parsed.get("fit", 3))))
    except (TypeError, ValueError):
        fit = 3
    return {
        "fit": fit,
        "summary": str(parsed.get("summary", "")).strip(),
        "why_fits": str(parsed.get("why_fits", "")).strip(),
        "watch_outs": str(parsed.get("watch_outs", "")).strip(),
        "model": cfg.model.strip() or DEFAULT_MODELS[cfg.provider],
    }


def test_connection(cfg: LlmConfig) -> str:
    reply = call_llm(cfg, 'Reply with JSON: {"status": "ok"}', "Ping")
    _extract_json(reply)
    return "Connected"
