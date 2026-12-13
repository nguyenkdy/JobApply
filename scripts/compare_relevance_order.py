"""Fit and audit English CV-to-JD rankings using only the source relevance labels."""

import argparse
import csv
import json
import sys
from collections import defaultdict

import joblib
import numpy as np
from scipy.sparse import csr_matrix, hstack
from sklearn.feature_extraction import DictVectorizer
from sklearn.linear_model import LogisticRegression

from experiment_jd_experience import DIAG_CV, add_lexical_similarity, enriched, read_documents
from english_ranker import EnglishRanker
from explain_matching_pair import probability_contributions
from matching_baselines import DATA, GAIN, encode
from matching_features import clean, experience, profile
from matching_inputs import scoring_text
from train_matching import evaluate, hard_negatives, matrix, pair, read_split

OUT = DATA / "ranking-order"


def lookup(path):
    with path.open(encoding="utf8", newline="") as file:
        return list(csv.DictReader(file))


def serialize(name, data):
    (OUT / name).write_text(json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False), encoding="utf8")


def term_pairs(rows, profiles):
    # A feature is active only when the CV contains the first professional term
    # and the JD contains the second. No document IDs or source labels enter X.
    keys = {}
    for side in ("cv", "jd"):
        for key, prof in profiles[side].items():
            keys[side, key] = {kind + ":" + f["term"] for kind in ("skills", "titles") for f in prof[kind]}
    for r in rows:
        cv, jd = pair(r)
        yield {a + "|" + b: 1 for a in keys["cv", cv] for b in keys["jd", jd]}


def prepare(rows, profiles, base):
    docs = read_documents(rows)
    current = {k: experience(clean(t), "jd") for k, t in docs["jd"].items()}
    result = enriched(rows, profiles, current)
    add_lexical_similarity(result, docs, base["vectorizer"])
    return result


def ordered_metrics(rows, scores):
    per, report = evaluate(rows, scores)
    groups = defaultdict(list)
    for row, score in zip(rows, scores, strict=True):
        groups[row["cv_id"]].append((float(score), row["jd_id"], row["label"]))
    for item in per:
        ranked = sorted(groups[item["cv_id"]], key=lambda r: (-r[0], r[1]))
        g = np.array([GAIN[label] for _, _, label in ranked])
        item["precision_at_5"] = float(np.mean(g[:5] == 2))
        pairs = np.triu_indices(len(g), k=1)
        high, low = g[pairs[0]], g[pairs[1]]
        item["pair_order_accuracy"] = float(np.sum(high > low) / np.sum(high != low))
    for key in ("precision_at_5", "pair_order_accuracy"):
        report[key] = float(np.mean([r[key] for r in per]))
    return report, per


def aggregate(rows, scores, exclude_diagnostic=False):
    if exclude_diagnostic:
        keep = [i for i, row in enumerate(rows) if row["cv_id"] != DIAG_CV]
        rows, scores = [rows[i] for i in keep], scores[keep]
    return ordered_metrics(rows, scores)[0]


def score(probs, classes, rule):
    pgood = probs[:, list(classes).index("Good Fit")]
    if rule == "expected_gain":
        return pgood + 0.5 * probs[:, list(classes).index("Potential Fit")]
    return pgood


def model_inputs(rows, profiles, base, encoder, fit=False):
    dense = base["pipeline"][:-1].transform(matrix(rows, base["columns"]))
    features = term_pairs(rows, profiles)
    terms = encoder.fit_transform(features) if fit else encoder.transform(features)
    return hstack([csr_matrix(dense), terms], format="csr")


