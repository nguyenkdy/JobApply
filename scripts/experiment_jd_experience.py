"""Audit the original comparable pairs and evaluate experience encodings offline."""
import argparse
import csv
import json
from collections import Counter, defaultdict

import joblib
import numpy as np
from sklearn.base import clone
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression

from matching_features import clean, compare, experience, values
from matching_baselines import GAIN
from prepare_matching import DATA, content_id, source_file, write_csv
from professional_cv import professional_text
from train_matching import evaluate, hard_negatives, matrix, pair, read_split

COUNT = "comparable_experience_scopes"
GAP = "min_stated_years_difference"
DIAG_CV = "d0a9a235028a94c7f8f71b11ac1987db9e8a17e1f2f333a0df329cd02a3e1093"
DIAG_JDS = ("7e213bd99c7b0129b02c14430e18701a37517385ef55ba2770a5f6c22eac9029",
            "571020a0af76eb78952fcb4746b891166a6329c85c19d192e3d084409f58c607")


def read_documents(rows):
    needed = {(r["source"], int(r["record"])): r for r in rows}
    docs = {"cv": {}, "jd": {}}
    for source in sorted({s for s, _ in needed}):
        with source_file(source, False).open(encoding="utf-8-sig", newline="") as f:
            for i, raw in enumerate(csv.DictReader(f), 1):
                row = needed.get((source, i))
                if row is None:
                    continue
                assert raw["label"] == row["label"]
                for side, column in (("cv", "resume_text"), ("jd", "job_description_text")):
                    key = row[side + "_id"]
                    assert key == content_id(raw[column])
                    docs[side][key] = raw[column]
    return docs


def matching_facts(cv, jd):
    for scope in sorted({f["scope"] for f in jd} - {"_unspecified"}):
        held = [f for f in cv if f["scope"] == scope]
        asked = [f for f in jd if f["scope"] == scope and f["status"] != "preferred"]
        if len({f["years"] for f in held}) == len({f["years"] for f in asked}) == 1:
            yield scope, held[0], asked[0]


def audit_training(train, cached, docs):
    audit = []
    for row in train:
        if row[GAP] == "":
            continue
        cv, jd = pair(row)
        for scope, held, asked in matching_facts(cached["cv"][cv]["experience"], cached["jd"][jd]["experience"]):
            item = {key: row[key] for key in ("source", "record", "cv_id", "jd_id", "label")}
            item.update(scope=scope, cv_years=held["years"], jd_years=asked["years"], gap=float(row[GAP]))
            for side, fact, key in (("cv", held, cv), ("jd", asked, jd)):
                start, end = fact["span"]
                text = clean(docs[side][key])
                item[side + "_number_text"] = text[start:end]
            audit.append(item)
    return audit


def add_lexical_similarity(rows, docs, vectorizer):
    cv_ids, jd_ids = (sorted({r[s + "_id"] for r in rows}) for s in ("cv", "jd"))
    cvs = vectorizer.transform([professional_text(docs["cv"][k]) for k in cv_ids])
    jds = vectorizer.transform([docs["jd"][k] for k in jd_ids])
    similarities = (cvs @ jds.T).toarray()
    ci, ji = ({key: i for i, key in enumerate(keys)} for keys in (cv_ids, jd_ids))
    for row in rows:
        cv, jd = pair(row)
        row["tfidf_cosine"] = float(similarities[ci[cv], ji[jd]])


def enriched(rows, cached, current):
    result = []
    for row in rows:
        cv, jd = pair(row)
        facts = dict(cached["jd"][jd], experience=current[jd])
        updated = row | compare(cached["cv"][cv], facts)
        gap = updated[GAP]
        updated["meets_stated_threshold"] = int(gap is not None and gap >= 0)
        updated["below_stated_threshold"] = int(gap is not None and gap < 0)
        updated["years_below_threshold"] = max(-gap, 0) if gap is not None else 0
        for field in ("skills", "titles"):
            candidate = values(cached["cv"][cv][field])
            posting = values(facts[field])
            union = candidate | posting
            updated[field + "_jaccard"] = len(candidate & posting) / len(union) if candidate and posting else None
        result.append(updated)
    return result


