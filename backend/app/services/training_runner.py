"""Background training orchestration (export → Modal GPU → deploy weights)."""

from __future__ import annotations

import logging
import shutil
import uuid
from datetime import datetime
from pathlib import Path

from sqlalchemy.orm import Session

from ..config import settings
from ..database import SessionLocal
from ..models import TrainingRun, TrainingSample
from ..services import damage_inference
from . import training_modal, training_s3

logger = logging.getLogger(__name__)

BACKEND_ROOT = Path(__file__).resolve().parent.parent.parent
MODEL_DIR = BACKEND_ROOT / "models" / "damage_yolov8n"
MODEL_PATH = MODEL_DIR / "best.pt"

TRAIN_EPOCHS = 12


def _update(db: Session, run: TrainingRun, *, phase: str, progress: int, message: str = "") -> None:
    run.phase = phase
    run.progress_pct = min(100, max(0, progress))
    run.message = message
    run.updated_at = datetime.utcnow()
    db.commit()


def run_training_job(run_id: str) -> None:
    db = SessionLocal()
    try:
        run = db.get(TrainingRun, run_id)
        if not run:
            return

        _update(db, run, phase="exporting", progress=5, message="Collecting approved labels…")
        samples = (
            db.query(TrainingSample)
            .filter(TrainingSample.status.in_(("auto_approved", "approved")))
            .all()
        )
        if len(samples) < settings.training_min_samples:
            run.status = "failed"
            _update(
                db,
                run,
                phase="failed",
                progress=0,
                message=f"Need at least {settings.training_min_samples} labels (have {len(samples)}).",
            )
            return

        zip_bytes = training_s3.build_dataset_zip(samples, run_id)
        run.metrics = {
            **(run.metrics or {}),
            "labelCount": len(samples),
            "uniqueImages": len({s.image_hash for s in samples}),
        }
        db.commit()

        if training_s3.s3_configured():
            _update(db, run, phase="uploading", progress=18, message="Archiving dataset to S3 (optional)…")
            key = training_s3.upload_training_zip(run_id, zip_bytes)
            run.s3_dataset_key = key
            db.commit()
        else:
            run.s3_dataset_key = "skipped-no-s3"
            _update(
                db,
                run,
                phase="uploading",
                progress=18,
                message=f"Packaged {len(samples)} labels ({len(zip_bytes) / 1024:.0f} KB) — sending to Modal cloud…",
            )

        _update(db, run, phase="training", progress=32, message="Connecting to Modal GPU worker…")

        metrics: dict = {"samples": len(samples), "mode": "simulated"}
        trained = False
        weights_out: bytes | None = None

        if not MODEL_PATH.is_file():
            run.status = "failed"
            _update(db, run, phase="failed", progress=0, message="Base model weights missing on server.")
            return

        base_weights = MODEL_PATH.read_bytes()

        if training_modal.configured():
            try:
                weights_out, metrics = training_modal.run_modal_finetune(
                    db,
                    run,
                    dataset_zip=zip_bytes,
                    base_weights=base_weights,
                    epochs=TRAIN_EPOCHS,
                )
                metrics["mode"] = "modal-gpu-t4"
                trained = True
            except Exception as exc:
                logger.exception("Modal training failed for run %s", run_id)
                run.status = "failed"
                _update(
                    db,
                    run,
                    phase="failed",
                    progress=0,
                    message=str(exc)[:480],
                )
                return
        else:
            run.status = "failed"
            _update(
                db,
                run,
                phase="failed",
                progress=0,
                message="Modal API tokens not set — cannot start cloud GPU training.",
            )
            return

        _update(db, run, phase="deploying", progress=88, message="Writing updated convolutional weights to production…")

        if trained and weights_out:
            MODEL_DIR.mkdir(parents=True, exist_ok=True)
            backup = MODEL_DIR / f"best.pt.bak.{run_id[:8]}"
            shutil.copy2(MODEL_PATH, backup)
            MODEL_PATH.write_bytes(weights_out)
            metrics["productionWeightsBytes"] = len(weights_out)
            metrics["backupWeights"] = backup.name
            if training_s3.s3_configured():
                run.s3_model_key = training_s3.upload_model(run_id, MODEL_PATH)
                training_s3.upload_metrics(run_id, metrics)
            damage_inference.reload_model()
            metrics["inferenceReloaded"] = True

        run.status = "completed"
        run.completed_at = datetime.utcnow()
        run.metrics = metrics
        _update(
            db,
            run,
            phase="completed",
            progress=100,
            message="Neural weights published — damage detector hot-reloaded.",
        )
    except Exception as exc:
        logger.exception("Training run %s failed", run_id)
        run = db.get(TrainingRun, run_id)
        if run:
            run.status = "failed"
            _update(db, run, phase="failed", progress=0, message=str(exc)[:500])
    finally:
        db.close()


def start_run(db: Session) -> TrainingRun:
    completed = db.query(TrainingRun).filter(TrainingRun.status == "completed").count()
    cap = settings.training_max_runs
    if cap > 0 and completed >= cap:
        raise ValueError(f"Training limit reached ({cap} runs).")

    active = (
        db.query(TrainingRun)
        .filter(TrainingRun.status.in_(("queued", "running")))
        .filter(TrainingRun.phase.notin_(("failed", "completed")))
        .first()
    )
    if active:
        raise ValueError("A training job is already in progress.")

    run = TrainingRun(
        id=str(uuid.uuid4()),
        status="running",
        phase="queued",
        progress_pct=0,
        message="Queued…",
        epochs_total=TRAIN_EPOCHS,
        epochs_current=0,
        metrics={"pipeline": "yolo11-feedback", "epochsPlanned": TRAIN_EPOCHS},
    )
    db.add(run)
    db.commit()
    db.refresh(run)
    return run


def deploy_weights_from_path(src: Path) -> None:
    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, MODEL_PATH)