def diagnostic(rows, baseline, selected, base, labels, probs):
    indices = [i for i, r in enumerate(rows) if r["cv_id"] == DIAG_CV]
    rankings = {}
    for name, scores in (("previous", baseline), ("candidate", selected)):
        order = sorted(indices, key=lambda i: (-scores[i], rows[i]["jd_id"]))
        rankings[name] = [
            dict(
                rank=j,
                jd_id=rows[i]["jd_id"],
                label=rows[i]["label"],
                score=float(scores[i]),
                source=rows[i]["source"],
                record=rows[i]["record"],
            )
            for j, i in enumerate(order, 1)
        ]
        if name == "candidate":
            for item, i in zip(rankings[name], order, strict=True):
                item["probabilities"] = dict(zip(labels, probs[i], strict=True))
    order = sorted(indices, key=lambda i: (-baseline[i], rows[i]["jd_id"]))
    wrong = [i for i in order[:5] if rows[i]["label"] == "Potential Fit"]
    missed = [i for i in order[5:] if rows[i]["label"] == "Good Fit"][:2]
    x = matrix(rows, base["columns"])
    pipe = base["pipeline"]
    comparisons = []
    for i in wrong:
        for j in missed:
            effects = probability_contributions(pipe, x[i], x[j], list(pipe.classes_).index("Good Fit"))
            comparisons.append(
                dict(
                    potential_rank=order.index(i) + 1,
                    good_rank=order.index(j) + 1,
                    probability_gap_pp=100 * float(baseline[i] - baseline[j]),
                    effects_pp=dict(zip(base["columns"], 100 * np.array(effects), strict=True)),
                )
            )
    serialize("diagnostic-49.json", rankings | {"previous_inversions": comparisons})


