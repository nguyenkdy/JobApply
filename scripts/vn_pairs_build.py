"""Build synthetic Vietnamese CVs and rule-labelled CV–JD candidate lists with hard negatives.

Input : data/vietnam-jobs/prepared/{jobs.jsonl, occupations.csv}
Output: data/vietnam-jobs/pairs/{cvs.jsonl, pairs.csv, summary.json}

Labels are produced by `label_pair` from role relation, years of experience and level. They are rule labels,
not human judgements: models are evaluated on how well they recover this rule from text. CV text is generated
from statistics of *training-split* JDs of the same role with noise (paraphrased titles, partial skill overlap,
off-role skills, career changers), so the label cannot be read off a copied JD.

Splits: JDs and CVs are both split 70/15/15 (train/val/test) and a CV is only paired with JDs of its own split,
so validation and test contain unseen CVs and unseen JDs.
"""

import argparse
import csv
import hashlib
import json
import math
import random
import re
from collections import Counter, defaultdict
from pathlib import Path

from scripts.vn_occupations import RELATED_FAMILIES, relation

ROOT = Path(__file__).resolve().parents[1]
PREPARED = ROOT / "data" / "vietnam-jobs" / "prepared"
OUT = ROOT / "data" / "vietnam-jobs" / "pairs"
SEED = 20261214
CVS_PER_SPLIT = {"train": 900, "val": 200, "test": 200}
LABELS = ("No Fit", "Potential Fit", "Good Fit")
# Candidate list of one CV: (candidate type, how many). Totals 30 when every bucket can be filled.
CANDIDATE_PLAN = [("same_role", 5), ("hard_seniority", 3), ("same_family", 4), ("related_family", 4),
                  ("hard_lexical", 6), ("random", 8)]
MIN_ROLE_JDS_IN_SPLIT = 6


# ---------------------------------------------------------------- split / labels
def split_of(key: str) -> str:
    bucket = int(hashlib.sha1(key.encode("utf-8")).hexdigest(), 16) % 100
    return "train" if bucket < 70 else "val" if bucket < 85 else "test"


def jd_min_years(jd: dict) -> float:
    return jd["exp_min"] if jd["exp_status"] == "required" and jd["exp_min"] is not None else 0


def label_pair(cv: dict, jd: dict) -> dict:
    """Rule label for one CV–JD pair.

    cv: role, family, level (0-4), years, optional prev_role/prev_family/prev_years (career changer)
    jd: role, family, level_min, level_max, exp_min, exp_status

    Good Fit      : same role, enough years, level within [level_min, level_max + 1]
    Potential Fit : same role with a small gap (<= 2 years short, <= 1 level under, <= 2 levels over);
                    or same family / related family with enough years and <= 1 level under;
                    or the CV's previous role equals the JD role with enough years in it
    No Fit        : everything else
    """
    rel = relation(cv, jd)
    year_gap = jd_min_years(jd) - cv["years"]
    level_min = jd["level_min"] if jd["level_min"] is not None else cv["level"]
    level_max = jd["level_max"] if jd["level_max"] is not None else level_min
    under = level_min - cv["level"]
    over = cv["level"] - level_max
    exp_ok = year_gap <= 0
    level_ok = under <= 0 and over <= 1

    if rel == "same_role" and exp_ok and level_ok:
        label = "Good Fit"
    elif rel == "same_role" and year_gap <= 2 and under <= 1 and over <= 2:
        label = "Potential Fit"
    elif rel in ("same_family", "related_family") and exp_ok and under <= 1:
        label = "Potential Fit"
    elif cv.get("prev_role") == jd["role"] and cv.get("prev_years", 0) >= jd_min_years(jd) and under <= 1:
        label = "Potential Fit"
    else:
        label = "No Fit"
    return {"label": label, "relation": rel, "year_gap": round(year_gap, 2), "level_under": under,
            "level_over": over}


