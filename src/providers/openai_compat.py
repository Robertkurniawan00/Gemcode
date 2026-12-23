"""
Universal OpenAI-Compatible & Anthropic-Compatible LLM Provider Adapter.
Allows 9Router to route seamlessly to OpenAI, OpenRouter, DeepSeek, Groq,
Mistral, xAI, Together, Zhipu/GLM, Anthropic Claude, or any custom endpoint,
with multi-key rotation, streaming SSE, tool-calling translation, and usage metrics.
"""

import json
import threading
import time
import uuid
from typing import Any, Callable, Dict, List, Optional

import requests

from .base import BaseLLMProvider


class ProviderHTTPError(RuntimeError):
    """Structured HTTP / transport error raised so SmartRouter can fail over cleanly."""

    def __init__(self, status_code: int, message: str, retry_after: Optional[float] = None):
        super().__init__(message)
        self.status_code = int(status_code)
        self.message = message
        self.retry_after = retry_after


PROVIDER_PRESETS: Dict[str, Dict[str, Any]] = {
    "openai": {
        "label": "OpenAI",
        "base_url": "https://api.openai.com/v1",
        "api_format": "openai",
        "default_tier": 1,
        "default_models": ["gpt-4o", "gpt-4o-mini", "o3-mini"],
    },
    "anthropic": {
        "label": "Anthropic Claude",
        "base_url": "https://api.anthropic.com/v1",
        "api_format": "anthropic",
        "default_tier": 1,
        "default_models": ["claude-3-7-sonnet-latest", "claude-3-5-haiku-latest"],
    },
    "openrouter": {
        "label": "OpenRouter",
        "base_url": "https://openrouter.ai/api/v1",
        "api_format": "openai",
        "default_tier": 2,
        "default_models": [
            "google/gemini-2.5-flash",
            "deepseek/deepseek-chat-v3-0324:free",
            "qwen/qwen-2.5-coder-32b-instruct:free",
        ],
    },
    "deepseek": {
        "label": "DeepSeek",
        "base_url": "https://api.deepseek.com/v1",
        "api_format": "openai",
        "default_tier": 2,
        "default_models": ["deepseek-chat", "deepseek-reasoner"],
    },
    "groq": {
        "label": "Groq",
        "base_url": "https://api.groq.com/openai/v1",
        "api_format": "openai",
        "default_tier": 3,
        "default_models": ["llama-3.3-70b-versatile", "qwen-2.5-coder-32b"],
    },
    "mistral": {
        "label": "Mistral AI",
        "base_url": "https://api.mistral.ai/v1",
        "api_format": "openai",
        "default_tier": 2,
        "default_models": ["codestral-latest", "mistral-small-latest"],
    },
    "xai": {
        "label": "xAI (Grok)",
        "base_url": "https://api.x.ai/v1",
        "api_format": "openai",
        "default_tier": 1,
        "default_models": ["grok-3-mini", "grok-3"],
    },
    "together": {
        "label": "Together AI",
        "base_url": "https://api.together.xyz/v1",
        "api_format": "openai",
        "default_tier": 2,
        "default_models": ["Qwen/Qwen2.5-Coder-32B-Instruct", "meta-llama/Llama-3.3-70B-Instruct-Turbo"],
    },
    "custom": {
        "label": "Custom OpenAI-Compatible",
        "base_url": "http://127.0.0.1:8000/v1",
        "api_format": "openai",
        "default_tier": 2,
        "default_models": [],
    },
}


