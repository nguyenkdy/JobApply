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


# ---------------------------------------------------------------- Rich Display-Only CV Feature Extractor (Zero ML Drift)
FAMILY_LABELS_VI = {
    "software_data": "Phần mềm, Dữ liệu & CNTT",
    "accounting_finance": "Kế toán, Kiểm toán & Tài chính",
    "engineering_trades": "Kỹ thuật Điện – Cơ khí – Xây dựng",
    "business_operations": "Phân tích Nghiệp vụ, Dự án & Vận hành",
    "sales_service": "Kinh doanh, Bán lẻ & Dịch vụ Khách hàng",
    "administration": "Hành chính, Nhân sự & Văn phòng",
}

SUBROLE_LABELS_VI = {
    "swe_app": "Phát triển Phần mềm & Ứng dụng Web",
    "cloud_devops": "Cloud, DevOps & Hạ tầng Hệ thống",
    "data_bi": "Phân tích Dữ liệu & Business Intelligence",
    "data_sci": "Khoa học Dữ liệu & Học máy (AI/ML)",
    "crm_erp": "Hệ thống ERP / CRM Doanh nghiệp",
    "hw_elec": "Kỹ thuật Điện – Điện tử & Tự động hóa",
    "mech_civil": "Kỹ thuật Cơ khí, Xây dựng & CAD",
    "acct_fin": "Kế toán, Thuế & Kiểm toán Tài chính",
    "biz_pm": "Quản trị Dự án & Phân tích Nghiệp vụ (BA/PM)",
    "sales_ops_cs": "Kinh doanh, Chuỗi cung ứng & Vận hành",
}

_FALLBACK_FAMILY_CATEGORY = {
    "software_data": "Framework, Web & Kiến trúc Phần mềm",
    "accounting_finance": "Kế toán, Kiểm toán, Tài chính & ERP",
    "engineering_trades": "Kỹ thuật Điện – Điện tử, Cơ khí & Xây dựng",
    "business_operations": "Nghiệp vụ, Quản trị Dự án & Vận hành",
    "sales_service": "Nghiệp vụ, Quản trị Dự án & Vận hành",
    "administration": "Công cụ Văn phòng & Cộng tác",
}

