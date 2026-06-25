from __future__ import annotations

import json
import traceback
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import Literal

from fastapi import BackgroundTasks, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from app import analytics
from app.agents import analyze_question, strategize, write
from app.cases import approve_case, create_case, get_case
from app.config import get_settings
from app.db import connection, init_operational_tables, table_exists
from app.narratives import TOOLS as NARRATIVE_TOOLS
from app.pipeline import (
    active_learn_narratives,
    classify_hybrid_narratives,
    classify_local_narratives,
    classify_narratives,
    prepare_dataset,
    preannotate_narratives,
    train_local_narratives,
)
from app.schemas import AgentRequest, ApprovalRequest, CaseCreate, ToolRequest
from app.schemas import AnalystReport
from app.strategy import assess_crisis_risk, get_response_playbook


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_operational_tables()
    yield


app = FastAPI(
    title="Datathon Crisis Intelligence API",
    version="1.0.0",
    description="Outils analytiques et agents du MVP CNC × Ultia.",
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health() -> dict:
    settings = get_settings()
    return {
        "status": "ok",
        "database_ready": table_exists("posts"),
        "gemini_configured": bool(settings.gemini_api_key),
        "model": settings.gemini_model,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


def _set_job(job_id: str, status: str, progress: float, detail: str) -> None:
    init_operational_tables()
    with connection() as conn:
        conn.execute(
            """
            INSERT INTO jobs VALUES (?, 'pipeline', ?, ?, ?, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
            ON CONFLICT (job_id) DO UPDATE
            SET status=excluded.status, progress=excluded.progress,
                detail=excluded.detail, updated_at=CURRENT_TIMESTAMP
            """,
            [job_id, status, progress, detail],
        )


def _run_prepare(job_id: str) -> None:
    try:
        _set_job(job_id, "RUNNING", 0.1, "Préparation du dataset")
        result = prepare_dataset()
        _set_job(job_id, "SUCCESS", 1.0, json.dumps(result, ensure_ascii=False))
    except Exception:
        _set_job(job_id, "FAILED", 1.0, traceback.format_exc()[-4000:])


def _run_classification(job_id: str, resume: bool, mode: str, sample_size: int) -> None:
    try:
        _set_job(job_id, "RUNNING", 0.1, f"Classification narrative ({mode})")
        if mode == "hybrid":
            result = classify_hybrid_narratives(size=sample_size, resume=resume)
        elif mode == "local":
            result = classify_local_narratives(resume=resume)
        else:
            result = classify_narratives(resume=resume)
        _set_job(job_id, "SUCCESS", 1.0, json.dumps(result, ensure_ascii=False))
    except Exception:
        _set_job(job_id, "FAILED", 1.0, traceback.format_exc()[-4000:])


@app.post("/admin/prepare")
def prepare(background_tasks: BackgroundTasks) -> dict:
    job_id = str(uuid.uuid4())
    _set_job(job_id, "QUEUED", 0.0, "En attente")
    background_tasks.add_task(_run_prepare, job_id)
    return {"job_id": job_id, "status": "QUEUED"}


@app.post("/admin/classify-narratives")
def classify(
    background_tasks: BackgroundTasks,
    resume: bool = True,
    mode: Literal["hybrid", "local", "gemini"] = "hybrid",
    sample_size: int = 300,
) -> dict:
    if not table_exists("unique_texts"):
        raise HTTPException(409, "Préparez d'abord le dataset.")
    if sample_size < 50 or sample_size > 1000:
        raise HTTPException(422, "sample_size doit être compris entre 50 et 1000.")
    job_id = str(uuid.uuid4())
    _set_job(job_id, "QUEUED", 0.0, "En attente")
    background_tasks.add_task(_run_classification, job_id, resume, mode, sample_size)
    return {"job_id": job_id, "status": "QUEUED", "mode": mode}


@app.post("/admin/preannotate-narratives")
def preannotate(
    background_tasks: BackgroundTasks,
    resume: bool = True,
    sample_size: int = 300,
) -> dict:
    if not table_exists("unique_texts"):
        raise HTTPException(409, "Préparez d'abord le dataset.")
    job_id = str(uuid.uuid4())
    _set_job(job_id, "QUEUED", 0.0, "En attente")

    def run() -> None:
        try:
            _set_job(job_id, "RUNNING", 0.1, "Préannotation Gemini")
            result = preannotate_narratives(size=sample_size, resume=resume)
            _set_job(job_id, "SUCCESS", 1.0, json.dumps(result, ensure_ascii=False))
        except Exception:
            _set_job(job_id, "FAILED", 1.0, traceback.format_exc()[-4000:])

    background_tasks.add_task(run)
    return {"job_id": job_id, "status": "QUEUED"}


@app.post("/admin/train-local-narratives")
def train_local(background_tasks: BackgroundTasks, require_reviewed: bool = False) -> dict:
    job_id = str(uuid.uuid4())
    _set_job(job_id, "QUEUED", 0.0, "En attente")

    def run() -> None:
        try:
            _set_job(job_id, "RUNNING", 0.1, "Entraînement local")
            result = train_local_narratives(require_reviewed=require_reviewed)
            _set_job(job_id, "SUCCESS", 1.0, json.dumps(result, ensure_ascii=False))
        except Exception:
            _set_job(job_id, "FAILED", 1.0, traceback.format_exc()[-4000:])

    background_tasks.add_task(run)
    return {"job_id": job_id, "status": "QUEUED"}


@app.post("/admin/active-learn-narratives")
def active_learn(
    background_tasks: BackgroundTasks,
    resume: bool = True,
    sample_size: int = 300,
    new_wave: bool = False,
) -> dict:
    job_id = str(uuid.uuid4())
    _set_job(job_id, "QUEUED", 0.0, "En attente")

    def run() -> None:
        try:
            _set_job(job_id, "RUNNING", 0.1, "Active learning narratif")
            result = active_learn_narratives(
                size=sample_size,
                resume=resume,
                new_wave=new_wave,
            )
            status = "SUCCESS" if result["status"] == "complete" else "PAUSED"
            _set_job(job_id, status, 1.0, json.dumps(result, ensure_ascii=False))
        except Exception:
            _set_job(job_id, "FAILED", 1.0, traceback.format_exc()[-4000:])

    background_tasks.add_task(run)
    return {"job_id": job_id, "status": "QUEUED"}


@app.get("/admin/jobs/{job_id}")
def get_job(job_id: str) -> dict:
    with connection(read_only=True) as conn:
        frame = conn.execute("SELECT * FROM jobs WHERE job_id=?", [job_id]).fetch_df()
    if frame.empty:
        raise HTTPException(404, "Job introuvable.")
    return frame.iloc[0].to_dict()


@app.post("/tools/{tool_name}")
def call_tool(tool_name: str, request: ToolRequest):
    if not table_exists("posts"):
        raise HTTPException(409, "Le dataset n'est pas préparé.")
    tool = analytics.TOOLS.get(tool_name) or NARRATIVE_TOOLS.get(tool_name)
    if not tool:
        raise HTTPException(404, f"Outil inconnu: {tool_name}")
    run_id = str(uuid.uuid4())
    try:
        response = tool(request)
        with connection() as conn:
            conn.execute(
                "INSERT INTO analysis_runs VALUES (?, ?, ?, ?, ?, CURRENT_TIMESTAMP)",
                [
                    run_id,
                    tool_name,
                    request.model_dump_json(),
                    "success",
                    json.dumps(response.result, ensure_ascii=False, default=str)[:10000],
                ],
            )
        return response
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    except Exception as exc:
        with connection() as conn:
            conn.execute(
                "INSERT INTO analysis_runs VALUES (?, ?, ?, ?, ?, CURRENT_TIMESTAMP)",
                [run_id, tool_name, request.model_dump_json(), "error", json.dumps({"error": str(exc)})],
            )
        raise HTTPException(500, str(exc)) from exc


@app.post("/cases")
def new_case(payload: CaseCreate) -> dict:
    return create_case(payload)


@app.get("/cases/{case_id}")
def case(case_id: str) -> dict:
    try:
        return get_case(case_id)
    except KeyError as exc:
        raise HTTPException(404, "Dossier introuvable.") from exc


@app.post("/cases/{case_id}/approve-strategy")
def approve_strategy(case_id: str, payload: ApprovalRequest) -> dict:
    try:
        return approve_case(case_id, "strategy", payload)
    except (KeyError, ValueError) as exc:
        raise HTTPException(409, str(exc)) from exc


@app.post("/cases/{case_id}/approve-draft")
def approve_draft(case_id: str, payload: ApprovalRequest) -> dict:
    try:
        return approve_case(case_id, "draft", payload)
    except (KeyError, ValueError) as exc:
        raise HTTPException(409, str(exc)) from exc


@app.post("/agents/analyze")
def agent_analyze(payload: AgentRequest):
    if not table_exists("posts"):
        raise HTTPException(409, "Le dataset n'est pas préparé.")
    try:
        return analyze_question(payload)
    except Exception as exc:
        raise HTTPException(500, str(exc)) from exc


@app.post("/agents/strategize")
def agent_strategize(payload: AgentRequest):
    try:
        return strategize(payload)
    except PermissionError as exc:
        raise HTTPException(403, str(exc)) from exc
    except (ValueError, KeyError) as exc:
        raise HTTPException(409, str(exc)) from exc
    except Exception as exc:
        raise HTTPException(500, str(exc)) from exc


@app.post("/agents/write")
def agent_write(payload: AgentRequest):
    try:
        return write(payload)
    except PermissionError as exc:
        raise HTTPException(403, str(exc)) from exc
    except (ValueError, KeyError) as exc:
        raise HTTPException(409, str(exc)) from exc
    except Exception as exc:
        raise HTTPException(500, str(exc)) from exc


@app.post("/strategy/assess-risk")
def strategy_risk(report: AnalystReport) -> dict:
    return assess_crisis_risk(report)


@app.get("/strategy/playbook")
def strategy_playbook():
    return get_response_playbook(ToolRequest())
