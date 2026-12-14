"""Second-stage PII scrub for Vietnamese CV text, run after scripts/professional_cv.professional_text.

`professional_text` removes labelled fields ("Giới tính: Nữ"). Free-text sentences such as
"Ứng viên nữ, 24 tuổi, chưa lập gia đình." pass through it; this module drops whole sentences that state age,
gender, marital/family status, hometown, ethnicity or religion. It never edits professional_text itself.
"""

import re

from scripts.vn_jobs_prepare import DEMOGRAPHIC_PATTERNS

PERSONAL_SENTENCE = re.compile(
    r"\b\d{2}\s*tuổi\b|\btuổi\s*:?\s*\d{2}\b|\bsinh năm\s*(?:19|20)\d{2}\b"
    r"|\b(?:ứng viên|tôi là|là|giới tính)\s+(?:nam|nữ)\b(?!\s*(?:định|từ liêm|bộ|hộ sinh))"
    r"|\b(?:nam|nữ)\s+giới\b"
    r"|lập gia đình|kết hôn|độc thân|ly hôn|ly thân|mang thai|có thai|nghỉ thai sản"
    r"|\b(?:có|một|hai|ba|\d)\s+(?:con|cháu)\b(?!\s*(?:người|số|dấu))|con nhỏ"
    r"|quê quán|nguyên quán|dân tộc|tôn giáo|chiều cao|cân nặng|ngoại hình",
    re.I,
)
SENTENCE_BREAK = re.compile(r"(?<=[.!?])\s+")  # "node.js", "TP.HCM" are not sentence ends


def is_personal(sentence: str) -> bool:
    lowered = sentence.lower()
    return bool(PERSONAL_SENTENCE.search(lowered)) or any(p.search(lowered) for p in DEMOGRAPHIC_PATTERNS.values())


def scrub_personal_sentences(text: str) -> str:
    """Drop sentences that carry personal attributes; keep everything else, including line structure."""
    lines = []
    for line in text.split("\n"):
        sentences = [s for s in SENTENCE_BREAK.split(line) if s.strip()]
        kept = [s for s in sentences if not is_personal(s)]
        if len(kept) == len(sentences):
            lines.append(line)  # nothing personal: keep the line byte for byte
        elif kept:
            lines.append(" ".join(kept))
    return "\n".join(lines)