def record(valid, scores):
    _, stats = evaluate(valid, scores)
    group = sorted(((s, r["jd_id"]) for r, s in zip(valid, scores, strict=True) if r["cv_id"] == DIAG_CV),
                   key=lambda entry: (-entry[0], entry[1]))
    stats["diagnostic"] = {jd[:8]: {"rank": i, "score": float(s)}
                           for i, (s, jd) in enumerate(group, 1) if jd in DIAG_JDS}
    return stats


def fit_pairwise(train, columns, template, weights):
    # Each preference follows two original labels for the same CV.
    transform = clone(template[:-1])
    x = transform.fit_transform(matrix(train, columns))
    indices = defaultdict(list)
    for i, r in enumerate(train):
        indices[r["cv_id"]].append(i)
    gain = np.array([GAIN[r["label"]] for r in train])
    differences, mass = [], []
    for group in indices.values():
        idx = np.array(group)
        high, low = np.where(gain[idx, None] > gain[idx])
        if not len(high):
            continue
        hi, lo = idx[high], idx[low]
        weight = (gain[hi] - gain[lo]) * np.asarray(weights)[lo]
        differences.append(x[hi] - x[lo])
        mass.append(weight / weight.sum())
    delta, mass = np.concatenate(differences), np.concatenate(mass)
    mass *= len(train) / (2 * mass.sum())
    ranking = LogisticRegression(C=template.steps[-1][1].C, fit_intercept=False, max_iter=1000)
    ranking.fit(np.vstack([delta, -delta]), np.repeat([1, 0], len(delta)), sample_weight=np.tile(mass, 2))
    calibration = LogisticRegression(max_iter=1000).fit(ranking.decision_function(x)[:, None], [r["label"] for r in train])
    return transform, ranking, calibration


def pairwise_scores(fitted, rows, columns):
    transform, ranking, calibration = fitted
    values = ranking.decision_function(transform.transform(matrix(rows, columns)))
    return calibration.predict_proba(values[:, None])[:, list(calibration.classes_).index("Good Fit")]


