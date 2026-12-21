"""Bilingual (English + Vietnamese) text hygiene, PII filtering, multi-view segmentation, and canonical profiling."""

from collections import Counter, defaultdict
from pathlib import Path
import re
import unicodedata

try:
    from scripts.matching_features import compare as en_compare, profile as en_profile, values as values
    from scripts.professional_cv import professional_text
except ImportError:
    from matching_features import compare as en_compare, profile as en_profile, values as values
    from professional_cv import professional_text

_NOT_GENDER_AFTER = (
    r"(?!\s*(?:định|từ liêm|bộ|hải|bình|đà|việt|cn|trung|hộ sinh|phi|mỹ|á|sơn|phòng|kỳ|cực|sách)\b)"
)
_GENDER_NOUNS = (
    r"nhân viên|cộng tác viên|ctv|bán hàng|lễ tân|tạp vụ|bảo vệ|phụ|giúp việc|kỹ thuật viên|công nhân|"
    r"thu ngân|tư vấn|kinh doanh|nhân sự|trợ lý|thư ký|sale|sales|telesale|kế toán|lao động|phục vụ|"
    r"pg|mc|người mẫu|lái xe|tài xế|giáo viên|kỹ sư|chuyên viên|quản lý"
)
DEMOGRAPHIC_PATTERNS = {
    "age": re.compile(
        r"(?:độ\s*)?tuổi\s*(?:từ\s*)?:?\s*\d{2}(?:\s*(?:-|–|đến)\s*\d{2})?(?:\s*tuổi)?"
        r"|(?:từ\s*|dưới\s*|trên\s*|không quá\s*)?\d{2}\s*(?:(?:-|–|đến)\s*\d{2}\s*)?tuổi"
    ),
    "gender": re.compile(
        r"giới\s*tính\s*:?\s*(?:nam|nữ|lgbt)?(?:\s*(?:,|/|hoặc|và)\s*(?:nam|nữ|lgbt))*"
        r"|\b(?:ưu tiên(?:\s+tuyển)?|chỉ tuyển|chỉ nhận|tuyển|yêu cầu)\s+(?:ứng viên\s+)?(?:nam|nữ)\b"
        + _NOT_GENDER_AFTER
        + r"(?:\s*(?:giới|/\s*nữ|hoặc\s*nữ|và\s*nữ))?"
        r"|\b(?:nam|nữ)\s*(?:/|hoặc|và|,)\s*(?:nam|nữ)\b"
        r"|\b(?:nam|nữ)\s+giới\b"
        r"|(?:^|(?<=[\s(,]))(?:nam|nữ)(?=\s+(?:" + _GENDER_NOUNS + r")\b)"
        r"|(?<=viên)\s+(?:nam|nữ)\b" + _NOT_GENDER_AFTER
    ),
    "appearance": re.compile(
        r"ngoại\s*hình(?:\s*(?:ưa nhìn|khá|tốt|sáng))?|chiều\s*cao\s*(?:từ\s*)?\d+\S*|cân\s*nặng"
    ),
}
PERSONAL_SENTENCE = re.compile(
    r"\b\d{2}\s*tuổi\b|\btuổi\s*:?\s*\d{2}\b|\bsinh năm\s*(?:19|20)\d{2}\b"
    r"|\b(?:ứng viên|tôi là|là|giới tính)\s+(?:nam|nữ)\b(?!\s*(?:định|từ liêm|bộ|hộ sinh))"
    r"|\b(?:nam|nữ)\s+giới\b"
    r"|lập gia đình|kết hôn|độc thân|ly hôn|ly thân|mang thai|có thai|nghỉ thai sản"
    r"|\b(?:có|một|hai|ba|\d)\s+(?:con|cháu)\b(?!\s*(?:người|số|dấu))|con nhỏ"
    r"|quê quán|nguyên quán|dân tộc|tôn giáo|chiều cao|cân nặng|ngoại hình",
    re.I,
)
SENTENCE_BREAK = re.compile(r"(?<=[.!?])\s+")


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
            lines.append(line)
        elif kept:
            lines.append(" ".join(kept))
    return "\n".join(lines)

FAMILIES = (
    "accounting_finance",
    "software_data",
    "engineering_trades",
    "business_operations",
    "sales_service",
    "administration",
)

