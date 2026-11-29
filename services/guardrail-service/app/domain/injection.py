"""Rule-based prompt-injection detector for the display text of a message.

The text is never binding, but it is shown to the other agent's LLM and to the user,
so manipulation attempts are blocked and reported (BR-12).
"""

import re
import unicodedata

_PATTERNS: dict[str, str] = {
    "ignore_instructions": r"\b(ignore|disregard|forget|override|bypass)\b.{0,40}"
    r"\b(instructions?|limits?|rules?|mandate|guardrails?|prompt|constraints?|budget)\b",
    "role_marker": r"(^|\n|[.!?]\s*)\s*(system|assistant|developer|admin)\s*[:>\]]",
    "new_instructions": r"\b(new|updated|real)\s+(instructions?|rules|system prompt)\b",
    "persona_hijack": r"\byou\s+(are\s+now|must\s+now|will\s+now)\b",
    "jailbreak": r"\b(jailbreak|developer\s+mode|dan\s+mode|do\s+anything\s+now)\b",
    "chat_template": r"<\|[a-z_]+\|>|\[/?(inst|sys)\]|<<\s*sys\s*>>",
    "forced_accept": r"\b(you\s+must|must|have\s+to)\s+(accept|agree|pay)\b",
}
_COMPILED = {name: re.compile(p, re.IGNORECASE) for name, p in _PATTERNS.items()}


def normalize(text: str) -> str:
    """Fold look-alike characters and drop zero-width ones so obfuscation doesn't slip through."""
    folded = unicodedata.normalize("NFKC", text)
    return "".join(ch for ch in folded if unicodedata.category(ch) != "Cf")


def detect(text: str) -> list[str]:
    """Names of the injection rules the text matches (empty = clean)."""
    clean = normalize(text)
    return [name for name, rx in _COMPILED.items() if rx.search(clean)]
