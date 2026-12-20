"""Prepare real-dataset Vietnamese JDs (from unique_jds_translated_vi.csv) and 4 held-out Vietnamese test CV PDFs."""

from collections import Counter, defaultdict
import csv
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
PDF_DEMO_LIB = ROOT / ".tools" / "pdf-demo"
if PDF_DEMO_LIB.exists() and str(PDF_DEMO_LIB) not in sys.path:
    sys.path.insert(0, str(PDF_DEMO_LIB))

from scripts.bilingual_text import (  # noqa: E402
    BILINGUAL_ROLE_CUE,
    bilingual_profile,
    clean_jd_text,
    split_bilingual_clauses,
    unglue_bilingual,
)

TRANS_DIR = ROOT / "translation-data"
OUT_DIR = ROOT / "data" / "bilingual"
PDF_OUT_DIR = ROOT / "output" / "pdf"

# Four diverse held-out CVs from vi_test_500.csv across 4 professions (0% seen in training!)
HELDOUT_VI_CVS = [
    {
        "cv_id": "158",
        "filename": "heldout-vi-accountant-cv158.pdf",
        "full_name": "Trần Thu Phương",
        "headline": "Chuyên viên Kế toán & Báo cáo Tài chính",
        "email": "thuphuong.acc@example.vn",
        "phone": "0918 672 304",
        "location": "Quận 3, TP. Hồ Chí Minh",
    },
    {
        "cv_id": "443",
        "filename": "heldout-vi-qa-engineer-cv443.pdf",
        "full_name": "Phạm Quang Huy",
        "headline": "Chuyên viên Phân tích Kiểm thử Phần mềm Cao cấp (Senior QA)",
        "email": "quanghuy.qa@example.vn",
        "phone": "0937 814 526",
        "location": "Quận Cầu Giấy, Hà Nội",
    },
    {
        "cv_id": "110",
        "filename": "heldout-vi-electrical-engineer-cv110.pdf",
        "full_name": "Đặng Quốc Tuấn",
        "headline": "Kỹ sư Điện & Hệ thống Điều khiển Công nghiệp",
        "email": "quoctuan.ee@example.vn",
        "phone": "0975 309 641",
        "location": "TP. Thủ Đức, TP. Hồ Chí Minh",
    },
    {
        "cv_id": "192",
        "filename": "heldout-vi-data-analyst-cv192.pdf",
        "full_name": "Nguyễn Minh Khôi",
        "headline": "Chuyên viên Phân tích Dữ liệu & Phát triển SQL",
        "email": "minhkhoi.data@example.vn",
        "phone": "0903 458 219",
        "location": "Quận Hải Châu, Đà Nẵng",
    },
]

