$ErrorActionPreference = "Stop"
. "$PSScriptRoot\config.ps1"
$NUM = Get-ProjectNumber

Write-Step "Workload Identity Federation para $GITHUB_REPO"
if (-not (Test-G iam workload-identity-pools describe $WIF_POOL --location=global)) {
    Invoke-G iam workload-identity-pools create $WIF_POOL --location=global --display-name="GitHub Actions"
}
if (-not (Test-G iam workload-identity-pools providers describe $WIF_PROVIDER --workload-identity-pool=$WIF_POOL --location=global)) {
    Invoke-G iam workload-identity-pools providers create-oidc $WIF_PROVIDER --workload-identity-pool=$WIF_POOL --location=global `
        --issuer-uri="https://token.actions.githubusercontent.com" `
        --attribute-mapping="google.subject=assertion.sub,attribute.repository=assertion.repository,attribute.ref=assertion.ref" `
        --attribute-condition="assertion.repository=='$GITHUB_REPO'"
}

Write-Step "Permissões mínimas do deployer"
Invoke-G iam service-accounts add-iam-policy-binding $SA_DEPLOYER --role=roles/iam.workloadIdentityUser `
    --member="principalSet://iam.googleapis.com/projects/$NUM/locations/global/workloadIdentityPools/$WIF_POOL/attribute.repository/$GITHUB_REPO"
Invoke-G artifacts repositories add-iam-policy-binding $AR_REPO --location=$REGION --member="serviceAccount:$SA_DEPLOYER" --role=roles/artifactregistry.writer
Invoke-G projects add-iam-policy-binding $PROJECT_ID --member="serviceAccount:$SA_DEPLOYER" --role=roles/run.developer --condition=None
foreach ($sa in @($SA_INGEST, $SA_GENERATOR)) {
    Invoke-G iam service-accounts add-iam-policy-binding $sa --member="serviceAccount:$SA_DEPLOYER" --role=roles/iam.serviceAccountUser
}

$provider = "projects/$NUM/locations/global/workloadIdentityPools/$WIF_POOL/providers/$WIF_PROVIDER"
$vars = [ordered]@{
    GCP_PROJECT_ID = $PROJECT_ID
    GCP_REGION = $REGION
    GCP_WIF_PROVIDER = $provider
    GCP_DEPLOYER_SA = $SA_DEPLOYER
    GCP_INGEST_SA = $SA_INGEST
    GCP_GENERATOR_SA = $SA_GENERATOR
}
Write-Step "Variáveis do repositório no GitHub (Settings > Secrets and variables > Actions > Variables)"
$vars.GetEnumerator() | ForEach-Object { Write-Host ("{0} = {1}" -f $_.Key, $_.Value) }
if (Get-Command gh -ErrorAction SilentlyContinue) {
    $vars.GetEnumerator() | ForEach-Object { & gh variable set $_.Key --repo $GITHUB_REPO --body $_.Value }
    Write-Host "Variáveis gravadas com gh." -ForegroundColor Green
}
Write-Host "`nNenhuma chave JSON foi criada. Faça push na main para o deploy, depois rode .\infra\03_post_deploy.ps1" -ForegroundColor Green
