"""Compare keyword/BM25, embedding similarity and learning-to-rank on the Vietnamese CV–JD pairs.

Input : data/vietnam-jobs/pairs/{cvs.jsonl, pairs.csv}, data/vietnam-jobs/prepared/jobs.jsonl
Output: data/vietnam-jobs/eval/{features.csv, validation.json, test.json, scores_test.csv, demo.json, *.joblib}

Protocol: every method ranks the ~28 candidate JDs of one CV. LTR models are trained on the train split only,
configurations are chosen on val by NDCG@10, and the chosen ones are scored once on test.

Only text is used at scoring time: `cv_text` (personal fields already removed) and `jd_text`. Years, level, skills
and occupation are *re-extracted from that text*; the generator's metadata (true role, years) is never a feature.
"""

import argparse
import csv
import hashlib
import json
import math
import re
from collections import Counter, defaultdict
from pathlib import Path

import joblib
import numpy as np

from scripts.vn_occupations import classify, relation

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "vietnam-jobs"
OUT = DATA / "eval"
EMBED_MODEL = "intfloat/multilingual-e5-small"
GAIN = {"No Fit": 0, "Potential Fit": 1, "Good Fit": 2}
HARD = {"hard_lexical", "hard_seniority"}
BOOTSTRAP_SEED = 20261214


# ---------------------------------------------------------------- tokenization
def syllables(text: str) -> list[str]:
    return re.findall(r"[\w+#]+", text.lower())


_VI_CACHE: dict = {}


def vi_words(text: str) -> list[str]:
    """pyvi word segmentation: 'kinh doanh bất động sản' -> ['kinh_doanh', 'bất_động_sản']."""
    if text not in _VI_CACHE:
        from pyvi import ViTokenizer
        _VI_CACHE[text] = [w for w in ViTokenizer.tokenize(text.lower()).split() if re.search(r"\w", w)]
    return _VI_CACHE[text]


class BM25:
    def __init__(self, docs: list[list[str]], k1: float = 1.2, b: float = 0.75):
        self.k1, self.b = k1, b
        self.avgdl = sum(map(len, docs)) / max(len(docs), 1)
        df = Counter(t for d in docs for t in set(d))
        n = len(docs)
        self.idf = {t: math.log(1 + (n - c + 0.5) / (c + 0.5)) for t, c in df.items()}

    def score(self, query: list[str], doc: list[str]) -> float:
        tf, dl = Counter(doc), len(doc)
        total = 0.0
        for term in set(query):
            if term in tf:
                f = tf[term]
                total += self.idf.get(term, 0.0) * f * (self.k1 + 1) / (f + self.k1 * (1 - self.b + self.b * dl / self.avgdl))
        return total


# ---------------------------------------------------------------- field extraction from text
LEVEL_WORDS = [(4, r"giám đốc|director"), (3, r"trưởng phòng|phó phòng|quản lý|manager|chuyên gia"),
               (2, r"trưởng nhóm|giám sát|leader|supervisor"), (0, r"thực tập|intern|mới tốt nghiệp|sinh viên")]
JD_LEVEL = {"thực tập sinh": 0, "nhân viên": 1, "trưởng nhóm": 2, "trưởng phòng": 3, "giám đốc": 4}


def cv_fields(text: str) -> dict:
    title = re.search(r"ở vị trí (.+?)\.\n", text) or re.search(r"định hướng làm (.+?)\.\n", text)
    title = title.group(1).strip() if title else text.split("\n")[1]
    if "mới tốt nghiệp" in text:
        title = f"thực tập sinh {title}"
    years = 0.0
    if m := re.search(r"(\d+) năm(?: (\d+) tháng)? kinh nghiệm", text):
        years = int(m.group(1)) + int(m.group(2) or 0) / 12
    elif m := re.search(r"(\d+) tháng kinh nghiệm", text):
        years = int(m.group(1)) / 12
    level = next((lv for lv, pattern in LEVEL_WORDS if re.search(pattern, title)), 1)
    skills = re.search(r"KỸ NĂNG\n(.+)", text)
    return {"title": title, "years": years, "level": level,
            "skills": [s.strip() for s in skills.group(1).split(",")] if skills else []}


def jd_fields(text: str) -> dict:
    lines = dict(line.split(": ", 1) for line in text.split("\n") if ": " in line)
    years = 0.0
    if m := re.search(r"(?:từ|^)\s*([\d.]+)(?: - [\d.]+)? năm", lines.get("Kinh nghiệm", "")):
        years = float(m.group(1))
    level_text = lines.get("Cấp bậc", "")
    level = next((lv for key, lv in JD_LEVEL.items() if level_text.startswith(key)), 1)
    return {"title": lines.get("Vị trí", ""), "years": years, "level": level,
            "skills": [s.strip() for s in lines.get("Kỹ năng", "").split(",") if s.strip()]}


