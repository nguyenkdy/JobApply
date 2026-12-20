"""Assign an occupation family and a specific role to each Vietnamese job post.

Input : data/vietnam-jobs/prepared/jobs.jsonl (from scripts/vn_jobs_prepare.py)
Output: data/vietnam-jobs/prepared/{occupations.csv, occupations_summary.json}

Rules live in scripts/vn_occupations.tsv. Decision order for one job:
1. strong rule on the cleaned title (earliest match wins: the Vietnamese head noun comes first);
2. strong rules on the skill terms (majority vote, skills often list role names);
3. the job_fields column mapped to a family (role `<family>.other`);
4. weak rule on the title (generic words such as "kỹ thuật", "tư vấn", "quản lý");
otherwise `unknown`.

The family/role is also what the CV side will be classified with, so the same function works on CV text.
"""

import argparse
import csv
import json
import re
from collections import Counter
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RULES = Path(__file__).with_name("vn_occupations.tsv")
PREPARED = ROOT / "data" / "vietnam-jobs" / "prepared"

FAMILY_LABELS = {
    "sales": "Kinh doanh / bán hàng", "customer_service": "Chăm sóc khách hàng", "marketing": "Marketing",
    "accounting": "Kế toán / kiểm toán", "finance_banking": "Tài chính / ngân hàng", "hr": "Nhân sự",
    "admin_office": "Hành chính / văn phòng", "legal": "Pháp lý", "it_software": "IT phần mềm",
    "data_analytics": "Dữ liệu / phân tích", "it_infra": "IT hạ tầng / viễn thông",
    "design_creative": "Thiết kế / sáng tạo", "media_content": "Media / báo chí", "education": "Giáo dục",
    "translation": "Biên phiên dịch", "healthcare": "Y tế / dược", "beauty_spa": "Làm đẹp / spa",
    "construction": "Xây dựng", "mechanical_electrical": "Cơ khí / điện", "manufacturing_qa": "Sản xuất / chất lượng",
    "logistics_supply": "Kho vận / XNK / mua hàng", "hospitality_fnb": "Nhà hàng / khách sạn / du lịch",
    "labor_services": "Lao động phổ thông / lái xe / bảo vệ", "agriculture": "Nông nghiệp",
    "management": "Quản lý điều hành",
}

# Families whose roles are close enough for a "Potential Fit" between them (made symmetric below).
_RELATED = {
    "sales": {"customer_service", "marketing"},
    "accounting": {"finance_banking"},
    "it_software": {"data_analytics", "it_infra"},
    "hr": {"admin_office"},
    "design_creative": {"media_content", "marketing"},
    "media_content": {"marketing"},
    "construction": {"mechanical_electrical"},
    "mechanical_electrical": {"manufacturing_qa"},
    "manufacturing_qa": {"logistics_supply"},
    "hospitality_fnb": {"customer_service"},
    "healthcare": {"beauty_spa"},
    "education": {"translation"},
}
RELATED_FAMILIES = {family: set() for family in FAMILY_LABELS}
for left, rights in _RELATED.items():
    for right in rights:
        RELATED_FAMILIES[left].add(right)
        RELATED_FAMILIES[right].add(left)

