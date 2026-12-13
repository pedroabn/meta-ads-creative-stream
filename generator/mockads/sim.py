import copy
import math
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta

import numpy as np

from . import config as C
from .world import (
    FORMAT_DURATION_S,
    Ad,
    Adset,
    Campaign,
    Creative,
    ad_payload,
    adset_payload,
    campaign_payload,
    creative_payload,
    event_uuid,
    meta_id,
)

HOUR = timedelta(hours=1)
ENTITY_EMIT_DELAY = timedelta(minutes=5)
DECAY_PER_HOUR = 0.98
DROP_HOUR_UTC = 15
LOCAL_MIDNIGHT_UTC_HOUR = (-C.UTC_OFFSET_HOURS) % 24
PURCHASE_ACTION = "offsite_conversion.fb_pixel_purchase"
ATC_ACTION = "offsite_conversion.fb_pixel_add_to_cart"
MAX_CTR = 0.2
MAX_CVR = 0.6


def zulu(ts: datetime) -> str:
    return ts.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def floor_hour(ts: datetime) -> datetime:
    return ts.astimezone(UTC).replace(minute=0, second=0, microsecond=0)


def envelope(event_type: str, key: str, version: int, event_ts: datetime, emitted_at: datetime, payload: dict) -> dict:
    return {
        "event_id": event_uuid(event_type, key, version),
        "event_type": event_type,
        "schema_version": C.SCHEMA_VERSION,
        "source": "mockads",
        "event_ts": zulu(event_ts),
        "emitted_at": zulu(emitted_at),
        "payload": payload,
    }


