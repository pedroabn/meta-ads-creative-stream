# Meta Ads Creative Stream

Pipeline de dados em streaming no GCP para entender o que o algoritmo da Meta está fazendo com criativos gerados por IA.

## O problema
Uma marca DTC de skincare passou a gerar dezenas de criativos por semana com IA, variando formato, gancho, paleta, CTA, presença de rosto e texto na tela. Com centenas de anúncios rodando, o time de mídia não consegue responder:

1. Para quais criativos o algoritmo está mandando a verba, e quantos ele simplesmente ignora?
2. Quais criativos já cansaram?
3. Quais atributos realmente reduzem o CPA, e quais só geram clique?
4. O que pedir para a IA na próxima leva, e o que pausar hoje?

Como não há conta real de anúncios, um gerador simula a Marketing API com padrões conhecidos (verba concentrada, fase de aprendizado, fadiga, efeito real por atributo, dados atrasados e duplicados). Assim dá para medir se a análise chega à resposta certa.

## Arquitetura
```mermaid
flowchart LR
  G["Gerador mock<br/>Cloud Run Job + Cloud Scheduler<br/>(ou local)"] -->|POST lotes JSON<br/>ID token| R["Cloud Run<br/>FastAPI de ingestão"]
  R -->|válidos| T1[("Pub/Sub<br/>meta-ads-events")]
  R -->|inválidos| T2[("Pub/Sub<br/>meta-ads-rejects")]
  T1 -->|assinatura Cloud Storage<br/>NDJSON a cada 5 min| L["GCS landing<br/>raw/events/"]
  T2 --> L2["GCS<br/>raw/rejects/"]
  T1 -.->|falhas| D[("DLQ")]
  L --> B["BigQuery bronze<br/>tabela externa + incremental"]
  L2 --> B
  B --> S["silver<br/>dedup, tipagem, SCD2"]
  S --> O["gold<br/>fatos, dims e marts"]
  O --> LS["Looker Studio"]
  subgraph Dataform ["Dataform (SQL versionado nesta repo, de hora em hora)"]
    B
    S
    O
  end
```

| Camada | Onde | O que faz |
|---|---|---|
| Ingestão | `ingest/` | Valida o envelope e o payload por tipo, carimba `ingested_at`, publica no Pub/Sub e manda inválidos para a quarentena |
| Landing | GCS | Arquivos NDJSON gravados pela assinatura nativa Pub/Sub → Cloud Storage. Lifecycle de 90 dias |
| Bronze | `definitions/bronze` | Tabela externa lê cada linha como STRING; o incremental carrega cada arquivo uma vez só |
| Silver | `definitions/staging`, `definitions/intermediate` | Dedup por `event_id` e por chave natural (mantém a versão mais recente de cada hora), números da API vindos como string viram tipos, fuso da conta, SCD2 de status, anúncio x dia com os totais do conjunto |
| Gold | `definitions/marts` | Dimensões, fatos e os marts analíticos abaixo |

## Marts e a pergunta que cada um responde
| Mart | Pergunta |
|---|---|
| `mart_delivery_concentration` | Quanto da verba vai para o top 1 e top 3, quantos anúncios competem de verdade (1/HHI) e quantos ficam sem entrega |
| `mart_creative_fatigue` | CTR dos últimos 3 dias contra o CTR inicial do próprio anúncio, curva por formato e público |
| `mart_attribute_scorecard` | Lift de CTR, de conversão e de compras de cada atributo, comparando cada anúncio com o próprio conjunto no mesmo dia e com shrinkage para amostras pequenas |
| `mart_next_drop_brief` | Briefing da próxima leva da IA: o que priorizar, o que evitar e por quê |
| `mart_recommendations` | Ação por anúncio ativo: aguardar aprendizado, pausar por fadiga ou ineficiência, escalar e variar, isolar sem entrega |
| `mart_pipeline_health` | Volume, rejeitados, duplicados e latência do streaming por hora |

Assertions do Dataform cobrem unicidade, nulos, invariantes de funil (cliques ≤ impressões, compras ≤ cliques no link), integridade referencial, gasto contra orçamento, taxa de rejeição e frescor do streaming.

## Decisões
- **Pub/Sub entre o Cloud Run e o Storage**: o Cloud Run é stateless e não deveria acumular eventos em memória. A assinatura nativa para Cloud Storage agrupa mensagens em arquivos sem código e sem custo de compute.
- **Bronze como texto bruto**: o parse do JSON fica no SQL, então uma mudança de contrato não quebra a carga, só a camada silver, e o dado original continua lá.
- **Lift dentro do conjunto e do dia**: o algoritmo dá mais verba para quem já vai bem, e públicos diferentes têm CTR diferente. Comparar cada anúncio com o próprio leilão evita confundir efeito do criativo com efeito de público e de entrega.
- **Dataform**: SQL nativo do BigQuery, gratuito, versionado neste repositório e agendado pelo próprio GCP.
- **Sem chave JSON**: gcloud local e Workload Identity Federation no GitHub Actions. Cada service account tem só o papel que precisa.

## Custo
Pensado para caber no nível gratuito em `us-central1`: Cloud Run (requisições e vCPU), Pub/Sub (10 GiB/mês), Cloud Storage (5 GB), BigQuery (1 TiB de consulta e 10 GiB de armazenamento), Cloud Scheduler (3 jobs), Artifact Registry (0,5 GB) e Secret Manager. O maior consumo é o Dataform de hora em hora lendo a landing: algo na casa de 100 a 200 GB/mês de consulta com o histórico de 90 dias. Os limites mudam, então confira na [página oficial](https://cloud.google.com/free/docs/free-cloud-features). O script de bootstrap cria um alerta de orçamento.

## Como rodar
Passo a passo em [docs/GUIA_WINDOWS.md](docs/GUIA_WINDOWS.md). Contrato dos eventos em [docs/CONTRATO.md](docs/CONTRATO.md). Dashboard em [docs/LOOKER.md](docs/LOOKER.md).

## Estrutura
```
generator/      gerador mock (simulação determinística, CLI backfill/tick/stream/truth)
ingest/         Cloud Run FastAPI (transporte em main.py, domínio em domain.py, Pub/Sub em publisher.py)
definitions/    modelos Dataform: sources, bronze, staging, intermediate, marts, assertions
includes/       constantes e helpers SQL do Dataform
infra/          scripts PowerShell (gcloud) de P0 a teardown
analysis/       conferência do placar de atributos contra a verdade do gerador
.github/        CI (ruff, pytest, dataform compile, sintaxe PowerShell) e deploy com WIF
```