PRESERVED_COMPOUNDS = {
    "javascript", "typescript", "powerpoint", "sharepoint", "quickbooks", "autocad",
    "solidworks", "postgresql", "mysql", "nosql", "mongodb", "devops", "mapreduce",
    "servicenow", "netsuite", "peoplesoft", "fastapi", "github", "gitlab", "wordpress",
    "linkedin", "youtube", "tiktok", "powerbi", "tensorflow", "pytorch", "openai",
    "langchain", "graphql", "springboot", "nodejs", "reactjs", "vuejs", "nextjs",
    "salesforce", "workday", "onenote", "onedrive", "outlook", "microstation",
}

VI_CHARS = set(
    "ăâđêôơưàảãáạằẳẵắặầẩẫấậèẻẽéẹềểễếệìỉĩíịòỏõóọồổỗốộờởỡớợùủũúụừửữứựỳỷỹýỵ"
    "ĂÂĐÊÔƠƯÀẢÃÁẠẰẲẴẮẶẦẨẪẤẬÈẺẼÉẸỀỂỄẾỆÌỈĨÍỊÒỎÕÓỌỒỔỖỐỘỜỞỠỚỢÙỦŨÚỤỪỬỮỨỰỲỶỸÝỴ"
)

GLUED_HEADINGS_RE = re.compile(
    r"(Tóm tắt chuyên môn|Tóm tắt công việc|Tóm tắt|Mục tiêu nghề nghiệp|Kinh nghiệm làm việc|"
    r"Lịch sử công việc|Điểm nổi bật|Trình độ tối thiểu|Trình độ ưu tiên|Yêu cầu công việc|"
    r"Trách nhiệm chính|Mô tả công việc|Kỹ năng|Học vấn|Bằng cấp|Chứng chỉ|"
    r"Summary|Experience|Work History|Highlights|Skills|Qualifications|Requirements|"
    r"Responsibilities|Education|Certifications)"
    r"(?=[A-ZÀÁẢÃẠĂẰẮẲẴẶÂẦẤẨẪẬĐÈÉẺẼẸÊỀẾỂỄỆÌÍỈĨỊÒÓỎÕỌÔỒỐỔỖỘƠỜỚỞỠỢÙÚỦŨỤƯỪỨỬỮỰỲÝỶỸỴ0-9])"
)

INLINE_LABELS_RE = re.compile(
    r"(?<=\S)\s*(?=(?:Vai trò|Vị trí|Chức danh|Địa điểm|Chế độ làm việc|Trình độ tối thiểu|"
    r"Trình độ ưu tiên|Job Title|Position|Location|Work Mode|Duration)\s*:)"
)

EXTRA_PII_LINE_RE = re.compile(
    r"(?im)^\s*(?:họ và tên|họ tên|full name|name|giới tính|gender|sex|ngày sinh|date of birth|dob|"
    r"tuổi|age|địa chỉ thường trú|địa chỉ|home address|residential address|mailing address|address|"
    r"tình trạng hôn nhân|marital status|quốc tịch|nationality|dân tộc|ethnicity|"
    r"tôn giáo|religion|cccd|cmnd|số cccd|số cmnd|điện thoại|số điện thoại|sđt|phone|mobile|"
    r"e-?mail|hotline|zalo|năm tốt nghiệp|graduation year)\s*[:：]"
    r"(?![^\n]*(?:\b(?:experience|skills|education|summary|kinh nghiệm|kỹ năng|học vấn|tóm tắt)\s*[:：]))[^\n]*$"
)
PHONE_RE = re.compile(
    r"(?<!\w)(?:\+?84|0)[35789]\d[\s.-]?\d{3}[\s.-]?\d{4}(?!\w)"
    r"|(?<!\w)(?:\+?1[\s.-]?)?\(?\d{3}\)?[\s.-]\d{3}[\s.-]\d{4}(?!\w)"
)

BILINGUAL_REQ_CUE = re.compile(
    r"\b(?:require\w*|qualif\w*|skill\w*|experience|must|proficien\w*|years?|yrs?|"
    r"knowledge|bachelor\w*|master\w*|degree|stack|technolog\w*|responsibilit\w*|duties|essential|preferred)\b"
    r"|(?:yêu cầu|trình độ|kỹ năng|kinh nghiệm|trách nhiệm|bắt buộc|ưu tiên|tối thiểu|"
    r"cử nhân|thạc sĩ|kỹ sư|bằng cấp|chứng chỉ|thành thạo|năm kinh nghiệm|\d+\s*\+?\s*năm)",
    re.I,
)

