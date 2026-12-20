"""Clean and normalize the Kaggle Vietnam Jobs dataset (nguyenchitinh/vietnam-jobs-dataset).

Input : data/vietnam-jobs/raw/jobs.csv (download with kagglehub, see docs/vietnam-matching.md)
Output: data/vietnam-jobs/prepared/{jobs.jsonl, jobs.csv, summary.json}

Every output row keeps the raw values next to the normalized ones so each decision can be audited.
Demographic requirements (age, gender, appearance) found in free text are flagged and removed from the
text used for matching; city and salary are kept as metadata only, never put into `jd_text`.
"""

import argparse
import csv
import hashlib
import json
import re
import unicodedata
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "vietnam-jobs" / "raw" / "jobs.csv"
OUT = ROOT / "data" / "vietnam-jobs" / "prepared"
RAW_SHA256 = "bfe16f30601afe0ff3f1ba0d0baa19ac4fabb07f96c60e7350ef22b87e4cd01d"
USD_TO_MILLION_VND = 0.025  # fixed assumption: 1 USD = 25.000 VND; only used for the salary metadata column
MAX_PLAUSIBLE_MIN_YEARS = 15  # "35 - 01 năm", "27 - 35 năm" are almost certainly ages or broken ranges


# ---------------------------------------------------------------- text helpers
def clean(text: str) -> str:
    text = unicodedata.normalize("NFC", text or "").lower().replace(" ", " ")
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    return re.sub(r"[ \t]+", " ", text).strip()


def fold(text: str) -> str:
    """Accent-insensitive key: 'Đắk Lắk' -> 'dak lak'."""
    text = unicodedata.normalize("NFD", clean(text).replace("đ", "d"))
    text = "".join(c for c in text if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9]+", " ", text).strip()


def dedupe(items):
    seen, out = set(), []
    for item in items:
        if item and item not in seen:
            seen.add(item)
            out.append(item)
    return out


# ---------------------------------------------------------------- demographics
# "nam"/"nữ" is also part of places (nam định, nam từ liêm, miền nam, việt nam) and of "nữ hộ sinh" (midwife),
# so a bare word only counts as gender when the context says so.
_NOT_GENDER_AFTER = r"(?!\s*(?:định|từ liêm|bộ|hải|bình|đà|việt|cn|trung|hộ sinh|phi|mỹ|á|sơn|phòng|kỳ|cực|sách)\b)"
_GENDER_NOUNS = (r"nhân viên|cộng tác viên|ctv|bán hàng|lễ tân|tạp vụ|bảo vệ|phụ|giúp việc|kỹ thuật viên|công nhân|"
                 r"thu ngân|tư vấn|kinh doanh|nhân sự|trợ lý|thư ký|sale|sales|telesale|kế toán|lao động|phục vụ|"
                 r"pg|mc|người mẫu|lái xe|tài xế|giáo viên|kỹ sư|chuyên viên|quản lý")
DEMOGRAPHIC_PATTERNS = {
    "age": re.compile(
        r"(?:độ\s*)?tuổi\s*(?:từ\s*)?:?\s*\d{2}(?:\s*(?:-|–|đến)\s*\d{2})?(?:\s*tuổi)?"
        r"|(?:từ\s*|dưới\s*|trên\s*|không quá\s*)?\d{2}\s*(?:(?:-|–|đến)\s*\d{2}\s*)?tuổi"
    ),
    "gender": re.compile(
        r"giới\s*tính\s*:?\s*(?:nam|nữ|lgbt)?(?:\s*(?:,|/|hoặc|và)\s*(?:nam|nữ|lgbt))*"
        r"|\b(?:ưu tiên(?:\s+tuyển)?|chỉ tuyển|chỉ nhận|tuyển|yêu cầu)\s+(?:ứng viên\s+)?(?:nam|nữ)\b" + _NOT_GENDER_AFTER +
        r"(?:\s*(?:giới|/\s*nữ|hoặc\s*nữ|và\s*nữ))?"
        r"|\b(?:nam|nữ)\s*(?:/|hoặc|và|,)\s*(?:nam|nữ)\b"
        r"|\b(?:nam|nữ)\s+giới\b"
        r"|(?:^|(?<=[\s(,]))(?:nam|nữ)(?=\s+(?:" + _GENDER_NOUNS + r")\b)"
        r"|(?<=viên)\s+(?:nam|nữ)\b" + _NOT_GENDER_AFTER
    ),
    "appearance": re.compile(r"ngoại\s*hình(?:\s*(?:ưa nhìn|khá|tốt|sáng))?|chiều\s*cao\s*(?:từ\s*)?\d+\S*|cân\s*nặng"),
}