# job_fields value -> family, for jobs whose title and skills match no rule.
FIELD_FAMILY = {
    "kinh doanh": "sales", "bán hàng": "sales", "bán sỉ": "sales", "bán lẻ": "sales", "quản lý cửa hàng": "sales",
    "cửa hàng": "sales", "bất động sản": "sales", "bảo hiểm": "sales", "bán hàng kỹ thuật": "sales",
    "thương mại": "sales", "hàng gia dụng": "sales",
    "chăm sóc khách hàng": "customer_service", "dịch vụ khách hàng": "customer_service",
    "marketing": "marketing", "tiếp thị": "marketing", "tiếp thị trực tuyến": "marketing", "quảng cáo": "marketing",
    "pr": "marketing", "tổ chức sự kiện": "marketing", "thương mại điện tử": "marketing", "đối ngoại": "marketing",
    "kế toán": "accounting", "kiểm toán": "accounting",
    "tài chính": "finance_banking", "ngân hàng": "finance_banking", "đầu tư": "finance_banking",
    "chứng khoán": "finance_banking",
    "nhân sự": "hr", "hành chính": "admin_office", "thư ký": "admin_office", "văn phòng": "admin_office",
    "luật": "legal", "pháp lý": "legal", "pháp chế": "legal", "tuân thủ": "legal",
    "cntt": "it_software", "phần mềm": "it_software", "it phần mềm": "it_software",
    "thống kê": "data_analytics", "thống kê dữ liệu": "data_analytics", "phân tích": "data_analytics",
    "phần cứng": "it_infra", "it phần cứng": "it_infra", "mạng": "it_infra", "viễn thông": "it_infra",
    "bưu chính viễn thông": "it_infra",
    "thiết kế": "design_creative", "kiến trúc": "design_creative", "nội thất": "design_creative",
    "nội ngoại thất": "design_creative", "thiết kế nội ngoại thất": "design_creative", "mỹ thuật": "design_creative",
    "nghệ thuật": "design_creative", "sáng tạo nghệ thuật": "design_creative", "sáng tạo": "design_creative",
    "thời trang": "design_creative", "in ấn": "manufacturing_qa", "chế bản": "manufacturing_qa",
    "truyền thông": "media_content", "truyền hình": "media_content", "báo chí": "media_content",
    "biên tập": "media_content", "xuất bản": "media_content", "giải trí": "media_content", "thông tin": "media_content",
    "giáo dục": "education", "đào tạo": "education", "thư viện": "education",
    "biên phiên dịch": "translation",
    "y tế": "healthcare", "chăm sóc sức khỏe": "healthcare", "dược phẩm": "healthcare",
    "làm đẹp": "beauty_spa", "thẩm mỹ": "beauty_spa", "spa": "beauty_spa", "mỹ phẩm": "beauty_spa",
    "hóa mỹ phẩm": "beauty_spa", "chăm sóc cá nhân": "beauty_spa",
    "xây dựng": "construction", "đấu thầu": "construction", "dự án": "construction", "địa chất": "construction",
    "trắc địa": "construction", "thủy lợi": "construction",
    "cơ khí": "mechanical_electrical", "tự động hóa": "mechanical_electrical", "ô tô": "mechanical_electrical",
    "điện": "mechanical_electrical", "điện tử": "mechanical_electrical", "điện lạnh": "mechanical_electrical",
    "điện công nghiệp": "mechanical_electrical", "bảo trì": "mechanical_electrical", "sửa chữa": "mechanical_electrical",
    "bảo dưỡng": "mechanical_electrical", "vận hành": "mechanical_electrical", "kỹ thuật": "mechanical_electrical",
    "sản xuất": "manufacturing_qa", "vận hành sản xuất": "manufacturing_qa", "dệt may": "manufacturing_qa",
    "da giày": "manufacturing_qa", "lắp ráp": "manufacturing_qa", "chế biến": "manufacturing_qa",
    "quản lý chất lượng (qa/qc)": "manufacturing_qa", "quản lý tiêu chuẩn và chất lượng": "manufacturing_qa",
    "hóa học": "manufacturing_qa", "hoá sinh": "manufacturing_qa", "hóa sinh": "manufacturing_qa",
    "công nghệ sinh học": "manufacturing_qa", "công nghệ thực phẩm": "manufacturing_qa", "khoa học": "manufacturing_qa",
    "an toàn lao động": "manufacturing_qa", "môi trường": "manufacturing_qa", "xử lý chất thải": "manufacturing_qa",
    "đồ gỗ": "manufacturing_qa", "thực phẩm & đồ uống": "manufacturing_qa", "thực phẩm": "manufacturing_qa",
    "đồ uống": "manufacturing_qa", "dinh dưỡng": "manufacturing_qa", "dầu khí": "manufacturing_qa",
    "khai thác năng lượng": "manufacturing_qa", "khoáng sản": "manufacturing_qa", "mỏ": "manufacturing_qa",
    "kho vận": "logistics_supply", "giao nhận": "logistics_supply", "vận chuyển": "logistics_supply",
    "xuất nhập khẩu": "logistics_supply", "thu mua": "logistics_supply", "vật tư": "logistics_supply",
    "chuỗi cung ứng": "logistics_supply", "vận tải": "logistics_supply", "hàng hải": "logistics_supply",
    "hàng không": "logistics_supply",
    "nhà hàng": "hospitality_fnb", "khách sạn": "hospitality_fnb", "du lịch": "hospitality_fnb",
    "khách sạn & nhà hàng": "hospitality_fnb",
    "lao động phổ thông": "labor_services", "lao động phổ thông khác": "labor_services", "lái xe": "labor_services",
    "bảo vệ": "labor_services", "an ninh": "labor_services",
    "nông": "agriculture", "lâm": "agriculture", "ngư nghiệp": "agriculture", "nông nghiệp": "agriculture",
    "lâm nghiệp": "agriculture", "thú y": "agriculture", "chăn nuôi": "agriculture", "thủy sản": "agriculture",
    "hải sản": "agriculture",
    "quản lý điều hành": "management", "quản lý": "management", "quản lý dự án": "management",
}
# Fields too generic to decide a family on their own.
NEUTRAL_FIELDS = {"tư vấn", "mới tốt nghiệp", "thực tập", "thực tập sinh", "ngành khác", "nghề nghiệp khác",
                  "phi lợi nhuận", "phi chính phủ"}