def test_candidate(features, candidate_path, cached, seen_cvs):
    # Load the selected artifact. This branch never fits or selects a model.
    candidate = joblib.load(candidate_path)
    features_by_pair = {pair(r): r for r in features if r["new_cv"] == "test"}
    with (DATA / "test/new_cv_scores.csv").open(encoding="utf8", newline="") as f:
        scores = list(csv.DictReader(f))
    assert len(scores) == len(features_by_pair) and {pair(r) for r in scores} == features_by_pair.keys()
    assert all(r["label"] == features_by_pair[pair(r)]["label"] and r["cv_id"] not in seen_cvs for r in scores)
    test = [features_by_pair[pair(r)] | r for r in scores]
    docs = read_documents(test)
    current = {k: experience(clean(text), "jd") for k, text in docs["jd"].items()}
    test = enriched(test, cached, current)
    add_lexical_similarity(test, docs, candidate["vectorizer"])
    model = candidate["pipeline"]
    probabilities = model.predict_proba(matrix(test, candidate["columns"]))[:, list(model.classes_).index("Good Fit")]
    old, baseline = evaluate(test, [float(r["lr"]) for r in test])
    new, results = evaluate(test, probabilities)
    assert [r["cv_id"] for r in old] == [r["cv_id"] for r in new]
    rng = np.random.default_rng(42)
    resamples = rng.integers(len(new), size=(5000, len(new)))
    intervals = {}
    for metric in baseline:
        delta = np.array([b[metric] - a[metric] for a, b in zip(old, new, strict=True)])
        intervals[metric] = np.quantile(delta[resamples].mean(axis=1), [0.025, 0.975]).tolist()
    return {"pairs": len(test), "eligible_cvs": len(old), "baseline": baseline, "candidate": results,
            "delta_bootstrap_95": intervals, "known_gaps": sum(r[GAP] is not None for r in test)}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--test-selected", action="store_true", help="Evaluate the selected saved candidate on held-out CVs")
    args = parser.parse_args()
    out = DATA / "jd-experience"
    out.mkdir(exist_ok=True)
    candidate_path = out / "new-cv-lexical-shortfall.joblib"
    with (DATA / "features/pairs.csv").open(encoding="utf8", newline="") as f:
        features = list(csv.DictReader(f))
    cached = json.loads((DATA / "features/profiles.json").read_text(encoding="utf8"))
    if args.test_selected:
        seen = {r["cv_id"] for r in features if r["new_cv"] != "test"}
        result = test_candidate(features, candidate_path, cached, seen)
        (out / "selected-test.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf8")
        print(json.dumps(result, indent=2))
        return
    train, valid = (read_split(features, "new_cv", split) for split in ("train", "validation"))
    assert not {r["cv_id"] for r in train} & {r["cv_id"] for r in valid}
    docs = read_documents(train + valid)
    audit = audit_training(train, cached, docs)
    current = {key: experience(clean(text), "jd") for key, text in docs["jd"].items()}
    bundle = joblib.load(DATA / "lr/new_cv.joblib")
    pipeline, full = bundle["pipeline"], bundle["columns"]
    good = list(pipeline.classes_).index("Good Fit")
    base = tuple(c for c in full if c not in (COUNT, GAP))
    report = {"frozen_original": record(valid, pipeline.predict_proba(matrix(valid, full))[:, good])}
    train, valid = (enriched(rows, cached, current) for rows in (train, valid))
    vocabulary = TfidfVectorizer(ngram_range=(1, 2), min_df=2, stop_words="english", sublinear_tf=True)
    vocabulary.fit(docs["jd"][k] for k in sorted({r["jd_id"] for r in train}))
    for rows in (train, valid):
        add_lexical_similarity(rows, docs, vocabulary)
    report["frozen_updated"] = record(valid, pipeline.predict_proba(matrix(valid, full))[:, good])
    hard = {pair(r) for r in hard_negatives(train)}
    weights = [bundle["config"]["negative_weight"] if pair(r) in hard else 1 for r in train]
    sizes = Counter(r["cv_id"] for r in train)
    per_cv = np.array([w / sizes[r["cv_id"]] for w, r in zip(weights, train, strict=True)])
    per_cv *= sum(weights) / per_cv.sum()
    for name, columns in {
        "retrained_full": full, "count_only": (*base, COUNT), "gap_only": (*base, GAP),
        "without_experience": base, "threshold": (*base, "meets_stated_threshold", "below_stated_threshold"),
        "shortfall_flag": (*base, "below_stated_threshold"),
        "shortfall_years": (*base, "years_below_threshold"),
        "count_and_shortfall": (*base, COUNT, "years_below_threshold"),
        "shortfall_and_overlap": (*base, "below_stated_threshold", "skills_jaccard", "titles_jaccard"),
        "overlap_without_experience": (*base, "skills_jaccard", "titles_jaccard"),
        "equal_cv_shortfall": (*base, "below_stated_threshold"),
        "equal_cv_full": full,
        "equal_cv_no_experience": base,
        "lexical_shortfall": (*base, "below_stated_threshold", "tfidf_cosine"),
        "lexical_full": (*full, "tfidf_cosine"),
        "lexical_no_experience": (*base, "tfidf_cosine"),
    }.items():
        model = clone(pipeline)
        model.fit(matrix(train, columns), [r["label"] for r in train],
                  logisticregression__sample_weight=per_cv if name.startswith("equal_cv_") else weights)
        report[name] = record(valid, model.predict_proba(matrix(valid, columns))[:, good])
        if name == "lexical_shortfall":
            joblib.dump(dict(pipeline=model, columns=columns, vectorizer=vocabulary, protocol="new_cv"), candidate_path)
    for name, columns in {"pairwise_full": full, "pairwise_shortfall": (*base, "below_stated_threshold"),
                          "pairwise_no_experience": base}.items():
        fitted = fit_pairwise(train, columns, pipeline, weights)
        report[name] = record(valid, pairwise_scores(fitted, valid, columns))
    write_csv(out / "original-training-audit.csv", audit, list(audit[0]))
    result = {"train_pairs": len(train), "validation_pairs": len(valid), "known_original": len(audit),
              "known_current": sum(r[GAP] is not None for r in train),
              "labels_current": dict(Counter(r["label"] for r in train if r[GAP] is not None)),
              "conditions": report}
    (out / "experience-experiment.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