def demographic_flags(text: str) -> list[str]:
    return [name for name, pattern in DEMOGRAPHIC_PATTERNS.items() if pattern.search(text)]


def scrub_demographics(text: str) -> str:
    """Remove demographic requirement phrases from a short field (title, a skill term)."""
    for pattern in DEMOGRAPHIC_PATTERNS.values():
        text = pattern.sub(" ", text)
    text = re.sub(r"\(\s*\)|\s+(?:và|hoặc)\s*$", " ", text)
    return re.sub(r"\s+", " ", text).strip(" ,-/:")


def strip_demographic_lines(text: str) -> str:
    """Drop whole lines/clauses that state demographic requirements."""
    parts = re.split(r"\n|(?<=[.;])\s+", text)
    return "\n".join(p for p in parts if p.strip() and not demographic_flags(p)).strip()


# ---------------------------------------------------------------- experience
NO_REQUIREMENT = {"không yêu cầu", "chưa có kinh nghiệm", "không yêu cầu kinh nghiệm", "không cần kinh nghiệm"}
NUM = r"(-?\d+(?:[.,]\d+)?)"


def _num(value: str) -> float:
    number = float(value.replace(",", "."))
    return int(number) if number.is_integer() else number


def parse_experience(raw: str) -> dict:
    """Return {min, max, status, note}; years are floats/ints, max None = open ended.

    status: required | none | invalid | missing
    """
    text = clean(raw)
    head, _, note = text.partition("\n")
    head = head.strip(" .-·•")
    result = {"min": None, "max": None, "status": "missing", "note": note.strip()}
    if not head or head == "error":
        return result
    if head in NO_REQUIREMENT:
        return {**result, "min": 0, "max": None, "status": "none"}
    patterns = [
        (rf"^{NUM}\s*-\s*{NUM}\s*năm$", lambda a, b: (a, b)),
        (rf"^(?:trên|từ|hơn|ít nhất|tối thiểu)\s*{NUM}\s*năm$", lambda a: (a, None)),
        (rf"^(?:dưới|lên đến|tối đa|đến)\s*{NUM}\s*năm$", lambda a: (0, a)),
        (rf"^{NUM}\s*năm$", lambda a: (a, None)),
    ]
    for pattern, build in patterns:
        match = re.match(pattern, head)
        if match:
            low, high = build(*(_num(g) for g in match.groups()))
            low = max(low, 0)
            if high is not None:
                high = max(high, 0)
            if (high is not None and low > high) or low > MAX_PLAUSIBLE_MIN_YEARS:
                return {**result, "status": "invalid"}
            status = "none" if low == 0 and high in (0, None) else "required"
            return {**result, "min": low, "max": high, "status": status}
    return {**result, "status": "invalid"}


