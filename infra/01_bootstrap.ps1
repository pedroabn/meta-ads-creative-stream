$ErrorActionPreference = "Stop"
. "$PSScriptRoot\config.ps1"

Write-Step "Projeto e APIs"
Invoke-G config set project $PROJECT_ID
Invoke-G services enable run.googleapis.com pubsub.googleapis.com storage.googleapis.com bigquery.googleapis.com `
    dataform.googleapis.com artifactregistry.googleapis.com cloudscheduler.googleapis.com iam.googleapis.com `
    iamcredentials.googleapis.com sts.googleapis.com secretmanager.googleapis.com billingbudgets.googleapis.com `
    cloudresourcemanager.googleapis.com
$NUM = Get-ProjectNumber
$PUBSUB_AGENT = "service-$NUM@gcp-sa-pubsub.iam.gserviceaccount.com"
& gcloud beta services identity create --service=pubsub.googleapis.com --project=$PROJECT_ID --quiet *> $null

if ($BILLING_ACCOUNT) {
    Write-Step "Alerta de orçamento ($BUDGET_AMOUNT)"
    $existing = & gcloud billing budgets list --billing-account=$BILLING_ACCOUNT --format="value(displayName)" 2>$null
    if ($existing -notcontains "meta-ads-budget") {
        Invoke-G billing budgets create --billing-account=$BILLING_ACCOUNT --display-name=meta-ads-budget `
            --budget-amount=$BUDGET_AMOUNT --filter-projects="projects/$PROJECT_ID" `
            --threshold-rule=percent=0.5 --threshold-rule=percent=0.9 --threshold-rule=percent=1.0
    }
} else {
    Write-Host "BILLING_ACCOUNT vazio: pulei o alerta de orçamento (veja 'gcloud billing accounts list')." -ForegroundColor Yellow
}

Write-Step "Bucket de landing gs://$BUCKET"
if (-not (Test-G storage buckets describe "gs://$BUCKET")) {
    Invoke-G storage buckets create "gs://$BUCKET" --location=$REGION --uniform-bucket-level-access --public-access-prevention
}
Invoke-G storage buckets update "gs://$BUCKET" --lifecycle-file="$PSScriptRoot\lifecycle.json"
$empty = New-TemporaryFile
foreach ($prefix in @("raw/events", "raw/rejects")) {
    if (-not (Test-G storage objects describe "gs://$BUCKET/$prefix/_init.ndjson")) {
        Invoke-G storage cp $empty.FullName "gs://$BUCKET/$prefix/_init.ndjson"
    }
}
Remove-Item $empty
Invoke-G storage buckets add-iam-policy-binding "gs://$BUCKET" --member="serviceAccount:$PUBSUB_AGENT" --role=roles/storage.objectCreator
Invoke-G storage buckets add-iam-policy-binding "gs://$BUCKET" --member="serviceAccount:$PUBSUB_AGENT" --role=roles/storage.legacyBucketReader

Write-Step "Pub/Sub"
foreach ($t in @($TOPIC_EVENTS, $TOPIC_REJECTS, $TOPIC_DLQ)) {
    if (-not (Test-G pubsub topics describe $t)) { Invoke-G pubsub topics create $t --message-retention-duration=1d }
}
Invoke-G pubsub topics add-iam-policy-binding $TOPIC_DLQ --member="serviceAccount:$PUBSUB_AGENT" --role=roles/pubsub.publisher
$gcsSubs = @(
    @{ name = $SUB_EVENTS; topic = $TOPIC_EVENTS; prefix = "raw/events/" },
    @{ name = $SUB_REJECTS; topic = $TOPIC_REJECTS; prefix = "raw/rejects/" }
)
foreach ($s in $gcsSubs) {
    if (-not (Test-G pubsub subscriptions describe $s.name)) {
        Invoke-G pubsub subscriptions create $s.name --topic=$($s.topic) `
            --cloud-storage-bucket=$BUCKET --cloud-storage-file-prefix=$($s.prefix) --cloud-storage-file-suffix=.ndjson `
            --cloud-storage-max-duration=5m --cloud-storage-output-format=text --ack-deadline=600 `
            --dead-letter-topic=$TOPIC_DLQ --max-delivery-attempts=10
    }
    Invoke-G pubsub subscriptions add-iam-policy-binding $s.name --member="serviceAccount:$PUBSUB_AGENT" --role=roles/pubsub.subscriber
}
if (-not (Test-G pubsub subscriptions describe $SUB_DLQ)) {
    Invoke-G pubsub subscriptions create $SUB_DLQ --topic=$TOPIC_DLQ --message-retention-duration=7d
}

Write-Step "Service accounts"
$sas = @{
    "sa-meta-ingest" = "Cloud Run de ingestão (só publica no Pub/Sub)";
    "sa-meta-generator" = "Gerador mock (só invoca o Cloud Run)";
    "sa-meta-dataform" = "Execuções do Dataform no BigQuery";
    "sa-meta-deployer" = "GitHub Actions via Workload Identity Federation"
}
foreach ($name in $sas.Keys) {
    if (-not (Test-G iam service-accounts describe "$name@$PROJECT_ID.iam.gserviceaccount.com")) {
        Invoke-G iam service-accounts create $name --display-name=$($sas[$name])
    }
}
Start-Sleep -Seconds 10
foreach ($t in @($TOPIC_EVENTS, $TOPIC_REJECTS)) {
    Invoke-G pubsub topics add-iam-policy-binding $t --member="serviceAccount:$SA_INGEST" --role=roles/pubsub.publisher
}
Invoke-G projects add-iam-policy-binding $PROJECT_ID --member="serviceAccount:$SA_DATAFORM" --role=roles/bigquery.jobUser --condition=None
Invoke-G projects add-iam-policy-binding $PROJECT_ID --member="serviceAccount:$SA_DATAFORM" --role=roles/bigquery.dataEditor --condition=None
Invoke-G storage buckets add-iam-policy-binding "gs://$BUCKET" --member="serviceAccount:$SA_DATAFORM" --role=roles/storage.objectViewer

Write-Step "Datasets do BigQuery"
foreach ($ds in $DATASETS) {
    & bq show --format=none "${PROJECT_ID}:$ds" *> $null
    if ($LASTEXITCODE -ne 0) { & bq --location=$REGION mk --dataset "${PROJECT_ID}:$ds" }
}

Write-Step "Artifact Registry"
if (-not (Test-G artifacts repositories describe $AR_REPO --location=$REGION)) {
    Invoke-G artifacts repositories create $AR_REPO --repository-format=docker --location=$REGION
}
Invoke-G artifacts repositories set-cleanup-policies $AR_REPO --location=$REGION --policy="$PSScriptRoot\ar-cleanup.json" --no-dry-run

Write-Host "`nBootstrap concluído. Próximo passo: .\infra\02_wif.ps1" -ForegroundColor Green
