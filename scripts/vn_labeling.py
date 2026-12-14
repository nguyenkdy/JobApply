"""Hand-label check of the rule labels: export a blind Excel sheet, then measure agreement once it is filled.

    python -m scripts.vn_labeling export            # -> data/vietnam-jobs/labeling/cham-nhan-200-cap.xlsx (+ key)
    python -m scripts.vn_labeling score [file.xlsx] # -> data/vietnam-jobs/labeling/agreement.json

The sheet shows only CV and JD text: no rule label and no candidate type, so the labeller is blind to the rule.
Pairs come from the test split, stratified on the rule label and shuffled. `score` reports Cohen's kappa
(unweighted and linear-weighted) between the human and the rule, the confusion matrix, and for every method of
vn_matching_eval the ROC AUC of its test score for human Good Fit vs the rest and human No Fit vs the rest.
"""

import argparse
import csv
import json
import random
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "vietnam-jobs"
OUT = DATA / "labeling"
SHEET = OUT / "cham-nhan-200-cap.xlsx"
KEY = OUT / "answer-key.csv"
LABELS = ["Good Fit", "Potential Fit", "No Fit"]
PER_LABEL = {"Good Fit": 67, "Potential Fit": 67, "No Fit": 66}
SEED = 20261215

DEFINITIONS = [
    ("Good Fit", "Ứng viên làm đúng nghề này, đủ số năm kinh nghiệm và đúng cấp bậc JD yêu cầu. "
                 "Nhà tuyển dụng nên mời phỏng vấn."),
    ("Potential Fit", "Nghề gần hoặc cùng lĩnh vực; hoặc đúng nghề nhưng thiếu ít kinh nghiệm / lệch một cấp. "
                      "Có thể cân nhắc."),
    ("No Fit", "Khác nghề, hoặc đúng nghề nhưng thiếu nhiều kinh nghiệm / cấp bậc quá xa. Không phù hợp."),
]


def load_test():
    cvs = {c["cv_id"]: c for c in map(json.loads, (DATA / "pairs" / "cvs.jsonl").open(encoding="utf-8"))}
    with (DATA / "pairs" / "pairs.csv").open(encoding="utf-8-sig", newline="") as handle:
        pairs = [p for p in csv.DictReader(handle) if p["split"] == "test"]
    needed = {p["job_id"] for p in pairs}
    jds = {}
    for line in (DATA / "prepared" / "jobs.jsonl").open(encoding="utf-8"):
        job = json.loads(line)
        if job["job_id"] in needed:
            jds[job["job_id"]] = job["jd_text"]
    return cvs, jds, pairs


def sample(pairs, rng):
    """Stratified on rule label; at most 2 pairs per CV so the sample covers many CVs."""
    chosen, per_cv = [], Counter()
    for label, count in PER_LABEL.items():
        pool = [p for p in pairs if p["label"] == label]
        rng.shuffle(pool)
        taken = 0
        for p in pool:
            if taken == count:
                break
            if per_cv[p["cv_id"]] < 2:
                per_cv[p["cv_id"]] += 1
                chosen.append(p)
                taken += 1
    rng.shuffle(chosen)
    return chosen