# (Category, Display Label, Family, Regex Pattern)
_RICH_SKILL_SPECS = [
    # 1. Ngôn ngữ Lập trình & Truy vấn
    ("Ngôn ngữ Lập trình & Truy vấn", "Python", "software_data", r"python"),
    ("Ngôn ngữ Lập trình & Truy vấn", "Java", "software_data", r"java(?!\s*script)"),
    ("Ngôn ngữ Lập trình & Truy vấn", "C#", "software_data", r"c#"),
    ("Ngôn ngữ Lập trình & Truy vấn", "VB.NET", "software_data", r"vb\.?\s*net|visual\s+basic\s*\.?\s*net"),
    ("Ngôn ngữ Lập trình & Truy vấn", "VB6", "software_data", r"vb\s*6|visual\s+basic\s+6"),
    ("Ngôn ngữ Lập trình & Truy vấn", "C / C++", "software_data", r"c\+\+|c/c\+\+"),
    ("Ngôn ngữ Lập trình & Truy vấn", "JavaScript", "software_data", r"javascript|\bjs\b"),
    ("Ngôn ngữ Lập trình & Truy vấn", "TypeScript", "software_data", r"typescript|\bts\b"),
    ("Ngôn ngữ Lập trình & Truy vấn", "Golang", "software_data", r"golang|\bgo\s+language\b"),
    ("Ngôn ngữ Lập trình & Truy vấn", "PHP", "software_data", r"php"),
    ("Ngôn ngữ Lập trình & Truy vấn", "Ruby", "software_data", r"ruby"),
    ("Ngôn ngữ Lập trình & Truy vấn", "Rust", "software_data", r"rust"),
    ("Ngôn ngữ Lập trình & Truy vấn", "Kotlin", "software_data", r"kotlin"),
    ("Ngôn ngữ Lập trình & Truy vấn", "Swift", "software_data", r"swift"),
    ("Ngôn ngữ Lập trình & Truy vấn", "SQL", "software_data", r"sql"),
    ("Ngôn ngữ Lập trình & Truy vấn", "T-SQL", "software_data", r"t-sql|transact-sql"),
    ("Ngôn ngữ Lập trình & Truy vấn", "PL/SQL", "software_data", r"pl/sql"),
    ("Ngôn ngữ Lập trình & Truy vấn", "R / MATLAB", "software_data", r"matlab|rstudio|ngôn\s+ngữ\s+r"),
    ("Ngôn ngữ Lập trình & Truy vấn", "Bash / Shell", "software_data", r"bash|shell\s+script\w*|powershell"),
    ("Ngôn ngữ Lập trình & Truy vấn", "VBA", "software_data", r"vba"),
    ("Ngôn ngữ Lập trình & Truy vấn", "HTML5", "software_data", r"html5?"),
    ("Ngôn ngữ Lập trình & Truy vấn", "CSS3", "software_data", r"css3?"),
    ("Ngôn ngữ Lập trình & Truy vấn", "SASS / LESS", "software_data", r"sass|scss|\bless\b"),
    ("Ngôn ngữ Lập trình & Truy vấn", "XML / XSLT", "software_data", r"xml|xslt"),
    ("Ngôn ngữ Lập trình & Truy vấn", "JSON", "software_data", r"json"),
    # 2. Framework, Web & Kiến trúc Phần mềm
    ("Framework, Web & Kiến trúc Phần mềm", ".NET Framework / .NET Core", "software_data", r"\.net(?:\s+framework|\s+core)?|dotnet"),
    ("Framework, Web & Kiến trúc Phần mềm", "ASP.NET MVC", "software_data", r"asp\.?\s*net\s+mvc"),
    ("Framework, Web & Kiến trúc Phần mềm", "ASP.NET Web API", "software_data", r"asp\.?\s*net\s+web\s+api|web\s+api\s+2?"),
    ("Framework, Web & Kiến trúc Phần mềm", "ASP.NET / Classic ASP", "software_data", r"asp\.?\s*net|classic\s+asp"),
    ("Framework, Web & Kiến trúc Phần mềm", "Entity Framework", "software_data", r"entity\s+framework"),
    ("Framework, Web & Kiến trúc Phần mềm", "WCF Services", "software_data", r"wcf(?:\s+services?)?"),
    ("Framework, Web & Kiến trúc Phần mềm", "WinForms / WPF", "software_data", r"(?:\.net\s+)?winforms|windows\s+forms|wpf"),
    ("Framework, Web & Kiến trúc Phần mềm", "Spring Boot / JavaFX", "software_data", r"spring(?:\s+boot|\s+mvc)?|javafx|hibernate"),
    ("Framework, Web & Kiến trúc Phần mềm", "Node.js / Express", "software_data", r"node\.?\s*js|express\.?\s*js|nestjs"),
    ("Framework, Web & Kiến trúc Phần mềm", "FastAPI / Django / Flask", "software_data", r"fastapi|django|flask"),
    ("Framework, Web & Kiến trúc Phần mềm", "React / Next.js", "software_data", r"react(?:\.?js)?|next\.?\s*js"),
    ("Framework, Web & Kiến trúc Phần mềm", "Angular / AngularJS", "software_data", r"angularjs|angular"),
    ("Framework, Web & Kiến trúc Phần mềm", "Vue.js", "software_data", r"vue(?:\.?js)?|nuxt"),
    ("Framework, Web & Kiến trúc Phần mềm", "jQuery / AJAX", "software_data", r"jquery|ajax|breezejs"),
    ("Framework, Web & Kiến trúc Phần mềm", "Bootstrap / Tailwind", "software_data", r"bootstrap|tailwind(?:\s+css)?"),
    ("Framework, Web & Kiến trúc Phần mềm", "Kendo UI / Infragistics", "software_data", r"kendo\s*ui|infragistics(?:\s+netadvantage)?"),
    ("Framework, Web & Kiến trúc Phần mềm", "RESTful API / GraphQL", "software_data", r"restful|rest\s+apis?|graphql|grpc"),
    ("Framework, Web & Kiến trúc Phần mềm", "Microservices", "software_data", r"microservices?"),
    ("Framework, Web & Kiến trúc Phần mềm", "OOP & Design Patterns", "software_data", r"oop|object[\s-]oriented|design\s+patterns?|lập\s+trình\s+hướng\s+đối\s+tượng"),
    ("Framework, Web & Kiến trúc Phần mềm", "MVC Architecture", "software_data", r"\bmvc\b"),
    ("Framework, Web & Kiến trúc Phần mềm", "Repository Pattern", "software_data", r"repository\s+pattern"),
    ("Framework, Web & Kiến trúc Phần mềm", "Dependency Injection (IoC)", "software_data", r"dependency\s+injection|\bioc\b"),
    ("Framework, Web & Kiến trúc Phần mềm", "AutoMapper / NLog", "software_data", r"automapper|nlog|log4net|serilog"),
    ("Framework, Web & Kiến trúc Phần mềm", "WebSphere / Tuxedo Middleware", "software_data", r"websphere|tuxedo|\bmiddleware\b"),
    ("Framework, Web & Kiến trúc Phần mềm", "SDLC (Vòng đời phần mềm)", "software_data", r"sdlc|software\s+development\s+lifecycle|vòng\s+đời\s+phát\s+triển"),
    ("Framework, Web & Kiến trúc Phần mềm", "GUI / UI Design", "software_data", r"gui\s+design|ui/ux|figma"),
    # 3. Cơ sở Dữ liệu, Dữ liệu lớn & BI
    ("Cơ sở Dữ liệu, Phân tích & BI", "Microsoft SQL Server", "software_data", r"sql\s+server|ms\s+sql"),
    ("Cơ sở Dữ liệu, Phân tích & BI", "PostgreSQL", "software_data", r"postgresql|postgres"),
    ("Cơ sở Dữ liệu, Phân tích & BI", "MySQL / MariaDB", "software_data", r"mysql|mariadb"),
    ("Cơ sở Dữ liệu, Phân tích & BI", "Oracle Database", "software_data", r"oracle(?:\s+database|\s+10g|\s+11g|\s+12c|\s+19c|\s+sql\s+developer)?"),
    ("Cơ sở Dữ liệu, Phân tích & BI", "Microsoft Access", "software_data", r"ms\s+access|microsoft\s+access"),
    ("Cơ sở Dữ liệu, Phân tích & BI", "MongoDB / NoSQL / Redis", "software_data", r"mongodb|nosql|redis|elasticsearch"),
    ("Cơ sở Dữ liệu, Phân tích & BI", "Stored Procedures & Triggers", "software_data", r"stored\s+procedures?|triggers?"),
    ("Cơ sở Dữ liệu, Phân tích & BI", "Window Functions & Indexing", "software_data", r"window\s+functions?|complex\s+joins?|indexing"),
    ("Cơ sở Dữ liệu, Phân tích & BI", "HADR / Failover Clustering", "software_data", r"hadr|failover\s+clustering|log\s+shipping|database\s+mirroring"),
    ("Cơ sở Dữ liệu, Phân tích & BI", "ETL Pipelines", "software_data", r"\betl\b"),
    ("Cơ sở Dữ liệu, Phân tích & BI", "SSIS (Integration Services)", "software_data", r"ssis|sql\s+server\s+integration\s+services|data\s+quality\s+services|\bdqs\b"),
    ("Cơ sở Dữ liệu, Phân tích & BI", "SSRS / Crystal Reports", "software_data", r"ssrs|reporting\s+services|crystal\s+reports"),
    ("Cơ sở Dữ liệu, Phân tích & BI", "SSAS (Analysis Services)", "software_data", r"ssas|analysis\s+services"),
    ("Cơ sở Dữ liệu, Phân tích & BI", "Power BI", "software_data", r"power\s*bi"),
    ("Cơ sở Dữ liệu, Phân tích & BI", "DAX & Power Query", "software_data", r"\bdax\b|power\s+query|power\s+pivot"),
    ("Cơ sở Dữ liệu, Phân tích & BI", "Tableau / Looker", "software_data", r"tableau|looker"),
    ("Cơ sở Dữ liệu, Phân tích & BI", "Data Modeling & Data Warehousing", "software_data", r"data\s+model\w*|mô\s+hình\s+hóa\s+dữ\s+liệu|data\s+warehous\w*|kho\s+dữ\s+liệu|snowflake|bigquery|\bdbt\b"),
    ("Cơ sở Dữ liệu, Phân tích & BI", "Data Analysis & Data Mining", "software_data", r"data\s+analysis|phân\s+tích\s+dữ\s+liệu|data\s+mining|khai\s+phá\s+dữ\s+liệu|rapidminer|xlminer"),
    ("Cơ sở Dữ liệu, Phân tích & BI", "pandas / NumPy / Spark", "software_data", r"pandas|numpy|pyspark|apache\s+spark|airflow|kafka"),
    ("Cơ sở Dữ liệu, Phân tích & BI", "Machine Learning / AI", "software_data", r"machine\s+learning|deep\s+learning|(?<!khoa\s)học\s+máy(?!\s+tính)|học\s+sâu|trí\s+tuệ\s+nhân\s+tạo|pytorch|tensorflow|scikit-learn|\bnlp\b"),
    # 4. Cloud, DevOps, Hệ thống & Kiểm thử (QA)
    ("Cloud, DevOps, Hệ thống & Kiểm thử", "AWS", "software_data", r"\baws\b|amazon\s+web\s+services"),
    ("Cloud, DevOps, Hệ thống & Kiểm thử", "Microsoft Azure", "software_data", r"azure"),
    ("Cloud, DevOps, Hệ thống & Kiểm thử", "Google Cloud (GCP)", "software_data", r"\bgcp\b|google\s+cloud"),
    ("Cloud, DevOps, Hệ thống & Kiểm thử", "Docker / Kubernetes", "software_data", r"docker|kubernetes|\bk8s\b"),
    ("Cloud, DevOps, Hệ thống & Kiểm thử", "CI/CD & DevOps", "software_data", r"ci/cd|devops|jenkins|github\s+actions|gitlab\s+ci|terraform|ansible"),
    ("Cloud, DevOps, Hệ thống & Kiểm thử", "Git / GitHub / GitLab", "software_data", r"\bgit\b|github|gitlab"),
    ("Cloud, DevOps, Hệ thống & Kiểm thử", "Team Foundation Server (TFS)", "software_data", r"team\s+foundation\s+server|\btfs\b|visual\s+source\s*safe"),
    ("Cloud, DevOps, Hệ thống & Kiểm thử", "Visual Studio / VS Code", "software_data", r"visual\s+studio(?:\s+code)?|vs\s+code"),
    ("Cloud, DevOps, Hệ thống & Kiểm thử", "IIS / Nginx / Web Server", "software_data", r"\biis\b|nginx|apache\s+http"),
    ("Cloud, DevOps, Hệ thống & Kiểm thử", "Linux / UNIX", "software_data", r"linux|unix|ubuntu|fedora|centos"),
    ("Cloud, DevOps, Hệ thống & Kiểm thử", "IBM Mainframe / AS400", "software_data", r"mainframe|as400|as/400"),
    ("Cloud, DevOps, Hệ thống & Kiểm thử", "Unit & Integration Testing", "software_data", r"unit\s+test\w*|integration\s+test\w*|kiểm\s+thử\s+đơn\s+vị|kiểm\s+thử\s+tích\s+hợp|pytest|junit"),
    ("Cloud, DevOps, Hệ thống & Kiểm thử", "System, Functional & Regression Testing", "software_data", r"system\s+testing|functional\s+testing|regression\s+testing|database\s+testing|kiểm\s+thử\s+hệ\s+thống|kiểm\s+thử\s+hồi\s+quy"),
    ("Cloud, DevOps, Hệ thống & Kiểm thử", "UAT (Kiểm thử chấp nhận)", "software_data", r"\buat\b|user\s+acceptance\s+testing|kiểm\s+thử\s+chấp\s+nhận"),
    ("Cloud, DevOps, Hệ thống & Kiểm thử", "Test Plan, Strategy & RTM", "software_data", r"test\s+plan\w*|test\s+strateg\w*|test\s+cases?|ma\s+trận\s+truy\s+vết|\brtm\b"),
    ("Cloud, DevOps, Hệ thống & Kiểm thử", "Automation Testing (Selenium/Playwright)", "software_data", r"selenium|playwright|cypress|postman|jmeter"),
    ("Cloud, DevOps, Hệ thống & Kiểm thử", "HP ALM / Quality Center / Bugzilla", "software_data", r"hp\s+alm|hp\s+quality\s+center|quality\s+center|bugzilla|jira"),
    ("Cloud, DevOps, Hệ thống & Kiểm thử", "Debugging & Troubleshooting", "software_data", r"debugging|troubleshooting|xử\s+lý\s+sự\s+cố"),
    # 5. Kế toán, Kiểm toán, Tài chính & ERP
    ("Kế toán, Kiểm toán, Tài chính & ERP", "Sổ cái tổng hợp (General Ledger)", "accounting_finance", r"general\s+ledger|sổ\s+cái"),
    ("Kế toán, Kiểm toán, Tài chính & ERP", "Bút toán nhật ký (Journal Entries)", "accounting_finance", r"journal\s+entr\w*|bút\s+toán"),
    ("Kế toán, Kiểm toán, Tài chính & ERP", "Công nợ phải trả (Accounts Payable)", "accounting_finance", r"accounts?\s+payable|công\s+nợ\s+phải\s+trả|tài\s+khoản\s+phải\s+trả"),
    ("Kế toán, Kiểm toán, Tài chính & ERP", "Công nợ phải thu (Accounts Receivable)", "accounting_finance", r"accounts?\s+receivable|công\s+nợ\s+phải\s+thu|tài\s+khoản\s+phải\s+thu"),
    ("Kế toán, Kiểm toán, Tài chính & ERP", "Trích trước & Tài sản cố định (Accruals & Fixed Assets)", "accounting_finance", r"accruals?|fixed\s+assets?|tài\s+sản\s+cố\s+định|trích\s+trước"),
    ("Kế toán, Kiểm toán, Tài chính & ERP", "Đối chiếu Ngân hàng & Tài khoản", "accounting_finance", r"bank\s+reconciliation\w*|account\s+reconciliation\w*|đối\s+chiếu\s+ngân\s+hàng|đối\s+chiếu\s+tài\s+khoản|đối\s+soát"),
    ("Kế toán, Kiểm toán, Tài chính & ERP", "Khóa sổ cuối kỳ (Month-End Close)", "accounting_finance", r"month[\s-]end\s+clos\w*|khóa\s+sổ\s+cuối|đóng\s+sổ\s+cuối|quyết\s+toán\s+cuối"),
    ("Kế toán, Kiểm toán, Tài chính & ERP", "Báo cáo Tài chính (Financial Statements)", "accounting_finance", r"financial\s+report\w*|financial\s+statements?|báo\s+cáo\s+tài\s+chính|bảng\s+cân\s+đối\s+kế\s+toán"),
    ("Kế toán, Kiểm toán, Tài chính & ERP", "Phân tích & Mô hình Tài chính", "accounting_finance", r"financial\s+analysis|financial\s+model\w*|phân\s+tích\s+tài\s+chính|mô\s+hình\s+tài\s+chính"),
    ("Kế toán, Kiểm toán, Tài chính & ERP", "Ngân sách & Dự báo (Budgeting & Forecasting)", "accounting_finance", r"budget\w*|forecast\w*|ngân\s+sách|dự\s+báo\s+tài\s+chính"),
    ("Kế toán, Kiểm toán, Tài chính & ERP", "Ghi sổ & Kế toán giá thành (Bookkeeping / Cost)", "accounting_finance", r"bookkeep\w*|cost\s+accounting|ghi\s+sổ|hạch\s+toán|kế\s+toán\s+chi\s+phí|kế\s+toán\s+giá\s+thành"),
    ("Kế toán, Kiểm toán, Tài chính & ERP", "Kê khai & Quyết toán Thuế", "accounting_finance", r"tax\s+returns?|tax\s+preparation|sales\s+(?:&|and)\s+use\s+tax|kê\s+khai\s+thuế|quyết\s+toán\s+thuế|tờ\s+khai\s+thuế|báo\s+cáo\s+thuế"),
    ("Kế toán, Kiểm toán, Tài chính & ERP", "Bảng lương (Payroll)", "accounting_finance", r"payroll|bảng\s+lương|tính\s+lương"),
    ("Kế toán, Kiểm toán, Tài chính & ERP", "Kiểm toán & Kiểm soát nội bộ", "accounting_finance", r"auditing|internal\s+controls?|kiểm\s+toán|kiểm\s+soát\s+nội\s+bộ"),
    ("Kế toán, Kiểm toán, Tài chính & ERP", "Chuẩn mực GAAP / IFRS / VAS", "accounting_finance", r"gaap|ifrs|\bvas\b"),
    ("Kế toán, Kiểm toán, Tài chính & ERP", "SAP / JD Edwards (JDE)", "accounting_finance", r"\bsap\b|jd\s+edwards|\bjde\b"),
    ("Kế toán, Kiểm toán, Tài chính & ERP", "PeopleSoft / NetSuite / Workday", "accounting_finance", r"peoplesoft|netsuite|workday|dynamics\s+365|odoo|\bcams\b"),
    ("Kế toán, Kiểm toán, Tài chính & ERP", "QuickBooks / MISA / Phần mềm Thuế", "accounting_finance", r"quick\s*books|misa|turbotax|ultra\s*tax|drake"),
    # 6. Kỹ thuật Điện – Điện tử, Cơ khí & Xây dựng
    ("Kỹ thuật Điện – Điện tử, Cơ khí & Xây dựng", "Thiết kế Tủ điện & Mạch động lực", "engineering_trades", r"tủ\s+bảng\s+điều\s+khiển|mạch\s+động\s+lực|control\s+panels?|power\s+distribution|phân\s+phối\s+điện"),
    ("Kỹ thuật Điện – Điện tử, Cơ khí & Xây dựng", "Sơ đồ Nguyên lý & Đấu nối Điện", "engineering_trades", r"electrical\s+schematics?|sơ\s+đồ\s+nguyên\s+lý|electrical\s+wiring|đấu\s+nối\s+dây"),
    ("Kỹ thuật Điện – Điện tử, Cơ khí & Xây dựng", "PLC / SCADA / HMI", "engineering_trades", r"\bplc\b|scada|\bhmi\b"),
    ("Kỹ thuật Điện – Điện tử, Cơ khí & Xây dựng", "Thiết kế Mạch in PCB / PCBA (Altium)", "engineering_trades", r"altium(?:\s+designer)?|pcba|\bpcb\b|mạch\s+in"),
    ("Kỹ thuật Điện – Điện tử, Cơ khí & Xây dựng", "Mô phỏng Mạch PSPICE / SPICE", "engineering_trades", r"pspice|ltspice"),
    ("Kỹ thuật Điện – Điện tử, Cơ khí & Xây dựng", "Hệ thống Nhúng & Vi điều khiển (AVR/ARM)", "engineering_trades", r"embedded\s+systems?|hệ\s+thống\s+nhúng|firmware|vi\s+điều\s+khiển|microcontrollers?|\bavr\b|\barm\b|arduino|raspberry\s+pi|fpga|verilog|vhdl"),
    ("Kỹ thuật Điện – Điện tử, Cơ khí & Xây dựng", "LabVIEW & Thu thập Dữ liệu (NI PXI)", "engineering_trades", r"labview|ni\s+pxi"),
    ("Kỹ thuật Điện – Điện tử, Cơ khí & Xây dựng", "SolidWorks / SolidWorks Electrical", "engineering_trades", r"solidworks(?:\s+electrical)?"),
    ("Kỹ thuật Điện – Điện tử, Cơ khí & Xây dựng", "AutoCAD / Revit / MicroStation", "engineering_trades", r"autocad|revit|microstation"),
    ("Kỹ thuật Điện – Điện tử, Cơ khí & Xây dựng", "Đo kiểm, Hàn mạch & Hiệu chuẩn (Oscilloscope)", "engineering_trades", r"oscilloscope|máy\s+hiện\s+sóng|calibration|hiệu\s+chuẩn|\bsmd\b|through-hole"),
    ("Kỹ thuật Điện – Điện tử, Cơ khí & Xây dựng", "Tiêu chuẩn Công nghiệp (UL 508A / IEC / NEC / OSHA)", "engineering_trades", r"ul\s*508a|iec\s*60079|\bnec\b|nfpa|osha"),
    ("Kỹ thuật Điện – Điện tử, Cơ khí & Xây dựng", "Bảo trì Phòng ngừa & HVAC", "engineering_trades", r"preventive\s+maintenance|bảo\s+trì\s+phòng\s+ngừa|hvac"),
    # 7. Nghiệp vụ, Quản trị Dự án & Vận hành
    ("Nghiệp vụ, Quản trị Dự án & Vận hành", "Agile / Scrum / Kanban", "business_operations", r"agile|scrum|kanban"),
    ("Nghiệp vụ, Quản trị Dự án & Vận hành", "Quản lý Dự án (Project Management)", "business_operations", r"project\s+management|quản\s+lý\s+dự\s+án"),
    ("Nghiệp vụ, Quản trị Dự án & Vận hành", "Phân tích Nghiệp vụ & Yêu cầu (BA)", "business_operations", r"requirements?\s+definition|requirements?\s+gathering|business\s+analysis|phân\s+tích\s+nghiệp\s+vụ|thu\s+thập\s+yêu\s+cầu|use\s+case"),
    ("Nghiệp vụ, Quản trị Dự án & Vận hành", "Cải tiến Quy trình & Quản trị Chất lượng", "business_operations", r"process\s+improvement|cải\s+tiến\s+quy\s+trình|iqms|rcsa|six\s+sigma"),
    ("Nghiệp vụ, Quản trị Dự án & Vận hành", "Quản lý Tồn kho & Điểm đặt hàng (Inventory)", "business_operations", r"inventory\s+management|inventory\s+control|inventory\s+replenishment|reorder[\s-]point|quản\s+lý\s+hàng\s+tồn\s+kho|kiểm\s+soát\s+hàng\s+tồn\s+kho|tồn\s+kho"),
    ("Nghiệp vụ, Quản trị Dự án & Vận hành", "Phân tích Bán lẻ, POS & KPI Thương mại", "sales_service", r"\bpos\b|kpi\s+reporting|kpi\s+dashboard|trading\s+scorecards?|retail\s+operations|chuỗi\s+bán\s+lẻ"),
    ("Nghiệp vụ, Quản trị Dự án & Vận hành", "Chuỗi cung ứng, Kho vận & Thu mua", "business_operations", r"supply\s+chain|warehouse|procurement|chuỗi\s+cung\s+ứng|kho\s+vận|thu\s+mua"),
    ("Nghiệp vụ, Quản trị Dự án & Vận hành", "Chăm sóc Khách hàng & CRM / Salesforce", "sales_service", r"customer\s+service|customer\s+relationships?|salesforce|chăm\s+sóc\s+khách\s+hàng|retail\s+sales"),
    ("Nghiệp vụ, Quản trị Dự án & Vận hành", "Đào tạo Người dùng & Tài liệu Kỹ thuật", "business_operations", r"user\s+training|technical\s+documentation|testing\s+&\s+documentation"),
    # 8. Công cụ Văn phòng & Cộng tác
    ("Công cụ Văn phòng & Cộng tác", "Microsoft Excel nâng cao", "administration", r"microsoft\s+excel|ms\s+excel|excel\s+nâng\s+cao|excel\s+skills"),
    ("Công cụ Văn phòng & Cộng tác", "Pivot Tables & XLOOKUP / VLOOKUP", "administration", r"pivot\s+tables?|xlookup|vlookup"),
    ("Công cụ Văn phòng & Cộng tác", "Microsoft Office (Word, PowerPoint, Outlook)", "administration", r"microsoft\s+office|ms\s+office|powerpoint|outlook"),
    ("Công cụ Văn phòng & Cộng tác", "Microsoft Visio / SharePoint", "administration", r"visio|sharepoint|confluence"),
]