class Simulator:
    def __init__(self, until: datetime):
        self.until = floor_hour(until)
        self.rng = np.random.default_rng(C.SEED)
        weights = np.array(C.DIURNAL, dtype=float)
        self.diurnal = weights / weights.sum()
        self.campaigns: list[Campaign] = []
        self.adsets: list[Adset] = []
        self.creatives: dict[str, Creative] = {}
        self.ads: dict[str, Ad] = {}
        self.counters = {"campaign": 0, "adset": 0, "creative": 0, "ad": 0}
        self.drop_number = 0

    def next_id(self, kind: str) -> str:
        self.counters[kind] += 1
        return meta_id(kind, self.counters[kind])

    def run(self) -> Iterator[tuple[datetime, dict]]:
        yield from self.bootstrap()
        h = C.SIM_START
        while h < self.until:
            if h.hour == LOCAL_MIDNIGHT_UTC_HOUR and h > C.SIM_START:
                yield from self.team_review(h)
            if h.hour == DROP_HOUR_UTC and ((h - C.SIM_START).days % C.DROP_EVERY_DAYS == 0):
                yield from self.creative_drop(h)
            for adset in self.adsets:
                yield from self.deliver(adset, h)
            h += HOUR

    def bootstrap(self) -> Iterator[tuple[datetime, dict]]:
        t = C.SIM_START
        for spec in C.CAMPAIGNS:
            c = Campaign(self.next_id("campaign"), spec["name"], spec["objective"], t)
            self.campaigns.append(c)
            yield from self.emit(envelope("campaign", c.campaign_id, 1, t, t + ENTITY_EMIT_DELAY, campaign_payload(c)))
            for audience in C.AUDIENCES:
                s = Adset(self.next_id("adset"), c.campaign_id, f"{c.name} | {audience}", audience, t)
                self.adsets.append(s)
                yield from self.emit(envelope("adset", s.adset_id, 1, t, t + ENTITY_EMIT_DELAY, adset_payload(s)))

    def sample_attrs(self) -> dict:
        return {k: str(self.rng.choice(list(v.keys()))) for k, v in C.ATTRIBUTES.items()}

    def pick_parent(self, adset: Adset) -> Creative | None:
        candidates = [a for a in self.ads.values() if a.adset_id == adset.adset_id and a.lifetime_purchases >= 3]
        if not candidates:
            return None
        candidates.sort(key=lambda a: a.lifetime_spend / a.lifetime_purchases)
        return self.creatives[candidates[int(self.rng.integers(0, min(3, len(candidates))))].creative_id]

    def creative_drop(self, t: datetime) -> Iterator[tuple[datetime, dict]]:
        self.drop_number += 1
        for adset in self.adsets:
            for _ in range(C.CREATIVES_PER_ADSET_PER_DROP):
                parent = self.pick_parent(adset) if self.rng.random() < C.VARIANT_SHARE else None
                if parent:
                    attrs = dict(parent.attrs)
                    mutate = str(self.rng.choice(list(C.ATTRIBUTES.keys())))
                    attrs[mutate] = str(self.rng.choice(list(C.ATTRIBUTES[mutate].keys())))
                else:
                    attrs = self.sample_attrs()
                dur_range = FORMAT_DURATION_S.get(attrs["formato"])
                duration = int(self.rng.integers(dur_range[0], dur_range[1] + 1)) if dur_range else None
                cid = self.next_id("creative")
                n = self.counters["creative"]
                cr = Creative(
                    creative_id=cid,
                    name=f"IA-D{self.drop_number:02d}-{n:04d}-{attrs['formato']}-{attrs['gancho']}",
                    drop_number=self.drop_number,
                    attrs=attrs,
                    duration_s=duration,
                    gen_model=C.GEN_MODELS[0] if self.drop_number <= 6 else str(self.rng.choice(C.GEN_MODELS)),
                    prompt_id=f"prm_{self.drop_number:02d}_{int(self.rng.integers(1, 40)):03d}",
                    parent_id=parent.creative_id if parent else None,
                    created_at=t,
                    ctr_noise=float(self.rng.lognormal(0, C.CREATIVE_NOISE_SIGMA)),
                    cvr_noise=float(self.rng.lognormal(0, C.CREATIVE_NOISE_SIGMA)),
                )
                self.creatives[cid] = cr
                yield from self.emit(envelope("creative", cid, 1, t, t + ENTITY_EMIT_DELAY, creative_payload(cr)))
                ad = Ad(
                    ad_id=self.next_id("ad"),
                    name=f"{cr.name} | {adset.audience}",
                    adset_id=adset.adset_id,
                    campaign_id=adset.campaign_id,
                    creative_id=cid,
                    created_at=t,
                )
                self.ads[ad.ad_id] = ad
                yield from self.emit(envelope("ad", ad.ad_id, 1, t, t + ENTITY_EMIT_DELAY, ad_payload(ad, t)))

    def team_review(self, t: datetime) -> Iterator[tuple[datetime, dict]]:
        for adset in self.adsets:
            active = [a for a in self.ads.values() if a.adset_id == adset.adset_id and a.status == "ACTIVE"]
            total = sum(a.day_spend for a in active)
            for a in active:
                share = a.day_spend / total if total > 0 else 0.0
                a.starved_days = a.starved_days + 1 if share < C.STARVED_SPEND_SHARE else 0
                too_old = a.age_hours(t) >= C.MAX_AD_AGE_DAYS * 24
                starved = a.starved_days >= C.STARVED_DAYS_TO_PAUSE and a.age_hours(t) >= 72
                a.day_spend = 0.0
                if too_old or starved:
                    a.status = "PAUSED"
                    a.paused_at = t
                    yield from self.emit(envelope("ad", a.ad_id, 2, t, t + ENTITY_EMIT_DELAY, ad_payload(a, t)))

    def allocation(self, ads: list[Ad], t: datetime) -> np.ndarray:
        est = np.array([(a.dec_purch + C.ALGO_PRIOR_PURCHASES) / (a.dec_impr / 1000 + C.ALGO_PRIOR_KIMPR) for a in ads])
        est = est * self.rng.lognormal(0, 0.2, len(ads))
        w = est**C.ALGO_GAMMA
        w = w / w.sum()
        learning = np.array([a.age_hours(t) < C.ALGO_EXPLORATION_HOURS for a in ads])
        w = np.where(learning, np.maximum(w, C.ALGO_EXPLORATION_FLOOR), w)
        return w / w.sum()

    def deliver(self, adset: Adset, h: datetime) -> Iterator[tuple[datetime, dict]]:
        ads = [a for a in self.ads.values() if a.adset_id == adset.adset_id and a.status == "ACTIVE" and a.created_at <= h]
        if not ads:
            return
        spec = adset.spec
        local = h + timedelta(hours=C.UTC_OFFSET_HOURS)
        hour_spend = spec["budget"] * self.diurnal[local.hour] * float(self.rng.lognormal(0, 0.1))
        cpm = spec["cpm"] * float(self.rng.lognormal(0, 0.08))
        total_impr = hour_spend / cpm * 1000
        weights = self.allocation(ads, h)
        for a, w in zip(ads, weights, strict=True):
            a.dec_impr *= DECAY_PER_HOUR
            a.dec_purch *= DECAY_PER_HOUR
            impr = int(self.rng.poisson(total_impr * w))
            if impr == 0:
                continue
            cr = self.creatives[a.creative_id]
            freq = a.cum_impr / spec["fatigue_pool"]
            fatigue = math.exp(-C.FATIGUE_K * cr.fatigue_mult * freq)
            ctr = min(C.BASE_CTR * cr.true_ctr_mult * fatigue, MAX_CTR)
            cvr = min(C.BASE_CVR * cr.true_cvr_mult * spec["cvr"], MAX_CVR)
            clicks = int(self.rng.binomial(impr, ctr))
            link_clicks = int(self.rng.binomial(clicks, 0.78))
            purchases = int(self.rng.binomial(link_clicks, cvr))
            atc = purchases + int(self.rng.binomial(link_clicks - purchases, min(cvr * (C.ATC_PER_PURCHASE - 1), 0.9)))
            revenue = self.revenue(purchases)
            spend = round(impr / 1000 * cpm * float(self.rng.lognormal(0, 0.05)), 2)
            reach = max(1, min(impr, int(round(impr / (1 + freq * 0.8)))))
            a.cum_impr += impr
            a.dec_impr += impr
            a.dec_purch += purchases
            a.day_spend += spend
            a.lifetime_spend += spend
            a.lifetime_purchases += purchases
            payload = self.insight_payload(a, h, local, impr, reach, clicks, link_clicks, atc, purchases, revenue, spend)
            emitted = h + HOUR + timedelta(minutes=C.EMIT_DELAY_MINUTES)
            yield from self.emit(envelope("insight_hourly", f"{a.ad_id}@{zulu(h)}", 1, h, emitted, payload), insight=True)
            if link_clicks > purchases and self.rng.random() < C.RESTATEMENT_RATE:
                rp = self.insight_payload(
                    a, h, local, impr, reach, clicks, link_clicks, max(atc, purchases + 1), purchases + 1, revenue + self.revenue(1), spend
                )
                r_emitted = emitted + timedelta(hours=C.RESTATEMENT_DELAY_HOURS)
                yield from self.emit(envelope("insight_hourly", f"{a.ad_id}@{zulu(h)}", 2, h, r_emitted, rp))

    def revenue(self, purchases: int) -> float:
        if purchases <= 0:
            return 0.0
        mu = math.log(C.AOV_MEAN) - C.AOV_SIGMA**2 / 2
        return round(float(self.rng.lognormal(mu, C.AOV_SIGMA, purchases).sum()), 2)

    @staticmethod
    def insight_payload(a: Ad, h: datetime, local: datetime, impr, reach, clicks, link_clicks, atc, purchases, revenue, spend) -> dict:
        actions = [("link_click", link_clicks), (ATC_ACTION, atc), (PURCHASE_ACTION, purchases)]
        return {
            "account_id": C.ACCOUNT_ID.removeprefix("act_"),
            "account_currency": C.ACCOUNT_CURRENCY,
            "campaign_id": a.campaign_id,
            "adset_id": a.adset_id,
            "ad_id": a.ad_id,
            "ad_name": a.name,
            "date_start": local.strftime("%Y-%m-%d"),
            "date_stop": local.strftime("%Y-%m-%d"),
            "hourly_stats_aggregated_by_advertiser_time_zone": f"{local.hour:02d}:00:00 - {local.hour:02d}:59:59",
            "impressions": str(impr),
            "reach": str(reach),
            "frequency": f"{impr / reach:.6f}",
            "clicks": str(clicks),
            "inline_link_clicks": str(link_clicks),
            "spend": f"{spend:.2f}",
            "cpm": f"{spend / impr * 1000:.6f}",
            "ctr": f"{clicks / impr * 100:.6f}",
            "actions": [{"action_type": k, "value": str(v)} for k, v in actions if v > 0],
            "action_values": [{"action_type": PURCHASE_ACTION, "value": f"{revenue:.2f}"}] if purchases > 0 else [],
        }

    def emit(self, env: dict, insight: bool = False) -> Iterator[tuple[datetime, dict]]:
        emitted_at = datetime.strptime(env["emitted_at"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)
        if insight and self.rng.random() < C.LATE_RATE:
            emitted_at += timedelta(hours=C.LATE_DELAY_HOURS)
            env["emitted_at"] = zulu(emitted_at)
        yield emitted_at, env
        if self.rng.random() < C.DUPLICATE_RATE:
            yield emitted_at, env
        if self.rng.random() < C.INVALID_RATE:
            bad = copy.deepcopy(env)
            bad["event_id"] = event_uuid("invalid", env["event_id"])
            if insight:
                bad["payload"].pop("ad_id", None)
            else:
                bad["event_ts"] = "not-a-timestamp"
            yield emitted_at, bad

    def truth(self) -> dict:
        return {
            "params": {
                "seed": C.SEED,
                "base_ctr": C.BASE_CTR,
                "base_cvr": C.BASE_CVR,
                "fatigue_k": C.FATIGUE_K,
                "audiences": C.AUDIENCES,
            },
            "attribute_effects": C.ATTRIBUTES,
            "creatives": [
                {
                    "creative_id": cr.creative_id,
                    "drop_number": cr.drop_number,
                    "parent_creative_id": cr.parent_id,
                    **cr.attrs,
                    "true_ctr_mult": round(cr.true_ctr_mult, 4),
                    "true_cvr_mult": round(cr.true_cvr_mult, 4),
                    "fatigue_mult": cr.fatigue_mult,
                }
                for cr in self.creatives.values()
            ],
        }