# ---------------------------------------------------------------- level / type
LEVELS = [  # (keyword, tier). 0 intern/fresher, 1 staff, 2 lead/supervisor, 3 manager/expert, 4 director+
    ("thực tập", 0), ("sinh viên", 0), ("mới tốt nghiệp", 0),
    ("cộng tác viên", 1), ("nhân viên", 1), ("chuyên viên", 1),
    ("trưởng nhóm", 2), ("giám sát", 2), ("quản lý nhóm", 2),
    ("trưởng phòng", 3), ("phó phòng", 3), ("trưởng, phó phòng", 3), ("quản lý cấp trung", 3), ("chuyên gia", 3),
    ("quản lý cấp cao", 4), ("phó giám đốc", 4), ("tổng giám đốc", 4), ("giám đốc", 4),
]
LEVEL_NAMES = {0: "intern_fresher", 1: "staff", 2: "lead_supervisor", 3: "manager", 4: "director"}


def parse_level(raw: str) -> dict:
    text = clean(raw)
    tiers = sorted({tier for key, tier in LEVELS if key in text})
    if not tiers and re.fullmatch(r"quản lý( , giám sát)?", text):
        tiers = [3] if text == "quản lý" else [2, 3]
    if not tiers:
        return {"level_min": None, "level_max": None, "level": None}
    return {"level_min": tiers[0], "level_max": tiers[-1], "level": LEVEL_NAMES[tiers[0]]}


JOB_TYPES = [
    ("full_time", ("full-time", "toàn thời gian", "nhân viên chính thức")),
    ("part_time", ("part-time", "bán thời gian")),
    ("internship", ("thực tập",)),
    ("seasonal_freelance", ("thời vụ", "nghề tự do", "tạm thời")),
    ("contract", ("hợp đồng",)),
]


def parse_job_type(raw: str) -> list[str]:
    text = clean(raw)
    types = [name for name, keys in JOB_TYPES if any(k in text for k in keys)]
    return types or (["other"] if text and text != "error" else [])


