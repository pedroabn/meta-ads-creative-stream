param(
    [switch]$Backfill
)
$ErrorActionPreference = "Stop"
. "$PSScriptRoot\config.ps1"

Write-Step "Quem pode chamar o Cloud Run de ingestão"
$INGEST_URL = (& gcloud run services describe $INGEST_SERVICE --region=$REGION --format="value(status.url)").Trim()
if (-not $INGEST_URL) { throw "Serviço $INGEST_SERVICE não encontrado. O deploy do GitHub Actions já rodou?" }
$ME = (& gcloud config get-value account).Trim()
Invoke-G run services add-iam-policy-binding $INGEST_SERVICE --region=$REGION --member="serviceAccount:$SA_GENERATOR" --role=roles/run.invoker
Invoke-G run services add-iam-policy-binding $INGEST_SERVICE --region=$REGION --member="user:$ME" --role=roles/run.invoker
Invoke-G run jobs add-iam-policy-binding $GENERATOR_JOB --region=$REGION --member="serviceAccount:$SA_GENERATOR" --role=roles/run.invoker

Write-Step "Agendamento do gerador (streaming de hora em hora)"
$runUri = "https://run.googleapis.com/v2/projects/$PROJECT_ID/locations/$REGION/jobs/${GENERATOR_JOB}:run"
if (-not (Test-G scheduler jobs describe $SCHEDULER_JOB --location=$REGION)) {
    Invoke-G scheduler jobs create http $SCHEDULER_JOB --location=$REGION --schedule="25 * * * *" --time-zone=$TIMEZONE `
        --uri=$runUri --http-method=POST --oauth-service-account-email=$SA_GENERATOR
}

if ($Backfill) {
    Write-Step "Backfill do histórico (roda o job uma vez com o comando backfill)"
    Invoke-G run jobs execute $GENERATOR_JOB --region=$REGION --args="backfill,--sink,http" --wait
}

Write-Host "`nINGEST_URL = $INGEST_URL" -ForegroundColor Green
Write-Host "Teste local: `$env:INGEST_URL='$INGEST_URL'; cd generator; python -m mockads tick" -ForegroundColor Green
Write-Host "Próximo passo: .\infra\04_dataform.ps1" -ForegroundColor Green