# ---------------------------------------------------------------- data
def load(data: Path):
    cvs = {c["cv_id"]: c for c in map(json.loads, (data / "pairs" / "cvs.jsonl").open(encoding="utf-8"))}
    with (data / "pairs" / "pairs.csv").open(encoding="utf-8-sig", newline="") as handle:
        pairs = list(csv.DictReader(handle))
    needed = {p["job_id"] for p in pairs}
    jds = {}
    for line in (data / "prepared" / "jobs.jsonl").open(encoding="utf-8"):
        job = json.loads(line)
        if job["job_id"] in needed:
            jds[job["job_id"]] = job["jd_text"]
    return cvs, jds, pairs


def embed(texts: list[str], prefix: str, cache_dir: Path, model_holder: dict) -> np.ndarray:
    """Normalized e5 embeddings with a per-text disk cache, so adding a few texts only encodes those."""
    cache_dir.mkdir(parents=True, exist_ok=True)
    path = cache_dir / f"emb-{EMBED_MODEL.replace('/', '_')}-{prefix.strip(': ')}.npz"
    cache = dict(np.load(path)) if path.exists() else {}
    keys = [hashlib.sha1(t.encode("utf-8")).hexdigest() for t in texts]
    missing = sorted({k: t for k, t in zip(keys, texts) if k not in cache}.items())
    if missing:
        if "model" not in model_holder:
            from sentence_transformers import SentenceTransformer
            model_holder["model"] = SentenceTransformer(EMBED_MODEL, device="cpu")
        # Sort by length so batches hold similar-length texts (much less padding on CPU).
        missing.sort(key=lambda kt: len(kt[1]))
        vectors = model_holder["model"].encode([prefix + t for _, t in missing], batch_size=64,
                                               normalize_embeddings=True, show_progress_bar=True)
        cache.update({k: v for (k, _), v in zip(missing, vectors)})
        np.savez(path, **cache)
    return np.stack([cache[k] for k in keys])


TEXT_FEATURES = ["bm25_syllable", "bm25_pyvi", "tfidf_pyvi", "emb_full", "emb_title", "skill_exact",
                 "skill_cover"]
FIELD_FEATURES = ["year_gap", "year_short", "level_under", "level_over", "occ_same_role", "occ_same_family",
                  "occ_related_family"]


def build_features(cvs, jds, pairs, cache_dir: Path, catalogs: dict | None = None) -> list[dict]:
    """Features for each pair. `catalogs` maps split -> JD ids indexed for BM25/TF-IDF (default: from pairs)."""
    from sklearn.feature_extraction.text import TfidfVectorizer

    cv_ids = sorted(cvs)
    jd_ids = sorted(jds)
    cv_info = {c: cv_fields(cvs[c]["cv_text"]) for c in cv_ids}
    jd_info = {j: jd_fields(jds[j]) for j in jd_ids}
    for info in (*cv_info.values(), *jd_info.values()):
        info["occ"] = classify(info["title"])

    holder = {}
    cv_full = embed([cvs[c]["cv_text"] for c in cv_ids], "query: ", cache_dir, holder)
    jd_full = embed([jds[j] for j in jd_ids], "passage: ", cache_dir, holder)
    cv_title = embed([cv_info[c]["title"] for c in cv_ids], "query: ", cache_dir, holder)
    jd_title = embed([jd_info[j]["title"] for j in jd_ids], "passage: ", cache_dir, holder)
    cv_pos = {c: i for i, c in enumerate(cv_ids)}
    jd_pos = {j: i for i, j in enumerate(jd_ids)}

    # Keyword statistics come from the JD catalog of each split (what a search engine would index).
    split_jds = catalogs or defaultdict(set)
    if catalogs is None:
        for p in pairs:
            split_jds[p["split"]].add(p["job_id"])
    bm25_syl = {s: BM25([syllables(jds[j]) for j in ids]) for s, ids in split_jds.items()}
    bm25_vi = {s: BM25([vi_words(jds[j]) for j in ids]) for s, ids in split_jds.items()}
    tfidf = TfidfVectorizer(analyzer=vi_words, sublinear_tf=True, min_df=2)
    tfidf.fit([jds[j] for j in sorted(split_jds["train"])])
    cv_tfidf = tfidf.transform([cvs[c]["cv_text"] for c in cv_ids])
    jd_tfidf = tfidf.transform([jds[j] for j in jd_ids])

    rows = []
    for p in pairs:
        c, j = p["cv_id"], p["job_id"]
        ci, ji = cv_info[c], jd_info[j]
        cv_skills, jd_skills = set(ci["skills"]), set(ji["skills"])
        cv_words = set(vi_words(cvs[c]["cv_text"]))
        covered = [all(w in cv_words for w in vi_words(s)) for s in jd_skills]
        rel = relation(ci["occ"], ji["occ"])
        gap = ji["years"] - ci["years"]
        rows.append({
            "cv_id": c, "job_id": j, "split": p["split"], "candidate": p["candidate"], "label": p["label"],
            "bm25_syllable": bm25_syl[p["split"]].score(syllables(cvs[c]["cv_text"]), syllables(jds[j])),
            "bm25_pyvi": bm25_vi[p["split"]].score(vi_words(cvs[c]["cv_text"]), vi_words(jds[j])),
            "tfidf_pyvi": float(cv_tfidf[cv_pos[c]].multiply(jd_tfidf[jd_pos[j]]).sum()),
            "emb_full": float(cv_full[cv_pos[c]] @ jd_full[jd_pos[j]]),
            "emb_title": float(cv_title[cv_pos[c]] @ jd_title[jd_pos[j]]),
            "skill_exact": len(cv_skills & jd_skills) / len(jd_skills) if jd_skills else 0.0,
            "skill_cover": sum(covered) / len(covered) if covered else 0.0,
            "year_gap": gap, "year_short": max(gap, 0.0),
            "level_under": max(ji["level"] - ci["level"], 0), "level_over": max(ci["level"] - ji["level"], 0),
            "occ_same_role": float(rel == "same_role"), "occ_same_family": float(rel == "same_family"),
            "occ_related_family": float(rel == "related_family"),
        })
    return rows


