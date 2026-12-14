from datetime import UTC, datetime

SEED = 20260914
SCHEMA_VERSION = "1.0"
SIM_START = datetime(2026, 9, 14, tzinfo=UTC)
ACCOUNT_ID = "act_1029384756"
ACCOUNT_CURRENCY = "BRL"
ACCOUNT_TIMEZONE = "America/Sao_Paulo"

CAMPAIGNS = [
    {"name": "BR | Vendas | Skincare", "objective": "OUTCOME_SALES"},
    {"name": "BR | Vendas | Kits", "objective": "OUTCOME_SALES"},
]

AUDIENCES = {
    "broad": {"size": 3_000_000, "cpm": 18.0, "budget": 700.0, "cvr": 0.85, "fatigue_pool": 400_000},
    "lookalike_1pct": {"size": 800_000, "cpm": 26.0, "budget": 450.0, "cvr": 1.0, "fatigue_pool": 160_000},
    "retargeting_30d": {"size": 60_000, "cpm": 42.0, "budget": 250.0, "cvr": 1.9, "fatigue_pool": 45_000},
}

DROP_EVERY_DAYS = 7
CREATIVES_PER_ADSET_PER_DROP = 14
VARIANT_SHARE = 0.4
MAX_AD_AGE_DAYS = 28
STARVED_DAYS_TO_PAUSE = 4
STARVED_SPEND_SHARE = 0.01

BASE_CTR = 0.011
BASE_CVR = 0.028
ATC_PER_PURCHASE = 3.2
AOV_MEAN = 189.0
AOV_SIGMA = 0.35
FATIGUE_K = 0.9

ALGO_GAMMA = 4.0
ALGO_PRIOR_PURCHASES = 2.0
ALGO_PRIOR_KIMPR = 8.0
ALGO_EXPLORATION_HOURS = 48
ALGO_EXPLORATION_FLOOR = 0.03

ATTRIBUTES = {
    "formato": {
        "video_curto": {"ctr": 1.20, "cvr": 1.00, "fatigue": 0.9},
        "video_longo": {"ctr": 0.90, "cvr": 1.15, "fatigue": 0.8},
        "imagem_estatica": {"ctr": 0.85, "cvr": 0.95, "fatigue": 1.4},
        "carrossel": {"ctr": 1.00, "cvr": 1.05, "fatigue": 1.1},
        "ugc": {"ctr": 1.30, "cvr": 1.10, "fatigue": 0.7},
    },
    "gancho": {
        "dor": {"ctr": 1.05, "cvr": 1.10},
        "prova_social": {"ctr": 1.10, "cvr": 1.15},
        "oferta": {"ctr": 1.15, "cvr": 0.95},
        "curiosidade": {"ctr": 1.30, "cvr": 0.70},
        "antes_depois": {"ctr": 1.25, "cvr": 1.05},
        "autoridade": {"ctr": 0.90, "cvr": 1.10},
    },
    "paleta": {
        "quente": {"ctr": 1.05, "cvr": 1.00},
        "fria": {"ctr": 0.95, "cvr": 1.00},
        "neutra": {"ctr": 0.92, "cvr": 1.02},
        "alto_contraste": {"ctr": 1.12, "cvr": 0.98},
    },
    "cta": {
        "comprar_agora": {"ctr": 0.95, "cvr": 1.20},
        "saiba_mais": {"ctr": 1.10, "cvr": 0.85},
        "garantir_desconto": {"ctr": 1.08, "cvr": 1.05},
        "experimentar": {"ctr": 1.00, "cvr": 1.00},
    },
    "tem_rosto": {
        "sim": {"ctr": 1.08, "cvr": 1.03},
        "nao": {"ctr": 1.00, "cvr": 1.00},
    },
    "texto_na_tela": {
        "sim": {"ctr": 1.04, "cvr": 1.00},
        "nao": {"ctr": 1.00, "cvr": 1.00},
    },
}

GEN_MODELS = ["imagegen-v1", "imagegen-v2"]
CREATIVE_NOISE_SIGMA = 0.12

DIURNAL = [
    0.012,
    0.008,
    0.006,
    0.005,
    0.006,
    0.012,
    0.025,
    0.040,
    0.050,
    0.052,
    0.053,
    0.055,
    0.058,
    0.056,
    0.053,
    0.052,
    0.053,
    0.056,
    0.062,
    0.068,
    0.070,
    0.064,
    0.045,
    0.029,
]
UTC_OFFSET_HOURS = -3

DUPLICATE_RATE = 0.005
LATE_RATE = 0.01
LATE_DELAY_HOURS = 3
RESTATEMENT_RATE = 0.02
RESTATEMENT_DELAY_HOURS = 24
INVALID_RATE = 0.001
EMIT_DELAY_MINUTES = 20

TICK_LOOKBACK_HOURS = 3
HTTP_BATCH_SIZE = 500
HTTP_TIMEOUT_S = 30
HTTP_RETRIES = 4
INGEST_PATH = "/v1/events"
