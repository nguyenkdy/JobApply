"""Publish curated multi-domain dataset JDs so the public JobApply catalog reaches 100 active jobs."""

import argparse
from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_INPUT = ROOT / "data/matching/demo-catalog-100/additional-77-dataset-jobs.json"
DEFAULT_CREDS = ROOT / ".tools/heldout-demo-logins.json"
VALID_LEVELS = {"Intern", "Junior", "Middle", "Senior", "Lead"}
VALID_MODES = {"Onsite", "Hybrid", "Remote"}


def digest(job: dict) -> str:
    return hashlib.sha256(
        "\n".join(job[k] for k in ("title", "description", "requirements")).encode("utf-8")
    ).hexdigest()


def validate_fixture(items: list[dict]) -> None:
    seen_titles = set()
    seen_fps = set()
    for idx, j in enumerate(items, 1):
        title = j["title"].strip()
        desc = j["description"].strip()
        reqs = j["requirements"].strip()
        loc = j["location"].strip()
        sal = j.get("salary", "").strip()
        assert 3 <= len(title) <= 160, f"Row {idx} invalid title length: {title!r}"
        assert 10 <= len(desc) <= 20000, f"Row {idx} invalid description length"
        assert 10 <= len(reqs) <= 20000, f"Row {idx} invalid requirements length"
        assert 2 <= len(loc) <= 120, f"Row {idx} invalid location: {loc!r}"
        assert j["level"] in VALID_LEVELS, f"Row {idx} invalid level: {j['level']!r}"
        assert j["work_mode"] in VALID_MODES, f"Row {idx} invalid work_mode: {j['work_mode']!r}"
        assert len(sal) <= 120, f"Row {idx} invalid salary length"
        t_key = title.casefold()
        fp = digest(j)
        assert t_key not in seen_titles, f"Duplicate fixture title: {title!r}"
        assert fp not in seen_fps, f"Duplicate fixture fingerprint at row {idx}"
        seen_titles.add(t_key)
        seen_fps.add(fp)


def fetch_all_public_jobs(client: httpx.Client) -> list[dict]:
    jobs = {}
    offset = 0
    while True:
        page = client.get("/job/jobs", params={"offset": offset, "limit": 100}).raise_for_status().json()
        for item in page:
            jobs[item["id"]] = item
        offset += len(page)
        if len(page) < 100:
            break
    return list(jobs.values())


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://192.168.123.136:8080/api")
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--creds", type=Path, default=DEFAULT_CREDS)
    parser.add_argument("--target-total", type=int, default=100)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    fixtures = json.loads(args.input.read_text(encoding="utf-8"))
    validate_fixture(fixtures)
    if args.dry_run:
        print(f"Dry-run OK: validated {len(fixtures)} diverse dataset JDs for {args.target_total}-JD catalog.")
        return

    accounts = json.loads(args.creds.read_text(encoding="utf-8"))
    owner = accounts["Recruiter"]
    deadline = (datetime.now(timezone.utc) + timedelta(days=90)).isoformat()

    with httpx.Client(base_url=args.base_url, trust_env=False, timeout=30) as client:
        public_before = fetch_all_public_jobs(client)
        existing_fps = {digest(j) for j in public_before}
        existing_titles = {j["title"].strip().casefold() for j in public_before}
        needed = max(0, args.target_total - len(public_before))
        print(f"Public active JDs before: {len(public_before)} | Needed to reach {args.target_total}: {needed}")

        if needed == 0:
            print("Catalog already meets target count. Nothing to add.")
            return

        token = (
            client.post("/account/auth/login", json={"email": owner["email"], "password": owner["password"]})
            .raise_for_status()
            .json()["access_token"]
        )
        client.headers["Authorization"] = f"Bearer {token}"

        if not client.get("/job/companies/mine").raise_for_status().json():
            client.post(
                "/job/companies",
                json={
                    "name": "JobApply Dataset Demo",
                    "description": (
                        "Research fixtures from a labelled CV-JD dataset across diverse industries and roles."
                    ),
                    "location": "Dataset demo",
                },
            ).raise_for_status()

        mine_by_fp = {digest(j): j for j in client.get("/job/jobs/mine").raise_for_status().json()}
        added = 0
        published_records = []
        for item in fixtures:
            if added >= needed:
                break
            fp = digest(item)
            if fp in existing_fps or item["title"].strip().casefold() in existing_titles:
                continue
            post = mine_by_fp.get(fp)
            if not post:
                payload = {
                    "title": item["title"],
                    "description": item["description"],
                    "requirements": item["requirements"],
                    "location": item["location"],
                    "level": item["level"],
                    "work_mode": item["work_mode"],
                    "salary": item.get("salary", ""),
                    "deadline": deadline,
                }
                post = client.post("/job/jobs", json=payload).raise_for_status().json()
            if post["status"] == "Draft":
                post = (
                    client.patch(f"/job/jobs/{post['id']}/status", json={"status": "Published"})
                    .raise_for_status()
                    .json()
                )
            assert post["status"] == "Published" and digest(post) == fp
            existing_fps.add(fp)
            existing_titles.add(post["title"].strip().casefold())
            published_records.append({"job_id": post["id"], "source_jd_id": item["source_jd_id"], "title": post["title"]})
            added += 1

        public_after = fetch_all_public_jobs(client)
        out_manifest = args.input.parent / "published-77-ids.json"
        out_manifest.write_text(json.dumps(published_records, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"Added {added} new dataset JDs. Public active JDs after: {len(public_after)}")
        assert len(public_after) == args.target_total, (
            f"Expected {args.target_total} active JDs, got {len(public_after)}"
        )


if __name__ == "__main__":
    main()
