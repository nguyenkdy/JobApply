"""Prepare the two offline CV -> JD evaluation protocols from published labels."""

import argparse
import csv
import hashlib
import json
import statistics
from collections import Counter, defaultdict
from pathlib import Path
from urllib.request import urlopen

DATASET = "cnamuangtoun/resume-job-description-fit"
REVISION = "08978e21714984bb417547d2c0f9b477f5298163"
CHECKSUMS = {
    "train": "b86fa488a21258015de1750633a9ac410f701ff96bf533f68978dbe3adec6d40",
    "test": "f3c48f4cc3559bf192ebb9c241a30c601b5b8b3eee6f1656dd4d26dfd4b0887a",
}
LABELS = {"No Fit", "Potential Fit", "Good Fit"}
DATA = Path(__file__).resolve().parents[1] / "data" / "matching"


def content_id(value):
    return hashlib.sha256(" ".join(value.split()).encode("utf-8")).hexdigest()


def source_file(split, download):
    path = DATA / "source" / REVISION / f"{split}.csv"
    if download and not path.exists():
        url = f"https://huggingface.co/datasets/{DATASET}/resolve/{REVISION}/{split}.csv?download=true"
        with urlopen(url, timeout=90) as response:
            payload = response.read()
        if hashlib.sha256(payload).hexdigest() != CHECKSUMS[split]:
            raise ValueError(f"Checksum mismatch for download: {split}")
        path.parent.mkdir(parents=True, exist_ok=True)
        temp = path.with_suffix(".part")
        temp.write_bytes(payload)
        temp.replace(path)
    with path.open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != CHECKSUMS[split]:
            raise ValueError(f"Checksum mismatch: {path}")
    return path


def read_pairs(download):
    groups = defaultdict(list)
    raw_counts = {}
    for source in CHECKSUMS:
        counts = Counter()
        with source_file(source, download).open(encoding="utf-8-sig", newline="") as f:
            rows = csv.DictReader(f)
            if rows.fieldnames != ["resume_text", "job_description_text", "label"]:
                raise ValueError(f"Unexpected schema in {source}")
            for record, row in enumerate(rows, start=1):
                label = row["label"]
                if label not in LABELS or not all(row[key].strip() for key in ("resume_text", "job_description_text")):
                    raise ValueError(f"Unexpected label or empty text at {source} record {record}")
                cv, jd = content_id(row["resume_text"]), content_id(row["job_description_text"])
                groups[cv, jd].append(dict(cv_id=cv, jd_id=jd, label=label, source=source, record=record))
                counts[label] += 1
        raw_counts[source] = dict(counts)
    kept, excluded = [], []
    for records in groups.values():
        if len({r["label"] for r in records}) > 1:
            excluded.extend(dict(r, reason="conflicting_labels") for r in records)
        else:
            kept.append(records[0])
            excluded.extend(dict(r, reason="duplicate") for r in records[1:])
    return kept, excluded, raw_counts


def split_groups(ids, train_fraction, validation_fraction):
    # Fixed pseudo-random order independent of the labels and the order of source records.
    ordered = sorted(set(ids), key=lambda key: content_id("jobapply-v1 " + key))
    train_end = int(len(ordered) * train_fraction)
    val_end = int(len(ordered) * (train_fraction + validation_fraction))
    parts = (("train", ordered[:train_end]), ("validation", ordered[train_end:val_end]), ("test", ordered[val_end:]))
    return {key: part for part, keys in parts for key in keys}


def pool_stats(rows):
    pools = defaultdict(list)
    for row in rows:
        pools[row["cv_id"]].append(row["label"])
    counts = [len(pool) for pool in pools.values()]
    return dict(pairs=len(rows), labels=dict(Counter(r["label"] for r in rows)),
                cvs=len(pools), jds=len({r["jd_id"] for r in rows}),
                min_jds=min(counts), median_jds=statistics.median(counts), max_jds=max(counts),
                eligible_top5=sum(len(p) > 5 and "Good Fit" in p and len(set(p)) > 1 for p in pools.values()))


def write_csv(path, rows, columns):
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--download", action="store_true", help="Download missing pinned source files.")
    rows, excluded, raw_counts = read_pairs(parser.parse_args().download)
    cvs = split_groups((r["cv_id"] for r in rows), 0.70, 0.15)
    # Preserve the original test JDs; validation is drawn only from original train JDs.
    train_jds = {r["jd_id"] for r in rows if r["source"] == "train"}
    test_jds = {r["jd_id"] for r in rows if r["source"] == "test"}
    if train_jds & test_jds:
        raise ValueError("Source splits contain shared JDs")
    jds = split_groups(train_jds, 0.85, 0.15)
    jds.update(dict.fromkeys(test_jds, "test"))
    for r in rows:
        r.update(new_cv=cvs[r["cv_id"]], new_jd=jds[r["jd_id"]])
    protocols = {p: {s: pool_stats([r for r in rows if r[p] == s]) for s in ("train", "validation", "test")}
                 for p in ("new_cv", "new_jd")}
    report = dict(dataset=DATASET, revision=REVISION, sha256=CHECKSUMS, raw_labels=raw_counts,
                  kept=len(rows), excluded_rows=dict(Counter(r["reason"] for r in excluded)),
                  conflicting_pairs=len({(r["cv_id"], r["jd_id"]) for r in excluded if r["reason"] == "conflicting_labels"}),
                  protocols=protocols)
    out = DATA / "prepared"
    out.mkdir(parents=True, exist_ok=True)
    columns = ["cv_id", "jd_id", "source", "record", "label"]
    write_csv(out / "pairs.csv", rows, columns + ["new_cv", "new_jd"])
    write_csv(out / "excluded.csv", excluded, columns + ["reason"])
    (out / "summary.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
