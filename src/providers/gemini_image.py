"""
Gemini Image Generation & Editing Service.
Uses the Interactions API (`gemini-nano-banana-2.1` by default, plus `gemini-3-pro-image`
and `gemini-3.1-flash-image`) via the official `google-genai` SDK when installed,
with a standard-library `urllib.request` REST fallback to `/v1beta/interactions`.
"""

import base64
import json
import mimetypes
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


SUPPORTED_IMAGE_MODELS = {
    "gemini-nano-banana-2.1",
    "gemini-3-pro-image",
    "gemini-3.1-flash-image",
}

SUPPORTED_ASPECT_RATIOS = {
    "1:1", "2:3", "3:2", "3:4", "4:3", "4:5", "5:4", "9:16", "16:9", "21:9"
}

SUPPORTED_IMAGE_SIZES = {"1K", "2K", "4K"}

INTERACTIONS_REST_URL = "https://generativelanguage.googleapis.com/v1beta/interactions"
API_REVISION = "2026-05-20"


from .base import split_api_keys


def _split_api_keys(api_key: str) -> List[str]:
    return split_api_keys(api_key)


def _normalize_image_model(model: Optional[str]) -> str:
    clean = (model or "gemini-nano-banana-2.1").strip()
    if clean == "gemini-3.1-flash-lite-image":
        return "gemini-3.1-flash-image"
    if clean in SUPPORTED_IMAGE_MODELS:
        return clean
    return "gemini-nano-banana-2.1"


def _normalize_output_mime(mime_type: Optional[str], output_path: Optional[str]) -> str:
    if mime_type in ("image/png", "image/jpeg", "image/webp"):
        return mime_type
    if output_path:
        ext = Path(output_path).suffix.lower()
        if ext in (".jpg", ".jpeg"):
            return "image/jpeg"
        if ext == ".webp":
            return "image/webp"
    return "image/png"


def _build_interaction_input(
    prompt: str,
    reference_image_bytes: Optional[bytes] = None,
    reference_mime_type: Optional[str] = None,
) -> Any:
    if reference_image_bytes:
        encoded_ref = base64.b64encode(reference_image_bytes).decode("ascii")
        return [
            {"type": "text", "text": prompt},
            {
                "type": "image",
                "data": encoded_ref,
                "mime_type": reference_mime_type or "image/png",
            },
        ]
    return [{"type": "text", "text": prompt}]


def _extract_from_rest_response(data: Dict[str, Any]) -> Tuple[Optional[str], Optional[str], str, Optional[str]]:
    """Extracts (base64_image_data, mime_type, text, interaction_id) from an Interactions API JSON dict."""
    interaction_id = data.get("id") or data.get("interaction_id")
    image_b64: Optional[str] = None
    image_mime: Optional[str] = None
    texts: List[str] = []

    for blk in data.get("outputs", []) or []:
        if not isinstance(blk, dict):
            continue
        btype = blk.get("type")
        if btype == "image" and blk.get("data"):
            image_b64 = blk["data"]
            image_mime = blk.get("mime_type") or image_mime
        elif btype == "text" and blk.get("text"):
            texts.append(blk["text"])

    for step in data.get("steps", []) or []:
        if step.get("type") != "model_output":
            continue
        for block in step.get("content", []) or []:
            btype = block.get("type")
            if btype == "image" and block.get("data"):
                image_b64 = block["data"]
                image_mime = block.get("mime_type") or image_mime
            elif btype == "text" and block.get("text"):
                texts.append(block["text"])

    if isinstance(image_b64, (bytes, bytearray)):
        image_b64 = base64.b64encode(bytes(image_b64)).decode("ascii")

    return image_b64, image_mime, "\n".join(texts).strip(), interaction_id


def _call_via_sdk(
    api_key: str,
    model: str,
    input_payload: Any,
    response_format: Dict[str, Any],
    previous_interaction_id: Optional[str],
) -> Dict[str, Any]:
    from google import genai  # type: ignore

    client = genai.Client(api_key=api_key)
    kwargs: Dict[str, Any] = {
        "model": model,
        "input": input_payload,
        "response_format": response_format,
    }
    if previous_interaction_id:
        kwargs["previous_interaction_id"] = previous_interaction_id

    interaction = client.interactions.create(**kwargs)

    out_img = getattr(interaction, "output_image", None)
    image_b64 = getattr(out_img, "data", None) if out_img else None
    image_mime = getattr(out_img, "mime_type", None) if out_img else None
    out_text = (getattr(interaction, "output_text", None) or "").strip()

    if not image_b64 and getattr(interaction, "outputs", None):
        for out_item in getattr(interaction, "outputs", []) or []:
            o_type = str(getattr(out_item, "type", "") or "").lower()
            if o_type == "image" and getattr(out_item, "data", None):
                image_b64 = out_item.data
                image_mime = getattr(out_item, "mime_type", None) or image_mime
            elif o_type == "text" and getattr(out_item, "text", None) and not out_text:
                out_text = out_item.text

    if not image_b64 and getattr(interaction, "steps", None):
        for step in interaction.steps:
            if getattr(step, "type", None) == "model_output":
                for block in getattr(step, "content", []) or []:
                    if getattr(block, "type", None) == "image" and getattr(block, "data", None):
                        image_b64 = block.data
                        image_mime = getattr(block, "mime_type", None) or image_mime
                    elif getattr(block, "type", None) == "text" and getattr(block, "text", None) and not out_text:
                        out_text = block.text

    if isinstance(image_b64, (bytes, bytearray)):
        image_b64 = base64.b64encode(bytes(image_b64)).decode("ascii")

    return {
        "interaction_id": getattr(interaction, "id", None),
        "image_b64": image_b64,
        "mime_type": image_mime or response_format.get("mime_type", "image/png"),
        "text": out_text,
    }


