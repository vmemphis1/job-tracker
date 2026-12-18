from __future__ import annotations

import json
import os
import re
from typing import Any

import httpx

from app.schemas import AiAssessmentResult, LlmConfig, SearchProfile


def _resolve_api_key(config: LlmConfig) -> str:
    if config.api_key and config.api_key.strip():
        return config.api_key.strip()
    env_map = {
        "openai": "OPENAI_API_KEY",
        "openai_compatible": "OPENAI_API_KEY",
        "anthropic": "ANTHROPIC_API_KEY",
        "gemini": "GEMINI_API_KEY",
    }
    return os.environ.get(env_map.get(config.provider, "OPENAI_API_KEY"), "").strip()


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


def _call_llm(config: LlmConfig, system_prompt: str, user_prompt: str) -> str:
    api_key = _resolve_api_key(config)
    if config.provider != "openai_compatible" and not api_key:
        raise ValueError(f"No API key configured for provider '{config.provider}'. Add one in Settings or environment.")

    timeout = 45.0
    with httpx.Client(timeout=timeout) as client:
        if config.provider in ("openai", "openai_compatible"):
            base = (config.base_url or "https://api.openai.com/v1").rstrip("/")
            url = f"{base}/chat/completions"
            headers = {"Content-Type": "application/json"}
            if api_key:
                headers["Authorization"] = f"Bearer {api_key}"
            payload = {
                "model": config.model or "gpt-4o-mini",
                "temperature": 0.2,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
            }
            resp = client.post(url, headers=headers, json=payload)
            resp.raise_for_status()
            data = resp.json()
            return data["choices"][0]["message"]["content"]

        if config.provider == "anthropic":
            base = (config.base_url or "https://api.anthropic.com").rstrip("/")
            url = f"{base}/v1/messages"
            headers = {
                "Content-Type": "application/json",
                "x-api-key": api_key,
                "anthropic-version": "2023-06-01",
            }
            payload = {
                "model": config.model or "claude-3-5-haiku-latest",
                "max_tokens": 500,
                "temperature": 0.2,
                "system": system_prompt,
                "messages": [{"role": "user", "content": user_prompt}],
            }
            resp = client.post(url, headers=headers, json=payload)
            resp.raise_for_status()
            data = resp.json()
            blocks = data.get("content") or []
            return "\n".join(b.get("text", "") for b in blocks if b.get("type") == "text")

        if config.provider == "gemini":
            model = config.model or "gemini-2.5-flash"
            base = (config.base_url or "https://generativelanguage.googleapis.com/v1beta").rstrip("/")
            url = f"{base}/models/{model}:generateContent"
            payload = {
                "systemInstruction": {"parts": [{"text": system_prompt}]},
                "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
                "generationConfig": {"temperature": 0.2, "responseMimeType": "application/json"},
            }
            # The key goes in a header, not the URL, so it never appears in error messages or logs.
            resp = client.post(url, headers={"x-goog-api-key": api_key}, json=payload)
            if resp.status_code == 403:
                # Never forward the URL, key, or raw provider response to the UI.
                reason = resp.text.casefold()
                if "leaked" in reason:
                    hint = "Google flagged this key as leaked. Replace it in Google AI Studio."
                elif "service_disabled" in reason or "has not been used" in reason:
                    hint = "Enable the Generative Language API for the key’s Google Cloud project."
                elif "verification" in reason or "billing" in reason:
                    hint = "Check project verification and billing in Google AI Studio."
                elif "api_key_" in reason:
                    hint = "Check the key’s application and API restrictions for server-side Gemini requests."
                else:
                    hint = "Check the key’s project permissions and access to the selected model in Google AI Studio."
                raise ValueError(f"Gemini denied access (403). {hint}")
            resp.raise_for_status()
            data = resp.json()
            candidates = data.get("candidates") or []
            parts = (candidates[0].get("content") or {}).get("parts") or [] if candidates else []
            return "".join(p.get("text", "") for p in parts)

    raise ValueError(f"Unsupported LLM provider: {config.provider}")


def assess_job_with_llm(
    job: dict[str, Any],
    profile: SearchProfile,
    config: LlmConfig,
) -> AiAssessmentResult:
    system_prompt = (
        "You are a concise, practical career advisor assessing a job posting against a candidate profile. "
        "Respond ONLY with valid JSON matching this schema: "
        '{"priority": "A"|"B"|"C", "fit": 1-5, "why_fits": "1-2 concise sentences", '
        '"watch_outs": "1-2 concise sentences on requirements, experience ask, visa, stack gaps, or competitiveness", '
        '"track_or_theme": "short track label like SWE, AI / ML, AI Safety & Evals, Quant & Finance, Data, Defence & Intel, Product"}.'
    )
    user_prompt = (
        f"Candidate profile:\n"
        f"- Summary: {profile.candidate_summary or 'Early-career technical candidate'}\n"
        f"- Skills: {', '.join(profile.candidate_skills) or 'Not specified'}\n"
        f"- Target roles: {', '.join(profile.target_roles) or 'Not specified'}\n\n"
        f"Job posting:\n"
        f"- Company: {job.get('company')}\n"
        f"- Role: {job.get('role')}\n"
        f"- Location / Region: {job.get('location')} ({job.get('region')})\n"
        f"- Level: {job.get('level')}\n"
        f"- Pay: {job.get('pay') or 'Not stated'}\n"
        f"- Job description:\n{(job.get('description') or job.get('why_fits') or 'No description fetched.')[:30000]}"
    )
    raw = _call_llm(config, system_prompt, user_prompt)
    parsed = _extract_json(raw)
    pri = str(parsed.get("priority", "B")).strip().upper()[:1]
    if pri not in ("A", "B", "C"):
        pri = "B"
    fit = max(1, min(5, int(parsed.get("fit", 3))))
    return AiAssessmentResult(
        priority=pri,  # type: ignore[arg-type]
        fit=fit,
        why_fits=str(parsed.get("why_fits", "")).strip(),
        watch_outs=str(parsed.get("watch_outs", "")).strip(),
        track_or_theme=str(parsed.get("track_or_theme", job.get("track", ""))).strip(),
    )


def test_llm_connection(config: LlmConfig) -> str:
    reply = _call_llm(
        config,
        "Reply with a short JSON object: {\"status\": \"ok\", \"message\": \"connected\"}",
        "Ping",
    )
    parsed = _extract_json(reply)
    return str(parsed.get("message") or "Connected successfully")