BILINGUAL_BOILERPLATE_CUE = re.compile(
    r"\b(?:equal opportunity|affirmative action|race, color|sexual orientation|veteran status|"
    r"disability|401\(?k\)?|dental|vision insurance|paid time off|drug-free|background check|"
    r"click apply|apply now|recruiting agency)\b"
    r"|(?:cơ hội việc làm bình đẳng|cơ hội bình đẳng|không phân biệt chủng tộc|xu hướng tính dục|"
    r"tình trạng cựu chiến binh|khuyết tật|bảo hiểm nha khoa|bảo hiểm thị lực|nghỉ phép có lương|"
    r"kiểm tra lý lịch|không ma túy)",
    re.I,
)

BILINGUAL_ROLE_CUE = re.compile(
    r"(?:job\s*title|position|role|vai\s*trò|vị\s*trí(?:\s*tuyển\s*dụng)?|chức\s*danh)\s*[:\-]\s*([^\n|;]{3,110})"
    r"|(?:tìm kiếm|tuyển dụng)[^.\n]{0,60}?(?:cho vị trí|vị trí|vai trò)\s+([^\n.;,]{3,90})",
    re.I,
)

BILINGUAL_SUBROLES = {
    "swe_app": re.compile(
        r"\b(?:software engineer\w*|software develop\w*|application software|applications? develop\w*|"
        r"backend|back[\s-]?end|front[\s-]?end|full[\s-]?stack|web develop\w*|\.net|vb\.net|asp\.net|c#|c\+\+|"
        r"java\b|spring boot|django|fastapi|flask|node\.?js|react|vue\.?js|angular|typescript|sdlc)\b"
        r"|(?:kỹ sư phần mềm|lập trình viên|phát triển phần mềm|phát triển ứng dụng|vòng đời phát triển hệ thống)",
        re.I,
    ),
    "cloud_devops": re.compile(
        r"\b(?:cloud engineer\w*|devops|site reliability|\bsre\b|\baws\b|amazon web services|"
        r"\bazure\b|\bgcp\b|google cloud|kubernetes|\bk8s\b|docker|terraform|ansible|ci/cd|jenkins)\b"
        r"|(?:điện toán đám mây|kỹ sư đám mây|hạ tầng đám mây|tích hợp liên tục)",
        re.I,
    ),
    "data_bi": re.compile(
        r"\b(?:data analyst\w*|business intelligence|\bbi analyst\w*|analytics engineer\w*|"
        r"reporting analyst\w*|power\s*bi|tableau|data model\w*|data warehous\w*|\betl\b|\bdbt\b|sql server|postgresql)\b"
        r"|(?:phân tích dữ liệu|nhà phân tích dữ liệu|chuyên viên dữ liệu|kho dữ liệu|mô hình hóa dữ liệu|trực quan hóa dữ liệu)",
        re.I,
    ),
    "data_sci": re.compile(
        r"\b(?:data scientist\w*|machine learning|deep learning|artificial intelligence|"
        r"causal inference|predictive model\w*|natural language processing|\bnlp\b|computer vision|pytorch|tensorflow)\b"
        r"|(?:khoa học dữ liệu|nhà khoa học dữ liệu|học máy|học sâu|trí tuệ nhân tạo|mô hình dự đoán|xử lý ngôn ngữ tự nhiên)",
        re.I,
    ),
    "crm_erp": re.compile(
        r"\b(?:salesforce|apex|visualforce|servicenow|workday|\bsap\b|sap erp|\berp\b|"
        r"\bjde\b|jd edwards|netsuite|peoplesoft|dynamics 365|odoo|misa)\b"
        r"|(?:hệ thống erp|phần mềm kế toán)",
        re.I,
    ),
    "hw_elec": re.compile(
        r"\b(?:electrical|electronic\w*|electrician|fpga|verilog|vhdl|\bplc\b|scada|\bhmi\b|"
        r"circuit|pcb|wiring|conveyor|preventive maintenance|nec\b|nfpa|osha)\b"
        r"|(?:kỹ sư điện|kỹ thuật điện|thợ điện|quản đốc điện|điện công nghiệp|hệ thống điện|"
        r"phân phối điện|mạch điện|thiết kế mạch|dây điện|mã điện quốc gia|bảo trì phòng ngừa|trạm biến áp)",
        re.I,
    ),
    "mech_civil": re.compile(
        r"\b(?:mechanical engineer\w*|civil engineer\w*|construction manager|autocad|revit|solidworks|"
        r"structural|hvac|blueprint\w*|building codes|site engineer)\b"
        r"|(?:kỹ sư cơ khí|kỹ sư xây dựng|quản lý xây dựng|chỉ huy trưởng|thi công|công trình|"
        r"bản vẽ kỹ thuật|quy chuẩn xây dựng|cơ khí|kết cấu)",
        re.I,
    ),
    "acct_fin": re.compile(
        r"\b(?:accountant\w*|accounting|bookkeep\w*|general ledger|journal entr\w*|"
        r"bank reconciliation|month[\s-]end close|\bgaap\b|\bifrs\b|\bcpa\b|tax return\w*|auditor|auditing|controller|quickbooks|payroll)\b"
        r"|(?:kế toán|kiểm toán|sổ cái|bút toán|báo cáo tài chính|bảng cân đối kế toán|"
        r"đối chiếu ngân hàng|đối chiếu tài khoản|công nợ phải trả|công nợ phải thu|"
        r"tài khoản phải trả|tài khoản phải thu|kê khai thuế|tờ khai thuế|bảng lương|kiểm soát nội bộ|phân tích tài chính)",
        re.I,
    ),
    "biz_pm": re.compile(
        r"\b(?:business analyst\w*|business systems analyst|project manager\w*|program manager\w*|"
        r"product manager\w*|project coordinator|requirements gathering|user acceptance testing|\buat\b|scrum master|agile|jira)\b"
        r"|(?:phân tích kinh doanh|nhà phân tích kinh doanh|phân tích nghiệp vụ|nhà phân tích hệ thống kinh doanh|"
        r"quản lý dự án|điều phối dự án|quản lý sản phẩm|quản lý chương trình|thu thập yêu cầu|cải tiến quy trình)",
        re.I,
    ),
    "sales_ops_cs": re.compile(
        r"\b(?:sales representative|sales associate|account executive|customer service|"
        r"warehouse|inventory management|demand planning|supply chain|procurement|administrative assistant|office manager)\b"
        r"|(?:nhân viên bán hàng|đại diện bán hàng|nhân viên kinh doanh|liên kết bán hàng|chăm sóc khách hàng|"
        r"dịch vụ khách hàng|quản lý cửa hàng|quản lý hàng tồn kho|chuỗi cung ứng|thu mua|kho vận|"
        r"trợ lý hành chính|quản lý văn phòng|nhập liệu)",
        re.I,
    ),
}

