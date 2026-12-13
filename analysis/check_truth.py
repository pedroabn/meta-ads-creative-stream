import argparse
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "generator"))

from mockads import config as G

GOLD_DATASET = "meta_ads_gold"
SCORECARD_TABLE = "mart_attribute_scorecard"
MIN_SPEARMAN = 0.6
MIN_TRUE_SPREAD = 1.15
DEBUG_TRUTH = os.getenv("DEBUG_TRUTH", "0") == "1"


def spearman(xs: list[float], ys: list[float]) -> float:
    def ranks(v):
        order = sorted(range(len(v)), key=lambda i: v[i])
        r = [0.0] * len(v)
        for pos, i in enumerate(order):
            r[i] = float(pos)
        return r

    rx, ry = ranks(xs), ranks(ys)
    n = len(xs)
    if n < 3:
        return float("nan")
    mx, my = sum(rx) / n, sum(ry) / n
    cov = sum((a - mx) * (b - my) for a, b in zip(rx, ry, strict=True))
    vx = sum((a - mx) ** 2 for a in rx) ** 0.5
    vy = sum((b - my) ** 2 for b in ry) ** 0.5
    return cov / (vx * vy) if vx and vy else float("nan")


def load_scorecard(project: str) -> list[dict]:
    from google.cloud import bigquery

    client = bigquery.Client(project=project)
    sql = f"SELECT attribute, value, ctr_lift, cvr_lift, purchase_lift, confidence FROM `{project}.{GOLD_DATASET}.{SCORECARD_TABLE}`"
    return [dict(r) for r in client.query(sql).result()]


def main() -> int:
    p = argparse.ArgumentParser(description="Compara o placar de atributos do BigQuery com a verdade embutida no gerador")
    p.add_argument("--project", default=os.getenv("GCP_PROJECT_ID"))
    args = p.parse_args()
    if not args.project:
        raise SystemExit("informe --project ou GCP_PROJECT_ID")
    rows = load_scorecard(args.project)
    ok = True
    print(f"{'atributo':<16}{'spearman':>10}{'n':>4}  melhor estimado / melhor real")
    for attribute, effects in G.ATTRIBUTES.items():
        est = {r["value"]: r for r in rows if r["attribute"] == attribute}
        common = [v for v in effects if v in est]
        truth = [effects[v]["ctr"] * effects[v]["cvr"] for v in common]
        guess = [est[v]["purchase_lift"] for v in common]
        rho = spearman(truth, guess)
        best_est = max(common, key=lambda v: est[v]["purchase_lift"]) if common else "-"
        best_true = max(common, key=lambda v: effects[v]["ctr"] * effects[v]["cvr"]) if common else "-"
        spread = max(truth) / min(truth) if truth else 1.0
        if spread < MIN_TRUE_SPREAD:
            flag = "  (efeito real pequeno, ruído esperado)"
        elif rho != rho or rho < MIN_SPEARMAN:
            flag = "  <- revisar"
            ok = False
        else:
            flag = ""
        print(f"{attribute:<16}{rho:>10.2f}{len(common):>4}  {best_est} / {best_true}{flag}")
        if DEBUG_TRUTH:
            print(
                json.dumps(
                    {v: {"real": round(t, 3), "estimado": round(g, 3)} for v, t, g in zip(common, truth, guess, strict=True)},
                    ensure_ascii=False,
                )
            )
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
