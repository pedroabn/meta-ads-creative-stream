# Guia passo a passo (Windows + conda + PowerShell)

Nenhum passo pede chave JSON de service account. Local usa o seu login do `gcloud`; o GitHub Actions usa Workload Identity Federation. Docker local não é necessário: as imagens são construídas no GitHub Actions.

## 0. Pré-requisitos
- [Google Cloud CLI](https://cloud.google.com/sdk/docs/install) com `bq` (vem junto).
- Miniconda ou Anaconda, Git e, opcionalmente, o [GitHub CLI](https://cli.github.com/) (`gh auth login`).
- Projeto GCP com billing ativo.

## 1. Ambiente
```powershell
git clone https://github.com/pedroabn/meta-ads-creative-stream.git
cd meta-ads-creative-stream
conda env create -f environment.yml
conda activate meta-ads
gcloud auth login
gcloud auth application-default login
Set-ExecutionPolicy -Scope Process Bypass
```

## 2. Configuração
Crie `infra/config.local.ps1` (fica fora do git) com os seus valores:
```powershell
$PROJECT_ID = "id-do-seu-projeto"
$BILLING_ACCOUNT = "XXXXXX-XXXXXX-XXXXXX"
$BUDGET_AMOUNT = "30BRL"
```
`gcloud billing accounts list` mostra o ID da conta de faturamento. A moeda do orçamento precisa ser a mesma da conta.

Troque também `defaultProject` e `landing_bucket` em `workflow_settings.yaml` pelo seu projeto (`<projeto>-meta-ads-landing`). Isso vale para os workspaces do Dataform; o agendamento já recebe esses valores pelo script.

## 3. Infra base (P0 e P3)
```powershell
.\infra\01_bootstrap.ps1
```
Cria APIs, alerta de orçamento, bucket com lifecycle de 90 dias, tópicos e assinaturas Pub/Sub → Cloud Storage, DLQ, service accounts, datasets e o Artifact Registry. Pode rodar de novo sem quebrar nada.

## 4. CI/CD sem chave (P7)
```powershell
.\infra\02_wif.ps1
```
Cria o pool de Workload Identity restrito a este repositório e grava as variáveis `GCP_*` no GitHub (se o `gh` estiver logado; senão ele imprime os valores para você colar em Settings > Secrets and variables > Actions > Variables).

Depois rode o workflow **Deploy** (aba Actions > Deploy > Run workflow) ou faça um push na `main` que mexa em `ingest/` ou `generator/`.

## 5. Ligar o streaming
```powershell
.\infra\03_post_deploy.ps1 -Backfill
```
Libera o gerador e o seu usuário para chamar o Cloud Run, agenda o gerador de hora em hora (minuto 25) e roda o backfill dos ~90 dias de histórico. Sem `-Backfill`, só agenda.

Para mandar eventos da sua máquina:
```powershell
$env:INGEST_URL = "<url impressa pelo script>"
cd generator
python -m mockads tick
python -m mockads stream --every-minutes 15
```

## 6. Transformação no BigQuery (P4 e P5)
```powershell
.\infra\04_dataform.ps1 -RunNow
```
Pede um token fine-grained do GitHub (só leitura de conteúdo deste repo), guarda no Secret Manager, cria o repositório do Dataform ligado à `main`, a release (compila no minuto 35) e o workflow (roda no minuto 45). `-RunNow` dispara a primeira execução.

## 7. Dashboard (P6)
Siga [LOOKER.md](LOOKER.md).

## 8. Conferir a análise contra a verdade
```powershell
python analysis\check_truth.py --project id-do-seu-projeto
```

## Rodar tudo sem GCP
```powershell
cd generator
python -m mockads backfill --sink file --out data\events.ndjson
python -m pytest -q tests
cd ..\ingest
$env:PUBLISHER_BACKEND = "memory"
uvicorn app.main:app --port 8080
```

## Desligar
`.\infra\99_teardown.ps1` remove tudo (pede o ID do projeto para confirmar). `-KeepData` preserva bucket e datasets. Para só pausar o streaming: `gcloud scheduler jobs pause meta-ads-generator-hourly --location us-central1`.
