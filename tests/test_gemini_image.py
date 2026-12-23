import base64
import json
import sys
import tempfile
import unittest
import urllib.error
from io import BytesIO
from pathlib import Path
from unittest.mock import MagicMock, patch

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.providers.gemini_image import (  # noqa: E402
    _extract_from_rest_response,
    generate_gemini_image,
)
from src.agent.tools import TOOL_DECLARATIONS, generate_image_asset  # noqa: E402


SAMPLE_PNG_BYTES = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="
)
SAMPLE_PNG_B64 = base64.b64encode(SAMPLE_PNG_BYTES).decode("ascii")


class TestGeminiImageFeature(unittest.TestCase):
    def test_tool_declaration_registered(self):
        names = [t["name"] for t in TOOL_DECLARATIONS]
        self.assertIn("generate_image", names)
        decl = next(t for t in TOOL_DECLARATIONS if t["name"] == "generate_image")
        self.assertEqual(decl["parameters"]["required"], ["prompt", "output_path"])

    def test_extract_from_rest_response(self):
        payload = {
            "id": "int_abc123",
            "steps": [
                {
                    "type": "model_output",
                    "content": [
                        {"type": "text", "text": "Here is your icon."},
                        {"type": "image", "data": SAMPLE_PNG_B64, "mime_type": "image/png"},
                    ],
                }
            ],
        }
        img_b64, mime, text, iid = _extract_from_rest_response(payload)
        self.assertEqual(img_b64, SAMPLE_PNG_B64)
        self.assertEqual(mime, "image/png")
        self.assertEqual(text, "Here is your icon.")
        self.assertEqual(iid, "int_abc123")

    def test_missing_api_key_returns_error(self):
        res = generate_gemini_image(api_key="", prompt="A minimalist app icon")
        self.assertFalse(res["success"])
        self.assertIn("API Key is missing", res["error"])

    def test_rest_fallback_and_key_rotation_on_429(self):
        calls = []

        def fake_urlopen(req, timeout=90):
            key = req.get_header("X-goog-api-key")
            calls.append((req.full_url, key, json.loads(req.data.decode("utf-8"))))
            if key == "key_one":
                raise urllib.error.HTTPError(
                    req.full_url,
                    429,
                    "Too Many Requests",
                    hdrs=None,
                    fp=BytesIO(b'{"error":{"message":"Quota exceeded (429)"}}'),
                )
            resp = MagicMock()
            resp.read.return_value = json.dumps(
                {
                    "id": "int_ok_999",
                    "steps": [
                        {
                            "type": "model_output",
                            "content": [
                                {"type": "image", "data": SAMPLE_PNG_B64, "mime_type": "image/png"}
                            ],
                        }
                    ],
                }
            ).encode("utf-8")
            resp.__enter__ = lambda s: s
            resp.__exit__ = lambda s, *a: False
            return resp

        with patch.dict(sys.modules, {"google": None, "google.genai": None}):
            with patch("urllib.request.urlopen", side_effect=fake_urlopen):
                res = generate_gemini_image(
                    api_key="key_one, key_two",
                    prompt="Modern dark mode dashboard mockup",
                    model="gemini-nano-banana-2.1",
                    aspect_ratio="16:9",
                    image_size="2K",
                    previous_interaction_id="int_prev_1",
                )

        self.assertTrue(res["success"])
        self.assertEqual(len(calls), 2)
        self.assertEqual(calls[0][1], "key_one")
        self.assertEqual(calls[1][1], "key_two")
        body = calls[1][2]
        self.assertEqual(body["model"], "gemini-nano-banana-2.1")
        self.assertEqual(body["previous_interaction_id"], "int_prev_1")
        self.assertEqual(
            body["response_format"],
            {
                "type": "image",
                "mime_type": "image/png",
                "aspect_ratio": "16:9",
                "image_size": "2K",
            },
        )
        self.assertEqual(res["image_bytes"], SAMPLE_PNG_BYTES)
        self.assertEqual(res["interaction_id"], "int_ok_999")

    def test_generate_image_asset_enforces_workspace_boundary_and_saves_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            # Path traversal outside workspace must be blocked
            blocked = generate_image_asset(
                prompt="Logo",
                output_path="../escape.png",
                api_key="test_key",
                workspace_root=tmp,
            )
            self.assertFalse(blocked["success"])
            self.assertIn("Security Violation", blocked["error"])

            # Valid workspace path saves image bytes cleanly
            fake_gen = {
                "success": True,
                "model": "gemini-nano-banana-2.1",
                "aspect_ratio": "1:1",
                "image_size": "1K",
                "mime_type": "image/png",
                "image_b64": SAMPLE_PNG_B64,
                "image_bytes": SAMPLE_PNG_BYTES,
                "text": "",
                "interaction_id": "int_saved_1",
            }
            with patch("src.providers.gemini_image.generate_gemini_image", return_value=fake_gen):
                ok = generate_image_asset(
                    prompt="Minimalist geometric app icon",
                    output_path="assets/icon.png",
                    api_key="test_key",
                    workspace_root=tmp,
                )

            self.assertTrue(ok["success"])
            self.assertEqual(ok["relative_path"], "assets/icon.png")
            saved_file = Path(tmp) / "assets" / "icon.png"
            self.assertTrue(saved_file.exists())
            self.assertEqual(saved_file.read_bytes(), SAMPLE_PNG_BYTES)


if __name__ == "__main__":
    unittest.main()