# ---------------------------------------------------------------- data loading
def load_pool(prepared: Path) -> list[dict]:
    occupations = {}
    with (prepared / "occupations.csv").open(encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            occupations[row["job_id"]] = row
    pool = []
    for line in (prepared / "jobs.jsonl").open(encoding="utf-8"):
        job = json.loads(line)
        occ = occupations[job["job_id"]]
        # Labelled pool: confident occupation (from title or skills) and a usable experience value.
        if occ["source"] not in ("title", "skills") or occ["role"] == "unknown":
            continue
        if job["experience"]["status"] in ("invalid", "missing"):
            continue
        pool.append({
            "job_id": job["job_id"], "title": job["title"], "role": occ["role"], "family": occ["family"],
            "level_min": job["level_min"], "level_max": job["level_max"],
            "exp_min": job["experience"]["min"], "exp_max": job["experience"]["max"],
            "exp_status": job["experience"]["status"], "skills": job["skills"], "fields": job["fields"],
            "province": job["province"], "jd_text": job["jd_text"], "split": split_of(job["job_id"]),
        })
    return pool


# ---------------------------------------------------------------- CV generation
FAMILY_NAMES = ["Nguyễn", "Trần", "Lê", "Phạm", "Hoàng", "Huỳnh", "Phan", "Vũ", "Võ", "Đặng", "Bùi", "Đỗ",
                "Hồ", "Ngô", "Dương", "Lý"]
GIVEN = {
    "Nữ": ["Thị Lan", "Thị Hương", "Ngọc Anh", "Thu Trang", "Minh Thư", "Thị Mai", "Phương Linh", "Hồng Nhung",
           "Thanh Hà", "Bảo Ngọc", "Khánh Linh", "Thị Thảo"],
    "Nam": ["Văn Hùng", "Minh Tuấn", "Quốc Bảo", "Đức Anh", "Văn Nam", "Hoàng Long", "Thành Đạt", "Gia Huy",
            "Văn Toàn", "Minh Quân", "Tiến Dũng", "Đình Khoa"],
}
DEGREES = {
    "sales": "Cử nhân Quản trị kinh doanh", "customer_service": "Cử nhân Quản trị kinh doanh",
    "marketing": "Cử nhân Marketing", "accounting": "Cử nhân Kế toán", "finance_banking": "Cử nhân Tài chính - Ngân hàng",
    "hr": "Cử nhân Quản trị nhân lực", "admin_office": "Cử nhân Quản trị văn phòng", "legal": "Cử nhân Luật",
    "it_software": "Kỹ sư Công nghệ thông tin", "data_analytics": "Cử nhân Hệ thống thông tin quản lý",
    "it_infra": "Kỹ sư Mạng máy tính và truyền thông", "design_creative": "Cử nhân Thiết kế đồ họa",
    "media_content": "Cử nhân Báo chí - Truyền thông", "education": "Cử nhân Sư phạm",
    "translation": "Cử nhân Ngôn ngữ", "healthcare": "Cử nhân Điều dưỡng / Dược", "beauty_spa": "Chứng chỉ nghề Chăm sóc sắc đẹp",
    "construction": "Kỹ sư Xây dựng", "mechanical_electrical": "Kỹ sư Cơ khí / Điện",
    "manufacturing_qa": "Kỹ sư Công nghệ kỹ thuật", "logistics_supply": "Cử nhân Logistics và quản lý chuỗi cung ứng",
    "hospitality_fnb": "Cao đẳng Quản trị nhà hàng - khách sạn", "labor_services": "Tốt nghiệp THPT",
    "agriculture": "Kỹ sư Nông nghiệp", "management": "Thạc sĩ Quản trị kinh doanh",
}
SCHOOLS = ["Đại học Kinh tế Quốc dân", "Đại học Bách khoa", "Đại học Kinh tế TP.HCM", "Đại học Công nghiệp",
           "Đại học Mở", "Học viện Ngân hàng", "Đại học Thương mại", "Cao đẳng Kỹ thuật Cao Thắng",
           "Đại học Tôn Đức Thắng", "Đại học Đà Nẵng", "Đại học Cần Thơ"]
COMPANIES = ["Công ty TNHH Minh Phát", "Công ty CP Sao Việt", "Công ty TNHH Hoàng Gia", "Tập đoàn An Thịnh",
             "Công ty CP Đông Á", "Công ty TNHH Thành Công", "Công ty CP Phú Hưng", "Công ty TNHH Tân Tiến",
             "Công ty CP Nam Long Group", "Công ty TNHH Bình Minh"]
DUTY_TEMPLATES = ["Phụ trách {s}.", "Thực hiện {s} hằng ngày theo quy trình của công ty.", "Tham gia {s} cùng nhóm.",
                  "Chịu trách nhiệm {s} và báo cáo cho quản lý trực tiếp.", "Hỗ trợ {s} cho các phòng ban.",
                  "Xây dựng và cải tiến {s}."]
OBJECTIVES = ["Mong muốn phát triển lâu dài ở vị trí {t}.", "Tìm kiếm cơ hội làm {t} trong môi trường chuyên nghiệp.",
              "Định hướng trở thành {t} giỏi, đóng góp vào kết quả chung của công ty.",
              "Ứng tuyển vị trí {t}, sẵn sàng học hỏi và nhận thêm trách nhiệm."]
YEARS_BY_LEVEL = {0: (0, 0.5), 1: (0.5, 6), 2: (3, 9), 3: (5, 13), 4: (8, 20)}
LEVEL_WORD = {0: "thực tập sinh", 1: "", 2: "trưởng nhóm", 3: "trưởng phòng", 4: "giám đốc"}


TITLE_LIKE = re.compile(r"\b(?:nhân viên|chuyên viên|trưởng|phó|giám đốc|giám sát|thực tập sinh|developer|engineer|"
                        r"manager|executive|staff|leader|specialist|officer|assistant|intern|programmer|accountant|designer|"
                        r"analyst|consultant|sales\w*person|technician|teacher|nurse)\b|viên\b")
SENIORITY = re.compile(r"\b(?:junior|senior|middle|fresher|sr|jr|lead|leader|trưởng nhóm|trưởng phòng|phó phòng|"
                       r"giám đốc|giám sát|quản lý|thực tập sinh|thực tập|intern|cao cấp|level \d+)\b")


def plain_title(title: str) -> str:
    """Strip seniority words so the CV can add exactly one, matching its own level."""
    plain = re.sub(r"\s+", " ", SENIORITY.sub(" ", title)).strip(" -,")
    return plain if len(plain.split()) >= 2 else title


class RoleStats:
    """What a CV of a role looks like, learned only from training-split JDs."""

    def __init__(self, train_pool: list[dict]):
        by_role = defaultdict(list)
        for jd in train_pool:
            by_role[jd["role"]].append(jd)
        self.titles, self.skills, self.levels, self.family = {}, {}, {}, {}
        for role, jds in by_role.items():
            self.family[role] = jds[0]["family"]
            titles = Counter(plain_title(j["title"]) for j in jds if len(j["title"].split()) <= 7)
            self.titles[role] = [t for t, _ in titles.most_common(25)] or [plain_title(jds[0]["title"])]
            self.levels[role] = Counter(j["level_min"] for j in jds if j["level_min"] is not None)
        # Distinctive skills only: lift = P(skill | role) / P(skill) >= 3, seen in >= 2 JDs of the role, and not a
        # job title ("advert developer", "nhân viên kinh doanh") which the source often puts in the skills column.
        overall = Counter(s for j in train_pool for s in set(j["skills"]))
        total = len(train_pool)
        for role, jds in by_role.items():
            counts = Counter(s for j in jds for s in set(j["skills"]))
            scored = [(s, c) for s, c in counts.items()
                      if c >= 2 and not TITLE_LIKE.search(s) and (c / len(jds)) / (overall[s] / total) >= 3]
            self.skills[role] = sorted(scored, key=lambda sc: -sc[1])[:40]
        self.all_skills = [s for s, _ in overall.most_common(400) if not TITLE_LIKE.search(s)]


def years_phrase(years: float) -> str:
    whole, months = int(years), int(round((years - int(years)) * 12))
    if whole == 0:
        return f"{months} tháng" if months else "chưa có kinh nghiệm chính thức"
    return f"{whole} năm {months} tháng" if months else f"{whole} năm"


def make_cv(cv_id: str, role: str, split: str, stats: RoleStats, provinces: list[str], rng: random.Random) -> dict:
    family = stats.family[role]
    levels = stats.levels[role] or Counter({1: 1})
    level = rng.choices(list(levels), weights=list(levels.values()))[0]
    low, high = YEARS_BY_LEVEL[level]
    years = round(rng.uniform(low, high) * 2) / 2  # half-year steps
    title = rng.choice(stats.titles[role])

    # Skills: weighted sample of the role's frequent skills, plus 0-2 off-role skills as noise.
    pool = stats.skills[role] or [(title, 1)]
    names, weights = zip(*pool)
    picked = []
    while len(picked) < min(len(names), rng.randint(3, 7)):
        skill = rng.choices(names, weights=weights)[0]
        if skill not in picked:
            picked.append(skill)
    noise = rng.sample(stats.all_skills, rng.choice([0, 0, 1, 2]))
    skills = picked + [s for s in noise if s not in picked]

    # 20% career changers: an earlier role in another family, with its own years.
    prev = None
    if years >= 2 and rng.random() < 0.2:
        others = [r for r in stats.titles if stats.family[r] != family and stats.skills[r]]
        prev_role = rng.choice(others)
        prev = {"role": prev_role, "family": stats.family[prev_role], "title": rng.choice(stats.titles[prev_role]),
                "years": round(rng.uniform(1, 4) * 2) / 2,
                "skills": [s for s, _ in rng.sample(stats.skills[prev_role], min(3, len(stats.skills[prev_role])))]}

    gender = rng.choice(["Nữ", "Nam"])
    name = f"{rng.choice(FAMILY_NAMES)} {rng.choice(GIVEN[gender])}"
    total_years = years + (prev["years"] if prev else 0)
    age = int(22 + total_years + rng.randint(0, 4))
    province = rng.choice(provinces)
    personal = {"name": name, "gender": gender, "age": age, "birth_year": 2026 - age, "province": province}

    shown_title = f"{LEVEL_WORD[level]} {title}".strip()
    body = ["MỤC TIÊU NGHỀ NGHIỆP", rng.choice(OBJECTIVES).format(t=title), "",
            "TÓM TẮT", f"{years_phrase(years)} kinh nghiệm ở vị trí {shown_title}."
            if years > 0 else f"Sinh viên mới tốt nghiệp, định hướng làm {title}.", "", "KINH NGHIỆM LÀM VIỆC"]
    if years > 0:
        body.append(f"{shown_title.capitalize()} | {rng.choice(COMPANIES)} | {years_phrase(years)}")
        for skill in picked[:3]:
            body.append("- " + rng.choice(DUTY_TEMPLATES).format(s=skill))
    if prev:
        body.append(f"{prev['title'].capitalize()} | {rng.choice(COMPANIES)} | {years_phrase(prev['years'])}")
        for skill in prev["skills"][:2]:
            body.append("- " + rng.choice(DUTY_TEMPLATES).format(s=skill))
    if years == 0 and not prev:
        body.append(f"Thực tập {title} | {rng.choice(COMPANIES)} | 3 tháng")
    body += ["", "KỸ NĂNG", ", ".join(skills), "", "HỌC VẤN",
             f"{DEGREES.get(family, 'Cử nhân')} - {rng.choice(SCHOOLS)}"]
    header = [f"Họ và tên: {name}", f"Giới tính: {gender}", f"Ngày sinh: 01/01/{personal['birth_year']}",
              f"Địa chỉ: {province}", f"Điện thoại: 09{rng.randint(10_000_000, 99_999_999)}",
              f"Email: ungvien.{cv_id}@example.com"]
    cv_text = "\n".join(body).strip()
    return {
        "cv_id": cv_id, "split": split, "role": role, "family": family, "level": level, "years": years,
        "title": title, "skills": skills, "noise_skills": [s for s in noise if s not in picked],
        "prev_role": prev["role"] if prev else None, "prev_family": prev["family"] if prev else None,
        "prev_years": prev["years"] if prev else 0, "personal": personal,
        "cv_text": cv_text, "cv_text_full": "\n".join(header) + "\n\n" + cv_text,
    }


# ---------------------------------------------------------------- candidate lists
GENERIC_TOKENS = {"nhân viên", "chuyên viên", "trưởng phòng", "trưởng nhóm", "quản lý", "giám sát", "thực tập",
                  "tập sinh", "khách hàng", "công ty", "kinh nghiệm", "làm việc", "phát triển", "viên kinh"}


def lexical_tokens(texts) -> set[str]:
    """Syllable bigrams and tech words; used only to find hard negatives that share surface vocabulary."""
    tokens = set()
    for text in texts:
        words = re.findall(r"[\wà-ỹ+#.]+", text.lower())
        tokens.update(w for w in words if re.search(r"[a-z]", w) and len(w) >= 3 and w.isascii())
        tokens.update(f"{a} {b}" for a, b in zip(words, words[1:]))
    return tokens - GENERIC_TOKENS


def candidate_lists(cv: dict, jds: list[dict], by_role, by_family, index, jd_tokens, rng) -> list[tuple]:
    chosen, out = set(), []

    def take(kind, items, count):
        items = [j for j in items if j["job_id"] not in chosen]
        for jd in items[:count] if kind == "hard_lexical" else rng.sample(items, min(count, len(items))):
            chosen.add(jd["job_id"])
            out.append((kind, jd))

    role_jds = by_role[cv["role"]]
    senior = [j for j in role_jds if (j["level_min"] or 0) >= cv["level"] + 2 or jd_min_years(j) >= cv["years"] + 3]
    family_jds = [j for j in by_family[cv["family"]] if j["role"] != cv["role"]]
    related = [j for f in RELATED_FAMILIES[cv["family"]] for j in by_family[f]]
    near = {cv["family"], *RELATED_FAMILIES[cv["family"]]}
    if cv["prev_family"]:
        near.add(cv["prev_family"])

    # Hard lexical negatives: unrelated family, ranked by shared surface tokens with the CV.
    overlap = Counter()
    for token in lexical_tokens([cv["title"], *cv["skills"], cv["cv_text"]]):
        for position in index.get(token, ()):
            overlap[position] += 1
    lexical = [jds[p] for p, _ in overlap.most_common(300) if jds[p]["family"] not in near]

    for kind, count in CANDIDATE_PLAN:
        if kind == "same_role":
            take(kind, [j for j in role_jds if j not in senior], count)
        elif kind == "hard_seniority":
            take(kind, senior, count)
        elif kind == "same_family":
            take(kind, family_jds, count)
        elif kind == "related_family":
            take(kind, related, count)
        elif kind == "hard_lexical":
            take(kind, lexical, count)
        else:
            take(kind, jds, count)
    return out


# ---------------------------------------------------------------- main
def run(prepared: Path, out: Path, seed: int) -> dict:
    rng = random.Random(seed)
    pool = load_pool(prepared)
    by_split = defaultdict(list)
    for jd in pool:
        by_split[jd["split"]].append(jd)
    stats = RoleStats(by_split["train"])
    provinces = [p for p, _ in Counter(j["province"] for j in pool if j["province"]).most_common(30)]

    cvs, pairs = [], []
    for split, n_cvs in CVS_PER_SPLIT.items():
        jds = by_split[split]
        by_role, by_family = defaultdict(list), defaultdict(list)
        for jd in jds:
            by_role[jd["role"]].append(jd)
            by_family[jd["family"]].append(jd)
        index, jd_tokens = defaultdict(list), []
        for position, jd in enumerate(jds):
            tokens = lexical_tokens([jd["title"], *jd["skills"]])
            jd_tokens.append(tokens)
            for token in tokens:
                index[token].append(position)
        # CV roles: roles with enough JDs in this split and known in training statistics; sqrt weighting keeps
        # small roles (backend, data analyst) represented next to the very large sales roles.
        roles = sorted(r for r, items in by_role.items()
                       if len(items) >= MIN_ROLE_JDS_IN_SPLIT and r in stats.titles and stats.skills[r])
        weights = [math.sqrt(len(by_role[r])) for r in roles]
        for i in range(n_cvs):
            cv = make_cv(f"{split}-{i:04d}", rng.choices(roles, weights=weights)[0], split, stats, provinces, rng)
            cvs.append(cv)
            for kind, jd in candidate_lists(cv, jds, by_role, by_family, index, jd_tokens, rng):
                pairs.append({"cv_id": cv["cv_id"], "job_id": jd["job_id"], "split": split, "candidate": kind,
                              "cv_role": cv["role"], "jd_role": jd["role"], **label_pair(cv, jd)})

    out.mkdir(parents=True, exist_ok=True)
    with (out / "cvs.jsonl").open("w", encoding="utf-8") as handle:
        for cv in cvs:
            handle.write(json.dumps(cv, ensure_ascii=False) + "\n")
    with (out / "pairs.csv").open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(pairs[0]))
        writer.writeheader()
        writer.writerows(pairs)
    summary = build_summary(pool, cvs, pairs, seed)
    (out / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    return summary


def build_summary(pool, cvs, pairs, seed) -> dict:
    per_cv = defaultdict(Counter)
    for p in pairs:
        per_cv[p["cv_id"]][p["label"]] += 1
    evaluable = {cv: c for cv, c in per_cv.items() if c["Good Fit"] and len(c) >= 2 and sum(c.values()) > 5}
    splits = {}
    for split in CVS_PER_SPLIT:
        sp = [p for p in pairs if p["split"] == split]
        splits[split] = {
            "jds_in_pool": sum(j["split"] == split for j in pool),
            "cvs": sum(c["split"] == split for c in cvs), "pairs": len(sp),
            "labels": dict(Counter(p["label"] for p in sp)),
            "cvs_with_good_and_other_label": sum(cv.startswith(split) for cv in evaluable),
        }
    by_kind = defaultdict(Counter)
    for p in pairs:
        by_kind[p["candidate"]][p["label"]] += 1
    return {
        "seed": seed, "labelled_jd_pool": len(pool), "splits": splits,
        "label_by_candidate_type": {k: dict(v) for k, v in by_kind.items()},
        "cv_roles": len({c["role"] for c in cvs}), "cv_families": dict(Counter(c["family"] for c in cvs)),
        "career_changers": sum(bool(c["prev_role"]) for c in cvs),
        "cv_levels": dict(Counter(c["level"] for c in cvs)),
        "mean_candidates_per_cv": round(len(pairs) / len(cvs), 2),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--prepared", type=Path, default=PREPARED)
    parser.add_argument("--out", type=Path, default=OUT)
    parser.add_argument("--seed", type=int, default=SEED)
    args = parser.parse_args()
    summary = run(args.prepared, args.out, args.seed)
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