_COMPILED_RICH_SKILLS = [
    (cat, label, fam, re.compile(r"(?<![\w+#])(?:" + pat + r")(?![\w+#])", re.I))
    for cat, label, fam, pat in _RICH_SKILL_SPECS
]

_CERTIFICATION_SPECS = [
    ("Certified Scrum Master (CSM)", r"certified\s+scrum\s+master|\bcsm\b"),
    ("Certified Software Development Professional (CSDP)", r"certified\s+software\s+development\s+professional|\bcsdp\b"),
    ("ISTQB Certified Tester", r"istqb"),
    ("Six Sigma", r"(?:lean\s+)?six\s+sigma"),
    ("PMP (Project Management Professional)", r"\bpmp\b|project\s+management\s+professional"),
    ("CPA (Certified Public Accountant)", r"\bcpa\b|certified\s+public\s+accountant|kế\s+toán\s+viên\s+công\s+chứng"),
    ("ACCA / CFA", r"\bacca\b|\bcfa\b"),
    ("AWS Certified", r"aws\s+certified"),
    ("Microsoft / Azure Certified", r"(?:microsoft|azure)\s+certified|\bmcsd\b|\bmcsa\b"),
    ("Cisco CCNA / CCNP", r"ccna|ccnp"),
    ("CompTIA / CISSP / CISA", r"comptia|cissp|cisa"),
    ("Chứng nhận An toàn OSHA / UL 508A / IEC 60079", r"osha\s*\d*|ul\s*508a|iec\s*60079"),
    ("IELTS / TOEIC", r"ielts(?:\s+\d(?:\.\d)?)?|toeic(?:\s+\d{3})?"),
    ("JLPT / HSK", r"jlpt\s*n[1-5]|\bhsk\s*[1-6]"),
]
_COMPILED_CERTS = [(label, re.compile(r"(?<![\w+#])(?:" + pat + r")(?![\w+#])", re.I)) for label, pat in _CERTIFICATION_SPECS]