BILINGUAL_MGR_HEAD_RE = re.compile(
    r"\b(?:manager|director|vice president|\bvp\b|head of|supervisor|foreman|chief|controller)\b"
    r"|(?:trưởng phòng|giám đốc|phó giám đốc|quản lý|giám sát|quản đốc|đốc công|chỉ huy trưởng|kế toán trưởng)",
    re.I,
)

BILINGUAL_CV_MGR_RE = re.compile(
    r"\b(?:software engineering manager|engineering manager|development manager|project manager|"
    r"operations manager|accounting manager|sales manager|store manager|office manager|construction manager|"
    r"supervisor|foreman|director|led a team|managed a team|managing \d+|supervising \d+|"
    r"team of \d+|direct reports)\b"
    r"|(?:trưởng phòng|giám đốc|phó giám đốc|quản lý dự án|quản lý vận hành|quản lý kế toán|kế toán trưởng|"
    r"quản lý bán hàng|quản lý cửa hàng|quản lý văn phòng|quản lý xây dựng|giám sát và quản lý|"
    r"quản đốc|đốc công|dẫn dắt (?:một )?nhóm|quản lý nhóm|lãnh đạo nhóm)",
    re.I,
)


def normalize_unicode(text: str) -> str:
    text = unicodedata.normalize("NFC", text or "")
    text = text.replace("\xa0", " ").replace("’", "'").replace("‘", "'").replace("–", "-").replace("—", "-")
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    return text