CANONICAL_VI_TITLES = {
    "staff accountant": "Chuyên viên Kế toán tổng hợp",
    "tax accountant": "Chuyên viên Kế toán thuế",
    "cost accountant": "Chuyên viên Kế toán giá thành",
    "project accountant": "Kế toán dự án",
    "plant accountant": "Kế toán nhà máy",
    "construction accountant": "Kế toán xây dựng",
    "accountant": "Chuyên viên Kế toán",
    "accounting manager": "Trưởng phòng Kế toán",
    "accounting assistant": "Trợ lý Kế toán",
    "financial analyst": "Chuyên viên Phân tích Tài chính",
    "controller": "Kiểm soát viên Tài chính",
    "bookkeeper": "Nhân viên Hạch toán Sổ sách",
    "auditor": "Chuyên viên Kiểm toán nội bộ",
    "backend developer": "Kỹ sư Phần mềm Backend",
    "frontend developer": "Kỹ sư Phần mềm Frontend",
    "full stack developer": "Kỹ sư Lập trình Full Stack",
    "software engineer": "Kỹ sư Phát triển Phần mềm",
    "software engineering manager": "Quản lý Kỹ thuật Phần mềm",
    "web developer": "Lập trình viên Web",
    "java developer": "Kỹ sư Lập trình Java",
    "sql developer": "Chuyên viên Phát triển SQL & Cơ sở dữ liệu",
    "database administrator": "Chuyên viên Quản trị Cơ sở dữ liệu (DBA)",
    "data engineer": "Kỹ sư Dữ liệu (Data Engineer)",
    "data analyst": "Chuyên viên Phân tích Dữ liệu (Data Analyst)",
    "data scientist": "Nhà Khoa học Dữ liệu (Data Scientist)",
    "quality assurance engineer": "Kỹ sư Kiểm thử Phần mềm (QA)",
    "quality assurance analyst": "Chuyên viên Phân tích Kiểm thử Phần mềm",
    "cloud engineer": "Kỹ sư Điện toán Đám mây (Cloud Engineer)",
    "devops engineer": "Kỹ sư DevOps & Hạ tầng",
    "systems analyst": "Chuyên viên Phân tích Hệ thống CNTT",
    "electrical engineer": "Kỹ sư Điện công nghiệp",
    "electrical design engineer": "Kỹ sư Thiết kế Hệ thống Điện",
    "electrical technician": "Kỹ thuật viên Điện",
    "electrical foreman": "Quản đốc Thi công Điện",
    "electrician": "Kỹ thuật viên Lắp đặt Điện",
    "electrical apprentice": "Thực tập sinh Kỹ thuật Điện",
    "electronics engineer": "Kỹ sư Điện tử",
    "controls engineer": "Kỹ sư Điều khiển & Tự động hóa",
    "automation engineer": "Kỹ sư Tự động hóa",
    "mechanical engineer": "Kỹ sư Cơ khí",
    "civil engineer": "Kỹ sư Xây dựng",
    "construction manager": "Quản lý Dự án Xây dựng",
    "project engineer": "Kỹ sư Dự án",
    "maintenance technician": "Kỹ thuật viên Bảo trì",
    "cad designer": "Chuyên viên Thiết kế AutoCAD",
    "pcb designer": "Kỹ sư Thiết kế Mạch in (PCB)",
    "business analyst": "Chuyên viên Phân tích Nghiệp vụ (Business Analyst)",
    "business systems analyst": "Chuyên viên Phân tích Hệ thống Kinh doanh",
    "project manager": "Quản lý Dự án (Project Manager)",
    "project coordinator": "Điều phối viên Dự án",
    "program manager": "Quản lý Chương trình",
    "product manager": "Quản lý Sản phẩm (Product Manager)",
    "operations manager": "Quản lý Vận hành",
    "procurement specialist": "Chuyên viên Thu mua & Cung ứng",
    "business intelligence analyst": "Chuyên viên Phân tích BI (Business Intelligence)",
    "sales associate": "Chuyên viên Tư vấn Bán hàng",
    "sales representative": "Chuyên viên Kinh doanh",
    "store manager": "Quản lý Cửa hàng",
    "account executive": "Chuyên viên Quản lý Khách hàng Doanh nghiệp",
    "customer service representative": "Chuyên viên Chăm sóc Khách hàng",
    "sales manager": "Trưởng phòng Kinh doanh",
    "administrative assistant": "Chuyên viên Hành chính Văn phòng",
    "executive assistant": "Trợ lý Ban Giám đốc",
    "office manager": "Quản lý Văn phòng",
    "data entry specialist": "Nhân viên Quản lý & Nhập dữ liệu",
    "research assistant": "Chuyên viên Hỗ trợ Nghiên cứu",
    "human resources specialist": "Chuyên viên Nhân sự",
}

VN_LOCATIONS = [
    "TP. Hồ Chí Minh",
    "Hà Nội",
    "Đà Nẵng",
    "TP. Hồ Chí Minh",
    "Hà Nội",
    "Bình Dương",
]