# ---------------------------------------------------------------- metrics
def dcg(gains):
    return sum(g / math.log2(i + 2) for i, g in enumerate(gains))


def evaluate(rows: list[dict], score_key) -> dict:
    """Mean metrics over CVs with > 5 candidates, at least one Good Fit and at least two labels."""
    by_cv = defaultdict(list)
    for row in rows:
        by_cv[row["cv_id"]].append(row)
    per_cv = {}
    for cv, items in by_cv.items():
        labels = Counter(r["label"] for r in items)
        if len(items) <= 5 or not labels["Good Fit"] or len(labels) < 2:
            continue
        ranked = sorted(items, key=lambda r: (-score_key(r), r["job_id"]))
        gains = [GAIN[r["label"]] for r in ranked]
        ideal = sorted(gains, reverse=True)
        good = labels["Good Fit"]
        first_good = next(i for i, r in enumerate(ranked) if r["label"] == "Good Fit")
        per_cv[cv] = {
            "ndcg@5": dcg(gains[:5]) / dcg(ideal[:5]), "ndcg@10": dcg(gains[:10]) / dcg(ideal[:10]),
            "recall@5": sum(r["label"] == "Good Fit" for r in ranked[:5]) / good,
            "recall@10": sum(r["label"] == "Good Fit" for r in ranked[:10]) / good,
            "mrr": 1 / (first_good + 1),
            "hard_neg@5": sum(r["candidate"] in HARD for r in ranked[:5]) / 5,
        }
    keys = next(iter(per_cv.values())).keys()
    return {"cvs": len(per_cv), **{k: round(float(np.mean([m[k] for m in per_cv.values()])), 4) for k in keys},
            "_per_cv": per_cv}


def bootstrap_diff(a: dict, b: dict, metric: str, n: int = 5000) -> list[float]:
    cvs = sorted(set(a) & set(b))
    diffs = np.array([a[c][metric] - b[c][metric] for c in cvs])
    rng = np.random.default_rng(BOOTSTRAP_SEED)
    means = diffs[rng.integers(0, len(diffs), (n, len(diffs)))].mean(axis=1)
    return [round(float(np.percentile(means, 2.5)), 4), round(float(np.percentile(means, 97.5)), 4)]


# ---------------------------------------------------------------- learning to rank
def make_model(kind: str, param):
    from sklearn.ensemble import HistGradientBoostingRegressor
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler

    if kind == "logreg":
        return make_pipeline(StandardScaler(), LogisticRegression(C=param, max_iter=2000))
    return HistGradientBoostingRegressor(max_depth=param, learning_rate=0.05, max_iter=300, random_state=0)