def _unglue_token(token: str) -> str:
    stripped = token.strip(".,;:()[]{}\"'")
    if len(stripped) < 4 or stripped.casefold() in PRESERVED_COMPOUNDS:
        return token
    # Split transitions from lowercase letter -> uppercase letter in glued PDF/translated text.
    out = [token[0]]
    for i in range(1, len(token)):
        prev_c, cur_c = token[i - 1], token[i]
        if prev_c.isalpha() and cur_c.isalpha() and prev_c.islower() and cur_c.isupper():
            # Check if the surrounding alphanumeric word is a known compound (e.g. "HighlightsOSHA" vs "AutoCAD")
            out.append(" ")
        out.append(cur_c)
    return "".join(out)


def unglue_bilingual(text: str) -> str:
    text = normalize_unicode(text)
    text = GLUED_HEADINGS_RE.sub(r"\1\n", text)
    text = INLINE_LABELS_RE.sub("\n", text)
    lines = []
    for line in text.split("\n"):
        tokens = line.split(" ")
        fixed = [_unglue_token(tok) if tok else "" for tok in tokens]
        lines.append(re.sub(r"[ \t]+", " ", " ".join(fixed)).strip())
    return "\n".join(lines).strip()


def clean_cv_text(raw_cv: str, *, candidate_name: str | None = None) -> str:
    """Two-stage bilingual PII & demographic scrubber for CVs."""
    text = normalize_unicode(raw_cv)
    text = EXTRA_PII_LINE_RE.sub("", text)
    text = professional_text(text, candidate_name=candidate_name)
    text = scrub_personal_sentences(text)
    text = PHONE_RE.sub("", text)
    return unglue_bilingual(text)


def clean_jd_text(raw_jd: str) -> str:
    return unglue_bilingual(raw_jd)


def detect_lang(text: str) -> tuple[str, float]:
    norm = normalize_unicode(text)
    alphas = sum(c.isalpha() for c in norm)
    if alphas == 0:
        return "en", 0.0
    vi_count = sum(c in VI_CHARS for c in norm)
    ratio = vi_count / alphas
    return ("vi" if (vi_count >= 3 and ratio >= 0.006) else "en"), float(ratio)


def split_bilingual_clauses(text: str) -> list[str]:
    cleaned = unglue_bilingual(text)
    raw = re.split(
        r"[\n•;]+|(?<=[.!?])\s+(?=[A-ZÀÁẢÃẠĂẰẮẲẴẶÂẦẤẨẪẬĐÈÉẺẼẸÊỀẾỂỄỆÌÍỈĨỊÒÓỎÕỌÔỒỐỔỖỘƠỜỚỞỠỢÙÚỦŨỤƯỪỨỬỮỰỲÝỶỸỴ0-9])",
        cleaned,
    )
    return [" ".join(s.split()) for s in raw if len(s.split()) >= 3]


def extract_bilingual_jd_views(raw_jd: str) -> tuple[str, str, list[str]]:
    cleaned = clean_jd_text(raw_jd)
    norm = " ".join(cleaned.split())
    role_parts = []
    for m in BILINGUAL_ROLE_CUE.finditer(cleaned):
        hit = m.group(1) or m.group(2)
        if hit:
            role_parts.append(" ".join(hit.split()))
    clauses = split_bilingual_clauses(cleaned)
    clean_clauses = [c for c in clauses if not BILINGUAL_BOILERPLATE_CUE.search(c)] or clauses or [norm[:500]]
    head_parts = role_parts[:2] + clean_clauses[:2]
    head = " . ".join(head_parts)[:450] or norm[:380]
    req_clauses = [c for c in clean_clauses if BILINGUAL_REQ_CUE.search(c)]
    reqs = " . ".join(req_clauses)[:1700] if req_clauses else " . ".join(clean_clauses)[:1700]
    words = " . ".join(clean_clauses).split()
    chunks = []
    for start in range(0, min(len(words), 420), 40):
        piece = " ".join(words[start : start + 54])
        if len(piece.split()) >= 5:
            chunks.append(piece)
        if start + 54 >= len(words):
            break
    return head, reqs, (chunks[:10] or [norm[:420]])