# ---------------------------------------------------------------- location
PROVINCES = {
    "north": ["hà nội", "hải phòng", "quảng ninh", "bắc ninh", "bắc giang", "hải dương", "hưng yên", "hà nam",
              "nam định", "thái bình", "ninh bình", "vĩnh phúc", "phú thọ", "thái nguyên", "bắc kạn", "cao bằng",
              "lạng sơn", "tuyên quang", "hà giang", "lào cai", "yên bái", "điện biên", "lai châu", "sơn la",
              "hòa bình"],
    "central": ["thanh hóa", "nghệ an", "hà tĩnh", "quảng bình", "quảng trị", "thừa thiên huế", "đà nẵng",
                "quảng nam", "quảng ngãi", "bình định", "phú yên", "khánh hòa", "ninh thuận", "bình thuận",
                "kon tum", "gia lai", "đắk lắk", "đắk nông", "lâm đồng"],
    "south": ["hồ chí minh", "bình dương", "đồng nai", "bà rịa - vũng tàu", "tây ninh", "bình phước", "long an",
              "tiền giang", "bến tre", "trà vinh", "vĩnh long", "đồng tháp", "an giang", "kiên giang", "cần thơ",
              "hậu giang", "sóc trăng", "bạc liêu", "cà mau"],
}
REGION = {p: region for region, provinces in PROVINCES.items() for p in provinces}
# Cities, districts and spellings seen in the data -> province. Keys are accent-folded.
PLACE_ALIASES = {
    "ha hoi": "hà nội", "hanoi": "hà nội", "ha noi": "hà nội",
    "ho chi minh city": "hồ chí minh", "ho chi minh": "hồ chí minh", "tp hcm": "hồ chí minh", "hcm": "hồ chí minh",
    "sai gon": "hồ chí minh", "dist": "hồ chí minh",
    "vung tau": "bà rịa - vũng tàu", "ba ria vung tau": "bà rịa - vũng tàu", "ba ria": "bà rịa - vũng tàu",
    "hue": "thừa thiên huế", "phu vang": "thừa thiên huế", "da nang": "đà nẵng",
    "dak lak": "đắk lắk", "daklak": "đắk lắk", "buon ma thuot": "đắk lắk", "bmt": "đắk lắk", "dak nong": "đắk nông",
    "thanh hoa": "thanh hóa", "hoa binh": "hòa bình", "khanh hoa": "khánh hòa", "bac can": "bắc kạn",
    "bien hoa": "đồng nai", "long khanh": "đồng nai", "nhon trach": "đồng nai", "long thanh": "đồng nai",
    "thong nhat": "đồng nai", "amata": "đồng nai",
    "thu dau mot": "bình dương", "di an": "bình dương", "thuan an": "bình dương", "ben cat": "bình dương",
    "tan uyen": "bình dương", "phu loi": "bình dương", "bd": "bình dương",
    "nha trang": "khánh hòa", "ha long": "quảng ninh", "my tho": "tiền giang", "cai lay": "tiền giang",
    "phan thiet": "bình thuận", "quy nhon": "bình định", "hoi an": "quảng nam", "phu ly": "hà nam",
    "duy tien": "hà nam", "phu quoc": "kiên giang", "duc hoa": "long an", "can giuoc": "long an",
    "trang bang": "tây ninh", "hoa thanh": "tây ninh", "hai an": "hải phòng", "kien an": "hải phòng",
    "hai chau": "đà nẵng", "lien chieu": "đà nẵng", "hoa cuong": "đà nẵng", "co do": "cần thơ",
    "thuan thanh": "bắc ninh", "bn": "bắc ninh", "van lam": "hưng yên", "yen my": "hưng yên",
    "kim dong": "hưng yên", "binh xuyen": "vĩnh phúc", "hau loc": "thanh hóa", "phu luong": "thái nguyên",
    "hai ha": "quảng ninh",
    # Hà Nội districts / landmarks
    "cau giay": "hà nội", "thanh xuan": "hà nội", "long bien": "hà nội", "bac tu liem": "hà nội",
    "nam tu liem": "hà nội", "hoang mai": "hà nội", "dong da": "hà nội", "ba dinh": "hà nội", "ha dong": "hà nội",
    "hai ba trung": "hà nội", "thanh tri": "hà nội", "hoan kiem": "hà nội", "tay ho": "hà nội",
    "co nhue": "hà nội", "phu xuyen": "hà nội", "hoai duc": "hà nội", "me linh": "hà nội", "ung hoa": "hà nội",
    "cat linh": "hà nội", "trung hoa": "hà nội", "dich vong": "hà nội", "nguyen chi thanh": "hà nội",
    "pham van dong": "hà nội", "thuy khue": "hà nội", "nguyen xien": "hà nội", "dan phuong": "hà nội",
    "quoc oai": "hà nội",
    # TP.HCM districts / landmarks
    "thu duc": "hồ chí minh", "tan binh": "hồ chí minh", "binh tan": "hồ chí minh", "phu nhuan": "hồ chí minh",
    "go vap": "hồ chí minh", "binh thanh": "hồ chí minh", "tan phu": "hồ chí minh", "hoc mon": "hồ chí minh",
    "binh chanh": "hồ chí minh", "cu chi": "hồ chí minh", "hiep binh phuoc": "hồ chí minh",
    "linh trung": "hồ chí minh", "tan chanh hiep": "hồ chí minh", "an phu an khanh": "hồ chí minh",
}
DISTRICT_NUMBER = re.compile(r"\b(quan|q|dist|district)\s*(\d{1,2})\b")
NATIONWIDE = ("toan quoc", "viet nam", "vietnam", "toan tinh", "toan khu vuc", "tat ca cac", "mien bac",
              "mien nam", "mien trung", "tay nguyen", "dong nam bo")
ABROAD = ("nuoc ngoai", "nhat ban", "quoc te", "han quoc", "dai loan")
REMOTE = ("online", "tai nha", "remote")
_PROVINCE_KEYS = sorted(((fold(p), p) for p in REGION), key=lambda kv: -len(kv[0]))
_ALIAS_KEYS = sorted(PLACE_ALIASES.items(), key=lambda kv: -len(kv[0]))


