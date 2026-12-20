"""Topic example: a Python/Django CV with 2 years should rank Backend Junior above Data Analyst.

Ranks one hand-written (fictional) CV against the JD catalog of all splits with every method of vn_matching_eval
and reports where a Python backend junior JD and a Python data analyst JD land.
Run after scripts/vn_matching_eval.py. Output: data/vietnam-jobs/eval/demo.json
"""

import json
from collections import Counter, defaultdict

import joblib
import numpy as np

from scripts.vn_matching_eval import DATA, OUT, SINGLE, build_features, jd_fields, load
from scripts.vn_occupations import classify

DEMO_CV = """MỤC TIÊU NGHỀ NGHIỆP
Tìm kiếm cơ hội làm lập trình viên backend python trong môi trường chuyên nghiệp.

TÓM TẮT
2 năm kinh nghiệm ở vị trí lập trình viên backend python.

KINH NGHIỆM LÀM VIỆC
Lập trình viên backend python | Công ty CP Sao Việt | 2 năm
- Phát triển rest api bằng python và django.
- Thiết kế cơ sở dữ liệu postgresql, viết unit test.
- Triển khai ứng dụng bằng docker và git.

KỸ NĂNG
python, django, rest api, postgresql, docker, git

HỌC VẤN
Kỹ sư Công nghệ thông tin - Đại học Bách khoa"""


def pick(jds, ids, role, must):
    """First catalog JD (by id) of the role whose text contains `must`, junior/staff level, <= 2 years."""
    for job_id in sorted(ids):
        fields = jd_fields(jds[job_id])
        if classify(fields["title"])["role"] == role and must in jds[job_id].lower() \
                and fields["level"] <= 1 and fields["years"] <= 2:
            return job_id
    return None


def main():
    cvs, jds, pairs = load(DATA)
    catalogs = defaultdict(set)
    for p in pairs:
        catalogs[p["split"]].add(p["job_id"])
    # The test catalog has no Python backend/analyst JD (the whole dataset has 35 Python posts), so this
    # illustration ranks against the catalog of all splits; the two target JDs may belong to the train split.
    all_ids = set().union(*catalogs.values())
    catalogs = {"all": all_ids, "train": catalogs["train"]}
    targets = {"Backend Junior (python)": pick(jds, all_ids, "it.backend", "python"),
               "Data Analyst (python)": pick(jds, all_ids, "data.analyst", "python")}
    targets = {k: v for k, v in targets.items() if v}

    demo_cvs = {"demo-python-django": {"cv_text": DEMO_CV}}
    demo_pairs = [{"cv_id": "demo-python-django", "job_id": j, "split": "all", "candidate": "catalog",
                   "label": "No Fit"} for j in sorted(all_ids)]
    rows = build_features(demo_cvs, jds, demo_pairs, OUT / "cache", catalogs=catalogs)

    methods = {name: np.array([r[name] for r in rows]) for name in SINGLE}
    for path in sorted(OUT.glob("ltr-*.joblib")):
        bundle = joblib.load(path)
        x = np.array([[r[f] for f in bundle["features"]] for r in rows])
        model = bundle["model"]
        methods[path.stem] = model.predict_proba(x) @ model.classes_ if bundle["kind"] == "logreg" \
            else model.predict(x)

    roles = [classify(jd_fields(jds[r["job_id"]])["title"])["role"] for r in rows]
    report = {"cv": DEMO_CV, "catalog_size": len(rows),
              "catalog_role_counts": {r: roles.count(r) for r in ("it.backend", "data.analyst")},
              "targets": {k: {"job_id": v, "jd_text": jds[v]} for k, v in targets.items()}, "methods": {}}
    for name, scores in methods.items():
        order = np.argsort(-scores, kind="stable")
        rank = {rows[i]["job_id"]: position + 1 for position, i in enumerate(order)}
        top5 = [{"title": jd_fields(jds[rows[i]["job_id"]])["title"],
                 "role": classify(jd_fields(jds[rows[i]["job_id"]])["title"])["role"],
                 "score": round(float(scores[i]), 4)} for i in order[:5]]
        target_ranks = {k: rank[v] for k, v in targets.items()}
        # Role-level view: best rank reached by any backend / data analyst JD, and the top-10 role mix.
        ranked_roles = [roles[i] for i in order]
        best = {r: ranked_roles.index(r) + 1 for r in ("it.backend", "data.analyst")}
        report["methods"][name] = {
            "best_rank": best, "backend_above_analyst": best["it.backend"] < best["data.analyst"],
            "top10_roles": dict(Counter(ranked_roles[:10])), "top5": top5,
            "specific_pair_ranks": target_ranks,
            "specific_pair_backend_above": target_ranks.get("Backend Junior (python)", 1e9)
            < target_ranks.get("Data Analyst (python)", 0)}
    (OUT / "demo.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    for k, v in targets.items():
        print(f"{k}: {jd_fields(jds[v])['title']!r}")
    for name, result in report["methods"].items():
        print(f"{name:<45} best rank {result['best_rank']} backend>analyst={result['backend_above_analyst']} | "
              f"pair {result['specific_pair_ranks']} | top10 {result['top10_roles']}")


if __name__ == "__main__":
    main()