class OpenAICompatProvider(BaseLLMProvider):
    """Adapter for OpenAI-compatible and Anthropic Messages endpoints with key rotation."""

    DEFAULT_COOLDOWN_SEC = 30.0
    MAX_COOLDOWN_SEC = 120.0

    def __init__(
        self,
        api_key: str = "",
        base_url: str = "https://api.openai.com/v1",
        model_name: str = "gpt-4o-mini",
        api_format: str = "openai",
        temperature: float = 0.2,
        max_output_tokens: int = 0,
        request_timeout: int = 90,
        extra_headers: Optional[Dict[str, str]] = None,
    ):
        self._lock = threading.RLock()
        self.base_url = (base_url or "https://api.openai.com/v1").strip().rstrip("/")
        self.model_name = model_name
        self.api_format = (api_format or "openai").strip().lower()
        self.temperature = float(temperature if temperature is not None else 0.2)
        self.max_output_tokens = max(0, int(max_output_tokens or 0))
        self.request_timeout = max(10, min(300, int(request_timeout or 90)))
        self.extra_headers = dict(extra_headers or {})
        self.api_keys: List[str] = []
        self.active_key_index = 0
        self._key_cooldowns: Dict[str, float] = {}
        self._key_stats: Dict[str, Dict[str, Any]] = {}
        self.set_api_key(api_key)

    def set_model(self, model_name: str):
        self.model_name = model_name

    def set_api_key(self, api_key: str):
        from .base import split_api_keys
        self.api_key = (api_key or "").strip()
        keys = list(dict.fromkeys(split_api_keys(self.api_key)))
        with self._lock:
            self.api_keys = keys
            self.active_key_index = 0
            self._key_cooldowns = {k: self._key_cooldowns[k] for k in self.api_keys if k in self._key_cooldowns}
            self._key_stats = {
                k: self._key_stats.get(k, {"in_flight": 0, "successes": 0, "failures": 0, "consecutive_429": 0})
                for k in self.api_keys
            }

    def get_current_api_key(self) -> str:
        with self._lock:
            if not self.api_keys:
                return ""
            now = time.time()
            healthy = [i for i, k in enumerate(self.api_keys) if now >= self._key_cooldowns.get(k, 0.0)]
            if healthy:
                idx = min(healthy, key=lambda i: self._key_stats[self.api_keys[i]]["in_flight"])
            else:
                idx = min(range(len(self.api_keys)), key=lambda i: self._key_cooldowns.get(self.api_keys[i], 0.0))
            self.active_key_index = idx
            return self.api_keys[idx]

    def acquire_api_key(self) -> str:
        with self._lock:
            if not self.api_keys:
                return ""
            now = time.time()
            healthy = [i for i, k in enumerate(self.api_keys) if now >= self._key_cooldowns.get(k, 0.0)]
            if healthy:
                idx = min(healthy, key=lambda i: self._key_stats[self.api_keys[i]]["in_flight"])
            else:
                idx = min(range(len(self.api_keys)), key=lambda i: self._key_cooldowns.get(self.api_keys[i], 0.0))
            self.active_key_index = idx
            key = self.api_keys[idx]
            self._key_stats.setdefault(key, {"in_flight": 0, "successes": 0, "failures": 0, "consecutive_429": 0})["in_flight"] += 1
            return key

    def release_api_key(self, key: str):
        if not key:
            return
        with self._lock:
            st = self._key_stats.get(key)
            if st:
                st["in_flight"] = max(0, int(st.get("in_flight", 0)) - 1)

    def mark_key_cooldown(self, key: str, seconds: Optional[float] = None):
        if not key:
            return
        with self._lock:
            st = self._key_stats.setdefault(key, {"in_flight": 0, "successes": 0, "failures": 0, "consecutive_429": 0})
            st["consecutive_429"] += 1
            st["failures"] += 1
            cd = (
                max(1.0, float(seconds))
                if seconds is not None
                else min(self.MAX_COOLDOWN_SEC, self.DEFAULT_COOLDOWN_SEC * (2 ** min(st["consecutive_429"] - 1, 2)))
            )
            self._key_cooldowns[key] = time.time() + cd

    def record_key_success(self, key: str):
        if not key:
            return
        with self._lock:
            st = self._key_stats.setdefault(key, {"in_flight": 0, "successes": 0, "failures": 0, "consecutive_429": 0})
            st["consecutive_429"] = 0
            st["successes"] += 1
            self._key_cooldowns.pop(key, None)

    @staticmethod
    def _to_openai_messages(contents: List[Dict[str, Any]], system_instruction: str) -> List[Dict[str, Any]]:
        messages: List[Dict[str, Any]] = []
        if system_instruction:
            messages.append({"role": "system", "content": system_instruction})

        call_id_counter = 0
        pending_call_ids: Dict[str, List[str]] = {}

        for msg in contents:
            role = msg.get("role", "user")
            parts = msg.get("parts", [])
            text_parts: List[str] = []
            image_parts: List[Dict[str, Any]] = []
            tool_calls: List[Dict[str, Any]] = []
            tool_responses: List[Dict[str, Any]] = []

            for p in parts:
                if not isinstance(p, dict):
                    continue
                if "text" in p and p["text"]:
                    text_parts.append(str(p["text"]))
                elif "inline_data" in p or "inlineData" in p:
                    d = p.get("inline_data") or p.get("inlineData") or {}
                    mime = d.get("mime_type") or d.get("mimeType") or "image/png"
                    b64 = d.get("data", "")
                    if b64:
                        image_parts.append({"type": "image_url", "image_url": {"url": f"data:{mime};base64,{b64}"}})
                elif "functionCall" in p:
                    fc = p["functionCall"] or {}
                    fn_name = str(fc.get("name") or "tool")
                    call_id_counter += 1
                    tc_id = str(fc.get("id") or f"call_{call_id_counter}_{uuid.uuid4().hex[:6]}")
                    pending_call_ids.setdefault(fn_name, []).append(tc_id)
                    tool_calls.append({
                        "id": tc_id,
                        "type": "function",
                        "function": {
                            "name": fn_name,
                            "arguments": json.dumps(fc.get("args") or {}),
                        },
                    })
                elif "functionResponse" in p:
                    fr = p["functionResponse"] or {}
                    fn_name = str(fr.get("name") or "tool")
                    resp_obj = fr.get("response", {})
                    if isinstance(resp_obj, dict) and "output" in resp_obj and len(resp_obj) <= 2:
                        out_val = resp_obj.get("output", "")
                        resp_str = out_val if isinstance(out_val, str) else json.dumps(out_val, ensure_ascii=False)
                    elif isinstance(resp_obj, str):
                        resp_str = resp_obj
                    else:
                        resp_str = json.dumps(resp_obj, ensure_ascii=False)
                    q = pending_call_ids.get(fn_name)
                    tc_id = str(fr.get("id") or (q.pop(0) if q else f"call_{fn_name}"))
                    tool_responses.append({
                        "role": "tool",
                        "tool_call_id": tc_id,
                        "content": resp_str,
                    })

            if tool_responses:
                messages.extend(tool_responses)
                if text_parts or image_parts:
                    if image_parts:
                        follow_arr: List[Dict[str, Any]] = []
                        if text_parts:
                            follow_arr.append({"type": "text", "text": "\n".join(text_parts)})
                        follow_arr.extend(image_parts)
                        messages.append({"role": "user", "content": follow_arr})
                    else:
                        messages.append({"role": "user", "content": "\n".join(text_parts)})
            elif role == "model":
                assistant_msg: Dict[str, Any] = {"role": "assistant"}
                joined = "\n".join(text_parts).strip()
                assistant_msg["content"] = joined if joined else (None if tool_calls else "")
                if tool_calls:
                    assistant_msg["tool_calls"] = tool_calls
                messages.append(assistant_msg)
            else:
                if image_parts:
                    content_arr: List[Dict[str, Any]] = []
                    if text_parts:
                        content_arr.append({"type": "text", "text": "\n".join(text_parts)})
                    content_arr.extend(image_parts)
                    messages.append({"role": "user", "content": content_arr})
                elif text_parts:
                    messages.append({"role": "user", "content": "\n".join(text_parts)})

        return messages or [{"role": "user", "content": "Hello"}]

    @staticmethod
    def _to_openai_tools(tools: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        out: List[Dict[str, Any]] = []
        for t in tools or []:
            if not isinstance(t, dict) or not t.get("name"):
                continue
            params = t.get("parameters") or {"type": "object", "properties": {}}
            out.append({
                "type": "function",
                "function": {
                    "name": t["name"],
                    "description": t.get("description", ""),
                    "parameters": params,
                },
            })
        return out

    @staticmethod
    def _to_anthropic_messages(contents: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        out: List[Dict[str, Any]] = []
        call_counter = 0
        pending_ids: Dict[str, List[str]] = {}
        for msg in contents:
            role = "assistant" if msg.get("role") == "model" else "user"
            parts = msg.get("parts", [])
            blocks: List[Dict[str, Any]] = []
            for p in parts:
                if not isinstance(p, dict):
                    continue
                if p.get("type") == "thinking" and ("thinking" in p or "signature" in p):
                    th_blk: Dict[str, Any] = {"type": "thinking", "thinking": str(p.get("thinking") or "")}
                    if p.get("signature"):
                        th_blk["signature"] = str(p["signature"])
                    blocks.append(th_blk)
                elif "text" in p and p["text"]:
                    blocks.append({"type": "text", "text": str(p["text"])})
                elif "inline_data" in p or "inlineData" in p:
                    d = p.get("inline_data") or p.get("inlineData") or {}
                    b64 = d.get("data", "")
                    if b64:
                        blocks.append({
                            "type": "image",
                            "source": {
                                "type": "base64",
                                "media_type": d.get("mime_type") or d.get("mimeType") or "image/png",
                                "data": b64,
                            },
                        })
                elif "functionCall" in p:
                    fc = p["functionCall"] or {}
                    name = str(fc.get("name") or "tool")
                    call_counter += 1
                    tid = str(fc.get("id") or f"toolu_{call_counter}_{uuid.uuid4().hex[:6]}")
                    pending_ids.setdefault(name, []).append(tid)
                    blocks.append({
                        "type": "tool_use",
                        "id": tid,
                        "name": name,
                        "input": fc.get("args") if isinstance(fc.get("args"), dict) else {},
                    })
                elif "functionResponse" in p:
                    fr = p["functionResponse"] or {}
                    name = str(fr.get("name") or "tool")
                    resp_obj = fr.get("response", {})
                    content_str = json.dumps(resp_obj) if not isinstance(resp_obj, str) else resp_obj
                    q = pending_ids.get(name)
                    tid = str(fr.get("id") or (q.pop(0) if q else f"toolu_{name}"))
                    blocks.append({
                        "type": "tool_result",
                        "tool_use_id": tid,
                        "content": content_str,
                    })
            if blocks:
                if out and out[-1]["role"] == role:
                    out[-1]["content"].extend(blocks)
                else:
                    out.append({"role": role, "content": blocks})
        if out and out[0]["role"] != "user":
            out.insert(0, {"role": "user", "content": [{"type": "text", "text": "Continue."}]})
        return out or [{"role": "user", "content": [{"type": "text", "text": "Hello"}]}]

    def generate_turn(
        self,
        contents: List[Dict[str, Any]],
        tools: List[Dict[str, Any]],
        system_instruction: str,
        on_text_chunk: Optional[Callable[[str], None]] = None,
        on_thought_chunk: Optional[Callable[[str], None]] = None,
        model_override: Optional[str] = None,
        thinking_budget_override: Optional[int] = None,
        temperature_override: Optional[float] = None,
        max_output_tokens_override: Optional[int] = None,
    ) -> Dict[str, Any]:
        model_id = (model_override or self.model_name).strip()
        eff_temp = self.temperature if temperature_override is None else float(temperature_override)
        eff_max_tok = self.max_output_tokens if max_output_tokens_override is None else int(max_output_tokens_override or 0)

        attempts = max(1, len(self.api_keys))
        last_err: Optional[ProviderHTTPError] = None

        for attempt in range(attempts):
            curr_key = self.acquire_api_key()
            try:
                if self.api_format == "anthropic":
                    res = self._call_anthropic(
                        curr_key,
                        model_id,
                        contents,
                        tools,
                        system_instruction,
                        eff_temp,
                        eff_max_tok,
                        thinking_budget_override,
                        on_text_chunk,
                        on_thought_chunk,
                    )
                else:
                    res = self._call_openai(
                        curr_key,
                        model_id,
                        contents,
                        tools,
                        system_instruction,
                        eff_temp,
                        eff_max_tok,
                        on_text_chunk,
                        on_thought_chunk,
                    )
                self.record_key_success(curr_key)
                return res
            except ProviderHTTPError as e:
                last_err = e
                if e.status_code in (401, 402, 403, 429) and curr_key:
                    self.mark_key_cooldown(curr_key, seconds=e.retry_after)
                    if attempt < attempts - 1:
                        continue
                raise
            finally:
                self.release_api_key(curr_key)

        if last_err:
            raise last_err
        raise ProviderHTTPError(500, "No API keys configured")

    def _call_openai(
        self,
        api_key: str,
        model_id: str,
        contents: List[Dict[str, Any]],
        tools: List[Dict[str, Any]],
        system_instruction: str,
        temperature: float,
        max_tokens: int,
        on_text_chunk: Optional[Callable[[str], None]],
        on_thought_chunk: Optional[Callable[[str], None]],
    ) -> Dict[str, Any]:
        endpoint = f"{self.base_url}/chat/completions"
        headers: Dict[str, str] = {
            "Content-Type": "application/json",
            "Accept": "text/event-stream",
            **self.extra_headers,
        }
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"

        mid_low = model_id.lower()
        is_reasoning_model = bool(
            mid_low == "o1" or mid_low.startswith(("o1-", "o3", "o4")) or "/o1" in mid_low or "/o3" in mid_low or "/o4" in mid_low
        )
        payload: Dict[str, Any] = {
            "model": model_id,
            "messages": self._to_openai_messages(contents, system_instruction),
            "stream": True,
            "stream_options": {"include_usage": True},
        }
        if not is_reasoning_model:
            payload["temperature"] = temperature
        if max_tokens > 0:
            if is_reasoning_model:
                payload["max_completion_tokens"] = max_tokens
            else:
                payload["max_tokens"] = max_tokens
        oa_tools = self._to_openai_tools(tools)
        if oa_tools:
            payload["tools"] = oa_tools

        text_acc: List[str] = []
        thought_acc: List[str] = []
        tc_acc: Dict[int, Dict[str, Any]] = {}
        usage_meta: Dict[str, int] = {"prompt_tokens": 0, "output_tokens": 0, "total_tokens": 0}
        finish_reason = "STOP"

        def _parse_ra(hdrs) -> Optional[float]:
            ra_hdr = hdrs.get("Retry-After") if hdrs else None
            if ra_hdr:
                try:
                    return float(ra_hdr)
                except (ValueError, TypeError):
                    pass
            return None

        try:
            resp_ctx = requests.post(endpoint, headers=headers, json=payload, stream=True, timeout=(15, self.request_timeout))
            if resp_ctx.status_code in (400, 422) and "stream_options" in resp_ctx.text:
                resp_ctx.close()
                payload.pop("stream_options", None)
                resp_ctx = requests.post(endpoint, headers=headers, json=payload, stream=True, timeout=(15, self.request_timeout))
            with resp_ctx as resp:
                if resp.status_code != 200:
                    raise ProviderHTTPError(resp.status_code, resp.text[:400], retry_after=_parse_ra(resp.headers))

                non_sse_lines: List[str] = []
                for raw_line in resp.iter_lines(decode_unicode=True):
                    if not raw_line:
                        continue
                    if not raw_line.startswith("data:"):
                        if raw_line.startswith("{") or non_sse_lines:
                            non_sse_lines.append(raw_line)
                        continue

                    data_str = raw_line[5:].strip()
                    if data_str == "[DONE]":
                        break
                    try:
                        chunk = json.loads(data_str)
                    except json.JSONDecodeError:
                        continue

                    if isinstance(chunk.get("error"), dict):
                        err_obj = chunk["error"]
                        raise ProviderHTTPError(
                            int(err_obj.get("code") or 502) if str(err_obj.get("code") or "").isdigit() else 502,
                            str(err_obj.get("message") or json.dumps(err_obj))[:400],
                        )

                    if isinstance(chunk.get("usage"), dict):
                        u = chunk["usage"]
                        pt = int(u.get("prompt_tokens") or 0)
                        ot = int(u.get("completion_tokens") or 0)
                        p_det = u.get("prompt_tokens_details") if isinstance(u.get("prompt_tokens_details"), dict) else {}
                        ct = int(p_det.get("cached_tokens") or 0)
                        usage_meta = {
                            "prompt_tokens": pt,
                            "output_tokens": ot,
                            "cached_tokens": ct,
                            "total_tokens": int(u.get("total_tokens") or (pt + ot)),
                        }

                    choices = chunk.get("choices") or []
                    if not choices:
                        continue
                    c0 = choices[0]
                    if c0.get("finish_reason"):
                        finish_reason = str(c0["finish_reason"]).upper()
                    delta = c0.get("delta") or {}

                    r_chunk = delta.get("reasoning_content") or delta.get("reasoning") or ""
                    if r_chunk:
                        thought_acc.append(r_chunk)
                        if on_thought_chunk:
                            on_thought_chunk(r_chunk)

                    c_chunk = delta.get("content") or ""
                    if c_chunk:
                        text_acc.append(c_chunk)
                        if on_text_chunk:
                            on_text_chunk(c_chunk)

                    for tc_delta in delta.get("tool_calls") or []:
                        idx = int(tc_delta.get("index") or 0)
                        entry = tc_acc.setdefault(idx, {"id": tc_delta.get("id") or f"call_{idx}", "name": "", "args_str": ""})
                        if tc_delta.get("id"):
                            entry["id"] = tc_delta["id"]
                        fn = tc_delta.get("function") or {}
                        if fn.get("name"):
                            fn_n = str(fn["name"])
                            if not entry["name"]:
                                entry["name"] = fn_n
                            elif fn_n != entry["name"] and not entry["name"].endswith(fn_n):
                                entry["name"] += fn_n
                        if fn.get("arguments"):
                            entry["args_str"] += fn["arguments"]

                if non_sse_lines and not text_acc and not tc_acc:
                    try:
                        obj = json.loads("\n".join(non_sse_lines))
                        ch = (obj.get("choices") or [{}])[0]
                        if ch.get("finish_reason"):
                            finish_reason = str(ch["finish_reason"]).upper()
                        msg = ch.get("message") or {}
                        rc = msg.get("reasoning_content") or msg.get("reasoning") or ""
                        if rc:
                            thought_acc.append(rc)
                            if on_thought_chunk:
                                on_thought_chunk(rc)
                        if msg.get("content"):
                            text_acc.append(msg["content"])
                            if on_text_chunk:
                                on_text_chunk(msg["content"])
                        for idx, tc in enumerate(msg.get("tool_calls") or []):
                            fn = tc.get("function") or {}
                            raw_a = fn.get("arguments")
                            args_str = raw_a if isinstance(raw_a, str) else json.dumps(raw_a or {})
                            tc_acc[idx] = {
                                "id": tc.get("id") or f"call_{idx}",
                                "name": str(fn.get("name") or "tool"),
                                "args_str": args_str,
                            }
                        if isinstance(obj.get("usage"), dict):
                            u = obj["usage"]
                            pt = int(u.get("prompt_tokens") or 0)
                            ot = int(u.get("completion_tokens") or 0)
                            p_det = u.get("prompt_tokens_details") if isinstance(u.get("prompt_tokens_details"), dict) else {}
                            usage_meta = {
                                "prompt_tokens": pt,
                                "output_tokens": ot,
                                "cached_tokens": int(p_det.get("cached_tokens") or 0),
                                "total_tokens": int(u.get("total_tokens") or (pt + ot)),
                            }
                    except Exception:
                        pass
        except requests.RequestException as e:
            raise ProviderHTTPError(503, f"Connection error to {self.base_url}: {e}")

        from .base import extract_think_blocks
        full_text, extracted_th = extract_think_blocks("".join(text_acc))
        full_thought = ("".join(thought_acc) + ("\n" + extracted_th if extracted_th else "")).strip()

        parsed_tool_calls: List[Dict[str, Any]] = []
        for idx in sorted(tc_acc.keys()):
            entry = tc_acc[idx]
            raw_args = entry["args_str"].strip()
            try:
                args_obj = json.loads(raw_args) if raw_args else {}
            except Exception:
                args_obj = {"raw": raw_args}
            parsed_tool_calls.append({
                "id": entry["id"],
                "name": entry["name"],
                "args": args_obj if isinstance(args_obj, dict) else {"value": args_obj},
            })

        return {
            "text": full_text,
            "thought": full_thought,
            "tool_calls": parsed_tool_calls,
            "model_used": model_id,
            "finish_reason": finish_reason,
            "usage": usage_meta,
            "raw_parts": None,
        }

    def _call_anthropic(
        self,
        api_key: str,
        model_id: str,
        contents: List[Dict[str, Any]],
        tools: List[Dict[str, Any]],
        system_instruction: str,
        temperature: float,
        max_tokens: int,
        thinking_budget: Optional[int],
        on_text_chunk: Optional[Callable[[str], None]],
        on_thought_chunk: Optional[Callable[[str], None]],
    ) -> Dict[str, Any]:
        endpoint = f"{self.base_url}/messages"
        headers: Dict[str, str] = {
            "Content-Type": "application/json",
            "anthropic-version": "2023-06-01",
            "x-api-key": api_key,
            **self.extra_headers,
        }
        eff_max = max_tokens if max_tokens > 0 else 4096
        eff_temp = temperature
        if thinking_budget and thinking_budget > 0:
            eff_budget = max(1024, int(thinking_budget))
            eff_max = max(eff_max, eff_budget + 1024)
            eff_temp = 1.0  # Anthropic requires temperature=1 when extended thinking is enabled
        payload: Dict[str, Any] = {
            "model": model_id,
            "messages": self._to_anthropic_messages(contents),
            "max_tokens": eff_max,
            "temperature": eff_temp,
            "stream": True,
        }
        if system_instruction:
            payload["system"] = system_instruction
        if thinking_budget and thinking_budget > 0:
            payload["thinking"] = {"type": "enabled", "budget_tokens": max(1024, int(thinking_budget))}
        if tools:
            payload["tools"] = [
                {
                    "name": t["name"],
                    "description": t.get("description", ""),
                    "input_schema": t.get("parameters") or {"type": "object", "properties": {}},
                }
                for t in tools
                if isinstance(t, dict) and t.get("name")
            ]

        text_acc: List[str] = []
        thought_acc: List[str] = []
        tool_calls: List[Dict[str, Any]] = []
        raw_parts: List[Dict[str, Any]] = []
        active_blocks: Dict[int, Dict[str, Any]] = {}
        in_tok = 0
        out_tok = 0
        cache_read = 0
        stop_reason = "end_turn"
        used_model = model_id

        try:
            with requests.post(endpoint, headers=headers, json=payload, stream=True, timeout=(15, self.request_timeout)) as resp:
                if resp.status_code != 200:
                    retry_after = None
                    ra_hdr = resp.headers.get("Retry-After")
                    if ra_hdr:
                        try:
                            retry_after = float(ra_hdr)
                        except (ValueError, TypeError):
                            pass
                    raise ProviderHTTPError(resp.status_code, resp.text[:400], retry_after=retry_after)

                non_sse_chunks: List[str] = []
                for raw_line in resp.iter_lines(decode_unicode=True):
                    if not raw_line:
                        continue
                    if raw_line.startswith("event:"):
                        continue
                    if not raw_line.startswith("data:"):
                        if raw_line.startswith("{") or non_sse_chunks:
                            non_sse_chunks.append(raw_line)
                        continue
                    data_str = raw_line[5:].strip()
                    if not data_str or data_str == "[DONE]":
                        continue
                    try:
                        evt = json.loads(data_str)
                    except json.JSONDecodeError:
                        continue
                    et = evt.get("type")
                    if et == "error":
                        err_obj = evt.get("error") or {}
                        raise ProviderHTTPError(502, str(err_obj.get("message") or json.dumps(evt))[:400])
                    elif et == "message_start":
                        msg_obj = evt.get("message") or {}
                        used_model = msg_obj.get("model") or used_model
                        u = msg_obj.get("usage") or {}
                        in_tok = int(u.get("input_tokens") or in_tok)
                        cache_read = int(u.get("cache_read_input_tokens") or cache_read)
                    elif et == "content_block_start":
                        idx = int(evt.get("index") or 0)
                        cb = evt.get("content_block") or {}
                        btype = cb.get("type")
                        blk_state: Dict[str, Any] = {
                            "type": btype,
                            "text": str(cb.get("text") or ""),
                            "thinking": str(cb.get("thinking") or ""),
                            "signature": str(cb.get("signature") or ""),
                            "id": cb.get("id") or f"toolu_{uuid.uuid4().hex[:8]}",
                            "name": cb.get("name") or "tool",
                            "partial_json": "",
                            "input": cb.get("input") if isinstance(cb.get("input"), dict) else None,
                        }
                        active_blocks[idx] = blk_state
                        if btype == "text" and blk_state["text"]:
                            text_acc.append(blk_state["text"])
                            if on_text_chunk:
                                on_text_chunk(blk_state["text"])
                        elif btype == "thinking" and blk_state["thinking"]:
                            thought_acc.append(blk_state["thinking"])
                            if on_thought_chunk:
                                on_thought_chunk(blk_state["thinking"])
                    elif et == "content_block_delta":
                        idx = int(evt.get("index") or 0)
                        blk = active_blocks.setdefault(idx, {"type": "text", "text": "", "thinking": "", "signature": "", "partial_json": ""})
                        delta = evt.get("delta") or {}
                        dt = delta.get("type")
                        if dt == "text_delta":
                            t = delta.get("text") or ""
                            if t:
                                blk["text"] += t
                                text_acc.append(t)
                                if on_text_chunk:
                                    on_text_chunk(t)
                        elif dt == "thinking_delta":
                            th = delta.get("thinking") or ""
                            if th:
                                blk["thinking"] += th
                                thought_acc.append(th)
                                if on_thought_chunk:
                                    on_thought_chunk(th)
                        elif dt == "signature_delta":
                            blk["signature"] += str(delta.get("signature") or "")
                        elif dt == "input_json_delta":
                            blk["partial_json"] += str(delta.get("partial_json") or "")
                    elif et == "message_delta":
                        d = evt.get("delta") or {}
                        if d.get("stop_reason"):
                            stop_reason = str(d["stop_reason"])
                        u = evt.get("usage") or {}
                        if "output_tokens" in u:
                            out_tok = int(u.get("output_tokens") or out_tok)
                        if "input_tokens" in u and u.get("input_tokens"):
                            in_tok = int(u["input_tokens"])

                if non_sse_chunks and not active_blocks:
                    try:
                        data = json.loads("\n".join(non_sse_chunks))
                        used_model = data.get("model") or used_model
                        stop_reason = str(data.get("stop_reason") or stop_reason)
                        usage_raw = data.get("usage") or {}
                        in_tok = int(usage_raw.get("input_tokens") or in_tok)
                        out_tok = int(usage_raw.get("output_tokens") or out_tok)
                        cache_read = int(usage_raw.get("cache_read_input_tokens") or cache_read)
                        for bi, blk in enumerate(data.get("content") or []):
                            if not isinstance(blk, dict):
                                continue
                            active_blocks[bi] = dict(blk)
                            bt = blk.get("type")
                            if bt == "text" and blk.get("text"):
                                text_acc.append(blk["text"])
                                if on_text_chunk:
                                    on_text_chunk(blk["text"])
                            elif bt == "thinking" and blk.get("thinking"):
                                thought_acc.append(blk["thinking"])
                                if on_thought_chunk:
                                    on_thought_chunk(blk["thinking"])
                    except Exception:
                        pass
        except requests.RequestException as e:
            raise ProviderHTTPError(503, f"Anthropic connection error: {e}")

        for idx in sorted(active_blocks.keys()):
            blk = active_blocks[idx]
            bt = blk.get("type")
            if bt == "thinking":
                th_part: Dict[str, Any] = {"type": "thinking", "thinking": blk.get("thinking") or ""}
                if blk.get("signature"):
                    th_part["signature"] = blk["signature"]
                raw_parts.append(th_part)
            elif bt == "text" and blk.get("text"):
                raw_parts.append({"text": blk["text"]})
            elif bt == "tool_use":
                args_obj = blk.get("input") if isinstance(blk.get("input"), dict) else {}
                pj = (blk.get("partial_json") or "").strip()
                if pj:
                    try:
                        parsed_args = json.loads(pj)
                        if isinstance(parsed_args, dict):
                            args_obj = parsed_args
                    except Exception:
                        args_obj = {"raw": pj}
                tid = blk.get("id") or f"toolu_{uuid.uuid4().hex[:8]}"
                tname = blk.get("name") or "tool"
                tool_calls.append({"id": tid, "name": tname, "args": args_obj})
                raw_parts.append({"functionCall": {"id": tid, "name": tname, "args": args_obj}})

        return {
            "text": "".join(text_acc),
            "thought": "".join(thought_acc),
            "tool_calls": tool_calls,
            "model_used": used_model,
            "finish_reason": str(stop_reason or "end_turn").upper(),
            "usage": {
                "prompt_tokens": in_tok,
                "output_tokens": out_tok,
                "cached_tokens": cache_read,
                "total_tokens": in_tok + out_tok,
            },
            "raw_parts": raw_parts if raw_parts else None,
        }