def parse_city(raw: str) -> dict:
    key = f" {fold(raw)} "
    province = None
    if key.strip():
        province = next((p for k, p in _PROVINCE_KEYS if f" {k} " in key), None)
        province = province or next((p for k, p in _ALIAS_KEYS if f" {k} " in key), None)
        if province is None and DISTRICT_NUMBER.search(key):
            province = "hồ chí minh"  # numbered districts ("quận 7", "q12", "dist 1") only exist in TP.HCM
    if province:
        return {"province": province, "region": REGION[province], "location_kind": "province"}
    for kind, keys in (("nationwide", NATIONWIDE), ("abroad", ABROAD), ("remote", REMOTE)):
        if any(f" {k} " in key for k in keys):
            return {"province": None, "region": None, "location_kind": kind}
    return {"province": None, "region": None, "location_kind": "unknown" if key.strip() else "missing"}


# ---------------------------------------------------------------- skills / fields / title
TERM_FIXES = {
    "qc)": "quản lý chất lượng (qa/qc)", "quản lý chất lượng (qa": "quản lý chất lượng (qa/qc)",
    "qc": "quản lý chất lượng (qa/qc)", "qa": "quản lý chất lượng (qa/qc)",
    "biên": "biên phiên dịch", "phiên dịch": "biên phiên dịch",
}


def split_terms(raw: str, split_dash: bool = False) -> list[str]:
    """Comma list -> cleaned terms. `split_dash` also breaks 'bán hàng - kinh doanh' into atomic fields."""
    terms = []
    for part in re.split(r"[,;\n]", clean(raw)):
        pieces = re.split(r"\s+-\s+", part) if split_dash else [part]
        for piece in pieces:
            piece = scrub_demographics(piece.strip(" .-•·"))
            term = TERM_FIXES.get(piece, piece)
            if term.count("(") != term.count(")"):
                term = term.replace("(", " ").replace(")", " ")
            term = re.sub(r"\s+", " ", term).strip()
            if term and term != "error" and len(term) > 1:
                terms.append(term)
    return dedupe(terms)


TITLE_NOISE = re.compile(
    r"\s+(thu nhập|lương|lcb|phỏng vấn|không yêu cầu|làm việc tại|tại\s|đi làm ngay|tuyển gấp|upto|up to|từ \d|"
    r"hot\b|hấp dẫn|\d+\s*(triệu|tr|k)\b|\d+(\s+\d+)?\s*tr\b).*$"
)
TITLE_PREFIX = re.compile(r"^((hot|gấp|urgent)\s*[-:!]*\s*)?((cần\s*)?tuyển( dụng)?( gấp)?\s*[-:]?\s*)?")


def clean_title(raw: str) -> str:
    text = re.sub(r"[\[\]{}()|!*#\"]+", " ", clean(raw))
    text = scrub_demographics(re.sub(r"\s+", " ", text).strip(" -:,."))
    text = TITLE_PREFIX.sub("", text)
    stripped = True
    while stripped:  # "bắc ninh lào cai chuyên viên ..." -> "chuyên viên ..."
        stripped = False
        for province in REGION:
            if text.startswith(province + " ") and len(text) > len(province) + 8:
                text, stripped = text[len(province):].strip(" -:,."), True
                break
    shorter = TITLE_NOISE.sub("", text).strip(" -:,.")
    return shorter if len(shorter) >= 3 else text


# ---------------------------------------------------------------- salary
def parse_salary(row: dict) -> dict:
    try:
        low, high = float(row.get("salary_min") or 0), float(row.get("salary_max") or 0)
    except ValueError:
        low = high = 0.0
    rate = USD_TO_MILLION_VND if clean(row.get("unit", "")) == "usd" else 1.0
    low_m, high_m = (round(low * rate, 2) or None), (round(high * rate, 2) or None)
    if low_m and high_m and low_m > high_m:
        low_m, high_m = high_m, low_m
    return {"salary_min_m_vnd": low_m, "salary_max_m_vnd": high_m}


