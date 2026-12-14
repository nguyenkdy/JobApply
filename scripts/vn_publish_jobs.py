"""Put the Vietnamese demo on JobApply: a catalog of Vietnamese JDs and synthetic CV PDFs to upload.

    python -m scripts.vn_publish_jobs select                      # local: fixtures + PDFs + expected labels
    python -m scripts.vn_publish_jobs publish --base-url URL      # needs the running JobApply (MyServer VM)
    python -m scripts.vn_publish_jobs publish --base-url URL --dry-run

`select` writes data/vietnam-jobs/publish/:
  jobs.json         postings in the structured format read by scripts/vn_production_ranker.posting_jd_text
  cv-*.pdf          synthetic CVs (test split + the Python/Django example); fake personal header on purpose,
                    so the web demo also shows the PII filter at work
  expected.json     rule labels of each demo CV against the published JDs, to check the web ranking

`publish` registers (or logs in) a dedicated demo recruiter and a demo candidate, stores their random passwords
in .tools/vn-demo-logins.json (gitignored), creates the company once and publishes every JD not yet posted
(idempotent by SHA-256 of title/description/requirements, like scripts/publish_dataset_100.py).
"""

import argparse
import csv
import hashlib
import json
import secrets
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "vietnam-jobs"
OUT = DATA / "publish"
LOGINS = ROOT / ".tools" / "vn-demo-logins.json"
DEMO_CVS_PER_FAMILY = 1
DEMO_CV_COUNT = 4
COMPANY = {"name": "Việc làm Việt Nam (demo dữ liệu Kaggle)",
           "description": "Tin tuyển dụng tiếng Việt lấy từ Vietnam Jobs dataset (Kaggle), đã chuẩn hóa; "
                          "dùng để demo matching CV–JD tiếng Việt. Thông tin công ty gốc đã được lược bỏ.",
           "location": "Việt Nam"}
DEMO_HEADER = ("Họ và tên: Phạm Quốc Bảo\nGiới tính: Nam\nNgày sinh: 01/01/2001\nĐịa chỉ: cầu giấy, hà nội\n"
               "Điện thoại: 0900000000\nEmail: ungvien.demo@example.com\n\n")


def digest(job: dict) -> str:
    return hashlib.sha256("\n".join(job[k] for k in ("title", "description", "requirements")).encode()).hexdigest()


def web_level(job: dict) -> str:
    tier, low = job["level_min"], job["experience"]["min"] or 0
    if tier == 0:
        return "Intern"
    if tier and tier >= 2:
        return "Lead"
    return "Junior" if low < 2 else "Middle" if low < 5 else "Senior"


def posting(job: dict) -> dict | None:
    lines = dict(line.split(": ", 1) for line in job["jd_text"].split("\n"))
    description = "\n".join(f"{k}: {lines[k]}" for k in ("Cấp bậc", "Lĩnh vực") if k in lines)
    requirements = "\n".join(f"{k}: {lines[k]}" for k in ("Kinh nghiệm", "Kỹ năng", "Yêu cầu khác") if k in lines)
    title = job["title"][:1].upper() + job["title"][1:]
    if len(description) < 10 or len(requirements) < 10 or not 3 <= len(title) <= 160:
        return None
    return {"source_job_id": job["job_id"], "title": title, "description": description[:20000],
            "requirements": requirements[:20000], "location": (job["province"] or "Việt Nam").title()[:120],
            "level": web_level(job), "work_mode": "Onsite", "salary": (job["salary_raw"] or "Thỏa thuận")[:120]}


# ---------------------------------------------------------------- select (local)
def write_pdf(path: Path, text: str):
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.pdfgen import canvas

    pdfmetrics.registerFont(TTFont("Arial", "C:/Windows/Fonts/arial.ttf"))
    page = canvas.Canvas(str(path), pagesize=A4)
    width, height = A4
    y = height - 60
    for line in text.split("\n"):
        if y < 60:
            page.showPage()
            y = height - 60
        page.setFont("Arial", 11)
        page.drawString(50, y, line)
        y -= 16
    page.save()


