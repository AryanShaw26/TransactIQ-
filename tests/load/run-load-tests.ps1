param(
    [ValidateSet("smoke","api-load","ingestion","pipeline","fraud-rules","all-safe")]
    [string]$Test = "smoke"
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$runId = "k6-$(Get-Date -Format 'yyyyMMdd-HHmmss')-$([guid]::NewGuid().ToString('N').Substring(0,8))"
$runDir = Join-Path $root "load-testing-reports/runs/$(Get-Date -Format 'yyyyMMdd-HHmmss')-$($runId)"
New-Item -ItemType Directory -Path $runDir -Force | Out-Null
$runtimeFile = Join-Path $runDir "runtime.json"

Push-Location $root
try {
    $target = "http://localhost:8001"
    $ingest = "http://localhost:8000"
    try {
        $resolvedApi = [System.Net.Dns]::GetHostAddresses(([Uri]$target).Host) |
            ForEach-Object { $_.IPAddressToString }
        $resolvedIngest = [System.Net.Dns]::GetHostAddresses(([Uri]$ingest).Host) |
            ForEach-Object { $_.IPAddressToString }
    } catch {
        throw "Local target resolution failed."
    }

    docker compose ps | Out-File -FilePath (Join-Path $runDir "environment-before.txt")
    docker stats --no-stream | Out-File -FilePath (Join-Path $runDir "docker-stats-before.txt")

    python tests/load/provision.py --run-id $runId --runtime-file $runtimeFile
    if ($LASTEXITCODE -ne 0) { throw "Dedicated test tenant provisioning failed." }
    $runtime = Get-Content $runtimeFile -Raw | ConvertFrom-Json

    $env:BASE_URL = $target
    $env:INGEST_URL = $ingest
    $env:API_KEY = $runtime.api_key
    $env:TEST_EMAIL = $runtime.email
    $env:TEST_PASSWORD = $runtime.password
    $env:TEST_TENANT_ID = $runtime.tenant_id
    $env:RUN_ID = $runId
    $env:K6_OUT_DIR = $runDir

    $map = @{
        "smoke" = @("smoke.js")
        "api-load" = @("api-load.js")
        "ingestion" = @("ingestion-concurrency.js","ingestion-arrival-rate.js")
        "pipeline" = @("pipeline-completion.js")
        "fraud-rules" = @("fraud-rules.js")
        "all-safe" = @("smoke.js","api-load.js","ingestion-concurrency.js","ingestion-arrival-rate.js","pipeline-completion.js","fraud-rules.js")
    }

    foreach ($script in $map[$Test]) {
        $name = [IO.Path]::GetFileNameWithoutExtension($script)
        & "C:\Program Files\k6\k6.exe" run --out "json=$runDir/$name.json" "tests/load/$script"
        if ($LASTEXITCODE -ne 0) {
            throw "k6 test $name exited with status $LASTEXITCODE."
        }
    }
} finally {
    if (Test-Path $runtimeFile) {
        try {
            Start-Sleep -Seconds 60
            python tests/load/provision.py --cleanup --run-id $runId --runtime-file $runtimeFile | Out-Null
        } catch {}
    }
    Remove-Item Env:API_KEY,Env:TEST_EMAIL,Env:TEST_PASSWORD,Env:TEST_TENANT_ID,Env:BASE_URL,Env:INGEST_URL,Env:RUN_ID,Env:K6_OUT_DIR -ErrorAction SilentlyContinue
    if (Test-Path $runtimeFile) { Remove-Item $runtimeFile -Force -ErrorAction SilentlyContinue }
    docker compose ps | Out-File -FilePath (Join-Path $runDir "environment-after.txt")
    docker stats --no-stream | Out-File -FilePath (Join-Path $runDir "docker-stats-after.txt")
    Pop-Location
}
