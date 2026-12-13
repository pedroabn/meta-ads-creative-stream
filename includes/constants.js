const BRONZE = "meta_ads_bronze";
const SILVER = "meta_ads_silver";
const GOLD = "meta_ads_gold";

const RAW_EVENTS_PREFIX = "raw/events/";
const RAW_REJECTS_PREFIX = "raw/rejects/";
const CSV_DELIMITER = "þ";

const ACCOUNT_TIMEZONE = "America/Sao_Paulo";
const INCREMENTAL_LOOKBACK_HOURS = 6;

const PURCHASE_ACTION = "offsite_conversion.fb_pixel_purchase";
const ATC_ACTION = "offsite_conversion.fb_pixel_add_to_cart";
const LINK_CLICK_ACTION = "link_click";

const CTA_MAP = {
  SHOP_NOW: "comprar_agora",
  LEARN_MORE: "saiba_mais",
  GET_OFFER: "garantir_desconto",
  ORDER_NOW: "experimentar",
};

const CREATIVE_ATTRIBUTES = ["formato", "gancho", "paleta", "cta", "tem_rosto", "texto_na_tela", "generator_model"];

const LEARNING_MIN_AGE_DAYS = 3;
const LEARNING_MIN_PURCHASES = 5;
const FATIGUE_BASELINE_DAYS = 3;
const FATIGUE_MIN_BASELINE_IMPRESSIONS = 3000;
const FATIGUE_CTR_INDEX_THRESHOLD = 0.75;
const RECO_WINDOW_DAYS = 7;
const RECO_INEFFICIENT_CPA_RATIO = 1.5;
const RECO_WINNER_CPA_RATIO = 0.8;
const RECO_WINNER_MIN_PURCHASES = 8;
const RECO_UNDERDELIVERY_SHARE = 0.02;
const SCORECARD_WINDOW_DAYS = 30;
const PRIOR_EXPECTED_CLICKS = 300;
const PRIOR_EXPECTED_PURCHASES = 25;
const FRESHNESS_MAX_HOURS = 3;
const MAX_REJECT_RATE = 0.01;

function ctaCase(column) {
  const whens = Object.entries(CTA_MAP)
    .map(([k, v]) => `WHEN '${k}' THEN '${v}'`)
    .join(" ");
  return `CASE ${column} ${whens} ELSE LOWER(${column}) END`;
}

function actionValue(jsonArrayExpr, actionType, castType) {
  return `(SELECT SUM(SAFE_CAST(JSON_VALUE(a, '$.value') AS ${castType})) FROM UNNEST(JSON_QUERY_ARRAY(${jsonArrayExpr})) AS a WHERE JSON_VALUE(a, '$.action_type') = '${actionType}')`;
}

function safeDivide(num, den) {
  return `SAFE_DIVIDE(${num}, ${den})`;
}

module.exports = {
  BRONZE,
  SILVER,
  GOLD,
  RAW_EVENTS_PREFIX,
  RAW_REJECTS_PREFIX,
  CSV_DELIMITER,
  ACCOUNT_TIMEZONE,
  INCREMENTAL_LOOKBACK_HOURS,
  PURCHASE_ACTION,
  ATC_ACTION,
  LINK_CLICK_ACTION,
  CTA_MAP,
  CREATIVE_ATTRIBUTES,
  LEARNING_MIN_AGE_DAYS,
  LEARNING_MIN_PURCHASES,
  FATIGUE_BASELINE_DAYS,
  FATIGUE_MIN_BASELINE_IMPRESSIONS,
  FATIGUE_CTR_INDEX_THRESHOLD,
  RECO_WINDOW_DAYS,
  RECO_INEFFICIENT_CPA_RATIO,
  RECO_WINNER_CPA_RATIO,
  RECO_WINNER_MIN_PURCHASES,
  RECO_UNDERDELIVERY_SHARE,
  SCORECARD_WINDOW_DAYS,
  PRIOR_EXPECTED_CLICKS,
  PRIOR_EXPECTED_PURCHASES,
  FRESHNESS_MAX_HOURS,
  MAX_REJECT_RATE,
  ctaCase,
  actionValue,
  safeDivide,
};
