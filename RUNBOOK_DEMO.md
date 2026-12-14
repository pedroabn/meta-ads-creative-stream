# Runbook da demo — 1.092 criativos + Cloud Run em streaming

Estado em 2026-12-13, fim do dia. Nada roda sozinho: scheduler `meta-ads-generator-hourly`
PAUSED, Cloud Run com minScale 0, sem cron de Dataform.

## O que já está feito

- `generator/mockads/config.py`: `CREATIVES_PER_ADSET_PER_DROP` de 4 para **14**.
- Validado local (sink `file`, zero GCP): **1.092 criativos**, 1.092 ads,
  520.120 eventos, 357 MB, 54s de geração. `ruff` e `pytest` verdes.
- **Ainda não foi enviado ao GCP.** O BigQuery tem os 312 criativos do run antigo.

## ATENÇÃO antes de rodar: limpar o universo antigo

O `SEED` é fixo, então o run novo reemite os **mesmos `creative_id`/`ad_id` com os
mesmos `emitted_at`**, mas com atributos diferentes (o RNG consome a sequência de
outro jeito). O dedup em `definitions/staging/*.sqlx` é
`QUALIFY ROW_NUMBER() OVER (PARTITION BY <id> ORDER BY emitted_at DESC) = 1` —
com `emitted_at` empatado, o desempate é **arbitrário**. Misturar os dois runs
não dá erro: dá uma análise silenciosamente corrompida, metade de cada universo.

Logo, o passo 1 é obrigatório.

## Passos

```bash
export CLOUDSDK_PYTHON="C:/Users/Pedro/AppData/Local/Google/Cloud SDK/google-cloud-sdk/platform/bundledpython/python.exe"
export PATH="$PATH:/c/Users/Pedro/AppData/Local/Google/Cloud SDK/google-cloud-sdk/bin"
PROJ=marketing-post-streaming
```

**1. Esvaziar landing + bronze**

```bash
gsutil -m rm -r "gs://$PROJ-meta-ads-landing/**"
bq rm -f -t "$PROJ:meta_ads_bronze.brz_events"
bq rm -f -t "$PROJ:meta_ads_bronze.brz_rejects"
```

**2. Backfill dos 90 dias (~1.040 requisições ao Cloud Run, 357 MB)**

```bash
gcloud run jobs execute meta-ads-generator --region=us-central1 --project=$PROJ \
  --args="backfill,--sink,http" --wait
```

Depois **espere 5 minutos** antes de conferir o GCS: a subscription do Pub/Sub tem
`--cloud-storage-max-duration=5m` e só descarrega ao fechar a janela. Conferir cedo
demais dá falso negativo.

**3. Transformar**

```bash
unset GOOGLE_APPLICATION_CREDENTIALS   # usa o ADC de usuário (owner), não a SA sem permissão
npx -y @dataform/cli@3.2.1 run --credentials .df-credentials.json
```

Esperado: 21 tabelas, 25 assertions. Confirmar a contagem:
`SELECT COUNT(*) FROM meta_ads_silver.stg_creatives` deve dar **1.092**.

**4. Validar contra a verdade embutida**

```bash
python analysis/check_truth.py
```

Hipótese a testar: com 3,5x mais criativos por valor de atributo, o poder
estatístico sobe e `cta`/`paleta` — que falharam com 312 — podem passar sem mexer
em `MIN_TRUE_SPREAD`. Se passarem, a escala resolveu o que um ajuste de limiar
teria só mascarado. Se não passarem, o argumento honesto continua valendo: o
`mart_next_drop_brief` já reporta "sem diferença clara" nesses dois atributos.

**5. Streaming ao vivo (a parte que o post precisa mostrar)**

O `backfill` é batch. Para o Cloud Run aparecer recebendo streaming, rodar local
apontando para o endpoint, durante a janela de gravação:

```bash
cd generator
INGEST_URL=$(gcloud run services describe meta-ads-ingest --region=us-central1 \
  --project=$PROJ --format='value(status.url)')
python -m mockads stream --every-minutes 2 --sink http --url "$INGEST_URL"
```

Com isso dá para filmar/printar em paralelo:
- os logs do Cloud Run aceitando lotes (`{"accepted": N, "rejected": M}`);
- o gráfico de requisições no console do Cloud Run;
- os objetos aparecendo no bucket a cada 5 min;
- `SELECT MAX(hour_start_utc) FROM meta_ads_silver.stg_insights_hourly` avançando.

**Encerrar com `Ctrl+C` ao fim da gravação.** É o único passo que, esquecido,
gera custo contínuo.

**6. Desmontar**

```powershell
pwsh -File .\infra\99_teardown.ps1
```

## Custo projetado do run de 1.092 criativos

Volume 2,9x o do run de 312. Tudo segue dentro do gratuito:

| serviço | uso projetado | gratuito | folga |
|---|---|---|---|
| Cloud Storage | 357 MB | 5 GB | 7% |
| Pub/Sub | ~740 MB | 10 GiB | 7% |
| BigQuery storage | ~950 MiB | 10 GiB | 9% |
| BigQuery query | ~4,8 GiB/run | 1 TiB | 0,5% |
| Cloud Run req. | ~1.040 | 2 M | 0,05% |
| Artifact Registry | 102 MB | 0,5 GB | **20%** |

O Artifact Registry é o único limite apertado, e não cresce com os dados — só com
rebuild de imagem. O `deploy.yml` só dispara em mudança de `ingest/**` ou
`generator/**`; como o passo 1 mexe em `generator/mockads/config.py`, **commitar
essa mudança dispara um build novo**. Fazer no máximo uns poucos.
