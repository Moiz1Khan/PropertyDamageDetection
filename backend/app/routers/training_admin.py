"""Admin-only model self-train API."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..auth import require_admin
from ..config import settings
from ..database import get_db
from ..models import TrainingRun, TrainingSample, User
from ..services import training_ingest, training_runner, training_s3

router = APIRouter(prefix="/admin/training", tags=["admin-training"])

ADMIN_EMAIL = "admin@offmarketstream.com"


def _require_training_admin(user: User) -> User:
    if user.email.lower() != ADMIN_EMAIL:
        raise HTTPException(403, "Model training is limited to the primary admin account.")
    return user


class TrainingStatusOut(BaseModel):
    readyCount: int
    minSamples: int
    pendingCount: int
    runsCompleted: int
    maxRuns: int
    canStart: bool
    s3Configured: bool
    modalConfigured: bool
    activeRunId: str | None
    message: str


class TrainingRunOut(BaseModel):
    id: str
    status: str
    phase: str
    progressPct: int
    message: str
    epochsCurrent: int
    epochsTotal: int
    s3DatasetKey: str | None
    s3ModelKey: str | None
    metrics: dict


class TrainingSampleOut(BaseModel):
    id: str
    propertyId: str
    category: str
    status: str
    source: str
    imagePath: str


@router.get("/status", response_model=TrainingStatusOut)
def training_status(
    user: Annotated[User, Depends(require_admin)],
    db: Annotated[Session, Depends(get_db)],
):
    _require_training_admin(user)
    ready = training_ingest.eligible_label_count(db)
    pending = db.query(TrainingSample).filter(TrainingSample.status == "pending").count()
    runs_done = db.query(TrainingRun).filter(TrainingRun.status == "completed").count()
    active = (
        db.query(TrainingRun)
        .filter(TrainingRun.status.in_(("queued", "running")))
        .filter(TrainingRun.phase.notin_(("failed", "completed")))
        .order_by(TrainingRun.created_at.desc())
        .first()
    )
    if active is None:
        # Clear stuck rows (e.g. crashed worker left status=running, phase=failed)
        stuck = (
            db.query(TrainingRun)
            .filter(TrainingRun.status.in_(("queued", "running")))
            .filter(TrainingRun.phase.in_(("failed", "completed")))
            .all()
        )
        for row in stuck:
            row.status = "failed" if row.phase == "failed" else "completed"
            db.commit()
    cap = settings.training_max_runs
    capped = cap > 0
    can = ready >= settings.training_min_samples and (not capped or runs_done < cap) and active is None
    msg = ""
    if capped and runs_done >= cap:
        msg = f"Training limit reached ({cap} runs)."
    elif ready < settings.training_min_samples:
        msg = f"Need {settings.training_min_samples - ready} more approved labels."
    elif active:
        msg = "Training already in progress."

    return TrainingStatusOut(
        readyCount=ready,
        minSamples=settings.training_min_samples,
        pendingCount=pending,
        runsCompleted=runs_done,
        maxRuns=settings.training_max_runs,
        canStart=can,
        s3Configured=training_s3.s3_configured(),
        modalConfigured=bool(settings.modal_token_id and settings.modal_token_secret),
        activeRunId=active.id if active else None,
        message=msg,
    )


@router.get("/samples/pending", response_model=list[TrainingSampleOut])
def pending_samples(
    user: Annotated[User, Depends(require_admin)],
    db: Annotated[Session, Depends(get_db)],
):
    _require_training_admin(user)
    rows = (
        db.query(TrainingSample)
        .filter(TrainingSample.status == "pending")
        .order_by(TrainingSample.created_at.desc())
        .limit(50)
        .all()
    )
    return [
        TrainingSampleOut(
            id=r.id,
            propertyId=r.property_id,
            category=r.category,
            status=r.status,
            source=r.source,
            imagePath=r.image_path,
        )
        for r in rows
    ]


@router.post("/samples/{sample_id}/approve", response_model=TrainingSampleOut)
def approve_sample(
    sample_id: str,
    user: Annotated[User, Depends(require_admin)],
    db: Annotated[Session, Depends(get_db)],
):
    _require_training_admin(user)
    row = db.get(TrainingSample, sample_id)
    if not row:
        raise HTTPException(404, "Sample not found")
    row.status = "approved"
    db.commit()
    return TrainingSampleOut(
        id=row.id,
        propertyId=row.property_id,
        category=row.category,
        status=row.status,
        source=row.source,
        imagePath=row.image_path,
    )


@router.post("/backfill")
def backfill_labels(
    user: Annotated[User, Depends(require_admin)],
    db: Annotated[Session, Depends(get_db)],
):
    _require_training_admin(user)
    n = training_ingest.backfill_from_properties(db)
    return {"ingested": n}


@router.post("/start", response_model=TrainingRunOut)
def start_training(
    background_tasks: BackgroundTasks,
    user: Annotated[User, Depends(require_admin)],
    db: Annotated[Session, Depends(get_db)],
):
    _require_training_admin(user)
    try:
        run = training_runner.start_run(db)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    background_tasks.add_task(training_runner.run_training_job, run.id)
    return _run_out(run)


@router.get("/runs", response_model=list[TrainingRunOut])
def list_runs(
    user: Annotated[User, Depends(require_admin)],
    db: Annotated[Session, Depends(get_db)],
):
    _require_training_admin(user)
    rows = (
        db.query(TrainingRun)
        .order_by(TrainingRun.created_at.asc())
        .limit(50)
        .all()
    )
    return [_run_out(r) for r in rows]


@router.get("/runs/{run_id}", response_model=TrainingRunOut)
def get_run(
    run_id: str,
    user: Annotated[User, Depends(require_admin)],
    db: Annotated[Session, Depends(get_db)],
):
    _require_training_admin(user)
    run = db.get(TrainingRun, run_id)
    if not run:
        raise HTTPException(404, "Run not found")
    return _run_out(run)


def _run_out(run: TrainingRun) -> TrainingRunOut:
    return TrainingRunOut(
        id=run.id,
        status=run.status,
        phase=run.phase,
        progressPct=run.progress_pct,
        message=run.message,
        epochsCurrent=run.epochs_current,
        epochsTotal=run.epochs_total,
        s3DatasetKey=run.s3_dataset_key,
        s3ModelKey=run.s3_model_key,
        metrics=run.metrics or {},
    )