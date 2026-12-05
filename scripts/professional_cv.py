"""Build the CV text used for matching. Operates on extracted text, not the display copy."""

import re
from unicodedata import normalize


# Only personal fields at field boundaries; e.g. "project name" and "address issues" are work content.
FIELDS = (r"full name|name|họ và tên|họ tên|gender|sex|giới tính|age|tuổi|date of birth|birth date|dob|ngày sinh|"
          r"home address|residential address|mailing address|address|địa chỉ thường trú|địa chỉ|"
          r"year of graduation|graduation year|năm tốt nghiệp|pronouns|đại từ|e-?mail|phone|mobile|điện thoại")
PERSONAL = re.compile(rf"(?<![^\n|;•])\s*(?:{FIELDS})\s*[:：]\s*", re.I)
NEXT_FIELD = re.compile(rf"\s+(?=(?:{FIELDS}|degree|education|skills|experience|qualifications|summary|"
                        r"work location|preferred location|work preference|bằng cấp|kỹ năng|kinh nghiệm)\s*[:：])", re.I)
CAREER_SUFFIX = re.compile(r"[,;]\s*(?=(?:willing to relocate|open to relocat|available for|preferred location|"
                           r"willing to work|sẵn sàng|mong muốn làm việc|BSc\b|MSc\b|bachelor\b|master\b|PhD\b))", re.I)
SENTENCE_END = re.compile(r"[.!?](?=\s+\S)")
EMAIL = re.compile(r"(?<![\w.+-])[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}\b")
CONTACT_URL = re.compile(r"(?:https?://)?(?:www\.)?(?:linkedin\.com/in|github\.com)/[\w.-]+/?(?=[\s,;|)]|$)", re.I)
GRAD_YEAR = re.compile(r"\b(?:graduated(?:\s+in)?|class of|tốt nghiệp(?:\s+năm)?)\s+(?:19|20)\d{2}\b", re.I)
DEGREE_YEAR = re.compile(r"(\b(?:bachelor(?:'s)?|master(?:'s)?|b\.?sc\.?|m\.?sc\.?|ph\.?d\.?)"
                         r"[^;.!?\n|()]{0,80}?)\s*\(((?:19|20)\d{2})\)", re.I)
HEADER_ROLE = re.compile(r"\b(?:engineer|engineering|developer|accountant|accounting|analyst|sales|"
                         r"customer|assistant|manager|technician|director|specialist|consultant|coordinator|"
                         r"officer|support|nurse|teacher|science|education|summary|skills|resume|curriculum|"
                         r"professional|project|kỹ sư|kế toán|chuyên viên|nhân viên)\b", re.I)
CONTACT_NEXT = re.compile(rf"^(?:{FIELDS}|contact)\s*[:：]|@|linkedin\.com/in/", re.I)
NAME_WORD = re.compile(r"[^\W\d_]+(?:[-'’][^\W\d_]+)*")
NON_NAME = re.compile(r"\b(?:bachelor|master|mba|phd|msc|bsc|degree|university|college|certified|"
                      r"developer|marketing|finance|information|technology|administration|business)\b", re.I)


def _strip_field(segment):
    # A fixture or text extractor may put the next professional sentence on the same line.
    while match := PERSONAL.match(segment):
        rest = segment[match.end():]
        cuts = [m.start() for m in NEXT_FIELD.finditer(rest)]
        cuts.extend(m.end() for m in CAREER_SUFFIX.finditer(rest))
        for m in SENTENCE_END.finditer(rest):
            # Initials and common titles/address abbreviations are still part of the value.
            if not re.search(r"(?:\b[A-Z]|\b(?:Mr|Mrs|Ms|Dr|St|Ave|Rd|Jr|Sr))$", rest[:m.start()], re.I):
                cuts.append(m.end())
                break
        if not cuts:
            return ""
        segment = rest[min(cuts):].lstrip()
    return segment


def professional_text(raw, *, candidate_name=None):
    """Filter explicit identity fields; optionally remove the known displayed name in free text."""
    text = normalize("NFC", raw)
    if candidate_name and candidate_name.strip():
        words = normalize("NFC", candidate_name).split()
        name = r"[^\S\n\r]+".join(re.escape(w) for w in words)
        pattern = r"(?<!\w)" + name + r"(?!\w)" if len(words) > 1 else r"^\s*" + name + r"\s*$"
        text = re.sub(pattern, "", text, flags=re.I | re.M)
    lines = text.splitlines()
    nonempty = [i for i, line in enumerate(lines) if line.strip()]
    if len(nonempty) > 1:
        first, second = nonempty[:2]
        words = lines[first].strip().split()
        if (2 <= len(words) <= 5 and all(NAME_WORD.fullmatch(w) and w[0].isupper() for w in words)
                and not HEADER_ROLE.search(lines[first]) and not NON_NAME.search(lines[first])
                and CONTACT_NEXT.search(lines[second].strip())):
            lines[first] = ""
    result = []
    for line in lines:
        parts = re.split(r"([|;•])", line)
        kept = []
        changed = False
        for i in range(0, len(parts), 2):
            part = _strip_field(parts[i])
            part = EMAIL.sub("", part)
            part = CONTACT_URL.sub("", part)
            part = GRAD_YEAR.sub("", part)
            part = DEGREE_YEAR.sub(r"\1", part)
            changed |= part != parts[i]
            if part.strip():
                if kept:
                    kept.append(parts[i - 1])
                kept.append(part)
        if not changed:
            result.append(line)
        elif kept:
            result.append("".join(kept))
    # Keep lines for scoped feature extraction. Encoder and BM25 use the same content.
    return "\n".join(result).strip()