# ---------------------------------------------------------------- rules
@lru_cache(maxsize=1)
def load_rules(path: Path = RULES) -> tuple:
    rules = []
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            if not line.strip() or line.startswith("#") or line.startswith("role\t"):
                continue
            role, family, strength, pattern = line.rstrip("\n").split("\t")
            if family not in FAMILY_LABELS:
                raise ValueError(f"Unknown family {family!r} for role {role!r}")
            if not role.startswith(_family_prefixes(family)):
                raise ValueError(f"Role {role!r} does not belong to family {family!r}")
            rules.append({"role": role, "family": family, "strength": strength,
                          "regex": re.compile(rf"(?<!\w)(?:{pattern})(?!\w)")})
    return tuple(rules)


def _family_prefixes(family: str) -> tuple:
    prefixes = {"it_software": ("it.",), "data_analytics": ("data.", "it.ba"), "it_infra": ("it.",),
                "customer_service": ("cs.",), "finance_banking": ("finance.",), "admin_office": ("admin.",),
                "design_creative": ("design.",), "media_content": ("media.",), "healthcare": ("health.", "pharma."),
                "beauty_spa": ("beauty.",), "mechanical_electrical": ("mecha.",), "manufacturing_qa": ("mfg.",),
                "logistics_supply": ("logistics.",), "hospitality_fnb": ("hospitality.",),
                "labor_services": ("labor.",), "agriculture": ("agri.",), "management": ("mgmt.",)}
    return prefixes.get(family, (family + ".",))


def best_match(text: str, strength: str) -> dict | None:
    """Earliest match among rules of one strength; ties broken by the longer match, then rule order.

    If the winner is a family's generic role ("nhân viên kinh doanh b2b" -> sales.general), a later match of a
    more specific role in the same family refines it (-> sales.b2b). The family never changes in this step.
    """
    hits = []
    for order, rule in enumerate(load_rules()):
        if rule["strength"] != strength:
            continue
        match = rule["regex"].search(text)
        if match:
            hits.append(((match.start(), -(match.end() - match.start()), order), rule, match.group(0)))
    if not hits:
        return None
    hits.sort(key=lambda hit: hit[0])
    _, rule, matched = hits[0]
    if rule["role"].endswith("general"):  # sales.general, it.software_general, ...
        specific = [h for h in hits[1:] if h[1]["family"] == rule["family"] and not h[1]["role"].endswith("general")]
        if specific:
            _, rule, refined = specific[0]
            matched = f"{matched} + {refined}"
    return {"role": rule["role"], "family": rule["family"], "matched": matched}


