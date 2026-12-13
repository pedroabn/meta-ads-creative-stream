from datetime import timedelta

import pytest

from mockads import config as C
from mockads.sim import Simulator, floor_hour

UNTIL = C.SIM_START + timedelta(days=15)
ENVELOPE_KEYS = {"event_id", "event_type", "schema_version", "source", "event_ts", "emitted_at", "payload"}
EVENT_TYPES = {"campaign", "adset", "creative", "ad", "insight_hourly"}


@pytest.fixture(scope="module")
def events():
    return list(Simulator(UNTIL).run())


def test_deterministic(events):
    again = list(Simulator(UNTIL).run())
    assert [e["event_id"] for _, e in events] == [e["event_id"] for _, e in again]


def test_prefix_stable_when_until_grows(events):
    longer = Simulator(UNTIL + timedelta(days=2)).run()
    ids_short = [e["event_id"] for _, e in events]
    ids_long = [e["event_id"] for _, e in longer][: len(ids_short)]
    assert ids_short == ids_long


def test_envelope_contract(events):
    for _, e in events:
        assert set(e) == ENVELOPE_KEYS
        assert e["event_type"] in EVENT_TYPES
        assert e["schema_version"] == C.SCHEMA_VERSION


def test_insight_invariants(events):
    for _, e in events:
        if e["event_type"] != "insight_hourly" or "ad_id" not in e["payload"] or e["event_ts"].startswith("not"):
            continue
        p = e["payload"]
        actions = {a["action_type"]: int(a["value"]) for a in p["actions"]}
        impr, clicks, link = int(p["impressions"]), int(p["clicks"]), int(p["inline_link_clicks"])
        purchases = actions.get("offsite_conversion.fb_pixel_purchase", 0)
        atc = actions.get("offsite_conversion.fb_pixel_add_to_cart", 0)
        assert impr > 0 and int(p["reach"]) <= impr
        assert link <= clicks <= impr
        assert purchases <= link and atc >= purchases
        assert float(p["spend"]) >= 0


def test_dirty_data_is_present(events):
    ids = [e["event_id"] for _, e in events]
    assert len(ids) > len(set(ids))
    keys = {}
    for _, e in events:
        if e["event_type"] == "insight_hourly" and "ad_id" in e["payload"]:
            keys.setdefault((e["payload"]["ad_id"], e["event_ts"]), set()).add(e["event_id"])
    assert any(len(v) > 1 for v in keys.values())
    assert any(e["event_ts"].startswith("not") or "ad_id" not in e["payload"] for _, e in events if e["event_type"] in EVENT_TYPES)


def test_tick_window_is_subset(events):
    now = UNTIL
    since = floor_hour(now) - timedelta(hours=3)
    window = {e["event_id"] for t, e in events if since <= t < now}
    assert window
    assert all(t < now for t, _ in events if _["event_id"] in window)
