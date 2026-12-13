# Contrato de eventos v1.0

Todo evento enviado ao Cloud Run de ingestão (`POST /v1/events`, corpo `{"events": [...]}`, até 1000 por lote) segue o mesmo envelope.

| Campo | Tipo | Regra |
|---|---|---|
| `event_id` | UUID | Determinístico no gerador (uuid5). Reenvio do mesmo fato = mesmo id |
| `event_type` | enum | `campaign`, `adset`, `creative`, `ad`, `insight_hourly` |
| `schema_version` | string | Major `1` aceito. Outro major vai para a quarentena |
| `source` | string | `mockads` |
| `event_ts` | timestamp UTC | Quando o fato aconteceu (para insights, início da hora em UTC) |
| `emitted_at` | timestamp UTC | Quando a origem emitiu. Desempata versões do mesmo fato |
| `payload` | objeto | Formato próximo ao da Marketing API da Meta (ver abaixo) |

A ingestão acrescenta `ingested_at` e `ingest_batch_id` e publica uma linha JSON ASCII por evento no tópico `meta-ads-events`. Eventos inválidos vão, com o motivo, para `meta-ads-rejects`.

## Payloads

**campaign**: `campaign_id`, `account_id`, `name`, `objective`, `buying_type`, `status`, `created_time`.

**adset**: `adset_id`, `campaign_id`, `name`, `daily_budget` (centavos, string), `optimization_goal`, `billing_event`, `targeting.audience_key`, `targeting.estimated_audience_size`, `status`, `created_time`.

**creative**: `creative_id`, `name`, `object_type`, `title`, `call_to_action_type` (`SHOP_NOW`, `LEARN_MORE`, `GET_OFFER`, `ORDER_NOW`), `created_time` e `ai_metadata`:

| Campo | Valores |
|---|---|
| `formato` | `video_curto`, `video_longo`, `imagem_estatica`, `carrossel`, `ugc` |
| `gancho` | `dor`, `prova_social`, `oferta`, `curiosidade`, `antes_depois`, `autoridade` |
| `paleta` | `quente`, `fria`, `neutra`, `alto_contraste` |
| `tem_rosto`, `texto_na_tela` | booleano |
| `duracao_s` | inteiro ou null (imagens e carrossel) |
| `generator_model` | `imagegen-v1`, `imagegen-v2` |
| `prompt_id`, `drop_number` | identificação da leva |
| `parent_creative_id` | criativo de origem quando é variação de um vencedor |

**ad**: `ad_id`, `name`, `adset_id`, `campaign_id`, `creative.id`, `status` (`ACTIVE`, `PAUSED`), `effective_status`, `created_time`, `updated_time`. Uma nova versão é emitida a cada mudança de status.

**insight_hourly**: espelha `GET /{ad_id}/insights?breakdowns=hourly_stats_aggregated_by_advertiser_time_zone`. Números chegam como string, como na API real.
`account_id`, `account_currency`, `campaign_id`, `adset_id`, `ad_id`, `ad_name`, `date_start`/`date_stop` (data no fuso da conta), `hourly_stats_aggregated_by_advertiser_time_zone` (`"14:00:00 - 14:59:59"`), `impressions`, `reach`, `frequency`, `clicks`, `inline_link_clicks`, `spend`, `cpm`, `ctr` (em %), `actions[]` e `action_values[]` com `action_type` em `link_click`, `offsite_conversion.fb_pixel_add_to_cart`, `offsite_conversion.fb_pixel_purchase`. Ações com valor zero são omitidas.

## Sujeira proposital

| Caso | Taxa | Onde é tratado |
|---|---|---|
| Reenvio idêntico (mesmo `event_id`) | 0,5% | silver, dedup por `event_id` / chave natural |
| Insight atrasado 3h | 1% | incremental com janela de 6h no silver |
| Reapresentação da hora 24h depois (+1 compra atribuída) | 2% | silver mantém a versão de maior `emitted_at` |
| Evento inválido (sem `ad_id` ou `event_ts` quebrado) | 0,1% | ingestão recusa, vai para `brz_rejects` |

## Verdade embutida

O gerador conhece o efeito real de cada atributo (multiplicadores de CTR e de conversão em `generator/mockads/config.py`), a fadiga por formato e por público e a regra de alocação do "algoritmo". `python -m mockads truth` exporta isso e `analysis/check_truth.py` mede se o placar do BigQuery recupera a ordem correta.