# ---------------------------------------------------------------- composition
def experience_label(exp: dict) -> str:
    if exp["status"] == "none":
        return "không yêu cầu kinh nghiệm"
    if exp["status"] != "required":
        return ""
    low, high = exp["min"], exp["max"]
    if high is None:
        return f"từ {low} năm kinh nghiệm"
    if low == 0:
        return f"tối đa {high} năm kinh nghiệm"
    return f"{low} - {high} năm kinh nghiệm" if low != high else f"{low} năm kinh nghiệm"


LEVEL_TEXT = {0: "thực tập sinh / mới tốt nghiệp", 1: "nhân viên / chuyên viên", 2: "trưởng nhóm / giám sát",
              3: "trưởng phòng / quản lý", 4: "giám đốc / quản lý cấp cao"}


def compose_jd_text(job: dict) -> str:
    """Matching text built only from job-relevant fields: no city, salary or demographic requirement."""
    lines = [f"Vị trí: {job['title']}"]
    if job["level_min"] is not None:
        lines.append(f"Cấp bậc: {LEVEL_TEXT[job['level_min']]}")
    if label := experience_label(job["experience"]):
        lines.append(f"Kinh nghiệm: {label}")
    if job["skills"]:
        lines.append("Kỹ năng: " + ", ".join(job["skills"]))
    if job["fields"]:
        lines.append("Lĩnh vực: " + ", ".join(job["fields"]))
    if job["experience_note_clean"]:
        lines.append("Yêu cầu khác: " + job["experience_note_clean"].replace("\n", "; "))
    return "\n".join(lines)


def normalize(row: dict) -> dict:
    exp = parse_experience(row.get("experience", ""))
    demo_source = " \n".join([row.get("experience", ""), row.get("job_title", ""), row.get("skills", "")])
    job = {
        "title_raw": clean(row.get("job_title", "")),
        "title": clean_title(row.get("job_title", "")),
        "job_types": parse_job_type(row.get("job_type", "")),
        **parse_level(row.get("position_level", "")),
        "experience_raw": clean(row.get("experience", "")),
        "experience": {k: exp[k] for k in ("min", "max", "status")},
        "experience_note_clean": strip_demographic_lines(exp["note"]),
        "demographic_flags": demographic_flags(clean(demo_source)),
        "skills": split_terms(row.get("skills", "")),
        "fields": split_terms(row.get("job_fields", ""), split_dash=True),
        "city_raw": clean(row.get("city", "")),
        **parse_city(row.get("city", "")),
        "salary_raw": clean(row.get("salary", "")),
        **parse_salary(row),
    }
    job["jd_text"] = compose_jd_text(job)
    return job


def dedupe_key(job: dict) -> str:
    parts = [job["title_raw"], ",".join(job["job_types"]), str(job["level_min"]), job["experience_raw"],
             "|".join(job["skills"]), "|".join(job["fields"]), job["city_raw"], job["salary_raw"]]
    return hashlib.sha1("\x1f".join(parts).encode("utf-8")).hexdigest()


