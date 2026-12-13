param(
    [switch]$RunNow
)
$ErrorActionPreference = "Stop"
. "$PSScriptRoot\config.ps1"
$NUM = Get-ProjectNumber
$DATAFORM_AGENT = "service-$NUM@gcp-sa-dataform.iam.gserviceaccount.com"
$API = "https://dataform.googleapis.com/v1"
$REPO_PATH = "projects/$PROJECT_ID/locations/$REGION/repositories/$DATAFORM_REPO"

function Invoke-Dataform($Method, $Path, $Body) {
    $token = (& gcloud auth print-access-token).Trim()
    $params = @{ Method = $Method; Uri = "$API/$Path"; Headers = @{ Authorization = "Bearer $token" }; ContentType = "application/json" }
    if ($Body) { $params.Body = ($Body | ConvertTo-Json -Depth 10) }
    try {
        return Invoke-RestMethod @params
    } catch {
        if ($_.Exception.Response.StatusCode.value__ -eq 409) {
            Write-Host "  já existe: $Path" -ForegroundColor DarkGray
            return $null
        }
        throw
    }
}

Write-Step "Token do GitHub no Secret Manager"
if (-not (Test-G secrets describe $DATAFORM_SECRET)) {
    Write-Host "Crie um fine-grained token em https://github.com/settings/personal-access-tokens com acesso só a $GITHUB_REPO e permissão Contents: Read-only."
    $secure = Read-Host "Cole o token aqui (não aparece na tela)" -AsSecureString
    $plain = [Runtime.InteropServices.Marshal]::PtrToStringAuto([Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure))
    $tmp = New-TemporaryFile
    [IO.File]::WriteAllText($tmp.FullName, $plain)
    try {
        Invoke-G secrets create $DATAFORM_SECRET --replication-policy=automatic --data-file=$($tmp.FullName)
    } finally {
        Remove-Item $tmp -Force
        $plain = $null
    }
}

Write-Step "Repositório do Dataform ligado ao GitHub"
$null = Invoke-Dataform POST "projects/$PROJECT_ID/locations/$REGION/repositories?repositoryId=$DATAFORM_REPO" @{
    gitRemoteSettings = @{
        url = "https://github.com/$GITHUB_REPO.git"
        defaultBranch = "main"
        authenticationTokenSecretVersion = "projects/$PROJECT_ID/secrets/$DATAFORM_SECRET/versions/latest"
    }
    serviceAccount = $SA_DATAFORM
}
Start-Sleep -Seconds 5
Invoke-G secrets add-iam-policy-binding $DATAFORM_SECRET --member="serviceAccount:$DATAFORM_AGENT" --role=roles/secretmanager.secretAccessor
Invoke-G iam service-accounts add-iam-policy-binding $SA_DATAFORM --member="serviceAccount:$DATAFORM_AGENT" --role=roles/iam.serviceAccountTokenCreator

Write-Step "Release (compila a main) e workflow (roda tudo de hora em hora)"
$null = Invoke-Dataform POST "$REPO_PATH/releaseConfigs?releaseConfigId=$DATAFORM_RELEASE" @{
    gitCommitish = "main"
    codeCompilationConfig = @{
        defaultDatabase = $PROJECT_ID
        defaultLocation = $REGION
        vars = @{ landing_bucket = $BUCKET }
    }
    cronSchedule = "35 * * * *"
    timeZone = $TIMEZONE
}
$null = Invoke-Dataform POST "$REPO_PATH/workflowConfigs?workflowConfigId=$DATAFORM_WORKFLOW" @{
    releaseConfig = "$REPO_PATH/releaseConfigs/$DATAFORM_RELEASE"
    invocationConfig = @{ serviceAccount = $SA_DATAFORM }
    cronSchedule = "45 * * * *"
    timeZone = $TIMEZONE
}

if ($RunNow) {
    Write-Step "Compilando e executando agora"
    $compilation = Invoke-Dataform POST "$REPO_PATH/compilationResults" @{ releaseConfig = "$REPO_PATH/releaseConfigs/$DATAFORM_RELEASE" }
    if ($compilation.compilationErrors) { $compilation.compilationErrors | Format-List; throw "Erro de compilação no Dataform" }
    $inv = Invoke-Dataform POST "$REPO_PATH/workflowInvocations" @{
        compilationResult = $compilation.name
        invocationConfig = @{ serviceAccount = $SA_DATAFORM }
    }
    Write-Host "Execução iniciada: $($inv.name)" -ForegroundColor Green
    Write-Host "Acompanhe em https://console.cloud.google.com/bigquery/dataform/locations/$REGION/repositories/$DATAFORM_REPO/details/workflows?project=$PROJECT_ID"
}

Write-Host "`nDataform configurado." -ForegroundColor Green