# ---------------------------------------------------------------- classification
def classify(title: str, skills: list[str] = (), fields: list[str] = ()) -> dict:
    title = (title or "").strip()
    if hit := best_match(title, "strong"):
        return {**hit, "source": "title"}

    votes = Counter()
    examples = {}
    for term in skills:
        if hit := best_match(term, "strong"):
            votes[(hit["role"], hit["family"])] += 1
            examples.setdefault((hit["role"], hit["family"]), hit["matched"])
    if votes:
        (role, family), _ = max(votes.items(), key=lambda kv: (kv[1], -list(votes).index(kv[0])))
        return {"role": role, "family": family, "matched": examples[(role, family)], "source": "skills"}

    families = Counter(FIELD_FAMILY[f] for f in fields if f in FIELD_FAMILY and f not in NEUTRAL_FIELDS)
    if families:
        family = max(families.items(), key=lambda kv: (kv[1], -list(families).index(kv[0])))[0]
        return {"role": f"{family}.other", "family": family, "matched": "", "source": "fields"}

    if hit := best_match(title, "weak"):
        return {**hit, "source": "title_weak"}
    return {"role": "unknown", "family": "unknown", "matched": "", "source": "none"}


def relation(a: dict, b: dict) -> str:
    """same_role | same_family | related_family | unrelated (used later for rule-based labels)."""
    if "unknown" in (a["family"], b["family"]):
        return "unrelated"
    if a["role"] == b["role"]:
        return "same_role"
    if a["family"] == b["family"]:
        return "same_family"
    return "related_family" if b["family"] in RELATED_FAMILIES[a["family"]] else "unrelated"


# ---------------------------------------------------------------- main
def run(prepared: Path) -> dict:
    jobs = [json.loads(line) for line in (prepared / "jobs.jsonl").open(encoding="utf-8")]
    rows = []
    for job in jobs:
        result = classify(job["title"], job["skills"], job["fields"])
        rows.append({"job_id": job["job_id"], "title": job["title"], **result,
                     "family_label": FAMILY_LABELS.get(result["family"], "Chưa xác định")})
    with (prepared / "occupations.csv").open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=["job_id", "family", "family_label", "role", "source", "matched",
                                                    "title"])
        writer.writeheader()
        writer.writerows(rows)

    n = len(rows)
    summary = {
        "jobs": n,
        "source": {k: {"count": v, "share": round(v / n, 4)} for k, v in Counter(r["source"] for r in rows).items()},
        "families": len({r["family"] for r in rows} - {"unknown"}),
        "roles": len({r["role"] for r in rows} - {"unknown"}),
        "family_counts": Counter(r["family"] for r in rows).most_common(),
        "role_counts": Counter(r["role"] for r in rows).most_common(),
        "top_unknown_titles": Counter(r["title"] for r in rows if r["family"] == "unknown").most_common(40),
        "top_weak_titles": Counter(r["title"] for r in rows if r["source"] == "title_weak").most_common(20),
    }
    (prepared / "occupations_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2),
                                                       encoding="utf-8")
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--prepared", type=Path, default=PREPARED)
    summary = run(parser.parse_args().prepared)
    print(json.dumps({k: summary[k] for k in ("jobs", "source", "families", "roles")}, ensure_ascii=False, indent=2))
    print("families:", summary["family_counts"])


if __name__ == "__main__":
    main()
