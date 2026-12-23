"""
Base interface for LLM Providers.
Enables pluggable backend models (Google Gemini API, Web Bridge, etc.)
"""

from abc import ABC, abstractmethod
import re
from typing import Dict, Any, List, Optional, Callable, Tuple


_SECRET_PATTERNS = (
    re.compile(r"(AIza[0-9A-Za-z_\-]{16,})"),
    re.compile(r"\b(sk-(?:or-|ant-|proj-)?[0-9A-Za-z_\-]{16,})\b"),
    re.compile(r"(Bearer\s+[0-9A-Za-z_\-\.=]{16,})", re.IGNORECASE),
)


def mask_secrets(text: str) -> str:
    """Redacts API keys and bearer tokens before logging or emitting telemetry events."""
    raw = str(text or "")
    if not raw:
        return raw
    masked = raw
    for pat in _SECRET_PATTERNS:
        masked = pat.sub(lambda m: (m.group(1)[:6] + "..." + m.group(1)[-4:]) if len(m.group(1)) > 12 else "***", masked)
    return masked


def split_api_keys(raw_key: str) -> List[str]:
    """Splits single or multi-key strings (comma/newline/semicolon separated) cleanly."""
    if not raw_key:
        return []
    return [k.strip() for k in re.split(r"[\r\n,;]+", str(raw_key)) if k.strip()]


def extract_think_blocks(raw_text: str) -> Tuple[str, str]:
    """Extracts `<think>...</think>` reasoning blocks, returning `(cleaned_text, thought_text)`."""
    text = str(raw_text or "")
    thoughts = [m.strip() for m in re.findall(r"<think>([\s\S]*?)</think>", text) if m and m.strip()]
    cleaned = re.sub(r"<think>[\s\S]*?</think>", "", text).strip()
    return cleaned, "\n\n".join(thoughts)


class BaseLLMProvider(ABC):
    @abstractmethod
    def generate_turn(
        self,
        contents: List[Dict[str, Any]],
        tools: List[Dict[str, Any]],
        system_instruction: str,
        on_text_chunk: Optional[Callable[[str], None]] = None,
        on_thought_chunk: Optional[Callable[[str], None]] = None,
    ) -> Dict[str, Any]:
        """
        Executes a model turn with streaming.
        Returns:
            {
                "text": str,
                "thought": str,
                "tool_calls": [{"name": str, "args": dict}]
            }
        """
        pass
