import json
import sys
import uuid
from functools import lru_cache
from typing import Any

from fastapi import Depends, FastAPI, HTTPException
from pydantic import BaseModel

from . import config as C
from .domain import process_batch, to_line, utc_now
from .publisher import Publisher, build_publisher

app = FastAPI(title="meta-ads-ingest", version="1.0.0")


class IngestRequest(BaseModel):
    events: list[Any]


class IngestResponse(BaseModel):
    ingest_batch_id: str
    received: int
    accepted: int
    rejected: list[dict]


@lru_cache(maxsize=1)
def get_publisher() -> Publisher:
    return build_publisher()


def log(severity: str, message: str, **fields) -> None:
    print(json.dumps({"severity": severity, "message": message, **fields}, default=str), file=sys.stdout, flush=True)


@app.get("/healthz")
def healthz() -> dict:
    return {"status": "ok"}


@app.post("/v1/events", response_model=IngestResponse)
def ingest(req: IngestRequest, publisher: Publisher = Depends(get_publisher)) -> IngestResponse:
    if not req.events:
        raise HTTPException(status_code=400, detail="lote vazio")
    if len(req.events) > C.MAX_BATCH_EVENTS:
        raise HTTPException(status_code=413, detail=f"máximo de {C.MAX_BATCH_EVENTS} eventos por lote")
    batch_id = str(uuid.uuid4())
    accepted, rejected = process_batch(req.events, batch_id, utc_now())
    try:
        if accepted:
            publisher.publish_many(C.EVENTS_TOPIC, accepted)
        if rejected:
            publisher.publish_many(C.REJECTS_TOPIC, [("rejected", to_line(r)) for r in rejected])
    except Exception as exc:
        log("ERROR", "falha ao publicar no Pub/Sub", ingest_batch_id=batch_id, error=repr(exc))
        raise HTTPException(status_code=503, detail="falha ao publicar, reenvie o lote") from exc
    if C.DEBUG_INGEST or rejected:
        log(
            "INFO" if not rejected else "WARNING",
            "lote processado",
            ingest_batch_id=batch_id,
            accepted=len(accepted),
            rejected=len(rejected),
        )
    return IngestResponse(
        ingest_batch_id=batch_id,
        received=len(req.events),
        accepted=len(accepted),
        rejected=[{k: r[k] for k in ("index", "event_id", "errors")} for r in rejected],
    )