def _call_via_rest(
    api_key: str,
    model: str,
    input_payload: Any,
    response_format: Dict[str, Any],
    previous_interaction_id: Optional[str],
    timeout_seconds: int = 90,
    base_url: Optional[str] = None,
) -> Dict[str, Any]:
    body: Dict[str, Any] = {
        "model": model,
        "input": input_payload,
        "response_format": response_format,
    }
    if previous_interaction_id:
        body["previous_interaction_id"] = previous_interaction_id

    eff_url = f"{base_url.rstrip('/')}/v1beta/interactions" if base_url else INTERACTIONS_REST_URL
    req = urllib.request.Request(
        eff_url,
        data=json.dumps(body).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "x-goog-api-key": api_key,
            "Api-Revision": API_REVISION,
        },
        method="POST",
    )

    try:
        with urllib.request.urlopen(req, timeout=timeout_seconds) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            data = json.loads(raw)
    except urllib.error.HTTPError as http_err:
        err_body = ""
        try:
            err_body = http_err.read().decode("utf-8", errors="replace")
        except Exception:
            err_body = str(http_err)
        err_msg = err_body
        try:
            err_json = json.loads(err_body)
            err_msg = err_json.get("error", {}).get("message", err_body)
        except Exception:
            pass
        raise RuntimeError(f"HTTP {http_err.code}: {err_msg}") from http_err

    image_b64, image_mime, text_out, interaction_id = _extract_from_rest_response(data)
    return {
        "interaction_id": interaction_id,
        "image_b64": image_b64,
        "mime_type": image_mime or response_format.get("mime_type", "image/png"),
        "text": text_out,
    }


def generate_gemini_image(
    api_key: str,
    prompt: str,
    model: str = "gemini-nano-banana-2.1",
    aspect_ratio: str = "1:1",
    image_size: str = "1K",
    mime_type: Optional[str] = None,
    output_path: Optional[str] = None,
    previous_interaction_id: Optional[str] = None,
    reference_image_path: Optional[Path] = None,
    base_url: Optional[str] = None,
    timeout_seconds: int = 90,
) -> Dict[str, Any]:
    """
    Generates or iteratively edits an image via Gemini Nano Banana (`v1beta/interactions`).
    Automatically rotates through comma/newline-separated API keys on HTTP 429.
    """
    keys = _split_api_keys(api_key)
    if not keys:
        return {
            "success": False,
            "error": "Gemini API Key is missing. Configure your key in Settings or GEMINI_API_KEY.",
        }

    clean_prompt = (prompt or "").strip()
    if not clean_prompt:
        return {"success": False, "error": "Image prompt cannot be empty."}

    chosen_model = _normalize_image_model(model)
    chosen_ratio = aspect_ratio if aspect_ratio in SUPPORTED_ASPECT_RATIOS else "1:1"
    chosen_size = image_size.upper() if isinstance(image_size, str) and image_size.upper() in SUPPORTED_IMAGE_SIZES else "1K"
    chosen_mime = _normalize_output_mime(mime_type, output_path)

    ref_bytes: Optional[bytes] = None
    ref_mime: Optional[str] = None
    if reference_image_path is not None:
        if not reference_image_path.exists() or not reference_image_path.is_file():
            return {"success": False, "error": f"Reference image not found: {reference_image_path}"}
        ref_bytes = reference_image_path.read_bytes()
        guessed_mime, _ = mimetypes.guess_type(str(reference_image_path))
        ref_mime = guessed_mime or "image/png"

    input_payload = _build_interaction_input(clean_prompt, ref_bytes, ref_mime)
    response_format = {
        "type": "image",
        "mime_type": chosen_mime,
        "aspect_ratio": chosen_ratio,
        "image_size": chosen_size,
    }

    last_error = ""
    for idx, key in enumerate(keys):
        try:
            try:
                if base_url and base_url.rstrip("/") != "https://generativelanguage.googleapis.com":
                    raise ImportError("Custom base_url uses REST interactions transport")
                result = _call_via_sdk(key, chosen_model, input_payload, response_format, previous_interaction_id)
                if not result.get("image_b64"):
                    raise ValueError("SDK returned empty image payload")
            except (ImportError, AttributeError, TypeError, ValueError):
                result = _call_via_rest(
                    key,
                    chosen_model,
                    input_payload,
                    response_format,
                    previous_interaction_id,
                    timeout_seconds=max(15, int(timeout_seconds or 90)),
                    base_url=base_url,
                )

            image_b64 = result.get("image_b64")
            if isinstance(image_b64, (bytes, bytearray)):
                image_b64 = base64.b64encode(bytes(image_b64)).decode("ascii")
            if not image_b64:
                return {
                    "success": False,
                    "error": "Gemini API returned no image output.",
                    "text": result.get("text", ""),
                    "interaction_id": result.get("interaction_id"),
                }

            return {
                "success": True,
                "model": chosen_model,
                "aspect_ratio": chosen_ratio,
                "image_size": chosen_size,
                "mime_type": result.get("mime_type") or chosen_mime,
                "image_b64": image_b64,
                "image_bytes": base64.b64decode(image_b64),
                "text": result.get("text", ""),
                "interaction_id": result.get("interaction_id"),
                "key_index": idx,
            }
        except Exception as exc:
            last_error = str(exc)
            is_rate_limit = "429" in last_error or "RESOURCE_EXHAUSTED" in last_error.upper()
            if is_rate_limit and idx < len(keys) - 1:
                continue
            break

    return {"success": False, "error": f"Gemini image generation failed: {last_error}"}