# ---------------------------------------------------------------- export
def export():
    from openpyxl import Workbook
    from openpyxl.comments import Comment
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.worksheet.datavalidation import DataValidation

    cvs, jds, pairs = load_test()
    chosen = sample(pairs, random.Random(SEED))
    OUT.mkdir(parents=True, exist_ok=True)

    font, bold = Font(name="Arial", size=10), Font(name="Arial", size=10, bold=True)
    title_font = Font(name="Arial", size=14, bold=True)
    header_fill = PatternFill("solid", start_color="1F3864")
    input_fill = PatternFill("solid", start_color="FFFF00")
    example_fill = PatternFill("solid", start_color="E7E6E6")
    thin = Side(style="thin", color="BFBFBF")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)
    wrap = Alignment(wrap_text=True, vertical="top")
    n = len(chosen)

    wb = Workbook()
    guide = wb.active
    guide.title = "Huong dan"
    guide["A1"] = "Chấm tay mức phù hợp CV – JD (200 cặp)"
    guide["A1"].font = title_font
    rows = [
        ("Mục đích", "Kiểm chứng nhãn do quy tắc tự sinh. Hãy chấm theo đánh giá của chính bạn như một nhà tuyển dụng."),
        ("Cách làm", f"Mở sheet 'Cham nhan'. Với mỗi dòng (2 → {n + 1}), đọc CV và JD rồi chọn nhãn ở cột E "
                     "(ô màu vàng, có danh sách thả xuống). Cột F ghi chú nếu phân vân (không bắt buộc)."),
        ("Chỉ sửa", "Cột E (Nhãn của bạn) và cột F (Ghi chú) trong sheet 'Cham nhan'. Không sửa, xóa hay sắp xếp "
                    "lại các cột khác: mã cặp ở cột B dùng để đối chiếu đáp án."),
        ("Lưu ý", "Không có đáp án trong file. CV và JD đều là dữ liệu giả lập / đã ẩn danh. Không cần chấm theo "
                  "thứ tự; có thể chấm nhiều lần và lưu lại."),
        ("Khi xong", "Lưu file (giữ định dạng .xlsx) và chạy: python -m scripts.vn_labeling score"),
    ]
    for i, (key, text) in enumerate(rows, start=3):
        guide.cell(i, 1, key).font = bold
        guide.cell(i, 2, text).font = font
        guide.cell(i, 2).alignment = wrap
    guide.cell(9, 1, "Định nghĩa nhãn").font = bold
    for i, (label, text) in enumerate(DEFINITIONS, start=10):
        guide.cell(i, 1, label).font = bold
        guide.cell(i, 2, text).font = font
        guide.cell(i, 2).alignment = wrap

    guide.cell(14, 1, "Dòng ví dụ (không tính)").font = bold
    example = ["VD", "vi-du", "TÓM TẮT\n3 năm kinh nghiệm ở vị trí kế toán tổng hợp.\n\nKỸ NĂNG\nmisa, kế toán thuế",
               "Vị trí: kế toán tổng hợp\nCấp bậc: nhân viên / chuyên viên\nKinh nghiệm: từ 2 năm kinh nghiệm\n"
               "Kỹ năng: misa, báo cáo thuế", "Good Fit", "Đúng nghề, đủ 2 năm"]
    for col, value in enumerate(example, start=1):
        cell = guide.cell(15, col, value)
        cell.font, cell.alignment, cell.fill, cell.border = font, wrap, example_fill, border

    guide.cell(17, 1, "Tiến độ").font = bold
    progress = [("Đã chấm", f"=COUNTA('Cham nhan'!E2:E{n + 1})"),
                ("Còn lại", f"={n}-B18"),
                ("Good Fit", f"=COUNTIF('Cham nhan'!E2:E{n + 1},\"Good Fit\")"),
                ("Potential Fit", f"=COUNTIF('Cham nhan'!E2:E{n + 1},\"Potential Fit\")"),
                ("No Fit", f"=COUNTIF('Cham nhan'!E2:E{n + 1},\"No Fit\")")]
    for i, (key, formula) in enumerate(progress, start=18):
        guide.cell(i, 1, key).font = font
        guide.cell(i, 2, formula).font = font
        guide.cell(i, 2).alignment = Alignment(horizontal="left")
    guide.cell(19, 3, f"{n} = tổng số cặp trong sheet 'Cham nhan'").font = Font(name="Arial", size=9, italic=True)
    guide.column_dimensions["A"].width = 22
    guide.column_dimensions["B"].width = 95
    guide.column_dimensions["C"].width = 55
    guide.column_dimensions["D"].width = 55
    guide.column_dimensions["E"].width = 14
    guide.column_dimensions["F"].width = 22

    sheet = wb.create_sheet("Cham nhan")
    headers = ["STT", "Mã cặp", "CV (đã ẩn danh)", "JD", "Nhãn của bạn", "Ghi chú"]
    for col, header in enumerate(headers, start=1):
        cell = sheet.cell(1, col, header)
        cell.font = Font(name="Arial", size=10, bold=True, color="FFFFFF")
        cell.fill, cell.border = header_fill, border
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    sheet["E1"].comment = Comment("Chọn: Good Fit / Potential Fit / No Fit", "vn_labeling")
    validation = DataValidation(type="list", formula1='"Good Fit,Potential Fit,No Fit"', allow_blank=True,
                                showErrorMessage=True, errorTitle="Nhãn không hợp lệ",
                                error="Chọn Good Fit, Potential Fit hoặc No Fit")
    sheet.add_data_validation(validation)
    key_rows = []
    for i, pair in enumerate(chosen, start=1):
        pair_id = f"P{i:03d}"
        values = [i, pair_id, cvs[pair["cv_id"]]["cv_text"], jds[pair["job_id"]], None, None]
        for col, value in enumerate(values, start=1):
            cell = sheet.cell(i + 1, col, value)
            cell.font, cell.alignment, cell.border = font, wrap, border
        sheet.cell(i + 1, 5).fill = input_fill
        sheet.cell(i + 1, 6).fill = input_fill
        validation.add(f"E{i + 1}")
        sheet.row_dimensions[i + 1].height = 230
        key_rows.append({"pair_id": pair_id, "cv_id": pair["cv_id"], "job_id": pair["job_id"],
                         "rule_label": pair["label"], "candidate": pair["candidate"], "relation": pair["relation"]})
    for col, width in zip("ABCDEF", (6, 9, 70, 55, 16, 28)):
        sheet.column_dimensions[col].width = width
    sheet.freeze_panes = "C2"
    sheet.auto_filter.ref = f"A1:F{n + 1}"
    wb.save(SHEET)

    with KEY.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(key_rows[0]))
        writer.writeheader()
        writer.writerows(key_rows)
    print(f"{SHEET} ({n} pairs) | key: {KEY}")
    print("rule labels:", dict(Counter(r["rule_label"] for r in key_rows)),
          "| candidate types:", dict(Counter(r["candidate"] for r in key_rows)),
          "| CVs:", len({r["cv_id"] for r in key_rows}))