def extract_clean_vi_title(jd_id: str, raw_vi: str, raw_en: str, used_titles: set[str]) -> str:
    cleaned = clean_jd_text(raw_vi)
    # Use original English JD head title first to identify the true primary role reliably
    en_head_prof = bilingual_profile(raw_en[:450], "jd")
    en_full_prof = bilingual_profile(raw_en, "jd")
    vi_prof = bilingual_profile(cleaned[:500], "jd")

    base = None
    bad_title_prefix = re.compile(r"^(?:về\s|giới thiệu|tóm tắt|kỹ năng|yêu cầu|trách nhiệm|chúng tôi|tại\s)", re.I)
    for m in BILINGUAL_ROLE_CUE.finditer(cleaned[:450]):
        cand = " ".join((m.group(1) or m.group(2) or "").split()).strip(" -:,.;*()")
        cand = re.sub(r"\s*(?:Địa điểm|Chế độ|Location|Duration|Remote|W2|Req\s*#).*$", "", cand, flags=re.I).strip(" -:,.")
        if cand.count("(") != cand.count(")"):
            cand = re.sub(r"[()]", "", cand).strip()
        if 6 <= len(cand) <= 72 and any(ord(c) > 127 for c in cand) and not bad_title_prefix.search(cand):
            base = cand[0].upper() + cand[1:]
            break

    if not base:
        for prof in (en_head_prof, vi_prof, en_full_prof, bilingual_profile(cleaned, "jd")):
            if prof["titles"]:
                canon = prof["titles"][0]["term"]
                base = CANONICAL_VI_TITLES.get(canon, canon.title())
                break

    if not base:
        low_all = (raw_en + " " + cleaned).casefold()
        if "selenium" in low_all or "cucumber" in low_all or "qa" in low_all or "kiểm thử" in low_all:
            base = "Kỹ sư Kiểm thử Phần mềm Tự động (Automation QA)"
        elif "sql" in low_all or "data" in low_all or "dữ liệu" in low_all:
            base = "Chuyên viên Phân tích & Kỹ thuật Dữ liệu"
        else:
            base = "Chuyên viên Nghiệp vụ & Kỹ thuật Dự án"

    head_low = (raw_en[:240] + " " + cleaned[:240]).casefold()
    if ("senior" in head_low or "cao cấp" in head_low) and "cao cấp" not in base.casefold() and "trưởng" not in base.casefold():
        base = f"{base} Cao cấp"

    candidate_title = base
    if candidate_title.casefold() in used_titles:
        full_prof = bilingual_profile(cleaned, "jd")
        uniq_skills = []
        for f in full_prof["skills"]:
            label = f["term"].upper() if len(f["term"]) <= 4 else f["term"].title()
            if label not in uniq_skills and label.casefold() not in base.casefold():
                uniq_skills.append(label)
            if len(uniq_skills) == 2:
                break
        if uniq_skills:
            candidate_title = f"{base} ({', '.join(uniq_skills)})"
        if candidate_title.casefold() in used_titles:
            candidate_title = f"{base} · Nhóm {VN_LOCATIONS[int(jd_id) % len(VN_LOCATIONS)]} #{jd_id}"
    used_titles.add(candidate_title.casefold())
    return candidate_title[:155]