def select():
    from scripts.vn_matching_demo import DEMO_CV
    from scripts.vn_production_ranker import posting_jd_text

    cvs = {c["cv_id"]: c for c in map(json.loads, (DATA / "pairs" / "cvs.jsonl").open(encoding="utf-8"))}
    with (DATA / "pairs" / "pairs.csv").open(encoding="utf-8-sig", newline="") as handle:
        pairs = [p for p in csv.DictReader(handle) if p["split"] == "test"]
    jobs = {j["job_id"]: j for j in map(json.loads, (DATA / "prepared" / "jobs.jsonl").open(encoding="utf-8"))}
    with (DATA / "prepared" / "occupations.csv").open(encoding="utf-8-sig", newline="") as handle:
        role = {r["job_id"]: r["role"] for r in csv.DictReader(handle)}

    by_cv = defaultdict(list)
    for p in pairs:
        by_cv[p["cv_id"]].append(p)
    chosen, families = [], Counter()
    for cv_id in sorted(by_cv):
        cv, labels = cvs[cv_id], Counter(p["label"] for p in by_cv[cv_id])
        if cv["prev_role"] or labels["Good Fit"] < 3 or families[cv["family"]] >= DEMO_CVS_PER_FAMILY:
            continue
        chosen.append(cv_id)
        families[cv["family"]] += 1
        if len(chosen) == DEMO_CV_COUNT:
            break

    # The topic example: Python JDs of backend / data roles, from every split (catalog for the Python/Django CV).
    python_jds = {j for j, job in jobs.items()
                  if "python" in job["jd_text"] and role.get(j, "").startswith(("it.", "data."))}
    wanted = sorted({p["job_id"] for c in chosen for p in by_cv[c]} | python_jds)
    fixtures, published, seen = [], {}, set()
    for job_id in wanted:
        post = posting(jobs[job_id])
        if post and posting_jd_text(post) == jobs[job_id]["jd_text"]:  # the ranker sees exactly the eval text
            published[job_id] = digest(post)  # same text as an earlier JD (other city/salary): one posting
            if published[job_id] not in seen:
                seen.add(published[job_id])
                fixtures.append(post)

    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "jobs.json").write_text(json.dumps(fixtures, ensure_ascii=False, indent=1), encoding="utf-8")
    expected = {}
    for i, cv_id in enumerate(chosen, 1):
        name = f"cv-{i}-{cvs[cv_id]['role'].replace('.', '-')}.pdf"
        write_pdf(OUT / name, cvs[cv_id]["cv_text_full"])
        expected[name] = {"cv_id": cv_id, "role": cvs[cv_id]["role"], "pairs": [
            {"source_job_id": p["job_id"], "fingerprint": published[p["job_id"]], "rule_label": p["label"],
             "candidate": p["candidate"]} for p in by_cv[cv_id] if p["job_id"] in published]}
    write_pdf(OUT / "cv-0-python-django-2-nam.pdf", DEMO_HEADER + DEMO_CV)
    expected["cv-0-python-django-2-nam.pdf"] = {"cv_id": "demo-python-django", "role": "it.backend", "pairs": [
        {"source_job_id": j, "fingerprint": published[j], "role": role.get(j)} for j in sorted(python_jds)
        if j in published]}
    (OUT / "expected.json").write_text(json.dumps(expected, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{len(fixtures)} JDs ({len(wanted) - len(fixtures)} skipped) | demo CVs:",
          {k: v["role"] for k, v in expected.items()})


# ---------------------------------------------------------------- publish (needs the running JobApply)
def account(client, logins: dict, key: str, role: str, full_name: str) -> str:
    if key not in logins:
        logins[key] = {"email": f"vn-demo-{role.lower()}-{secrets.token_hex(3)}@example.com",
                       "password": secrets.token_urlsafe(18), "role": role}
        LOGINS.parent.mkdir(parents=True, exist_ok=True)
        LOGINS.write_text(json.dumps(logins, indent=2), encoding="utf-8")
    creds = logins[key]
    response = client.post("/account/auth/register", json={**creds, "full_name": full_name})
    if response.status_code not in (201, 409):
        response.raise_for_status()
    login = client.post("/account/auth/login", json={"email": creds["email"], "password": creds["password"]})
    return login.raise_for_status().json()["access_token"]


def publish(base_url: str, dry_run: bool):
    import httpx

    fixtures = json.loads((OUT / "jobs.json").read_text(encoding="utf-8"))
    assert len({digest(f) for f in fixtures}) == len(fixtures), "duplicate fixtures"
    if dry_run:
        print(f"Dry-run OK: {len(fixtures)} Vietnamese JDs, levels {dict(Counter(f['level'] for f in fixtures))}")
        return
    logins = json.loads(LOGINS.read_text(encoding="utf-8")) if LOGINS.exists() else {}
    deadline = (datetime.now(timezone.utc) + timedelta(days=90)).isoformat()
    with httpx.Client(base_url=base_url, trust_env=False, timeout=30) as client:
        account(client, logins, "candidate", "Candidate", "Ứng viên demo tiếng Việt")
        token = account(client, logins, "recruiter", "Recruiter", "Nhà tuyển dụng demo tiếng Việt")
        client.headers["Authorization"] = f"Bearer {token}"
        if not client.get("/job/companies/mine").raise_for_status().json():
            client.post("/job/companies", json=COMPANY).raise_for_status()
        mine = {digest(j): j for j in client.get("/job/jobs/mine").raise_for_status().json()}
        added = 0
        for item in fixtures:
            post = mine.get(digest(item))
            if not post:
                payload = {k: item[k] for k in ("title", "description", "requirements", "location", "level",
                                                "work_mode", "salary")}
                post = client.post("/job/jobs", json={**payload, "deadline": deadline}).raise_for_status().json()
                added += 1
            if post["status"] == "Draft":
                client.patch(f"/job/jobs/{post['id']}/status", json={"status": "Published"}).raise_for_status()
    print(f"Published {added} new Vietnamese JDs ({len(fixtures)} in fixture). Logins: {LOGINS}")


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("select")
    pub = sub.add_parser("publish")
    pub.add_argument("--base-url", default="http://192.168.123.136:8080/api")
    pub.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    select() if args.command == "select" else publish(args.base_url, args.dry_run)


if __name__ == "__main__":
    main()
