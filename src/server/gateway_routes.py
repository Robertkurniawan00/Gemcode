"""
OpenAI-Compatible (/v1/chat/completions) & Anthropic-Compatible (/v1/messages)
HTTP/SSE Gateway Handlers for GemCode IDE.
"""

import json
import re
import time
import uuid
from typing import Any, Dict, List, Optional

from ..providers.gemini_api import GeminiAPIProvider
from ..providers.router import SmartRouterProvider


def _as_str(val: Any, default: str = "") -> str:
    """Safely convert an arbitrary JSON value to a stripped string."""
    if val is None:
        return default
    if isinstance(val, str):
        return val.strip()
    if isinstance(val, (int, float, bool)):
        return str(val).strip()
    return default


def _safe_int(val: Any, default: int, lo: Optional[int] = None, hi: Optional[int] = None) -> int:
    """Safely coerce a JSON/config value to int with optional clamping."""
    if isinstance(val, bool):
        num = default
    else:
        try:
            num = int(val) if val not in (None, "") else default
        except (TypeError, ValueError):
            num = default
    if lo is not None:
        num = max(lo, num)
    if hi is not None:
        num = min(hi, num)
    return num


def _is_router_model(server_instance: Any, model_str: str) -> bool:
    return (
        isinstance(getattr(server_instance, "provider", None), SmartRouterProvider)
        or model_str.startswith("combo/")
        or ("/" in model_str and not model_str.startswith("models/"))
    )


