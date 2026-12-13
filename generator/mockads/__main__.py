import argparse
import json
import os
import sys
import time
from datetime import UTC, datetime, timedelta

from . import config as C
from .sim import Simulator, floor_hour
from .sinks import build_sink

DEBUG_CLI = os.getenv("DEBUG_CLI", "0") == "1"


def parse_ts(value: str | None) -> datetime:
    if not value:
        return datetime.now(UTC)
    ts = datetime.fromisoformat(value.replace("Z", "+00:00"))
    return ts if ts.tzinfo else ts.replace(tzinfo=UTC)


def emit_window(since: datetime | None, until: datetime, sink) -> dict:
    sim = Simulator(until)
    batch: list[dict] = []
    counts: dict[str, int] = {}
    for emitted_at, env in sim.run():
        if emitted_at >= until or (since is not None and emitted_at < since):
            continue
        batch.append(env)
        counts[env["event_type"]] = counts.get(env["event_type"], 0) + 1
        if len(batch) >= C.HTTP_BATCH_SIZE:
            sink.send(batch)
            batch = []
    if batch:
        sink.send(batch)
    return {"window": [since.isoformat() if since else None, until.isoformat()], "events": counts, **sink.close()}


def cmd_backfill(args) -> dict:
    return emit_window(None, parse_ts(args.until), build_sink(args.sink, args.url, args.out))


def cmd_tick(args) -> dict:
    now = parse_ts(args.now)
    since = floor_hour(now) - timedelta(hours=args.lookback_hours)
    return emit_window(since, now, build_sink(args.sink, args.url, args.out))


def cmd_stream(args) -> None:
    while True:
        args.now = None
        print(json.dumps(cmd_tick(args), ensure_ascii=False), flush=True)
        time.sleep(args.every_minutes * 60)


def cmd_truth(args) -> dict:
    sim = Simulator(parse_ts(args.until))
    for _ in sim.run():
        pass
    os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as fh:
        json.dump(sim.truth(), fh, ensure_ascii=False, indent=2)
    return {"creatives": len(sim.creatives), "ads": len(sim.ads), "out": args.out}


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="mockads", description="Gerador mock de eventos Meta Ads (criativos gerados por IA)")
    sub = p.add_subparsers(dest="cmd", required=True)

    def sink_args(sp):
        sp.add_argument("--sink", choices=["http", "file", "stdout"], default="http")
        sp.add_argument("--url", default=os.getenv("INGEST_URL"))
        sp.add_argument("--out", default=None)

    b = sub.add_parser("backfill", help="envia todo o histórico desde SIM_START até --until")
    b.add_argument("--until", default=None)
    sink_args(b)
    b.set_defaults(fn=cmd_backfill)

    t = sub.add_parser("tick", help="envia só os eventos emitidos nas últimas horas")
    t.add_argument("--now", default=None)
    t.add_argument("--lookback-hours", type=int, default=C.TICK_LOOKBACK_HOURS)
    sink_args(t)
    t.set_defaults(fn=cmd_tick)

    s = sub.add_parser("stream", help="roda tick em loop")
    s.add_argument("--every-minutes", type=float, default=15)
    s.add_argument("--lookback-hours", type=int, default=C.TICK_LOOKBACK_HOURS)
    sink_args(s)
    s.set_defaults(fn=cmd_stream)

    tr = sub.add_parser("truth", help="exporta a verdade embutida (efeitos reais por atributo e criativo)")
    tr.add_argument("--until", default=None)
    tr.add_argument("--out", default="data/truth.json")
    tr.set_defaults(fn=cmd_truth)
    return p


def main(argv=None) -> None:
    args = build_parser().parse_args(argv)
    started = time.time()
    result = args.fn(args)
    if result is not None:
        if DEBUG_CLI:
            result["elapsed_s"] = round(time.time() - started, 2)
        print(json.dumps(result, ensure_ascii=False), file=sys.stderr if getattr(args, "sink", None) == "stdout" else sys.stdout)


if __name__ == "__main__":
    main()