_SECTION_SPECS = [
    ("Tóm tắt chuyên môn", r"(?im)^\s*(?:tóm\s+tắt(?:\s+chuyên\s+môn|\s+công\s+việc)?|mục\s+tiêu\s+nghề\s+nghiệp|professional\s+profile|professional\s+summary|summary|profile)\b"),
    ("Kỹ năng chuyên môn", r"(?im)^\s*(?:kỹ\s+năng(?:\s+chuyên\s+môn|\s+kỹ\s+thuật)?|điểm\s+nổi\s+bật|technical\s+skills|technical\s+profile|skills|highlights|core\s+competencies)\b"),
    ("Kinh nghiệm làm việc", r"(?im)^\s*(?:kinh\s+nghiệm(?:\s+làm\s+việc)?|lịch\s+sử\s+công\s+việc|work\s+experience|professional\s+experience|experience|work\s+history)\b"),
    ("Dự án tiêu biểu", r"(?im)^\s*(?:dự\s+án(?:\s+tiêu\s+biểu|\s+nổi\s+bật)?|selected\s+.*projects?|projects?)\b"),
    ("Học vấn", r"(?im)^\s*(?:học\s+vấn(?:\s*&\s*chứng\s+chỉ)?|bằng\s+cấp|education(?:\s+and\s+certifications?)?)\b"),
    ("Chứng chỉ", r"(?im)^\s*(?:chứng\s+chỉ|certifications?|licenses?)\b"),
]
_COMPILED_SECTIONS = [(label, re.compile(pat)) for label, pat in _SECTION_SPECS]

