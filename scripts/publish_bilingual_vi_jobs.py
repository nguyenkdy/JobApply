"""Publish 80 sequential real-dataset Vietnamese JDs (from unique_jds_translated_vi.csv) onto JobApply."""

import argparse
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import sys

import httpx

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.publish_dataset_100 import digest, fetch_all_public_jobs, validate_fixture  # noqa: E402

DEFAULT_INPUT = ROOT / "data/bilingual/vietnam-80-dataset-jobs.json"
DEFAULT_CREDS = ROOT / ".tools/heldout-demo-logins.json"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://192.168.123.136:8080/api")
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--creds", type=Path, default=DEFAULT_CREDS)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    fixtures = json.loads(args.input.read_text(encoding="utf-8"))
    validate_fixture(fixtures)
    if args.dry_run:
        print(f"Dry-run OK: validated {len(fixtures)} real-dataset Vietnamese JDs.")
        return

    accounts = json.loads(args.creds.read_text(encoding="utf-8"))
    owner = accounts["Recruiter"]
    deadline = (datetime.now(timezone.utc) + timedelta(days=90)).isoformat()

    with httpx.Client(base_url=args.base_url, trust_env=False, timeout=30) as client:
        public_before = fetch_all_public_jobs(client)
        existing_fps = {digest(j) for j in public_before}
        existing_titles = {j["title"].strip().casefold() for j in public_before}
        print(f"Public active JDs before: {len(public_before)}")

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
                    "description": "Danh mục việc làm thực nghiệm song ngữ Anh - Việt có nhãn gốc.",
                    "location": "TP. Hồ Chí Minh · Hà Nội",
                },
            ).raise_for_status()

        mine_by_fp = {digest(j): j for j in client.get("/job/jobs/mine").raise_for_status().json()}
        added = 0
        published_records = []
        for item in fixtures:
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
            published_records.append(
                {
                    "job_id": post["id"],
                    "source_jd_id": item["source_jd_id"],
                    "raw_jd_id": item["raw_jd_id"],
                    "title": post["title"],
                }
            )
            added += 1

        public_after = fetch_all_public_jobs(client)
        out_manifest = args.input.parent / "published-vi-80-ids.json"
        out_manifest.write_text(json.dumps(published_records, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"Added {added} new Vietnamese dataset JDs. Public active JDs after: {len(public_after)}")


if __name__ == "__main__":
    main()
