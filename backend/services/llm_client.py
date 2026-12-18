"""Unified LLM gateway supporting Gemini, Groq, OpenRouter, OpenAI, local Ollama, and vision input."""

import base64
import json
import re
from typing import Any, Dict, Optional

import httpx

from config import get_settings

_CACHED_GEMINI_MODEL: Optional[str] = None


def _extract_json_block(raw_text: str) -> Optional[Dict[str, Any]]:
    """Parse JSON from an LLM response, stripping optional markdown fences."""
    text = (raw_text or "").strip()
    if not text:
        return None
    fence_match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, flags=re.DOTALL)
    if fence_match:
        text = fence_match.group(1)
    else:
        start = text.find("{")
        end = text.rfind("}")
        if start != -1 and end > start:
            text = text[start : end + 1]
    try:
        parsed = json.loads(text)
        return parsed if isinstance(parsed, dict) else None
    except json.JSONDecodeError:
        return None


def inspect_image_metadata(image_data_url: str, image_name: Optional[str] = None) -> Dict[str, Any]:
    """Inspect uploaded base64 image dimensions & mime type using pure Python."""
    mime = "image/png"
    b64_payload = image_data_url
    if image_data_url.startswith("data:") and "," in image_data_url:
        header, b64_payload = image_data_url.split(",", 1)
        if ";" in header:
            mime = header[5:].split(";", 1)[0]

    try:
        raw = base64.b64decode(b64_payload)
    except Exception:
        return {"mime": mime, "size_kb": 0, "width": None, "height": None, "name": image_name or "image"}

    width = None
    height = None
    if raw[:8] == b"\x89PNG\r\n\x1a\n" and len(raw) >= 24:
        width = int.from_bytes(raw[16:20], "big")
        height = int.from_bytes(raw[20:24], "big")
    elif raw[:2] == b"\xff\xd8":
        i = 2
        while i + 9 < len(raw):
            if raw[i] != 0xFF:
                break
            marker = raw[i + 1]
            if marker in {0xC0, 0xC1, 0xC2}:
                height = int.from_bytes(raw[i + 5 : i + 7], "big")
                width = int.from_bytes(raw[i + 7 : i + 9], "big")
                break
            seg_len = int.from_bytes(raw[i + 2 : i + 4], "big")
            if seg_len < 2:
                break
            i += 2 + seg_len

    return {
        "name": image_name or "uploaded-image",
        "mime": mime,
        "size_kb": round(len(raw) / 1024, 1),
        "width": width,
        "height": height,
        "b64": b64_payload,
    }


