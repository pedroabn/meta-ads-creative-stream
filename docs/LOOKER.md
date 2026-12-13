# Dashboard no Looker Studio

Fonte de dados: conector BigQuery, projeto do GCP, dataset `meta_ads_gold`. Use só tabelas gold, que são pequenas, para não gastar cota de consulta. Em cada fonte, ative "Atualização de dados" a cada 1 hora.

Fontes a adicionar: `fct_ad_daily` combinada (blend) com `dim_ad` por `ad_id`, `fct_ad_hourly`, `mart_delivery_concentration`, `mart_creative_fatigue`, `mart_attribute_scorecard`, `mart_recommendations`, `mart_next_drop_brief`, `mart_pipeline_health`.

Campos calculados (sempre razão de somas, nunca média de razões):

| Nome | Fórmula |
|---|---|
| CTR | `SUM(clicks) / SUM(impressions)` |
| CPM | `SUM(spend) * 1000 / SUM(impressions)` |
| CVR | `SUM(purchases) / SUM(link_clicks)` |
| CPA | `SUM(spend) / SUM(purchases)` |
| ROAS | `SUM(revenue) / SUM(spend)` |

## Página 1: Visão geral
- Controle de período em `date_local` e filtros por `audience`, `formato`, `gancho`.
- Cards: Spend, Compras, CPA, ROAS, CTR, anúncios ativos (`COUNT_DISTINCT(ad_id)` com `status = ACTIVE`).
- Série diária de Spend (barras) e CPA (linha).
- Tabela por `drop_number`: spend, CPA, ROAS. Mostra se as levas novas da IA estão melhorando.

## Página 2: O que o algoritmo está entregando
Fonte `mart_delivery_concentration`.
- Série de `top1_share` e `top3_share` por `audience`.
- Série de `effective_ads` contra `ads_active`: quantos anúncios realmente competem versus quantos estão no ar.
- Barra de `ads_without_delivery` por dia: criativos que o time sobe e o algoritmo ignora.
- `new_ads_spend_share`: quanto da verba vai para teste de criativo novo.
- Tabela de `fct_ad_daily` + `dim_ad`: ranking por `adset_spend_share` no último dia, com `formato`, `gancho`, CPA.

## Página 3: Fadiga
Fonte `mart_creative_fatigue`.
- Linha de `AVG(ctr_index)` por `ad_age_days`, uma série por `formato` (filtro `has_reliable_baseline = true`). É a curva de fadiga.
- Mesmo gráfico quebrado por `audience`: retargeting cansa muito antes.
- Tabela dos anúncios com `is_fatigued = true` no último dia.

## Página 4: Atributos e próximos passos
- `mart_attribute_scorecard`: barras de `purchase_lift` por `value`, filtro de `attribute`, linha de referência em 1. Cor por `confidence`. Mostre `ctr_lift` e `cvr_lift` lado a lado para expor ganchos que só geram clique.
- `mart_next_drop_brief`: tabela com `attribute`, `priorizar`, `evitar`, `leitura`. É o briefing da próxima leva da IA.
- `mart_recommendations`: tabela com `action`, `ad_name`, `reason`, `cpa_w`, `adset_cpa_w`, filtro por `action`. Formatação condicional: vermelho para `PAUSAR_*`, verde para `ESCALAR_E_VARIAR`.

## Página 5: Saúde do streaming
Fonte `mart_pipeline_health` e `fct_ad_hourly`.
- Eventos por hora de ingestão, empilhado por `event_type`.
- `rejected` e `duplicate_rows` por hora.
- `p50_ingest_to_bq_s` e `p95_ingest_to_bq_s`: latência do Cloud Run até o BigQuery.
- Card com `MAX(ingested_at)` de `fct_ad_hourly`: última atualização.