def fit_predict(kind, param, features, train_rows, score_rows):
    x = np.array([[r[f] for f in features] for r in train_rows])
    y = np.array([GAIN[r["label"]] for r in train_rows])
    model = make_model(kind, param).fit(x, y)
    xs = np.array([[r[f] for f in features] for r in score_rows])
    # Logistic regression: expected gain over the three ordered labels.
    scores = model.predict_proba(xs) @ model.classes_ if kind == "logreg" else model.predict(xs)
    return model, scores


LTR_CONFIGS = {
    "ltr_text": TEXT_FEATURES,
    "ltr_text+fields": TEXT_FEATURES + FIELD_FEATURES,
}
GRID = [("logreg", 0.1), ("logreg", 1.0), ("logreg", 10.0), ("hgb", 3), ("hgb", 6)]
SINGLE = ["bm25_syllable", "bm25_pyvi", "tfidf_pyvi", "emb_full", "emb_title"]


def strip(result):
    return {k: v for k, v in result.items() if not k.startswith("_")}


def run(data: Path, out: Path) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    cvs, jds, pairs = load(data)
    rows = build_features(cvs, jds, pairs, out / "cache")
    with (out / "features.csv").open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    split = defaultdict(list)
    for row in rows:
        split[row["split"]].append(row)

    validation = {name: strip(evaluate(split["val"], lambda r, f=name: r[f])) for name in SINGLE}
    chosen = {}
    for name, features in LTR_CONFIGS.items():
        for hard in (True, False):
            train = split["train"] if hard else [r for r in split["train"] if r["candidate"] not in HARD]
            label = f"{name}{'' if hard else ' (no hard negatives in training)'}"
            best = None
            for kind, param in GRID:
                _, scores = fit_predict(kind, param, features, train, split["val"])
                score_of = dict(zip((id(r) for r in split["val"]), scores))
                result = evaluate(split["val"], lambda r, s=score_of: s[id(r)])
                validation[f"{label} [{kind} {param}]"] = strip(result)
                if best is None or result["ndcg@10"] > best[0]:
                    best = (result["ndcg@10"], kind, param)
            chosen[label] = {"features": features, "hard": hard, "kind": best[1], "param": best[2]}
    (out / "validation.json").write_text(json.dumps({"results": validation, "chosen": chosen}, ensure_ascii=False,
                                                    indent=2), encoding="utf-8")

    # Test: single methods plus each LTR configuration chosen on val; fit once on train, score once.
    test_results, per_cv, test_scores = {}, {}, {name: [r[name] for r in split["test"]] for name in SINGLE}
    for name in SINGLE:
        result = evaluate(split["test"], lambda r, f=name: r[f])
        per_cv[name], test_results[name] = result["_per_cv"], strip(result)
    for label, config in chosen.items():
        train = split["train"] if config["hard"] else [r for r in split["train"] if r["candidate"] not in HARD]
        model, scores = fit_predict(config["kind"], config["param"], config["features"], train, split["test"])
        joblib.dump({"model": model, "features": config["features"], "kind": config["kind"]},
                    out / f"{re.sub(r'[^a-z0-9+]+', '-', label.lower()).strip('-')}.joblib")
        score_of = dict(zip((id(r) for r in split["test"]), scores))
        result = evaluate(split["test"], lambda r, s=score_of: s[id(r)])
        per_cv[label], test_results[label] = result["_per_cv"], strip(result) | {"config": f"{config['kind']} "
                                                                                              f"{config['param']}"}
        test_scores[label] = list(scores)
    comparisons = {}
    for label in chosen:
        for baseline in ("bm25_pyvi", "emb_full"):
            comparisons[f"{label} - {baseline}"] = {m: bootstrap_diff(per_cv[label], per_cv[baseline], m)
                                                   for m in ("ndcg@10", "recall@5")}
    test = {"results": test_results, "bootstrap_95ci": comparisons}
    (out / "test.json").write_text(json.dumps(test, ensure_ascii=False, indent=2), encoding="utf-8")
    with (out / "scores_test.csv").open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["cv_id", "job_id", "candidate", "label", *test_scores])
        for i, row in enumerate(split["test"]):
            writer.writerow([row["cv_id"], row["job_id"], row["candidate"], row["label"],
                             *(round(float(v[i]), 6) for v in test_scores.values())])
    return {"validation": validation, "chosen": chosen, "test": test}


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--data", type=Path, default=DATA)
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args()
    result = run(args.data, args.out)
    print(json.dumps(result["chosen"], ensure_ascii=False, indent=1))
    for name, metrics in result["test"]["results"].items():
        print(f"{name:<55} " + " ".join(f"{k}={v}" for k, v in metrics.items()))
    print(json.dumps(result["test"]["bootstrap_95ci"], indent=1))


if __name__ == "__main__":
    main()