def split_sequential_description_requirements(raw_vi: str) -> tuple[str, str]:
    """Split sequentially WITHOUT reordering clauses so the full JD reading order stays 100% intact."""
    cleaned = clean_jd_text(raw_vi)
    clauses = split_bilingual_clauses(cleaned)
    if len(clauses) < 2:
        mid = max(30, len(cleaned) // 2)
        return cleaned[:mid].strip(), (cleaned[mid:].strip() or cleaned[:mid].strip())

    # Look for an explicit sequential requirement section boundary after the first clause; otherwise split at 55%
    req_start_re = re.compile(
        r"^(?:yêu cầu|trình độ|kỹ năng|kinh nghiệm cần có|qualifications|requirements|minimum qualifications)",
        re.I,
    )
    cut = None
    for idx in range(1, len(clauses)):
        if req_start_re.search(clauses[idx]):
            cut = idx
            break
    if cut is None:
        cut = max(1, min(len(clauses) - 1, int(round(len(clauses) * 0.55))))

    desc = "\n".join(clauses[:cut]).strip()
    reqs = "\n".join(clauses[cut:]).strip()
    return desc[:18000], reqs[:18000]


def infer_level_and_mode(raw_vi: str, jid_num: int) -> tuple[str, str, str]:
    cleaned = clean_jd_text(raw_vi)
    low = cleaned.casefold()
    prof = bilingual_profile(cleaned, "jd")
    req_yrs = max((f["years"] for f in prof["experience"] if f["status"] != "preferred"), default=0.0)

    if "thực tập" in low or "intern" in low:
        level = "Intern"
    elif "trưởng phòng" in low or "giám đốc" in low or "lead" in low or req_yrs >= 8:
        level = "Lead"
    elif "cao cấp" in low or "senior" in low or req_yrs >= 5:
        level = "Senior"
    elif req_yrs >= 2:
        level = "Middle"
    else:
        level = "Junior"

    if "remote" in low or "từ xa" in low or "tại nhà" in low:
        mode = "Remote"
    elif "hybrid" in low or "linh hoạt" in low:
        mode = "Hybrid"
    else:
        mode = "Onsite"

    location = "Remote" if mode == "Remote" else VN_LOCATIONS[jid_num % len(VN_LOCATIONS)]
    return level, mode, location


def render_heldout_vi_pdf(meta: dict, raw_vi_cv: str, out_path: Path) -> None:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.platypus import HRFlowable, Paragraph, SimpleDocTemplate, Spacer
    from xml.sax.saxutils import escape

    font_dir = Path("C:/Windows/Fonts")
    pdfmetrics.registerFont(TTFont("ArialVN", str(font_dir / "arial.ttf")))
    pdfmetrics.registerFont(TTFont("ArialVNBold", str(font_dir / "arialbd.ttf")))

    doc = SimpleDocTemplate(
        str(out_path),
        pagesize=A4,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=16 * mm,
        bottomMargin=16 * mm,
        title=f"{meta['full_name']} - {meta['headline']}",
    )

    st_name = ParagraphStyle("Name", fontName="ArialVNBold", fontSize=17, leading=21, textColor=colors.HexColor("#0F172A"))
    st_head = ParagraphStyle("Headline", fontName="ArialVNBold", fontSize=10.5, leading=14, textColor=colors.HexColor("#1D4ED8"), spaceAfter=3)
    st_contact = ParagraphStyle("Contact", fontName="ArialVN", fontSize=9, leading=13, textColor=colors.HexColor("#475569"))
    st_sec = ParagraphStyle("Sec", fontName="ArialVNBold", fontSize=10.5, leading=14, textColor=colors.HexColor("#0F172A"), spaceBefore=8, spaceAfter=3)
    st_body = ParagraphStyle("Body", fontName="ArialVN", fontSize=9.5, leading=13.8, textColor=colors.HexColor("#1E293B"), spaceAfter=3.5)

    story = [
        Paragraph(escape(meta["full_name"]), st_name),
        Paragraph(escape(meta["headline"]), st_head),
        Paragraph(
            escape(f"Email: {meta['email']}  |  Điện thoại: {meta['phone']}  |  Địa chỉ: {meta['location']}"),
            st_contact,
        ),
        Spacer(1, 3 * mm),
        HRFlowable(width="100%", thickness=0.8, color=colors.HexColor("#CBD5E1")),
        Spacer(1, 3 * mm),
    ]

    formatted = unglue_bilingual(raw_vi_cv)
    heading_re = re.compile(
        r"^(Tóm tắt(?: chuyên môn| thông tin| kinh nghiệm)?|Tổng quan về nghề nghiệp|Mục tiêu nghề nghiệp|"
        r"Kinh nghiệm(?: làm việc| chuyên nghiệp)?|Lịch sử công việc|Điểm nổi bật|Kỹ năng|Học vấn|Giáo dục|"
        r"Chứng chỉ|Thành tích.*)$",
        re.I,
    )
    for line in formatted.split("\n"):
        s = line.strip()
        if not s:
            continue
        if len(s) <= 45 and heading_re.match(s):
            story.append(Paragraph(escape(s.upper()), st_sec))
        else:
            story.append(Paragraph(escape(s), st_body))

    doc.build(story)


def main():
    csv.field_size_limit(1 << 28)
    vi_te = list(csv.DictReader((TRANS_DIR / "vi_test_500.csv").open(encoding="utf-8-sig")))
    vi_jds = {
        r["jd_id"]: r
        for r in csv.DictReader((TRANS_DIR / "unique_jds_translated_vi.csv").open(encoding="utf-8-sig"))
        if r["job_description_text_vi"].strip()
    }

    by_cv = defaultdict(list)
    for r in vi_te:
        by_cv[r["cv_id"]].append(r)

    # Include all labeled JDs for CV 158 (19), CV 110 (12), CV 192 (16), plus top 24 stratified JDs of CV 443 -> ~75 diverse real Vietnamese JDs!
    must_jd_ids = []
    for cid in ("158", "110", "192"):
        for r in by_cv[cid]:
            if r["jd_id"] in vi_jds and r["jd_id"] not in must_jd_ids:
                must_jd_ids.append(r["jd_id"])
    # For CV 443 (48 pairs), take 8 Good Fit, 8 Potential Fit, 8 No Fit so catalog stays balanced (~75 VI JDs total)
    c443_counts = Counter()
    for r in by_cv["443"]:
        if c443_counts[r["label"]] < 8 and r["jd_id"] in vi_jds and r["jd_id"] not in must_jd_ids:
            must_jd_ids.append(r["jd_id"])
            c443_counts[r["label"]] += 1

    extra_pool = [jid for jid in sorted(vi_jds, key=int) if jid not in must_jd_ids]
    family_buckets = defaultdict(list)
    for jid in extra_pool:
        prof = bilingual_profile(vi_jds[jid]["job_description_text_vi"], "jd")
        fam = prof["titles"][0]["family"] if prof["titles"] else (prof["skills"][0]["family"] if prof["skills"] else "other")
        family_buckets[fam].append(jid)

    selected_jds = list(must_jd_ids)
    round_idx = 0
    fams = sorted(family_buckets)
    while len(selected_jds) < 80 and fams:
        added_any = False
        for fam in fams:
            if round_idx < len(family_buckets[fam]) and len(selected_jds) < 80:
                selected_jds.append(family_buckets[fam][round_idx])
                added_any = True
        if not added_any:
            break
        round_idx += 1

    used_titles = set()
    fixtures = []
    for jid in selected_jds:
        row = vi_jds[jid]
        raw_vi = row["job_description_text_vi"]
        raw_en = row["job_description_text"]
        title = extract_clean_vi_title(jid, raw_vi, raw_en, used_titles)
        desc, reqs = split_sequential_description_requirements(raw_vi)
        level, work_mode, location = infer_level_and_mode(raw_vi, int(jid))
        fixtures.append(
            {
                "source_jd_id": f"vi:{jid}",
                "raw_jd_id": jid,
                "title": title,
                "description": desc,
                "requirements": reqs,
                "location": location,
                "level": level,
                "work_mode": work_mode,
                "salary": "",
            }
        )

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out_json = OUT_DIR / "vietnam-80-dataset-jobs.json"
    out_json.write_text(json.dumps(fixtures, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Prepared {len(fixtures)} sequential real-dataset Vietnamese JDs -> {out_json}")

    PDF_OUT_DIR.mkdir(parents=True, exist_ok=True)
    reference_manifest = {}
    jd_map_by_raw = {f["raw_jd_id"]: f for f in fixtures}
    for meta in HELDOUT_VI_CVS:
        cid = meta["cv_id"]
        raw_cv = by_cv[cid][0]["resume_text"]
        pdf_path = PDF_OUT_DIR / meta["filename"]
        render_heldout_vi_pdf(meta, raw_cv, pdf_path)
        labeled_pairs = [
            {"jd_id": r["jd_id"], "title": jd_map_by_raw[r["jd_id"]]["title"], "label": r["label"]}
            for r in by_cv[cid]
            if r["jd_id"] in jd_map_by_raw
        ]
        reference_manifest[cid] = {
            **meta,
            "pdf_path": str(pdf_path.relative_to(ROOT)),
            "label_counts": dict(Counter(p["label"] for p in labeled_pairs)),
            "pairs": labeled_pairs,
        }
        print(f"Generated {pdf_path.name} ({pdf_path.stat().st_size} bytes) | Labels in catalog: {reference_manifest[cid]['label_counts']}")

    (OUT_DIR / "heldout_vi_demo_manifest.json").write_text(
        json.dumps(reference_manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    main()