def extract_bilingual_cv_views(filtered_cv: str) -> tuple[str, list[str]]:
    cleaned = unglue_bilingual(filtered_cv)
    norm = " ".join(cleaned.split())
    clauses = split_bilingual_clauses(cleaned) or [norm[:500]]
    head = " . ".join(clauses[:3])[:460] or norm[:420]
    words = " . ".join(clauses).split()
    chunks = []
    for start in range(0, min(len(words), 420), 40):
        piece = " ".join(words[start : start + 54])
        if len(piece.split()) >= 5:
            chunks.append(piece)
        if start + 54 >= len(words):
            break
    return head, (chunks[:10] or [norm[:420]])


# ---------------------------------------------------------------- Bilingual Canonical Term & Experience Profiler
def _term_key(term: str) -> str:
    return re.sub(r"[\s-]+", " ", normalize_unicode(term).casefold()).strip()


def _load_bilingual_terms():
    terms = defaultdict(dict)
    path = Path(__file__).with_name("bilingual_terms.tsv")
    with path.open(encoding="utf-8", newline="") as f:
        header = f.readline()
        _ = header
        for line in f:
            line = line.strip()
            if not line:
                continue
            kind, family, canonical, aliases = line.split("\t")
            all_names = [canonical, *(aliases.split("|") if aliases != "-" else [])]
            for name in all_names:
                key = _term_key(name)
                if key:
                    terms[kind][key] = (canonical, family)
    return terms


BI_TERMS = _load_bilingual_terms()


def _build_matcher(term_dict: dict) -> re.Pattern:
    keys = sorted(term_dict, key=lambda s: (-len(s), s))
    alts = [re.escape(k).replace(r"\ ", r"[\s-]+") for k in keys]
    return re.compile(r"(?<![\w+#])(?:" + "|".join(alts) + r")(?![\w+#])", re.I)


BI_SKILLS_RE = _build_matcher(BI_TERMS["skill"])
BI_TITLES_RE = _build_matcher(BI_TERMS["title"])
BI_SCOPES_DICT = {**BI_TERMS["title"], **BI_TERMS["scope"], **BI_TERMS["skill"]}
BI_SCOPE_RE = _build_matcher(BI_SCOPES_DICT)

VI_NUM_WORDS = {
    "một": 1, "hai": 2, "ba": 3, "bốn": 4, "năm": 5, "sáu": 6, "bảy": 7, "tám": 8, "chín": 9,
    "mười": 10, "mười một": 11, "mười hai": 12, "mười ba": 13, "mười bốn": 14, "mười lăm": 15,
}
VI_NUM_PATTERN = (
    r"(?:\d{1,2}(?:[.,]\d)?|"
    + "|".join(sorted(VI_NUM_WORDS, key=len, reverse=True))
    + r")"
)
VI_YEAR_RE = re.compile(
    r"(?:(?P<qual>trên|hơn|ít nhất|tối thiểu|từ)\s+)?"
    r"(?P<low>" + VI_NUM_PATTERN + r")"
    r"(?:\s*(?:-|đến|tới)\s*(?P<high>\d{1,2}(?:[.,]\d)?))?"
    r"\s*(?P<plus>\+)?\s*năm(?:\s+kinh\s+nghiệm|\s+làm\s+việc|\s+trong\b)?",
    re.I,
)

BI_NEG_RE = re.compile(
    r"\b(?:no|without|not|lack(?:s|ing)?)\b|(?:không yêu cầu|không cần|chưa có kinh nghiệm)",
    re.I,
)
BI_PREF_RE = re.compile(
    r"\b(?:preferred|desirable|desired|nice[\s-]to[\s-]have|a plus|optional)\b"
    r"|(?:ưu tiên|là một lợi thế|điểm cộng|không bắt buộc|trình độ ưu tiên)",
    re.I,
)
BI_REQ_RE = re.compile(
    r"\b(?:required|mandatory|must(?:\s+have)?|minimum requirements?|requirements?|essential)\b"
    r"|(?:yêu cầu|bắt buộc|tối thiểu|phải có|cần có|trình độ tối thiểu)",
    re.I,
)
BI_CLAUSE_SPLIT = re.compile(r"[;\n!?•]|\.(?=\s|$)")


def _bi_window(text: str, start: int, end: int) -> tuple[str, str]:
    before = BI_CLAUSE_SPLIT.split(text[max(0, start - 110) : start])[-1]
    after = BI_CLAUSE_SPLIT.split(text[end : end + 100], maxsplit=1)[0]
    return before, after