_ROLE_NOUN_RE = re.compile(
    r"\b(?:software\s+engineer\w*|engineer\w*|developer\w*|analyst\w*|accountant\w*|auditor\w*|controller|"
    r"bookkeeper|managers?|directors?|consultants?|advisors?|specialists?|coordinators?|technicians?|"
    r"electricians?|administrators?|architects?|scientists?|designers?|associates?|representatives?|"
    r"supervisor|foreman|intern)\b"
    r"|(?:kỹ\s+sư|lập\s+trình\s+viên|chuyên\s+viên|nhà\s+phân\s+tích|nhà\s+khoa\s+học|nhân\s+viên|quản\s+lý|"
    r"trưởng\s+phòng|trưởng\s+nhóm|giám\s+đốc|điều\s+phối\s+viên|kế\s+toán(?:\s+viên|\s+trưởng|\s+thuế|\s+tổng\s+hợp)?|"
    r"kiểm\s+toán\s+viên|kỹ\s+thuật\s+viên|thợ\s+điện|quản\s+đốc|thực\s+tập\s+sinh|trợ\s+lý|kiến\s+trúc\s+sư)",
    re.I,
)
_ROLE_REJECT_RE = re.compile(
    r"(?:\b(?:công\s+ty|tập\s+đoàn|đại\s+học|trường|university|college|institute|corporation|corp\.?|inc\.?|llc|ltd\.?|"
    r"tóm\s+tắt|kỹ\s+năng|kinh\s+nghiệm\s+làm\s+việc|học\s+vấn|chứng\s+chỉ|mục\s+tiêu|hồ\s+sơ\s+giả\s+lập|"
    r"summary|work\s+experience|professional\s+experience|professional\s+profile|technical\s+skills|technical\s+profile|"
    r"education|highlights|fictional\s+resume|graduated|tốt\s+nghiệp|thành\s+thạo|chuyên\s+sâu\s+trên|"
    r"cử\s+nhân|thạc\s+sĩ|tiến\s+sĩ|bachelor|master|associate\s+of)\b)",
    re.I,
)
_EN_MONTHS = {
    "jan": 1, "january": 1, "feb": 2, "february": 2, "mar": 3, "march": 3,
    "apr": 4, "april": 4, "may": 5, "jun": 6, "june": 6, "jul": 7, "july": 7,
    "aug": 8, "august": 8, "sep": 9, "sept": 9, "september": 9,
    "oct": 10, "october": 10, "nov": 11, "november": 11, "dec": 12, "december": 12,
}
_DATE_SPAN_RE = re.compile(
    r"^\s*(?:(?P<m1>\d{1,2})/(?P<y1>(?:19|20)\d{2})|(?P<em1>Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|"
    r"Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\s+(?P<ey1>(?:19|20)\d{2}))"
    r"\s*(?:-|–|—|to|đến)\s*"
    r"(?:(?P<m2>\d{1,2})/(?P<y2>(?:19|20)\d{2})|(?P<em2>Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|"
    r"Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\s+(?P<ey2>(?:19|20)\d{2})|"
    r"(?P<now>Present|Current|Hiện\s+tại|Nay))\s*$",
    re.I,
)
_DEGREE_LINE_RE = re.compile(
    r"(?:^\s*(?:cử\s+nhân|thạc\s+sĩ|tiến\s+sĩ|cao\s+đẳng|bằng\s+kỹ\s+sư|"
    r"bachelor(?:'s)?(?:\s+of\b)?|master(?:'s)?(?:\s+of\b)?|b\.?sc\.?\b|m\.?sc\.?\b|\bmba\b|ph\.?d\.?\b|"
    r"associate\s+of\s+(?:arts|science)|associate\s+degree)\b[^\n]{0,120})",
    re.I,
)
_SPOKEN_LANG_SPECS = [
    ("Tiếng Anh", r"tiếng\s+anh|anh\s+văn|ielts|toeic|toefl|bilingual\s+english"),
    ("Tiếng Nhật", r"tiếng\s+nhật|nhật\s+ngữ|jlpt"),
    ("Tiếng Trung", r"tiếng\s+trung|tiếng\s+hoa|\bhsk\b|mandarin"),
    ("Tiếng Hàn", r"tiếng\s+hàn|topik"),
    ("Tiếng Pháp", r"tiếng\s+pháp|delf"),
    ("Tiếng Tây Ban Nha (Spanish)", r"bilingual\s+.*spanish|fluent\s+in\s+spanish"),
]
_COMPILED_SPOKEN = [(label, re.compile(pat, re.I)) for label, pat in _SPOKEN_LANG_SPECS]


