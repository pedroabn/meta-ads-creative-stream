param(
    [switch]$KeepData
)
$ErrorActionPreference = "Continue"
. "$PSScriptRoot\config.ps1"

$answer = Read-Host "Isso apaga scheduler, Cloud Run, Pub/Sub e Dataform do projeto $PROJECT_ID. Digite o ID do projeto para confirmar"
if ($answer -ne $PROJECT_ID) { Write-Host "Cancelado."; exit 1 }

& gcloud scheduler jobs delete $SCHEDULER_JOB --location=$REGION --quiet
& gcloud run jobs delete $GENERATOR_JOB --region=$REGION --quiet
& gcloud run services delete $INGEST_SERVICE --region=$REGION --quiet
foreach ($s in @($SUB_EVENTS, $SUB_REJECTS, $SUB_DLQ)) { & gcloud pubsub subscriptions delete $s --quiet }
foreach ($t in @($TOPIC_EVENTS, $TOPIC_REJECTS, $TOPIC_DLQ)) { & gcloud pubsub topics delete $t --quiet }
$token = (& gcloud auth print-access-token).Trim()
Invoke-RestMethod -Method DELETE -Uri "https://dataform.googleapis.com/v1/projects/$PROJECT_ID/locations/$REGION/repositories/${DATAFORM_REPO}?force=true" -Headers @{ Authorization = "Bearer $token" }
if (-not $KeepData) {
    & gcloud storage rm --recursive "gs://$BUCKET"
    foreach ($ds in $DATASETS) { & bq rm -r -f -d "${PROJECT_ID}:$ds" }
}
Write-Host "Recursos removidos." -ForegroundColor Green