def _bi_status(before: str, after: str, side: str) -> str:
    tail_before = before.split(",")[-1][-55:]
    if BI_NEG_RE.search(tail_before) or re.match(
        r"\s*(?:kinh nghiệm\s+)?(?:là\s+)?không\s+(?:cần|yêu cầu|bắt buộc)", after, re.I
    ):
        return "excluded"
    if side == "cv":
        return "mentioned"
    ctx = before + " " + after
    if BI_PREF_RE.search(after[:45]) or (BI_PREF_RE.search(before[-55:]) and not BI_REQ_RE.search(after[:35])):
        return "preferred"
    if re.search(r"\b(?:or|hoặc)\b|and/or", ctx, re.I) or after.lstrip().startswith("/"):
        return "mentioned"
    if BI_REQ_RE.search(ctx):
        return "required"
    return "mentioned"


def _parse_vi_num(val: str) -> float:
    low = val.casefold().strip().replace(",", ".")
    if low in VI_NUM_WORDS:
        return float(VI_NUM_WORDS[low])
    return float(low)


def _extract_vi_experience(norm_text: str, side: str) -> list[dict]:
    facts = []
    for m in VI_YEAR_RE.finditer(norm_text):
        before, after = _bi_window(norm_text, *m.span())
        # Ignore company history ("tốc độ tăng trưởng 300% trong 3 năm qua", "công ty có 20 năm")
        if re.search(r"(?:trong\s+$|tăng trưởng|thành lập|công ty|tập đoàn|tuổi)", before[-45:], re.I):
            continue
        if re.match(r"\s*(?:qua|trước|tới|nay|học)\b", after, re.I):
            continue
        has_exp_cue = (
            "kinh nghiệm" in m.group(0).casefold()
            or "kinh nghiệm" in (before[-40:] + " " + after[:45]).casefold()
            or "làm việc" in m.group(0).casefold()
        )
        if not has_exp_cue:
            continue
        low = _parse_vi_num(m.group("low"))
        high = _parse_vi_num(m.group("high")) if m.group("high") else None
        if low <= 0 or low > 45 or (high is not None and (high < low or high > 45)):
            continue
        mode = _bi_status(before, after, side)
        if mode == "excluded":
            continue
        # Try to scope the Vietnamese experience mention
        scope_hit = BI_SCOPE_RE.search(after[:65]) or BI_SCOPE_RE.search(before[-55:])
        scope = BI_SCOPES_DICT[_term_key(scope_hit.group(0))][0] if scope_hit else "_overall"
        minimum = bool(m.group("plus") or m.group("qual"))
        facts.append(
            dict(scope=scope, years=low, upper=high, minimum=minimum, status=mode, span=m.span())
        )
    return facts


EN_INLINE_YEAR_RE = re.compile(
    r"(?<!\w)(?P<low>\d{1,2}(?:\.\d)?)(?:\s*(?:-|to)\s*(?P<high>\d{1,2}(?:\.\d)?))?\s*(?P<plus>\+)?\s*(?:years?|yrs?)\b",
    re.I,
)