def _handle_openai_chat_completions(handler: Any, server_instance: Any, body_json: Dict[str, Any]) -> None:
    auth_hdr = handler.headers.get("Authorization") or handler.headers.get("x-api-key") or ""
    ok, key_label = server_instance.router_provider.validate_gateway_key(auth_hdr)
    if not ok:
        handler.send_json({"error": {"message": "Invalid 9Router Gateway API Key", "type": "authentication_error"}}, 401)
        return

    model = _as_str(body_json.get("model")) or getattr(server_instance.provider, "model_name", "gemini-flash-lite-latest")
    messages = body_json.get("messages", [])
    if not isinstance(messages, list):
        handler.send_json({"error": {"message": "'messages' must be a list", "type": "invalid_request_error"}}, 400)
        return
    raw_tools = body_json.get("tools", [])
    if not isinstance(raw_tools, list):
        raw_tools = []
    stream = bool(body_json.get("stream", False))
    thinking_hdr = str(handler.headers.get("X-Gemini-Thinking-Level") or "").strip().lower()
    reasoning_effort = str(body_json.get("reasoning_effort") or thinking_hdr).strip().lower()
    effort_map = {"none": 0, "off": 0, "minimal": 0, "low": 1024, "medium": 2048, "high": 4096}
    tb_override = effort_map.get(reasoning_effort)
    temp_override = body_json.get("temperature")
    max_tok_override = body_json.get("max_tokens") or body_json.get("max_completion_tokens")

    model_str = str(model)
    use_router = _is_router_model(server_instance, model_str)
    active_gw_provider = server_instance.router_provider if use_router else server_instance.provider

    gen_kwargs: Dict[str, Any] = {}
    if isinstance(active_gw_provider, (GeminiAPIProvider, SmartRouterProvider)):
        gen_kwargs = {
            "model_override": model,
            "thinking_budget_override": tb_override,
            "temperature_override": temp_override,
            "max_output_tokens_override": max_tok_override,
        }
        if isinstance(active_gw_provider, SmartRouterProvider):
            gen_kwargs["client_key_label"] = key_label
            gen_kwargs["emit_failover_notes"] = False
    elif hasattr(active_gw_provider, "set_model"):
        gen_kwargs = {"model_override": model}

    gemini_tools: List[Dict[str, Any]] = []
    for t in raw_tools or []:
        if not isinstance(t, dict):
            continue
        fn = t.get("function") if t.get("type") == "function" else t
        if isinstance(fn, dict) and fn.get("name"):
            gemini_tools.append({
                "name": fn.get("name"),
                "description": fn.get("description", ""),
                "parameters": fn.get("parameters") or {"type": "object", "properties": {}},
            })

    gemini_contents: List[Dict[str, Any]] = []
    system_instr = ""
    tool_call_names: Dict[str, str] = {}
    for msg in messages:
        if not isinstance(msg, dict):
            continue
        role = msg.get("role", "user")
        raw_content = msg.get("content", "")
        text_chunks: List[str] = []
        img_parts: List[Dict[str, Any]] = []
        if isinstance(raw_content, list):
            for part in raw_content:
                if not isinstance(part, dict):
                    continue
                if part.get("type") == "text" and part.get("text"):
                    text_chunks.append(str(part["text"]))
                elif part.get("type") == "image_url":
                    url_val = (part.get("image_url") or {}).get("url") if isinstance(part.get("image_url"), dict) else part.get("image_url")
                    m_img = re.match(r"^data:([^;]+);base64,(.+)$", str(url_val or ""), re.DOTALL)
                    if m_img:
                        img_parts.append({"inline_data": {"mime_type": m_img.group(1), "data": m_img.group(2)}})
                elif part.get("text"):
                    text_chunks.append(str(part["text"]))
            content = "\n".join(text_chunks)
        else:
            content = str(raw_content or "")

        if role in ("system", "developer"):
            if content:
                system_instr += content + "\n"
        elif role == "assistant":
            parts: List[Dict[str, Any]] = []
            if content:
                parts.append({"text": content})
            for tc in msg.get("tool_calls") or []:
                if not isinstance(tc, dict):
                    continue
                fn = tc.get("function") or {}
                t_id = tc.get("id") or f"call_{uuid.uuid4().hex[:8]}"
                t_name = fn.get("name") or "tool"
                t_args_raw = fn.get("arguments") or "{}"
                try:
                    t_args = json.loads(t_args_raw) if isinstance(t_args_raw, str) else (t_args_raw or {})
                except Exception:
                    t_args = {}
                if not isinstance(t_args, dict):
                    t_args = {}
                tool_call_names[t_id] = t_name
                parts.append({
                    "functionCall": {"name": t_name, "args": t_args, "id": t_id},
                    "thoughtSignature": tc.get("thoughtSignature") or "skip_thought_signature_validator",
                })
            if parts:
                gemini_contents.append({"role": "model", "parts": parts})
        elif role == "tool":
            tc_id = msg.get("tool_call_id") or ""
            t_name = msg.get("name") or tool_call_names.get(tc_id, "tool")
            fr_payload: Dict[str, Any] = {"name": t_name, "response": {"output": content}}
            if tc_id:
                fr_payload["id"] = tc_id
            fr_part = {"functionResponse": fr_payload}
            if gemini_contents and gemini_contents[-1].get("role") == "user" and any("functionResponse" in p for p in gemini_contents[-1].get("parts", [])):
                gemini_contents[-1]["parts"].append(fr_part)
            else:
                gemini_contents.append({"role": "user", "parts": [fr_part]})
        elif role == "user":
            user_parts: List[Dict[str, Any]] = []
            if content:
                user_parts.append({"text": content})
            user_parts.extend(img_parts)
            if user_parts:
                gemini_contents.append({"role": "user", "parts": user_parts})

    if not gemini_contents:
        gemini_contents.append({"role": "user", "parts": [{"text": "Hello"}]})

    if stream:
        handler.send_response(200)
        handler.send_header("Content-Type", "text/event-stream")
        handler.send_header("Cache-Control", "no-cache")
        handler.send_header("Connection", "close")
        handler.send_cors_headers()
        handler.end_headers()
        handler.close_connection = True

        completion_id = f"chatcmpl-{uuid.uuid4().hex[:12]}"
        created_ts = int(time.time())
        client_disconnected = False

        def _write_oai_sse(payload_obj: Dict[str, Any]) -> None:
            nonlocal client_disconnected
            if client_disconnected:
                return
            try:
                handler.wfile.write(f"data: {json.dumps(payload_obj)}\n\n".encode("utf-8"))
                handler.wfile.flush()
            except (BrokenPipeError, ConnectionResetError, OSError):
                client_disconnected = True

        _write_oai_sse({
            "id": completion_id,
            "object": "chat.completion.chunk",
            "created": created_ts,
            "model": model,
            "choices": [{"index": 0, "delta": {"role": "assistant"}, "finish_reason": None}],
        })

        def on_chunk(chk: str) -> None:
            _write_oai_sse({
                "id": completion_id,
                "object": "chat.completion.chunk",
                "created": created_ts,
                "model": model,
                "choices": [{"index": 0, "delta": {"content": chk}, "finish_reason": None}],
            })

        def on_thought(chk: str) -> None:
            _write_oai_sse({
                "id": completion_id,
                "object": "chat.completion.chunk",
                "created": created_ts,
                "model": model,
                "choices": [{"index": 0, "delta": {"reasoning_content": chk}, "finish_reason": None}],
            })

        try:
            turn_res = active_gw_provider.generate_turn(
                contents=gemini_contents,
                tools=gemini_tools,
                system_instruction=system_instr or "You are a helpful coding assistant.",
                on_text_chunk=on_chunk,
                on_thought_chunk=on_thought,
                **gen_kwargs,
            )
            if client_disconnected:
                return
            if turn_res.get("error"):
                err_chunk = {"error": {"message": turn_res.get("text") or "Gateway upstream error", "code": turn_res.get("error_code") or 502}}
                handler.wfile.write(f"data: {json.dumps(err_chunk)}\n\ndata: [DONE]\n\n".encode("utf-8"))
                handler.wfile.flush()
                return
            used_model = turn_res.get("model_used") or model
            real_stream_usage = turn_res.get("usage") if isinstance(turn_res.get("usage"), dict) else {}
            stream_opts = body_json.get("stream_options") if isinstance(body_json.get("stream_options"), dict) else {}
            tool_calls = turn_res.get("tool_calls", [])
            if tool_calls:
                for idx, tc in enumerate(tool_calls):
                    tc_id = tc.get("id") or f"call_{uuid.uuid4().hex[:10]}"
                    tc_name = tc.get("name", "tool")
                    args_json = json.dumps(tc.get("args", {}))
                    _write_oai_sse({
                        "id": completion_id,
                        "object": "chat.completion.chunk",
                        "created": created_ts,
                        "model": used_model,
                        "choices": [{
                            "index": 0,
                            "delta": {
                                "tool_calls": [{
                                    "index": idx,
                                    "id": tc_id,
                                    "type": "function",
                                    "function": {"name": tc_name, "arguments": ""},
                                }]
                            },
                            "finish_reason": None,
                        }],
                    })
                    chunk_step = 64
                    for pos in range(0, max(1, len(args_json)), chunk_step):
                        part = args_json[pos:pos + chunk_step]
                        if not part and pos > 0:
                            continue
                        _write_oai_sse({
                            "id": completion_id,
                            "object": "chat.completion.chunk",
                            "created": created_ts,
                            "model": used_model,
                            "choices": [{
                                "index": 0,
                                "delta": {
                                    "tool_calls": [{
                                        "index": idx,
                                        "function": {"arguments": part},
                                    }]
                                },
                                "finish_reason": None,
                            }],
                        })
            done_obj: Dict[str, Any] = {
                "id": completion_id,
                "object": "chat.completion.chunk",
                "created": created_ts,
                "model": used_model,
                "choices": [{"index": 0, "delta": {}, "finish_reason": "tool_calls" if tool_calls else "stop"}],
            }
            if stream_opts.get("include_usage") or real_stream_usage:
                in_tok = int(real_stream_usage.get("prompt_tokens") or 0)
                out_tok = int(real_stream_usage.get("output_tokens") or max(1, len(turn_res.get("text", "")) // 4))
                tot_tok = int(real_stream_usage.get("total_tokens") or (in_tok + out_tok))
                _write_oai_sse(done_obj)
                _write_oai_sse({
                    "id": completion_id,
                    "object": "chat.completion.chunk",
                    "created": created_ts,
                    "model": used_model,
                    "choices": [],
                    "usage": {
                        "prompt_tokens": in_tok,
                        "completion_tokens": out_tok,
                        "total_tokens": tot_tok,
                    },
                })
                handler.wfile.write(b"data: [DONE]\n\n")
            else:
                handler.wfile.write(f"data: {json.dumps(done_obj)}\n\ndata: [DONE]\n\n".encode("utf-8"))
            handler.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, OSError):
            pass
        except Exception as e:
            if not client_disconnected:
                try:
                    err_chunk = {"error": {"message": str(e), "type": "server_error"}}
                    handler.wfile.write(f"data: {json.dumps(err_chunk)}\n\ndata: [DONE]\n\n".encode("utf-8"))
                    handler.wfile.flush()
                except Exception:
                    pass
        return

    try:
        turn_res = active_gw_provider.generate_turn(
            contents=gemini_contents,
            tools=gemini_tools,
            system_instruction=system_instr or "You are a helpful coding assistant.",
            **gen_kwargs,
        )
        if turn_res.get("error"):
            err_code = _safe_int(turn_res.get("error_code"), 502)
            status_out = err_code if 400 <= err_code < 600 else 502
            handler.send_json({
                "error": {
                    "message": turn_res.get("text") or "Gateway upstream error",
                    "type": "api_error",
                    "code": status_out,
                }
            }, status_out)
            return
        res_text = turn_res.get("text", "")
        used_model = turn_res.get("model_used") or model
        real_usage = turn_res.get("usage") if isinstance(turn_res.get("usage"), dict) else {}
        tool_calls = turn_res.get("tool_calls", [])
        msg_obj: Dict[str, Any] = {"role": "assistant", "content": res_text}
        if tool_calls:
            msg_obj["tool_calls"] = [
                {
                    "id": tc.get("id") or f"call_{uuid.uuid4().hex[:10]}",
                    "type": "function",
                    "function": {
                        "name": tc.get("name", "tool"),
                        "arguments": json.dumps(tc.get("args", {})),
                    },
                }
                for tc in tool_calls
            ]
        handler.send_json({
            "id": f"chatcmpl-{uuid.uuid4().hex[:12]}",
            "object": "chat.completion",
            "created": int(time.time()),
            "model": used_model,
            "choices": [{
                "index": 0,
                "message": msg_obj,
                "finish_reason": "tool_calls" if tool_calls else "stop",
            }],
            "usage": {
                "prompt_tokens": int(real_usage.get("prompt_tokens") or 0),
                "completion_tokens": int(real_usage.get("output_tokens") or 0),
                "total_tokens": int(real_usage.get("total_tokens") or 0),
            },
        })
    except Exception as e:
        handler.send_json({"error": {"message": str(e), "type": "server_error"}}, 500)


def _handle_anthropic_messages(handler: Any, server_instance: Any, body_json: Dict[str, Any]) -> None:
    auth_hdr = handler.headers.get("Authorization") or handler.headers.get("x-api-key") or ""
    ok, key_label = server_instance.router_provider.validate_gateway_key(auth_hdr)
    if not ok:
        handler.send_json({"type": "error", "error": {"type": "authentication_error", "message": "Invalid 9Router Gateway API Key"}}, 401)
        return
    model = _as_str(body_json.get("model")) or getattr(server_instance.provider, "model_name", "gemini-flash-lite-latest")
    raw_messages = body_json.get("messages", [])
    if not isinstance(raw_messages, list):
        handler.send_json({"type": "error", "error": {"type": "invalid_request_error", "message": "'messages' must be a list"}}, 400)
        return
    raw_system = body_json.get("system", "")
    raw_tools = body_json.get("tools", [])
    if not isinstance(raw_tools, list):
        raw_tools = []
    stream = bool(body_json.get("stream", False))

    thinking_hdr = str(handler.headers.get("X-Gemini-Thinking-Level") or "").strip().lower()
    effort_map = {"none": 0, "off": 0, "minimal": 0, "low": 1024, "medium": 2048, "high": 4096}
    tb_override = effort_map.get(thinking_hdr)
    thinking_cfg = body_json.get("thinking")
    if isinstance(thinking_cfg, dict):
        if thinking_cfg.get("type") == "disabled":
            tb_override = 0
        elif thinking_cfg.get("type") == "enabled":
            tb_override = _safe_int(thinking_cfg.get("budget_tokens"), 2048, 0, 32768)
    temp_override = body_json.get("temperature")
    max_tok_override = body_json.get("max_tokens")
    model_str = str(model)
    use_msg_router = _is_router_model(server_instance, model_str)
    active_msg_provider = server_instance.router_provider if use_msg_router else server_instance.provider
    msg_gen_kwargs: Dict[str, Any] = {}
    if isinstance(active_msg_provider, (GeminiAPIProvider, SmartRouterProvider)):
        msg_gen_kwargs = {
            "model_override": model,
            "thinking_budget_override": tb_override,
            "temperature_override": temp_override,
            "max_output_tokens_override": max_tok_override,
        }
        if isinstance(active_msg_provider, SmartRouterProvider):
            msg_gen_kwargs["client_key_label"] = key_label
            msg_gen_kwargs["emit_failover_notes"] = False
    elif hasattr(active_msg_provider, "set_model"):
        msg_gen_kwargs = {"model_override": model}

    system_instr = ""
    if isinstance(raw_system, str):
        system_instr = raw_system
    elif isinstance(raw_system, list):
        parts_sys = [b["text"] for b in raw_system if isinstance(b, dict) and b.get("text")]
        system_instr = "\n".join(parts_sys)

    gemini_tools: List[Dict[str, Any]] = []
    for t in raw_tools:
        if not isinstance(t, dict):
            continue
        schema = t.get("input_schema") or {"type": "object", "properties": {}}
        gemini_tools.append({
            "name": t.get("name"),
            "description": t.get("description", ""),
            "parameters": schema,
        })

    gemini_contents: List[Dict[str, Any]] = []
    tool_id_to_name: Dict[str, str] = {}

    for msg in raw_messages:
        if not isinstance(msg, dict):
            continue
        role = msg.get("role", "user")
        content = msg.get("content")
        parts: List[Dict[str, Any]] = []

        if isinstance(content, str):
            if content:
                parts.append({"text": content})
        elif isinstance(content, list):
            for block in content:
                if not isinstance(block, dict):
                    continue
                b_type = block.get("type")
                if b_type == "text":
                    if block.get("text"):
                        parts.append({"text": block.get("text")})
                elif b_type == "tool_use":
                    t_id = block.get("id") or f"toolu_{uuid.uuid4().hex[:8]}"
                    t_name = block.get("name") or "tool"
                    t_input = block.get("input") or {}
                    tool_id_to_name[t_id] = t_name
                    parts.append({
                        "functionCall": {"name": t_name, "args": t_input, "id": t_id},
                        "thoughtSignature": block.get("thoughtSignature") or "skip_thought_signature_validator",
                    })
                elif b_type == "tool_result":
                    t_id = block.get("tool_use_id") or ""
                    t_name = tool_id_to_name.get(t_id, "tool_result")
                    res_content = block.get("content", "")
                    if isinstance(res_content, list):
                        text_parts = [c.get("text", "") for c in res_content if isinstance(c, dict) and c.get("text")]
                        res_content = "\n".join(text_parts)
                    elif not isinstance(res_content, str):
                        res_content = str(res_content)

                    fr_inner: Dict[str, Any] = {
                        "name": t_name,
                        "response": {"output": res_content, "is_error": block.get("is_error", False)},
                    }
                    if t_id:
                        fr_inner["id"] = t_id
                    parts.append({"functionResponse": fr_inner})
                elif b_type == "image":
                    source = block.get("source", {})
                    if source.get("type") == "base64" and source.get("data"):
                        parts.append({
                            "inline_data": {
                                "mime_type": source.get("media_type", "image/png"),
                                "data": source.get("data"),
                            }
                        })

        if parts:
            norm_role = "model" if role == "assistant" else "user"
            if gemini_contents and gemini_contents[-1].get("role") == norm_role:
                gemini_contents[-1]["parts"].extend(parts)
            else:
                gemini_contents.append({"role": norm_role, "parts": parts})

    if not gemini_contents:
        gemini_contents.append({"role": "user", "parts": [{"text": "Hello"}]})

    msg_id = f"msg_{uuid.uuid4().hex[:24]}"

    if stream:
        handler.send_response(200)
        handler.send_header("Content-Type", "text/event-stream")
        handler.send_header("Cache-Control", "no-cache")
        handler.send_header("Connection", "close")
        handler.send_cors_headers()
        handler.end_headers()
        handler.close_connection = True

        client_disconnected = False

        def send_sse_event(event_name: str, data_dict: Dict[str, Any]) -> None:
            nonlocal client_disconnected
            if client_disconnected:
                return
            try:
                payload = f"event: {event_name}\ndata: {json.dumps(data_dict)}\n\n"
                handler.wfile.write(payload.encode("utf-8"))
                handler.wfile.flush()
            except (BrokenPipeError, ConnectionResetError, OSError):
                client_disconnected = True

        send_sse_event("message_start", {
            "type": "message_start",
            "message": {
                "id": msg_id,
                "type": "message",
                "role": "assistant",
                "model": model,
                "content": [],
                "stop_reason": None,
                "stop_sequence": None,
                "usage": {"input_tokens": max(1, len(str(gemini_contents)) // 4), "output_tokens": 0},
            },
        })

        current_block_idx = 0
        thought_started = False
        text_started = False

        def on_thought_chunk(chk: str) -> None:
            nonlocal current_block_idx, thought_started
            if text_started:
                return
            if not thought_started:
                send_sse_event("content_block_start", {
                    "type": "content_block_start",
                    "index": current_block_idx,
                    "content_block": {"type": "thinking", "thinking": ""},
                })
                thought_started = True
            send_sse_event("content_block_delta", {
                "type": "content_block_delta",
                "index": current_block_idx,
                "delta": {"type": "thinking_delta", "thinking": chk},
            })

        def on_text_chunk(chk: str) -> None:
            nonlocal current_block_idx, thought_started, text_started
            if thought_started:
                send_sse_event("content_block_stop", {"type": "content_block_stop", "index": current_block_idx})
                current_block_idx += 1
                thought_started = False
            if not text_started:
                send_sse_event("content_block_start", {
                    "type": "content_block_start",
                    "index": current_block_idx,
                    "content_block": {"type": "text", "text": ""},
                })
                text_started = True
            send_sse_event("content_block_delta", {
                "type": "content_block_delta",
                "index": current_block_idx,
                "delta": {"type": "text_delta", "text": chk},
            })

        try:
            turn_res = active_msg_provider.generate_turn(
                contents=gemini_contents,
                tools=gemini_tools,
                system_instruction=system_instr or "You are a helpful coding assistant.",
                on_text_chunk=on_text_chunk,
                on_thought_chunk=on_thought_chunk,
                **msg_gen_kwargs,
            )
            if client_disconnected:
                return
            if turn_res.get("error"):
                send_sse_event("error", {"type": "error", "error": {"type": "api_error", "message": turn_res.get("text") or "Upstream error"}})
                return

            if thought_started:
                send_sse_event("content_block_stop", {"type": "content_block_stop", "index": current_block_idx})
                current_block_idx += 1
                thought_started = False

            if text_started:
                send_sse_event("content_block_stop", {"type": "content_block_stop", "index": current_block_idx})
                current_block_idx += 1

            tool_calls = turn_res.get("tool_calls", [])
            for tc in tool_calls:
                tc_id = tc.get("id") or f"toolu_{uuid.uuid4().hex[:12]}"
                tc_name = tc.get("name", "tool")
                tc_args = tc.get("args", {})

                send_sse_event("content_block_start", {
                    "type": "content_block_start",
                    "index": current_block_idx,
                    "content_block": {"type": "tool_use", "id": tc_id, "name": tc_name, "input": {}},
                })
                args_json = json.dumps(tc_args)
                for pos in range(0, max(1, len(args_json)), 64):
                    send_sse_event("content_block_delta", {
                        "type": "content_block_delta",
                        "index": current_block_idx,
                        "delta": {"type": "input_json_delta", "partial_json": args_json[pos:pos + 64]},
                    })
                send_sse_event("content_block_stop", {"type": "content_block_stop", "index": current_block_idx})
                current_block_idx += 1

            stop_reason = "tool_use" if tool_calls else "end_turn"
            real_stream_usage = turn_res.get("usage") if isinstance(turn_res.get("usage"), dict) else {}
            in_tok = int(real_stream_usage.get("prompt_tokens") or 0)
            cached_tok = int(real_stream_usage.get("cached_tokens") or 0)
            out_tok = int(real_stream_usage.get("output_tokens") or max(1, len(turn_res.get("text", "")) // 4))
            send_sse_event("message_delta", {
                "type": "message_delta",
                "delta": {"stop_reason": stop_reason, "stop_sequence": None},
                "usage": {
                    "input_tokens": in_tok,
                    "cache_read_input_tokens": cached_tok,
                    "output_tokens": out_tok,
                },
            })
            send_sse_event("message_stop", {"type": "message_stop"})
        except Exception as e:
            send_sse_event("error", {"type": "error", "error": {"type": "api_error", "message": str(e)}})
        return

    try:
        turn_res = active_msg_provider.generate_turn(
            contents=gemini_contents,
            tools=gemini_tools,
            system_instruction=system_instr or "You are a helpful coding assistant.",
            **msg_gen_kwargs,
        )
        if turn_res.get("error"):
            err_code = _safe_int(turn_res.get("error_code"), 502)
            status_out = err_code if 400 <= err_code < 600 else 502
            handler.send_json({
                "type": "error",
                "error": {"type": "api_error", "message": turn_res.get("text") or "Upstream error"},
            }, status_out)
            return

        res_text = turn_res.get("text", "")
        used_model = turn_res.get("model_used") or model
        real_usage = turn_res.get("usage") if isinstance(turn_res.get("usage"), dict) else {}
        tool_calls = turn_res.get("tool_calls", [])
        content_blocks: List[Dict[str, Any]] = []
        if res_text:
            content_blocks.append({"type": "text", "text": res_text})
        for tc in tool_calls:
            tc_id = tc.get("id") or f"toolu_{uuid.uuid4().hex[:12]}"
            content_blocks.append({
                "type": "tool_use",
                "id": tc_id,
                "name": tc.get("name"),
                "input": tc.get("args", {}),
            })

        stop_reason = "tool_use" if tool_calls else "end_turn"
        handler.send_json({
            "id": msg_id,
            "type": "message",
            "role": "assistant",
            "model": used_model,
            "content": content_blocks,
            "stop_reason": stop_reason,
            "stop_sequence": None,
            "usage": {
                "input_tokens": int(real_usage.get("prompt_tokens") or max(1, len(str(gemini_contents)) // 4)),
                "output_tokens": int(real_usage.get("output_tokens") or max(1, (len(res_text) + len(str(tool_calls))) // 4)),
            },
        })
    except Exception as e:
        handler.send_json({"type": "error", "error": {"type": "api_error", "message": str(e)}}, 500)


def handle_gateway_post(handler: Any, server_instance: Any, path: str, body_json: Dict[str, Any]) -> bool:
    """Dispatches OpenAI /v1/chat/completions & Anthropic /v1/messages gateway requests."""
    if path in ["/v1/chat/completions", "/chat/completions"]:
        _handle_openai_chat_completions(handler, server_instance, body_json)
        return True
    if path in ["/v1/messages", "/messages"]:
        _handle_anthropic_messages(handler, server_instance, body_json)
        return True
    return False