# ---------------------------------------------------------------- score
def kappa(a: list[str], b: list[str], weighted: bool = False) -> float:
    index = {label: i for i, label in enumerate(LABELS)}
    k, n = len(LABELS), len(a)
    observed = [[0] * k for _ in range(k)]
    for x, y in zip(a, b):
        observed[index[x]][index[y]] += 1
    rows = [sum(r) for r in observed]
    cols = [sum(observed[i][j] for i in range(k)) for j in range(k)]

    def weight(i, j):
        return abs(i - j) / (k - 1) if weighted else float(i != j)

    disagree_obs = sum(weight(i, j) * observed[i][j] for i in range(k) for j in range(k)) / n
    disagree_exp = sum(weight(i, j) * rows[i] * cols[j] for i in range(k) for j in range(k)) / (n * n)
    return 1 - disagree_obs / disagree_exp if disagree_exp else 1.0


def auc(positive: list[float], negative: list[float]) -> float | None:
    if not positive or not negative:
        return None
    wins = sum((p > q) + 0.5 * (p == q) for p in positive for q in negative)
    return wins / (len(positive) * len(negative))


def score(path: Path):
    from openpyxl import load_workbook

    sheet = load_workbook(path, read_only=True)["Cham nhan"]
    human = {}
    for row in sheet.iter_rows(min_row=2, values_only=True):
        pair_id, label = row[1], (row[4] or "").strip() if isinstance(row[4], str) else None
        if pair_id and label in LABELS:
            human[pair_id] = label
    with KEY.open(encoding="utf-8-sig", newline="") as handle:
        key = {r["pair_id"]: r for r in csv.DictReader(handle)}
    labelled = sorted(set(human) & set(key))
    if not labelled:
        raise SystemExit("Chưa có dòng nào được chấm trong cột E.")
    rule = [key[p]["rule_label"] for p in labelled]
    hum = [human[p] for p in labelled]

    confusion = {r: {h: 0 for h in LABELS} for r in LABELS}
    for r, h in zip(rule, hum):
        confusion[r][h] += 1
    by_candidate = defaultdict(lambda: [0, 0])
    for p in labelled:
        by_candidate[key[p]["candidate"]][0] += key[p]["rule_label"] == human[p]
        by_candidate[key[p]["candidate"]][1] += 1

    scores = {}
    with (DATA / "eval" / "scores_test.csv").open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        methods = [c for c in reader.fieldnames if c not in ("cv_id", "job_id", "candidate", "label")]
        for row in reader:
            scores[(row["cv_id"], row["job_id"])] = {m: float(row[m]) for m in methods}
    method_auc = {}
    for method in methods:
        values = {p: scores[(key[p]["cv_id"], key[p]["job_id"])][method] for p in labelled}
        method_auc[method] = {
            "auc_good_vs_rest": auc([values[p] for p in labelled if human[p] == "Good Fit"],
                                    [values[p] for p in labelled if human[p] != "Good Fit"]),
            "auc_fit_vs_nofit": auc([values[p] for p in labelled if human[p] != "No Fit"],
                                    [values[p] for p in labelled if human[p] == "No Fit"]),
        }
    result = {
        "file": str(path), "labelled": len(labelled), "of": len(key),
        "agreement": round(sum(r == h for r, h in zip(rule, hum)) / len(labelled), 4),
        "cohen_kappa": round(kappa(rule, hum), 4), "cohen_kappa_linear": round(kappa(rule, hum, True), 4),
        "confusion_rule_rows_human_cols": confusion,
        "agreement_by_candidate_type": {k: f"{v[0]}/{v[1]}" for k, v in sorted(by_candidate.items())},
        "human_label_counts": dict(Counter(hum)),
        "method_auc_on_human_labels": {m: {k: (round(v, 4) if v is not None else None) for k, v in a.items()}
                                       for m, a in method_auc.items()},
    }
    (OUT / "agreement.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("export")
    scorer = sub.add_parser("score")
    scorer.add_argument("file", nargs="?", type=Path, default=SHEET)
    args = parser.parse_args()
    export() if args.command == "export" else score(args.file)


if __name__ == "__main__":
    main()