def _clean_role_candidate(line: str) -> str | None:
    stripped = line.strip().lstrip("•-*· ").strip()
    if not stripped or stripped.endswith(".") or ":" in stripped:
        return None
    # Strip trailing tenure / company segments separated by "|", "—" or " - "
    head = re.split(r"\s*\|\s*|\s+—\s+|\s+–\s+", stripped, maxsplit=1)[0].strip()
    head = re.sub(r"\s*\(continued\)\s*$", "", head, flags=re.I).strip()
    if len(head) < 5 or len(head) > 92 or head.count("(") != head.count(")"):
        return None
    words = head.split()
    if not (2 <= len(words) <= 14):
        return None
    if re.search(r"\b(?:19|20)\d{2}\b|\b\d+\s*(?:năm|years?|yrs?)\b", head, re.I):
        return None
    if _ROLE_REJECT_RE.search(head) or not _ROLE_NOUN_RE.search(head):
        return None
    return head


def _parse_date_span_years(line: str) -> tuple[int, int] | None:
    m = _DATE_SPAN_RE.match(line.strip())
    if not m:
        return None
    if m.group("m1"):
        sm, sy = int(m.group("m1")), int(m.group("y1"))
    else:
        sm, sy = _EN_MONTHS[m.group("em1").casefold()[:3]], int(m.group("ey1"))
    if m.group("now"):
        em, ey = 12, 2026
    elif m.group("m2"):
        em, ey = int(m.group("m2")), int(m.group("y2"))
    else:
        em, ey = _EN_MONTHS[m.group("em2").casefold()[:3]], int(m.group("ey2"))
    start_idx = sy * 12 + max(1, min(12, sm))
    end_idx = ey * 12 + max(1, min(12, em))
    if end_idx < start_idx:
        return None
    return start_idx, end_idx


