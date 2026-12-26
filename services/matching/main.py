import hashlib
import os
import threading
import time
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field


def _fetch_active_jobs() -> dict[str, dict]:
    jobs = {}
    offset = 0
    with httpx.Client(base_url=os.environ["JOB_SERVICE_URL"], timeout=10) as client:
        while True:
            page = client.get("/jobs", params={"offset": offset, "limit": 100}).raise_for_status().json()
            jobs.update((job["id"], job) for job in page)
            offset += len(page)
            if len(page) < 100:
                break
    return jobs


def _background_prewarm(ranker):
    if not hasattr(ranker, "prepare_catalog") or "JOB_SERVICE_URL" not in os.environ:
        return
    for _ in range(15):
        try:
            jobs = _fetch_active_jobs()
            if jobs:
                documents = tuple(
                    sorted(
                        (key, "\n".join([p["title"], p["description"], p["requirements"]]))
                        for key, p in jobs.items()
                    )
                )
                ranker.prepare_catalog(documents)
            return
        except Exception:
            time.sleep(2)


@asynccontextmanager
async def lifespan(app):
    # MATCHING_RANKER defaults to unified bilingual ('bilingual'); legacy English ('en') remains selectable.
    mode = os.getenv("MATCHING_RANKER", "bilingual")
    if mode == "bilingual":
        try:
            from scripts.bilingual_ranker import BilingualProductionRanker
        except ImportError:
            from bilingual_ranker import BilingualProductionRanker
        app.state.ranker = BilingualProductionRanker()
    else:
        from production_ranker import ProductionRanker
        app.state.ranker = ProductionRanker()
    threading.Thread(target=_background_prewarm, args=(app.state.ranker,), daemon=True).start()
    yield


app = FastAPI(lifespan=lifespan)


class MatchInput(BaseModel):
    text: str = Field(min_length=1)
    reference_fingerprints: set[str] = Field(default_factory=set, max_length=100)


@app.get("/health")
def health():
    return {"status": "ok"}


def _clean_excerpt(raw: str, limit: int = 320) -> str:
    text = " ".join((raw or "").split())
    if len(text) <= limit:
        return text
    cut = text[:limit].rsplit(" ", 1)[0]
    return f"{cut}…"


def _enrich_ranked_job(item: dict, source_job: dict) -> dict:
    return dict(
        item,
        company=source_job["company"]["name"],
        location=source_job.get("location"),
        level=source_job.get("level"),
        work_mode=source_job.get("work_mode"),
        salary=source_job.get("salary"),
        deadline=source_job.get("deadline"),
        description=source_job.get("description", ""),
        requirements=source_job.get("requirements", ""),
        job_preview={
            "description_excerpt": _clean_excerpt(source_job.get("description", ""), 320),
            "requirements_excerpt": _clean_excerpt(source_job.get("requirements", ""), 320),
        },
    )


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
    result = {
        "total": len(ranked),
        "jobs": [_enrich_ranked_job(job, jobs[job["job_id"]]) for job in ranked[:5]],
    }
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
