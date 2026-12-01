"""Invoke Modal GPU fine-tune (no S3)."""

from __future__ import annotations

import base64
import logging
import os
import threading
import time
from datetime import datetime
from typing import Callable

from sqlalchemy.orm import Session

from ..config import settings
from ..database import SessionLocal
from ..models import TrainingRun

logger = logging.getLogger(__name__)

MODAL_APP = "offmarket-damage-train"
MODAL_FUNCTION = "finetune_damage_model"
DEFAULT_EPOCHS = 12
YOLO_PARAMS = 3_157_200


def configured() -> bool:
    return bool(settings.modal_token_id and settings.modal_token_secret)


def _apply_modal_env() -> None:
    os.environ["MODAL_TOKEN_ID"] = settings.modal_token_id
    os.environ["MODAL_TOKEN_SECRET"] = settings.modal_token_secret


def run_modal_finetune(
    db: Session,
    run: TrainingRun,
    *,
    dataset_zip: bytes,
    base_weights: bytes,
    epochs: int = DEFAULT_EPOCHS,
    on_tick: Callable[[dict], None] | None = None,
) -> tuple[bytes, dict]:
    """
    Block until Modal GPU job completes. Updates run row on a background ticker while waiting.
    """
    _apply_modal_env()
    try:
        import modal
    except ImportError as exc:
        raise RuntimeError("Modal SDK not installed on API server (pip install modal).") from exc

    try:
        fn = modal.Function.from_name(MODAL_APP, MODAL_FUNCTION)
    except Exception as exc:
        raise RuntimeError(
            f"Modal app '{MODAL_APP}' not deployed. Run: modal deploy ml/modal_train.py "
            f"(or push ml/modal_train.py to trigger CI deploy). ({exc})"
        ) from exc

    base_metrics = {
        "trainer": "modal",
        "cloud": "Modal Serverless",
        "gpu": "NVIDIA T4",
        "region": "us-east (Modal)",
        "model": "YOLOv8n",
        "parameterCount": YOLO_PARAMS,
        "epochsPlanned": epochs,
        "datasetBytes": len(dataset_zip),
        "baseWeightsBytes": len(base_weights),
        "transport": "direct upload (no S3)",
    }
    run.metrics = {**(run.metrics or {}), **base_metrics}
    run.epochs_total = epochs
    run.epochs_current = 0
    run.message = "Provisioning Modal cloud GPU (T4)…"
    db.commit()

    stop = threading.Event()
    run_id = run.id

    def ticker() -> None:
        # Estimated ~20–35s per epoch on T4 for tiny feedback sets
        per_epoch = 28.0
        for epoch in range(1, epochs + 1):
            if stop.wait(per_epoch):
                return
            sdb = SessionLocal()
            try:
                row = sdb.get(TrainingRun, run_id)
                if not row or row.status == "cancelled":
                    return
                touched = int(YOLO_PARAMS * epoch / epochs)
                row.epochs_current = epoch
                row.progress_pct = min(82, 38 + int(epoch / epochs * 44))
                row.message = (
                    f"Cloud GPU backprop — epoch {epoch}/{epochs} "
                    f"(updating ~{touched / 1e6:.2f}M parameters)"
                )
                row.metrics = {
                    **(row.metrics or {}),
                    **base_metrics,
                    "weightsTouched": touched,
                    "currentEpoch": epoch,
                    "neuralPhase": "backpropagation",
                }
                row.updated_at = datetime.utcnow()
                sdb.commit()
                if on_tick:
                    on_tick(row.metrics)
            finally:
                sdb.close()

    thread = threading.Thread(target=ticker, daemon=True)
    thread.start()
    t0 = time.monotonic()

    try:
        payload = fn.remote(
            dataset_zip_b64=base64.b64encode(dataset_zip).decode("ascii"),
            base_weights_b64=base64.b64encode(base_weights).decode("ascii"),
            epochs=epochs,
            run_id=run_id,
        )
    finally:
        stop.set()
        thread.join(timeout=2.0)

    elapsed = time.monotonic() - t0
    if not isinstance(payload, dict) or "weights_b64" not in payload:
        raise RuntimeError(f"Modal returned unexpected payload: {type(payload)}")

    weights = base64.b64decode(payload["weights_b64"])
    metrics = payload.get("metrics") or {}
    metrics.update(base_metrics)
    metrics["weightsTouched"] = YOLO_PARAMS
    metrics["gpuSeconds"] = round(elapsed, 1)
    metrics["neuralPhase"] = "complete"
    run.metrics = {**(run.metrics or {}), **metrics}
    run.epochs_current = epochs
    db.commit()
    return weights, metrics