# ---------------------------------------------------------------- main
def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def run(raw: Path, out: Path) -> dict:
    digest = sha256(raw)
    if digest != RAW_SHA256:
        raise SystemExit(f"Unexpected SHA-256 for {raw}: {digest}")
    csv.field_size_limit(1 << 30)
    with raw.open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))

    jobs, counts, dropped = {}, Counter(), Counter()
    for index, row in enumerate(rows, start=2):  # line number of the record start (header = 1), approximate
        job = normalize(row)
        if not job["title"]:
            dropped["empty_title"] += 1
            continue
        key = dedupe_key(job)
        counts[key] += 1
        if key not in jobs:
            jobs[key] = {"job_id": key[:16], "source_row": index - 1, **job}
    for key, job in jobs.items():
        job["duplicate_count"] = counts[key]

    out.mkdir(parents=True, exist_ok=True)
    ordered = sorted(jobs.values(), key=lambda j: j["source_row"])
    with (out / "jobs.jsonl").open("w", encoding="utf-8") as handle:
        for job in ordered:
            handle.write(json.dumps(job, ensure_ascii=False) + "\n")
    flat_columns = ["job_id", "source_row", "duplicate_count", "title", "title_raw", "level", "level_min",
                    "level_max", "job_types", "exp_min", "exp_max", "exp_status", "experience_raw", "skills",
                    "fields", "province", "region", "location_kind", "city_raw", "salary_min_m_vnd",
                    "salary_max_m_vnd", "demographic_flags", "jd_text"]
    with (out / "jobs.csv").open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=flat_columns)
        writer.writeheader()
        for job in ordered:
            writer.writerow({
                **{c: job.get(c) for c in flat_columns},
                "exp_min": job["experience"]["min"], "exp_max": job["experience"]["max"],
                "exp_status": job["experience"]["status"],
                **{c: " | ".join(job[c]) for c in ("job_types", "skills", "fields", "demographic_flags")},
            })

    summary = build_summary(rows, ordered, dropped, digest)
    (out / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    return summary


def build_summary(rows, jobs, dropped, digest) -> dict:
    n = len(jobs)

    def share(count):
        return {"count": count, "share": round(count / n, 4) if n else 0}

    unknown_cities = Counter(j["city_raw"] for j in jobs if j["location_kind"] == "unknown")
    return {
        "source": {"dataset": "nguyenchitinh/vietnam-jobs-dataset", "file": "jobs.csv", "sha256": digest,
                   "raw_rows": len(rows)},
        "dropped": dict(dropped),
        "unique_jobs": n,
        "removed_duplicates": len(rows) - sum(dropped.values()) - n,
        "experience_status": dict(Counter(j["experience"]["status"] for j in jobs)),
        "level": dict(Counter(str(j["level"]) for j in jobs)),
        "job_types": dict(Counter(t for j in jobs for t in j["job_types"])),
        "location_kind": dict(Counter(j["location_kind"] for j in jobs)),
        "region": dict(Counter(str(j["region"]) for j in jobs)),
        "top_provinces": Counter(j["province"] for j in jobs if j["province"]).most_common(15),
        "top_unknown_city_values": unknown_cities.most_common(25),
        "coverage": {
            "has_skills": share(sum(bool(j["skills"]) for j in jobs)),
            "has_fields": share(sum(bool(j["fields"]) for j in jobs)),
            "has_level": share(sum(j["level_min"] is not None for j in jobs)),
            "has_salary": share(sum(bool(j["salary_min_m_vnd"] or j["salary_max_m_vnd"]) for j in jobs)),
            "title_changed_by_cleaning": share(sum(j["title"] != j["title_raw"] for j in jobs)),
        },
        "demographic_requirements": {
            flag: share(sum(flag in j["demographic_flags"] for j in jobs)) for flag in DEMOGRAPHIC_PATTERNS
        },
        "unique_skills": len({s for j in jobs for s in j["skills"]}),
        "unique_fields": len({f for j in jobs for f in j["fields"]}),
        "top_skills": Counter(s for j in jobs for s in j["skills"]).most_common(30),
        "top_fields": Counter(f for j in jobs for f in j["fields"]).most_common(40),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--raw", type=Path, default=RAW)
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args()
    summary = run(args.raw, args.out)
    print(json.dumps({k: summary[k] for k in ("unique_jobs", "removed_duplicates", "experience_status",
                                              "location_kind", "coverage", "demographic_requirements")},
                     ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
