"""
Ollama Local LLM Provider for GemCode IDE.
Enables 100% offline coding, local inference, and zero-API-cost development
using local models like Qwen 2.5 Coder, DeepSeek-R1, Llama 3.2, etc.
"""

import json
import re
from typing import Dict, Any, List, Optional, Callable
import requests

from .base import BaseLLMProvider


class OllamaProvider(BaseLLMProvider):
    name = "ollama"

    def __init__(
        self,
        endpoint: str = "http://127.0.0.1:11434",
        model_name: str = "qwen2.5-coder:7b",
        model: Optional[str] = None,
        temperature: float = 0.2,
        workspace_root: str = ".",
        request_timeout: int = 120,
    ):
        self.endpoint = (endpoint or "http://127.0.0.1:11434").rstrip("/")
        self.model_name = model or model_name or "qwen2.5-coder:7b"
        self.temperature = temperature
        self.workspace_root = workspace_root
        self.request_timeout = max(15, min(600, int(request_timeout or 120)))
        self.api_key = "ollama-local"

    def set_model(self, model_name: str):
        self.model_name = model_name

    def set_api_key(self, api_key: str):
        pass

    def get_current_api_key(self) -> str:
        return "ollama-local"

    def get_available_models(self) -> List[str]:
        try:
            resp = requests.get(f"{self.endpoint}/api/tags", timeout=2.5)
            if resp.status_code == 200:
                data = resp.json()
                return [m.get("name") for m in data.get("models", []) if m.get("name")]
        except Exception:
            pass
        return []

    def _convert_contents_to_openai_messages(self, contents: List[Dict[str, Any]], system_prompt: str) -> List[Dict[str, Any]]:
        messages = [{"role": "system", "content": system_prompt}]
        for msg in contents:
            role = msg.get("role", "user")
            parts = msg.get("parts", [])
            text_acc = []
            image_urls = []
            for p in parts:
                if "text" in p and p["text"]:
                    text_acc.append(p["text"])
                elif "inline_data" in p or "inlineData" in p:
                    data_obj = p.get("inline_data") or p.get("inlineData") or {}
                    mime = data_obj.get("mime_type") or data_obj.get("mimeType") or "image/png"
                    b64 = data_obj.get("data", "")
                    if b64:
                        image_urls.append(f"data:{mime};base64,{b64}")
                elif "functionCall" in p:
                    fc = p["functionCall"]
                    fn_name = fc.get("name", "tool")
                    fn_args = json.dumps(fc.get("args", {}))
                    text_acc.append(f'<tool_call name="{fn_name}">\n{fn_args}\n</tool_call>')
                elif "functionResponse" in p:
                    fr = p["functionResponse"]
                    fn_name = fr.get("name", "tool")
                    fn_out = json.dumps(fr.get("response", {}))
                    text_acc.append(f'<tool_response name="{fn_name}">\n{fn_out}\n</tool_response>')
            joined = "\n".join(text_acc).strip()
            if image_urls and role == "user":
                content_list = []
                if joined:
                    content_list.append({"type": "text", "text": joined})
                for img_url in image_urls:
                    content_list.append({"type": "image_url", "image_url": {"url": img_url}})
                messages.append({
                    "role": "user",
                    "content": content_list
                })
            elif joined:
                messages.append({
                    "role": "assistant" if role == "model" else "user",
                    "content": joined
                })
        return messages

    def extract_react_tool_calls(self, text: str) -> List[Dict[str, Any]]:
        tool_calls = []
        xml_pattern = r'<tool_call\s+name=["\']([^"\']+)["\']\s*>(.*?)</tool_call>'
        for match in re.finditer(xml_pattern, text, re.DOTALL):
            tool_name = match.group(1).strip()
            raw_args = match.group(2).strip()
            args = {}
            if raw_args:
                try:
                    args = json.loads(raw_args)
                except Exception:
                    try:
                        args = json.loads(re.sub(r'[\r\n]+', ' ', raw_args))
                    except Exception:
                        args = {"raw_input": raw_args}
            tool_calls.append({"name": tool_name, "args": args})

        if not tool_calls:
            fenced_pattern = r'```(?:tool_call|json:tool_call)\s*([\s\S]*?)```'
            for match in re.finditer(fenced_pattern, text, re.IGNORECASE):
                try:
                    data = json.loads(match.group(1).strip())
                    if isinstance(data, dict) and "name" in data:
                        tool_calls.append({"name": data["name"], "args": data.get("args", {})})
                except Exception:
                    pass

        return tool_calls

    def clean_visible_text(self, text: str) -> str:
        cleaned = re.sub(r'<tool_call\s+name=["\'][^"\']+["\']\s*>.*?</tool_call>', '', text, flags=re.DOTALL)
        cleaned = re.sub(r'```(?:tool_call|json:tool_call)\s*[\s\S]*?```', '', cleaned, flags=re.IGNORECASE)
        return cleaned.strip()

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
        from ..agent.prompts import REACT_SYSTEM_PROMPT
        from .base import extract_think_blocks

        eff_model = (model_override or self.model_name).strip()
        eff_temp = self.temperature if temperature_override is None else float(temperature_override)

        oa_tools = [
            {
                "type": "function",
                "function": {
                    "name": t["name"],
                    "description": t.get("description", ""),
                    "parameters": t.get("parameters") or {"type": "object", "properties": {}},
                },
            }
            for t in (tools or [])
            if isinstance(t, dict) and t.get("name")
        ]

        full_system_prompt = REACT_SYSTEM_PROMPT.replace("{workspace_root}", str(self.workspace_root or "."))
        if system_instruction:
            full_system_prompt += f"\n\nProject Specific Rules:\n{system_instruction}"

        endpoint = f"{self.endpoint}/v1/chat/completions"
        messages = self._convert_contents_to_openai_messages(contents, full_system_prompt)
        payload: Dict[str, Any] = {
            "model": eff_model,
            "messages": messages,
            "temperature": eff_temp,
            "stream": True,
        }
        if oa_tools:
            payload["tools"] = oa_tools
        if max_output_tokens_override and int(max_output_tokens_override) > 0:
            payload["max_tokens"] = int(max_output_tokens_override)

        accumulated: List[str] = []
        thought_acc: List[str] = []
        tc_acc: Dict[int, Dict[str, Any]] = {}
        try:
            resp_ctx = requests.post(endpoint, json=payload, stream=True, timeout=(15, getattr(self, "request_timeout", 120)))
            if resp_ctx.status_code == 400 and "tools" in payload and "tool" in resp_ctx.text.lower():
                resp_ctx.close()
                payload.pop("tools", None)
                resp_ctx = requests.post(endpoint, json=payload, stream=True, timeout=(15, getattr(self, "request_timeout", 120)))

            with resp_ctx as resp:
                if resp.status_code != 200:
                    err_text = resp.text[:200]
                    raise RuntimeError(f"Ollama returned HTTP {resp.status_code}: {err_text}")

                # Buffer potential leading <think> or <tool_call> tags during stream
                stream_buf = ""
                inside_hidden_tag: Optional[str] = None

                def _flush_visible(piece: str):
                    nonlocal stream_buf, inside_hidden_tag
                    stream_buf += piece
                    while stream_buf:
                        if inside_hidden_tag == "think":
                            end_idx = stream_buf.find("</think>")
                            if end_idx == -1:
                                if on_thought_chunk and len(stream_buf) > 16:
                                    safe_cut = len(stream_buf) - 10
                                    on_thought_chunk(stream_buf[:safe_cut])
                                    stream_buf = stream_buf[safe_cut:]
                                break
                            if on_thought_chunk and end_idx > 0:
                                on_thought_chunk(stream_buf[:end_idx])
                            stream_buf = stream_buf[end_idx + len("</think>"):]
                            inside_hidden_tag = None
                            continue
                        if inside_hidden_tag == "tool_call":
                            end_idx = stream_buf.find("</tool_call>")
                            if end_idx == -1:
                                break
                            stream_buf = stream_buf[end_idx + len("</tool_call>"):]
                            inside_hidden_tag = None
                            continue
                        t_pos = stream_buf.find("<think>")
                        tc_pos = stream_buf.find("<tool_call")
                        next_pos = min([p for p in (t_pos, tc_pos) if p != -1], default=-1)
                        if next_pos == -1:
                            # Hold back partial prefix '<' at tail in case a tag spans chunks
                            lt_pos = stream_buf.rfind("<")
                            if lt_pos != -1 and len(stream_buf) - lt_pos < 14:
                                emit = stream_buf[:lt_pos]
                                stream_buf = stream_buf[lt_pos:]
                            else:
                                emit = stream_buf
                                stream_buf = ""
                            if emit and on_text_chunk:
                                on_text_chunk(emit)
                            break
                        if next_pos > 0 and on_text_chunk:
                            on_text_chunk(stream_buf[:next_pos])
                        stream_buf = stream_buf[next_pos:]
                        if stream_buf.startswith("<think>"):
                            stream_buf = stream_buf[len("<think>"):]
                            inside_hidden_tag = "think"
                        else:
                            gt = stream_buf.find(">")
                            if gt == -1:
                                break
                            stream_buf = stream_buf[gt + 1:]
                            inside_hidden_tag = "tool_call"

                for raw_line in resp.iter_lines(decode_unicode=True):
                    if not raw_line:
                        continue
                    if raw_line.startswith("data:"):
                        data_str = raw_line[5:].strip()
                        if data_str == "[DONE]":
                            break
                        try:
                            chunk_obj = json.loads(data_str)
                            choices = chunk_obj.get("choices") or []
                            if not choices:
                                continue
                            delta = (choices[0] or {}).get("delta") or {}
                            r_chunk = delta.get("reasoning_content") or delta.get("reasoning") or ""
                            if r_chunk:
                                thought_acc.append(r_chunk)
                                if on_thought_chunk:
                                    on_thought_chunk(r_chunk)
                            content_chunk = delta.get("content") or ""
                            if content_chunk:
                                accumulated.append(content_chunk)
                                _flush_visible(content_chunk)
                            for tc_delta in delta.get("tool_calls") or []:
                                idx = int(tc_delta.get("index") or 0)
                                entry = tc_acc.setdefault(idx, {"id": tc_delta.get("id") or f"call_{idx}", "name": "", "args_str": ""})
                                if tc_delta.get("id"):
                                    entry["id"] = tc_delta["id"]
                                fn = tc_delta.get("function") or {}
                                if fn.get("name"):
                                    entry["name"] += str(fn["name"])
                                if fn.get("arguments"):
                                    raw_a = fn["arguments"]
                                    entry["args_str"] += raw_a if isinstance(raw_a, str) else json.dumps(raw_a)
                        except Exception:
                            continue
                    elif raw_line.startswith("{"):
                        try:
                            obj = json.loads(raw_line)
                            choices = obj.get("choices") or []
                            if not choices:
                                continue
                            msg_obj = (choices[0] or {}).get("message") or {}
                            r_chunk = msg_obj.get("reasoning_content") or msg_obj.get("reasoning") or ""
                            if r_chunk:
                                thought_acc.append(r_chunk)
                                if on_thought_chunk:
                                    on_thought_chunk(r_chunk)
                            content_chunk = msg_obj.get("content") or ""
                            if content_chunk:
                                accumulated.append(content_chunk)
                                _flush_visible(content_chunk)
                            for idx, tc in enumerate(msg_obj.get("tool_calls") or []):
                                fn = tc.get("function") or {}
                                raw_a = fn.get("arguments")
                                tc_acc[idx] = {
                                    "id": tc.get("id") or f"call_{idx}",
                                    "name": str(fn.get("name") or "tool"),
                                    "args_str": raw_a if isinstance(raw_a, str) else json.dumps(raw_a or {}),
                                }
                        except Exception:
                            continue

                if stream_buf and inside_hidden_tag is None and on_text_chunk:
                    on_text_chunk(stream_buf)

            full_raw_text = "".join(accumulated)
            full_raw_text, extracted_thought = extract_think_blocks(full_raw_text)
            if extracted_thought and on_thought_chunk and not thought_acc:
                on_thought_chunk(extracted_thought)
            full_thought = ("".join(thought_acc) + ("\n" + extracted_thought if extracted_thought and thought_acc else extracted_thought)).strip()

            native_tool_calls: List[Dict[str, Any]] = []
            for idx in sorted(tc_acc.keys()):
                entry = tc_acc[idx]
                raw_args = entry["args_str"].strip()
                try:
                    args_obj = json.loads(raw_args) if raw_args else {}
                except Exception:
                    args_obj = {"raw": raw_args}
                native_tool_calls.append({
                    "id": entry["id"],
                    "name": entry["name"],
                    "args": args_obj if isinstance(args_obj, dict) else {"value": args_obj},
                })

            tool_calls = native_tool_calls or self.extract_react_tool_calls(full_raw_text)
            clean_text = self.clean_visible_text(full_raw_text)
            in_tok = max(1, len(json.dumps(messages, ensure_ascii=False)) // 4)
            out_tok = max(1, len(full_raw_text) // 4) if full_raw_text else 0
            return {
                "text": clean_text,
                "thought": full_thought,
                "tool_calls": tool_calls,
                "model_used": eff_model,
                "usage": {
                    "prompt_tokens": in_tok,
                    "output_tokens": out_tok,
                    "cached_tokens": 0,
                    "total_tokens": in_tok + out_tok,
                },
                "raw_parts": None
            }

        except Exception as e:
            msg = (
                f"### 🦙 Ollama Local LLM Connection Error\n\n"
                f"Gagal menghubungi Ollama di `{self.endpoint}`.\n"
                f"- Pastikan Ollama sudah berjalan: jalankan `ollama serve` di terminal.\n"
                f"- Pastikan model `{eff_model}` sudah diunduh: jalankan `ollama run {eff_model}`.\n\n"
                f"*Detail Error: {str(e)}*"
            )
            if on_text_chunk:
                on_text_chunk(f"\n> [!WARNING]\n> {msg}\n")
            return {"text": msg, "thought": "", "tool_calls": [], "error": True, "error_code": 503}
