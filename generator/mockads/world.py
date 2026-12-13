import math
import uuid
from dataclasses import dataclass
from datetime import datetime

from . import config as C

ID_NAMESPACE = uuid.UUID("6b7d1f0e-3c1a-4f5e-9a51-2f7f3b1d9c00")
ID_PREFIX = {"campaign": "1202100", "adset": "1202200", "creative": "1202300", "ad": "1202400"}
CTA_TO_META = {
    "comprar_agora": "SHOP_NOW",
    "saiba_mais": "LEARN_MORE",
    "garantir_desconto": "GET_OFFER",
    "experimentar": "ORDER_NOW",
}
FORMAT_TO_OBJECT_TYPE = {
    "video_curto": "VIDEO",
    "video_longo": "VIDEO",
    "imagem_estatica": "PHOTO",
    "carrossel": "SHARE",
    "ugc": "VIDEO",
}
FORMAT_DURATION_S = {"video_curto": (6, 15), "video_longo": (25, 60), "ugc": (12, 35)}
HOOK_HEADLINES = {
    "dor": "Pele oleosa o dia todo?",
    "prova_social": "Mais de 40 mil clientes aprovam",
    "oferta": "Kit completo com 30% off",
    "curiosidade": "O ingrediente que ninguém te conta",
    "antes_depois": "28 dias de diferença",
    "autoridade": "Fórmula criada com dermatologistas",
}


def meta_id(kind: str, n: int) -> str:
    return f"{ID_PREFIX[kind]}{n:011d}"


def event_uuid(*parts) -> str:
    return str(uuid.uuid5(ID_NAMESPACE, "|".join(str(p) for p in (C.SEED, *parts))))


@dataclass
class Campaign:
    campaign_id: str
    name: str
    objective: str
    created_at: datetime


@dataclass
class Adset:
    adset_id: str
    campaign_id: str
    name: str
    audience: str
    created_at: datetime

    @property
    def spec(self) -> dict:
        return C.AUDIENCES[self.audience]


@dataclass
class Creative:
    creative_id: str
    name: str
    drop_number: int
    attrs: dict
    duration_s: int | None
    gen_model: str
    prompt_id: str
    parent_id: str | None
    created_at: datetime
    ctr_noise: float
    cvr_noise: float

    @property
    def true_ctr_mult(self) -> float:
        return math.prod(C.ATTRIBUTES[k][v]["ctr"] for k, v in self.attrs.items()) * self.ctr_noise

    @property
    def true_cvr_mult(self) -> float:
        return math.prod(C.ATTRIBUTES[k][v]["cvr"] for k, v in self.attrs.items()) * self.cvr_noise

    @property
    def fatigue_mult(self) -> float:
        return C.ATTRIBUTES["formato"][self.attrs["formato"]]["fatigue"]


@dataclass
class Ad:
    ad_id: str
    name: str
    adset_id: str
    campaign_id: str
    creative_id: str
    created_at: datetime
    status: str = "ACTIVE"
    paused_at: datetime | None = None
    cum_impr: int = 0
    obs_purchases: int = 0
    day_spend: float = 0.0
    starved_days: int = 0
    lifetime_spend: float = 0.0
    lifetime_purchases: int = 0
    dec_impr: float = 0.0
    dec_purch: float = 0.0

    def age_hours(self, now: datetime) -> float:
        return (now - self.created_at).total_seconds() / 3600


def campaign_payload(c: Campaign) -> dict:
    return {
        "campaign_id": c.campaign_id,
        "account_id": C.ACCOUNT_ID.removeprefix("act_"),
        "name": c.name,
        "objective": c.objective,
        "buying_type": "AUCTION",
        "status": "ACTIVE",
        "created_time": iso(c.created_at),
    }


def adset_payload(s: Adset) -> dict:
    return {
        "adset_id": s.adset_id,
        "campaign_id": s.campaign_id,
        "name": s.name,
        "daily_budget": str(int(round(s.spec["budget"] * 100))),
        "optimization_goal": "OFFSITE_CONVERSIONS",
        "billing_event": "IMPRESSIONS",
        "targeting": {"audience_key": s.audience, "estimated_audience_size": s.spec["size"], "geo_locations": {"countries": ["BR"]}},
        "status": "ACTIVE",
        "created_time": iso(s.created_at),
    }


def creative_payload(cr: Creative) -> dict:
    return {
        "creative_id": cr.creative_id,
        "name": cr.name,
        "object_type": FORMAT_TO_OBJECT_TYPE[cr.attrs["formato"]],
        "title": HOOK_HEADLINES[cr.attrs["gancho"]],
        "call_to_action_type": CTA_TO_META[cr.attrs["cta"]],
        "created_time": iso(cr.created_at),
        "ai_metadata": {
            "generator_model": cr.gen_model,
            "prompt_id": cr.prompt_id,
            "parent_creative_id": cr.parent_id,
            "drop_number": cr.drop_number,
            "formato": cr.attrs["formato"],
            "gancho": cr.attrs["gancho"],
            "paleta": cr.attrs["paleta"],
            "tem_rosto": cr.attrs["tem_rosto"] == "sim",
            "texto_na_tela": cr.attrs["texto_na_tela"] == "sim",
            "duracao_s": cr.duration_s,
        },
    }


def ad_payload(a: Ad, updated_at: datetime) -> dict:
    return {
        "ad_id": a.ad_id,
        "name": a.name,
        "adset_id": a.adset_id,
        "campaign_id": a.campaign_id,
        "creative": {"id": a.creative_id},
        "status": a.status,
        "effective_status": a.status,
        "created_time": iso(a.created_at),
        "updated_time": iso(updated_at),
    }


def iso(ts: datetime) -> str:
    return ts.strftime("%Y-%m-%dT%H:%M:%S+0000")