def _merge_month_intervals(intervals: list[tuple[int, int]]) -> float | None:
    if not intervals:
        return None
    ordered = sorted(intervals)
    merged = [list(ordered[0])]
    for s, e in ordered[1:]:
        if s <= merged[-1][1] + 1:
            merged[-1][1] = max(merged[-1][1], e)
        else:
            merged.append([s, e])
    total_months = sum(max(1, e - s) for s, e in merged)
    return round(total_months / 12.0, 1)


def extract_rich_cv_features(raw_text: str, base_profile: dict | None = None) -> dict:
    """Extract categorized, PII-safe occupational features for UI inspection without touching ML ranking."""
    cleaned = clean_cv_text(raw_text)
    if not cleaned.strip():
        return {}
    prof = base_profile if base_profile is not None else bilingual_profile(cleaned, "cv")
    lang, _ = detect_lang(cleaned)
    has_ascii_tech = bool(re.search(r"\b(?:SQL|Python|Java|C#|ASP\.NET|Power\s*BI|SAP|Excel|Agile|Scrum|API)\b", cleaned, re.I))
    language_label = (
        "Tiếng Việt (kèm thuật ngữ chuyên ngành)"
        if (lang == "vi" and has_ascii_tech)
        else ("Tiếng Việt" if lang == "vi" else "Tiếng Anh")
    )

    # 1. Categorized rich skills + canonical fallback coverage
    grouped: dict[str, list[str]] = defaultdict(list)
    seen_skill_keys: set[str] = set()
    family_votes: Counter = Counter()
    for f in prof["titles"]:
        family_votes[f["family"]] += 3
    for f in prof["skills"]:
        family_votes[f["family"]] += 1

    low_cleaned = cleaned.casefold()
    for cat, label, fam, rx in _COMPILED_RICH_SKILLS:
        m = rx.search(low_cleaned)
        if not m:
            continue
        if label == "Microsoft Excel nâng cao" and re.match(r"\s+(?:in|at|as)\b", low_cleaned[m.end() : m.end() + 12]):
            continue
        grouped[cat].append(label)
        seen_skill_keys.add(label.casefold())
        family_votes[fam] += 1

    # Ensure every canonical ML skill is accounted for in total count / groups without bilingual duplication
    for f in prof["skills"]:
        term = f["term"]
        t_low = term.casefold()
        if any(t_low in k or k in t_low for k in seen_skill_keys) or any(
            rx.search(t_low) for _, _, _, rx in _COMPILED_RICH_SKILLS
        ):
            continue
        cat = _FALLBACK_FAMILY_CATEGORY.get(f["family"], "Nghiệp vụ, Quản trị Dự án & Vận hành")
        pretty = term.upper() if len(term) <= 4 and term.isalpha() else term.title()
        grouped[cat].append(pretty)
        seen_skill_keys.add(t_low)

    category_order = [
        "Ngôn ngữ Lập trình & Truy vấn",
        "Framework, Web & Kiến trúc Phần mềm",
        "Cơ sở Dữ liệu, Phân tích & BI",
        "Cloud, DevOps, Hệ thống & Kiểm thử",
        "Kế toán, Kiểm toán, Tài chính & ERP",
        "Kỹ thuật Điện – Điện tử, Cơ khí & Xây dựng",
        "Nghiệp vụ, Quản trị Dự án & Vận hành",
        "Công cụ Văn phòng & Cộng tác",
    ]
    skill_groups = [
        {"category": cat, "skills": grouped[cat]}
        for cat in category_order
        if grouped.get(cat)
    ]
    total_skills_count = sum(len(g["skills"]) for g in skill_groups)

    # 2. Dominant family & active subroles
    primary_family = family_votes.most_common(1)[0][0] if family_votes else None
    subrole_hits = [
        (key, len(rx.findall(cleaned)))
        for key, rx in BILINGUAL_SUBROLES.items()
    ]
    active_subroles = [
        SUBROLE_LABELS_VI[k]
        for k, cnt in sorted(subrole_hits, key=lambda item: (-item[1], item[0]))
        if cnt > 0
    ][:4]

    # 3. Specific roles & dated work history (converted to years, never exposing calendar years)
    raw_lines = [ln.strip() for ln in cleaned.splitlines() if ln.strip()]
    lines: list[str] = []
    skip_next = False
    for idx, ln in enumerate(raw_lines):
        if skip_next:
            skip_next = False
            continue
        if ln.count("(") > ln.count(")") and idx + 1 < len(raw_lines) and ")" in raw_lines[idx + 1] and len(raw_lines[idx + 1]) <= 40:
            lines.append(f"{ln} {raw_lines[idx + 1]}")
            skip_next = True
        else:
            lines.append(ln)
    specific_roles: list[str] = []
    seen_roles: set[str] = {f["term"].casefold() for f in prof["titles"]}
    existing_exp_roles = {
        f["role"].casefold() for f in prof["experience"] if f.get("role")
    }
    work_history: list[dict] = []
    seen_wh: set[tuple[str, float]] = set()
    month_intervals: list[tuple[int, int]] = []

    for idx, ln in enumerate(lines):
        role_cand = _clean_role_candidate(ln)
        if role_cand and role_cand.casefold() not in seen_roles:
            seen_roles.add(role_cand.casefold())
            specific_roles.append(role_cand)

        span = _parse_date_span_years(ln)
        if span is not None:
            month_intervals.append(span)
            yrs = round(max(1, span[1] - span[0]) / 12.0, 1)
            prev_role = _clean_role_candidate(lines[idx - 1]) if idx >= 1 else None
            if prev_role and prev_role.casefold() not in existing_exp_roles:
                wh_key = (prev_role.casefold(), yrs)
                if wh_key not in seen_wh:
                    seen_wh.add(wh_key)
                    work_history.append({"role": prev_role, "years": yrs})

    # 4. Education (scrub any remaining 4-digit graduation years) & certifications & spoken languages
    education: list[str] = []
    seen_edu: set[str] = set()
    for ln in lines:
        if re.search(r"\b(?:kinh\s+nghiệm|years?\s+of\s+experience|seeking)\b", ln, re.I):
            continue
        m = _DEGREE_LINE_RE.match(ln)
        if not m:
            continue
        deg = m.group(0)
        deg = re.sub(r"\s*[|•—–-]\s*(?:tốt\s+nghiệp|graduated)[^|•\n]*", "", deg, flags=re.I)
        deg = re.sub(r"\b(?:tốt\s+nghiệp|graduated|class\s+of)\s*:?\s*(?:19|20)?\d{0,4}\b", "", deg, flags=re.I)
        deg = re.sub(r"\(\s*(?:19|20)\d{2}\s*\)", "", deg)
        deg = re.sub(r"\b(?:19|20)\d{2}\b", "", deg)
        deg = " ".join(deg.strip(" |—–-•,;").split())
        if len(deg) >= 8 and deg.casefold() not in seen_edu:
            seen_edu.add(deg.casefold())
            education.append(deg)

    certifications = [label for label, rx in _COMPILED_CERTS if rx.search(cleaned)]
    spoken_languages = [label for label, rx in _COMPILED_SPOKEN if rx.search(cleaned)]
    detected_sections = [label for label, rx in _COMPILED_SECTIONS if rx.search(cleaned)]

    # 5. Total experience & seniority hint
    overall_vals = [float(f["years"]) for f in prof["experience"] if f.get("scope") == "_overall" and not f.get("role")]
    role_vals = [float(f["years"]) for f in prof["experience"] if f.get("role")]
    merged_span_years = _merge_month_intervals(month_intervals)
    if overall_vals:
        total_years = round(max(overall_vals), 1)
    elif merged_span_years:
        total_years = merged_span_years
    elif role_vals:
        total_years = round(sum(role_vals), 1)
    elif prof["experience"]:
        total_years = round(max(float(f["years"]) for f in prof["experience"]), 1)
    else:
        total_years = None

    has_mgmt = bool(BILINGUAL_CV_MGR_RE.search(cleaned))
    has_senior_kw = bool(re.search(r"\b(?:senior|lead|principal|cao\s+cấp|chính|trưởng\s+nhóm)\b", cleaned[:500], re.I))
    has_intern_kw = bool(re.search(r"\b(?:intern|thực\s+tập\s+sinh|fresher)\b", cleaned[:350], re.I))
    if has_mgmt and (total_years is None or total_years >= 5):
        seniority_hint = "Senior / Quản lý"
    elif (total_years is not None and total_years >= 5) or has_senior_kw:
        seniority_hint = "Senior"
    elif total_years is not None and total_years >= 2:
        seniority_hint = "Middle"
    elif has_intern_kw:
        seniority_hint = "Intern / Fresher"
    elif total_years is not None:
        seniority_hint = "Junior"
    else:
        seniority_hint = None

    word_count = len(cleaned.split())
    canonical_titles_count = len({f["term"] for f in prof["titles"]})
    total_feature_count = (
        canonical_titles_count
        + len(specific_roles)
        + total_skills_count
        + len(prof["experience"])
        + len(work_history)
        + len(education)
        + len(certifications)
        + len(active_subroles)
    )

    return {
        "overview": {
            "language": lang,
            "language_label": language_label,
            "primary_family": primary_family,
            "primary_family_label": FAMILY_LABELS_VI.get(primary_family),
            "subroles": active_subroles,
            "has_management": has_mgmt,
            "total_years": total_years,
            "seniority_hint": seniority_hint,
            "word_count": word_count,
            "detected_sections": detected_sections,
            "total_feature_count": total_feature_count,
            "pii_filtered": True,
        },
        "specific_roles": specific_roles[:8],
        "skill_groups": skill_groups,
        "total_skills_count": total_skills_count,
        "work_history": work_history[:8],
        "education": education[:5],
        "certifications": certifications,
        "spoken_languages": spoken_languages,
    }
