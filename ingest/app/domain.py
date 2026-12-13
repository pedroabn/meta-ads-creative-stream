import json
import uuid
from datetime import UTC, datetime
from typing import Any, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, ValidationError, field_validator, model_validator

from .config import SUPPORTED_SCHEMA_MAJOR

EventType = Literal["campaign", "adset", "creative", "ad", "insight_hourly"]
REQUIRED_PAYLOAD_KEYS: dict[str, set[str]] = {
    "campaign": {"campaign_id", "name", "objective"},
    "adset": {"adset_id", "campaign_id", "targeting"},
    "creative": {"creative_id", "call_to_action_type", "ai_metadata"},
    "ad": {"ad_id", "adset_id", "campaign_id", "creative", "status"},
    "insight_hourly": {
        "ad_id",
        "adset_id",
        "campaign_id",
        "date_start",
        "hourly_stats_aggregated_by_advertiser_time_zone",
        "impressions",
        "clicks",
        "spend",
    },
}


class Envelope(BaseModel):
    model_config = ConfigDict(extra="forbid")

    event_id: uuid.UUID
    event_type: EventType
    schema_version: str
    source: str
    event_ts: AwareDatetime
    emitted_at: AwareDatetime
    payload: dict[str, Any]

    @field_validator("schema_version")
    @classmethod
    def check_schema(cls, v: str) -> str:
        if v.split(".")[0] != SUPPORTED_SCHEMA_MAJOR:
            raise ValueError(f"schema_version {v} não suportada")
        return v

    @model_validator(mode="after")
    def check_payload(self) -> "Envelope":
        missing = REQUIRED_PAYLOAD_KEYS[self.event_type] - self.payload.keys()
        if missing:
            raise ValueError(f"payload sem campos obrigatórios: {sorted(missing)}")
        return self


def utc_now() -> datetime:
    return datetime.now(UTC)


def zulu(ts: datetime) -> str:
    return ts.astimezone(UTC).isoformat(timespec="microseconds").replace("+00:00", "Z")


def to_line(obj: dict) -> bytes:
    return json.dumps(obj, ensure_ascii=True, separators=(",", ":")).encode("ascii")


def process_batch(raw_events: list[Any], batch_id: str, now: datetime) -> tuple[list[tuple[str, bytes]], list[dict]]:
    accepted: list[tuple[str, bytes]] = []
    rejected: list[dict] = []
    for i, raw in enumerate(raw_events):
        try:
            if not isinstance(raw, dict):
                raise ValueError("evento não é um objeto JSON")
            env = Envelope.model_validate(raw)
        except (ValidationError, ValueError) as exc:
            errors = [e["msg"] for e in exc.errors()] if isinstance(exc, ValidationError) else [str(exc)]
            rejected.append(
                {
                    "index": i,
                    "event_id": raw.get("event_id") if isinstance(raw, dict) else None,
                    "errors": errors,
                    "raw": raw,
                    "ingest_batch_id": batch_id,
                    "rejected_at": zulu(now),
                }
            )
            continue
        record = dict(raw)
        record["ingested_at"] = zulu(now)
        record["ingest_batch_id"] = batch_id
        accepted.append((env.event_type, to_line(record)))
    return accepted, rejected
