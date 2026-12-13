import json
import sys
from datetime import timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "generator"))

from app import config as C
from app.main import app, get_publisher
from app.publisher import MemoryPublisher
from mockads import config as G
from mockads.sim import Simulator


@pytest.fixture()
def publisher():
    pub = MemoryPublisher()
    app.dependency_overrides[get_publisher] = lambda: pub
    yield pub
    app.dependency_overrides.clear()


@pytest.fixture(scope="module")
def sample_events():
    return [e for _, e in Simulator(G.SIM_START + timedelta(days=2)).run()]


def test_healthz():
    assert TestClient(app).get("/healthz").json() == {"status": "ok"}


def test_accepts_valid_batch(publisher, sample_events):
    valid = [e for e in sample_events if "ad_id" in e["payload"] or e["event_type"] != "insight_hourly"]
    valid = [e for e in valid if not e["event_ts"].startswith("not")][:300]
    r = TestClient(app).post("/v1/events", json={"events": valid})
    assert r.status_code == 200
    body = r.json()
    assert body["accepted"] == len(valid) and body["rejected"] == []
    lines = publisher.topics[C.EVENTS_TOPIC]
    first = json.loads(lines[0][1])
    assert first["ingest_batch_id"] == body["ingest_batch_id"]
    assert first["ingested_at"].endswith("Z")
    assert all(b"\n" not in data and data.isascii() for _, data in lines)


def test_rejects_bad_events_individually(publisher, sample_events):
    good = sample_events[0]
    missing = json.loads(json.dumps(sample_events[-1]))
    missing["event_type"] = "insight_hourly"
    missing["payload"] = {"impressions": "1"}
    bad_ts = dict(good, event_ts="not-a-timestamp")
    wrong_schema = dict(good, schema_version="2.0")
    r = TestClient(app).post("/v1/events", json={"events": [good, missing, bad_ts, wrong_schema, "texto"]})
    body = r.json()
    assert r.status_code == 200
    assert body["accepted"] == 1
    assert [x["index"] for x in body["rejected"]] == [1, 2, 3, 4]
    assert len(publisher.topics[C.REJECTS_TOPIC]) == 4


def test_limits(publisher, sample_events):
    client = TestClient(app)
    assert client.post("/v1/events", json={"events": []}).status_code == 400
    assert client.post("/v1/events", json={"events": [sample_events[0]] * (C.MAX_BATCH_EVENTS + 1)}).status_code == 413


def test_publish_failure_returns_503(sample_events):
    class Broken:
        def publish_many(self, topic, messages):
            raise RuntimeError("pubsub fora")

    app.dependency_overrides[get_publisher] = lambda: Broken()
    try:
        r = TestClient(app).post("/v1/events", json={"events": [sample_events[0]]})
    finally:
        app.dependency_overrides.clear()
    assert r.status_code == 503