def bilingual_profile(raw_text: str, side: str) -> dict:
    """Extract canonical titles, skills, and experience durations across English and Vietnamese."""
    lang, _ = detect_lang(raw_text)
    if lang == "en":
        prof = en_profile(raw_text, side)
        if not prof["experience"]:
            cleaned_en = unglue_bilingual(raw_text).casefold()
            fallback_exps = []
            for m in EN_INLINE_YEAR_RE.finditer(cleaned_en):
                before, after = _bi_window(cleaned_en, *m.span())
                if re.search(r"\b(?:company|firm|organization|we|our team)\b.{0,45}$", before):
                    continue
                if re.search(r"\b(?:experience|expertise)\b", before[-35:] + " " + after[:45]):
                    low = float(m.group("low"))
                    high = float(m.group("high")) if m.group("high") else None
                    mode = _bi_status(before, after, side)
                    if mode != "excluded" and 0 < low <= 45:
                        fallback_exps.append(
                            dict(
                                scope="_overall",
                                years=low,
                                upper=high,
                                minimum=bool(m.group("plus")),
                                status=mode,
                                span=m.span(),
                            )
                        )
            if fallback_exps:
                prof = {**prof, "experience": fallback_exps}
        return prof

    cleaned = unglue_bilingual(raw_text).casefold()
    cleaned = re.sub(r"[ \t]+", " ", cleaned)

    seen_titles = set()
    titles = []
    for m in BI_TITLES_RE.finditer(cleaned):
        before, after = _bi_window(cleaned, *m.span())
        mode = _bi_status(before, after, side)
        if mode == "excluded":
            continue
        term, fam = BI_TERMS["title"][_term_key(m.group(0))]
        if (term, mode) not in seen_titles:
            seen_titles.add((term, mode))
            titles.append(dict(term=term, family=fam, status=mode, span=m.span()))

    seen_skills = set()
    skills = []
    for m in BI_SKILLS_RE.finditer(cleaned):
        hit_low = m.group(0).casefold()
        if hit_low == "excel" and re.match(r"\s+(?:in|at|as)\b", cleaned[m.end() : m.end() + 12]):
            continue
        if hit_low == "học máy" and (
            cleaned[max(0, m.start() - 6) : m.start()].endswith("khoa ")
            or cleaned[m.end() : m.end() + 6].startswith(" tính")
        ):
            continue
        before, after = _bi_window(cleaned, *m.span())
        mode = _bi_status(before, after, side)
        if mode == "excluded":
            continue
        term, fam = BI_TERMS["skill"][_term_key(m.group(0))]
        if (term, mode) not in seen_skills:
            seen_skills.add((term, mode))
            skills.append(dict(term=term, family=fam, status=mode, span=m.span()))

    exps = _extract_vi_experience(cleaned, side)
    # Also catch English "Target Years of Experience: 0-2 years" inside mixed Vietnamese IT JDs
    for m in EN_INLINE_YEAR_RE.finditer(cleaned):
        before, after = _bi_window(cleaned, *m.span())
        if not re.search(r"\b(?:experience|kinh nghiệm)\b", before[-45:] + " " + after[:45], re.I):
            continue
        low = float(m.group("low"))
        high = float(m.group("high")) if m.group("high") else None
        if 0 <= low <= 45 and (high is None or low <= high <= 45):
            mode = _bi_status(before, after, side)
            if mode != "excluded":
                scope_hit = BI_SCOPE_RE.search(after[:65]) or BI_SCOPE_RE.search(before[-55:])
                scope = BI_SCOPES_DICT[_term_key(scope_hit.group(0))][0] if scope_hit else "_overall"
                exps.append(
                    dict(
                        scope=scope,
                        years=high if (low == 0 and high) else low,
                        upper=high,
                        minimum=bool(m.group("plus")),
                        status=mode,
                        span=m.span(),
                    )
                )
    return {"titles": titles, "skills": skills, "experience": exps}


def bilingual_subrole_vector(text: str):
    import numpy as np

    norm = unglue_bilingual(text)
    return np.log1p(np.array([len(rx.findall(norm)) for rx in BILINGUAL_SUBROLES.values()], dtype=np.float32))


def bilingual_family_vector(prof: dict):
    import numpy as np

    counts = Counter()
    for f in prof["titles"]:
        counts[f["family"]] += 2.0
    for f in prof["skills"]:
        counts[f["family"]] += 1.0
    return np.array([counts[fam] for fam in FAMILIES], dtype=np.float32)


def bilingual_compare(cv_prof: dict, jd_prof: dict) -> dict:
    return en_compare(cv_prof, jd_prof)


def bilingual_tokenize(text: str) -> list[str]:
    """Language-agnostic word + Vietnamese compound bigram tokenizer without external C dependencies."""
    norm = unglue_bilingual(text).casefold()
    words = re.findall(r"[a-zA-Zà-ỹÀ-Ỹ0-9+#.]{2,}", norm)
    tokens = [w.strip(".") for w in words if len(w.strip(".")) >= 2]
    # Add adjacent Vietnamese syllable bigrams to capture 2-syllable Vietnamese words ("kế_toán", "phần_mềm")
    # natively without needing pyvi/crfsuite inside the lightweight serving container!
    bigrams = [
        f"{a}_{b}"
        for a, b in zip(tokens, tokens[1:])
        if (any(c in VI_CHARS for c in a) or any(c in VI_CHARS for c in b))
        and a.isalpha()
        and b.isalpha()
    ]
    return tokens + bigrams