def replay_demo(saved, base):
    folder = DATA / "demo-heldout-7aced869"
    jobs = json.loads((folder / "published-catalog.json").read_text(encoding="utf8"))
    text = scoring_text(sys.stdin.read())
    ranker = EnglishRanker()
    postings = {j["id"]: "\n".join(j[k] for k in ("title", "description", "requirements")) for j in jobs}
    catalog = ranker.catalog(tuple(sorted(postings.items())))
    vec = encode({"cv": text}, ranker.root, batch_size=1, runtime=ranker.runtime)["cv"]
    rows = [
        r | {"cv_id": "cv", "jd_id": k}
        for k, r in zip(catalog.ids, catalog.features(text, vec, catalog.ids), strict=True)
    ]
    for row in rows:
        gap = row["min_stated_years_difference"]
        row["below_stated_threshold"] = int(gap is not None and gap < 0)
    add_lexical_similarity(rows, {"cv": {"cv": text}, "jd": postings}, base["vectorizer"])
    profiles = {"cv": {"cv": profile(text, "cv")}, "jd": catalog.profiles}
    model = saved["model"]
    probs = model.predict_proba(model_inputs(rows, profiles, base, saved["encoder"]))
    predicted = score(probs, model.classes_, saved["rule"])
    old_model = ranker.bundle["pipeline"]
    old = score(old_model.predict_proba(matrix(rows, ranker.bundle["columns"])), old_model.classes_, "good")
    web = json.loads((folder / "web-result.json").read_text(encoding="utf8"))
    refs = {r["job_id"]: r for r in web["comparison"]["jobs"]}
    names = {j["id"]: j["title"] for j in jobs}
    old_order = sorted(range(len(rows)), key=lambda i: (-old[i], catalog.ids[i]))
    items = []
    for rank, i in enumerate(sorted(range(len(rows)), key=lambda i: (-predicted[i], catalog.ids[i])), 1):
        jd = catalog.ids[i]
        ref = refs.get(jd)
        old_rank = old_order.index(i) + 1
        if ref:
            assert old_rank == ref["global_rank"]
            np.testing.assert_allclose(old[i], ref["good_fit_score"], rtol=0, atol=1e-9)
        items.append(
            dict(
                rank=rank,
                previous_web_rank=old_rank,
                title=names[jd],
                jd_id=jd,
                score=float(predicted[i]),
                label=ref["source_label"] if ref else None,
            )
        )
    serialize("demo-23.json", items)
    print(items[:5])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--test", action="store_true", help="Evaluate the saved choice without refitting")
    parser.add_argument("--demo", action="store_true", help="Replay the saved web catalog for demo PDF text on stdin")
    args = parser.parse_args()
    OUT.mkdir(exist_ok=True)
    features = lookup(DATA / "features/pairs.csv")
    profiles = json.loads((DATA / "features/profiles.json").read_text(encoding="utf8"))
    base = joblib.load(DATA / "jd-experience/new-cv-lexical-shortfall.joblib")
    path = OUT / "candidate.joblib"
    if args.demo:
        replay_demo(joblib.load(path), base)
        return
    if args.test:
        saved = joblib.load(path)
        by_pair = {pair(r): r for r in features if r["new_cv"] == "test"}
        cached = lookup(DATA / "test/new_cv_scores.csv")
        assert len(by_pair) == len(cached) and by_pair.keys() == {pair(r) for r in cached}
        assert all(by_pair[pair(r)]["label"] == r["label"] for r in cached)
        assert not {r["cv_id"] for r in cached} & {r["cv_id"] for r in features if r["new_cv"] != "test"}
        rows = prepare([by_pair[pair(r)] | r for r in cached], profiles, base)
        model = saved["model"]
        probs = model.predict_proba(model_inputs(rows, profiles, base, saved["encoder"]))
        scores = score(probs, model.classes_, saved["rule"])
        previous = score(
            base["pipeline"].predict_proba(matrix(rows, base["columns"])), base["pipeline"].classes_, "good"
        )
        report, per = ordered_metrics(rows, scores)
        old, ref = ordered_metrics(rows, previous)
        assert [r["cv_id"] for r in per] == [r["cv_id"] for r in ref]
        idx = np.random.default_rng(42).integers(len(per), size=(5000, len(per)))
        delta_ci = {
            k: np.quantile(
                np.array([b[k] - a[k] for b, a in zip(per, ref, strict=True)])[idx].mean(axis=1), [0.025, 0.975]
            ).tolist()
            for k in report
        }
        serialize(
            "test.json",
            dict(
                candidate=report,
                previous=old,
                production=aggregate(rows, [float(r["lr"]) for r in cached]),
                eligible=len(per),
                pairs=len(rows),
                delta_ci=delta_ci,
            ),
        )
        print(report)
        return
    train, val = (prepare(read_split(features, "new_cv", s), profiles, base) for s in ("train", "validation"))
    assert not {r["cv_id"] for r in train} & {r["cv_id"] for r in val}
    encoder = DictVectorizer()
    x = model_inputs(train, profiles, base, encoder, fit=True)
    v = model_inputs(val, profiles, base, encoder)
    hard = {pair(r) for r in hard_negatives(train)}
    weight = [2 if pair(r) in hard else 1 for r in train]
    prev = score(base["pipeline"].predict_proba(matrix(val, base["columns"])), base["pipeline"].classes_, "good")
    grid = []
    best = None
    for c in (0.01, 0.1, 1.0):
        model = LogisticRegression(solver="lbfgs", C=c, max_iter=1000)
        model.fit(x, [r["label"] for r in train], sample_weight=weight)
        probs = model.predict_proba(v)
        for rule in ("good", "expected_gain"):
            scores = score(probs, model.classes_, rule)
            metrics = aggregate(val, scores, exclude_diagnostic=True)
            grid.append(dict(C=c, rule=rule, **metrics))
            key = (metrics["ndcg_at_5"], metrics["precision_at_5"], metrics["pair_order_accuracy"], -c)
            if best is None or key > best:
                best = key
                chosen = dict(model=model, encoder=encoder, rule=rule, C=c)
    joblib.dump(chosen, path)
    model = chosen["model"]
    probs = model.predict_proba(v)
    scores = score(probs, model.classes_, chosen["rule"])
    diagnostic(val, prev, scores, base, model.classes_, probs)
    report = dict(
        grid=grid, previous=aggregate(val, prev), candidate=aggregate(val, scores), C=chosen["C"], rule=chosen["rule"]
    )
    serialize("validation.json", report)
    print(report)


if __name__ == "__main__":
    main()