class LLMClient:
    """Routes text & vision prompts to Gemini, Groq, OpenRouter, OpenAI, Ollama, or built-in synthesis."""

    def __init__(self) -> None:
        self.settings = get_settings()

    @property
    def provider(self) -> str:
        return self.settings.active_llm_provider()

    @property
    def is_generative_enabled(self) -> bool:
        return self.provider in {"gemini", "groq", "openrouter", "openai", "ollama"}

    def generate_text(
        self,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.2,
        image_data_url: Optional[str] = None,
        json_mode: bool = False,
    ) -> Optional[str]:
        provider = self.provider
        if provider == "gemini":
            return self._call_gemini(
                system_prompt,
                user_prompt,
                temperature,
                image_data_url=image_data_url,
                json_mode=json_mode,
            )
        if provider == "groq":
            return self._call_openai_compatible(
                base_url="https://api.groq.com/openai/v1/chat/completions",
                api_key=self.settings.groq_api_key,
                model=self.settings.groq_model,
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                temperature=temperature,
            )
        if provider == "openrouter":
            return self._call_openai_compatible(
                base_url="https://openrouter.ai/api/v1/chat/completions",
                api_key=self.settings.openrouter_api_key,
                model=self.settings.openrouter_model,
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                temperature=temperature,
            )
        if provider == "openai":
            return self._call_openai(system_prompt, user_prompt, temperature, image_data_url=image_data_url)
        if provider == "ollama":
            return self._call_ollama(system_prompt, user_prompt, temperature, image_data_url=image_data_url)
        return None

    def generate_json(self, system_prompt: str, user_prompt: str, temperature: float = 0.1) -> Optional[Dict[str, Any]]:
        json_instruction = (
            f"{system_prompt}\n\n"
            "Respond ONLY with a single valid JSON object. Do not include commentary outside JSON."
        )
        raw = self.generate_text(json_instruction, user_prompt, temperature=temperature, json_mode=True)
        if not raw:
            return None
        return _extract_json_block(raw)

    def _call_gemini(
        self,
        system_prompt: str,
        user_prompt: str,
        temperature: float,
        image_data_url: Optional[str] = None,
        json_mode: bool = False,
    ) -> Optional[str]:
        try:
            from google import genai
            from google.genai import types

            global _CACHED_GEMINI_MODEL
            client = genai.Client(
                api_key=self.settings.gemini_api_key,
                http_options=types.HttpOptions(timeout=12_000),
            )
            contents: Any = user_prompt
            if image_data_url:
                meta = inspect_image_metadata(image_data_url)
                contents = [
                    user_prompt,
                    types.Part.from_bytes(data=base64.b64decode(meta["b64"]), mime_type=meta["mime"]),
                ]
            candidate_models = []
            for m in (
                _CACHED_GEMINI_MODEL,
                self.settings.gemini_model,
                "gemini-3.1-flash-lite",
                "gemini-3.5-flash",
                "gemini-3.5-flash-lite",
            ):
                if m and m not in candidate_models:
                    candidate_models.append(m)

            cfg_kwargs: Dict[str, Any] = {
                "system_instruction": system_prompt,
                "temperature": temperature,
            }
            if json_mode:
                cfg_kwargs["response_mime_type"] = "application/json"

            for model_name in candidate_models[:3]:
                try:
                    response = client.models.generate_content(
                        model=model_name,
                        contents=contents,
                        config=types.GenerateContentConfig(**cfg_kwargs),
                    )
                    text = getattr(response, "text", None)
                    if text:
                        _CACHED_GEMINI_MODEL = model_name
                        return text
                except Exception as exc:
                    err_str = str(exc).upper()
                    if any(code in err_str for code in ("401", "403", "PERMISSION_DENIED")):
                        break
                    if model_name == _CACHED_GEMINI_MODEL:
                        _CACHED_GEMINI_MODEL = None
                    continue
            return None
        except Exception:
            return None

    def _call_openai_compatible(
        self,
        base_url: str,
        api_key: str,
        model: str,
        system_prompt: str,
        user_prompt: str,
        temperature: float,
    ) -> Optional[str]:
        try:
            with httpx.Client(timeout=25.0) as client:
                resp = client.post(
                    base_url,
                    headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
                    json={
                        "model": model,
                        "temperature": temperature,
                        "messages": [
                            {"role": "system", "content": system_prompt},
                            {"role": "user", "content": user_prompt},
                        ],
                    },
                )
                resp.raise_for_status()
                choices = resp.json().get("choices") or []
                return (choices[0].get("message") or {}).get("content") if choices else None
        except Exception:
            return None

    def _call_openai(
        self,
        system_prompt: str,
        user_prompt: str,
        temperature: float,
        image_data_url: Optional[str] = None,
    ) -> Optional[str]:
        try:
            from openai import OpenAI

            client = OpenAI(api_key=self.settings.openai_api_key)
            user_content: Any = user_prompt
            if image_data_url:
                user_content = [
                    {"type": "text", "text": user_prompt},
                    {"type": "image_url", "image_url": {"url": image_data_url}},
                ]
            response = client.chat.completions.create(
                model=self.settings.openai_model,
                temperature=temperature,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_content},
                ],
            )
            return response.choices[0].message.content
        except Exception:
            return None

    def _call_ollama(
        self,
        system_prompt: str,
        user_prompt: str,
        temperature: float,
        image_data_url: Optional[str] = None,
    ) -> Optional[str]:
        try:
            msg: Dict[str, Any] = {"role": "user", "content": user_prompt}
            if image_data_url:
                meta = inspect_image_metadata(image_data_url)
                msg["images"] = [meta["b64"]]
            with httpx.Client(timeout=25.0) as client:
                resp = client.post(
                    f"{self.settings.ollama_base_url.rstrip('/')}/api/chat",
                    json={
                        "model": self.settings.ollama_model,
                        "stream": False,
                        "options": {"temperature": temperature},
                        "messages": [
                            {"role": "system", "content": system_prompt},
                            msg,
                        ],
                    },
                )
                resp.raise_for_status()
                return (resp.json().get("message") or {}).get("content")
        except Exception:
            return None
