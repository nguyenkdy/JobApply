import hashlib
import os
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field


@asynccontextmanager
async def lifespan(app):
    # MATCHING_RANKER=vi serves the Vietnamese ranker (services/matching/Dockerfile.vi); default is English.
    if os.getenv("MATCHING_RANKER", "en") == "vi":
        from scripts.vn_production_ranker import VietnameseRanker
        app.state.ranker = VietnameseRanker()
    else:
        from production_ranker import ProductionRanker
        app.state.ranker = ProductionRanker()
    yield


app = FastAPI(lifespan=lifespan)


class MatchInput(BaseModel):
    text: str = Field(min_length=1)
    reference_fingerprints: set[str] = Field(default_factory=set, max_length=100)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/rank")
def rank(data: MatchInput):
    jobs = {}
    offset = 0
    try:
        with httpx.Client(base_url=os.environ["JOB_SERVICE_URL"], timeout=10) as client:
            while True:
                page = client.get("/jobs", params={"offset": offset, "limit": 100}).raise_for_status().json()
                jobs.update((job["id"], job) for job in page)
                offset += len(page)
                if len(page) < 100:
                    break
    except httpx.HTTPError as exc:
        raise HTTPException(503, "Không lấy được danh sách việc đang tuyển.") from exc
    ranked = app.state.ranker.rank(data.text, list(jobs.values()))
    result = {"total": len(ranked), "jobs": [
        dict(job, company=jobs[job["job_id"]]["company"]["name"]) for job in ranked[:5]
    ]}
    if data.reference_fingerprints:
        reference_rows = []
        remaining = data.reference_fingerprints.copy()
        for position, item in enumerate(ranked, 1):
            job = jobs[item["job_id"]]
            document = "\n".join(job[field] for field in ("title", "description", "requirements"))
            fingerprint = hashlib.sha256(document.encode()).hexdigest()
            if fingerprint in remaining:
                reference_rows.append(dict(item, global_rank=position, fingerprint=fingerprint))
                remaining.remove(fingerprint)
        result["reference_rows"] = reference_rows
    return result
