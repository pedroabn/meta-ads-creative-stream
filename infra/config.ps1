$PROJECT_ID = "seu-projeto-gcp"
$REGION = "us-central1"
$BILLING_ACCOUNT = ""
$BUDGET_AMOUNT = "30BRL"
$GITHUB_REPO = "pedroabn/meta-ads-creative-stream"
$TIMEZONE = "America/Sao_Paulo"

$local = Join-Path $PSScriptRoot "config.local.ps1"
if (Test-Path $local) { . $local }

$BUCKET = "$PROJECT_ID-meta-ads-landing"
$TOPIC_EVENTS = "meta-ads-events"
$TOPIC_REJECTS = "meta-ads-rejects"
$TOPIC_DLQ = "meta-ads-dlq"
$SUB_EVENTS = "meta-ads-events-to-gcs"
$SUB_REJECTS = "meta-ads-rejects-to-gcs"
$SUB_DLQ = "meta-ads-dlq-hold"
$AR_REPO = "meta-ads"
$INGEST_SERVICE = "meta-ads-ingest"
$GENERATOR_JOB = "meta-ads-generator"
$SCHEDULER_JOB = "meta-ads-generator-hourly"
$DATASETS = @("meta_ads_bronze", "meta_ads_silver", "meta_ads_gold", "meta_ads_assertions")
$SA_INGEST = "sa-meta-ingest@$PROJECT_ID.iam.gserviceaccount.com"
$SA_GENERATOR = "sa-meta-generator@$PROJECT_ID.iam.gserviceaccount.com"
$SA_DATAFORM = "sa-meta-dataform@$PROJECT_ID.iam.gserviceaccount.com"
$SA_DEPLOYER = "sa-meta-deployer@$PROJECT_ID.iam.gserviceaccount.com"
$WIF_POOL = "github-pool"
$WIF_PROVIDER = "github-provider"
$DATAFORM_REPO = "meta-ads-creative-stream"
$DATAFORM_SECRET = "github-dataform-token"
$DATAFORM_RELEASE = "producao"
$DATAFORM_WORKFLOW = "horario"
$DEBUG_INFRA = $env:DEBUG_INFRA -eq "1"

function Invoke-G {
    if ($DEBUG_INFRA) { Write-Host "> gcloud $args" -ForegroundColor DarkGray }
    & gcloud @args
    if ($LASTEXITCODE -ne 0) { throw "gcloud falhou: $args" }
}

function Test-G {
    & gcloud @args *> $null
    return $LASTEXITCODE -eq 0
}

function Get-ProjectNumber {
    return (& gcloud projects describe $PROJECT_ID --format="value(projectNumber)").Trim()
}

function Write-Step($msg) { Write-Host "`n== $msg" -ForegroundColor Cyan }
