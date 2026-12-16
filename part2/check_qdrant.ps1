param(
    [string]$LegacyRepo,
    [string]$ModelCache,
    [string]$Container = '',
    [string]$Image = 'hybrid-finance:da-index'
)
$ErrorActionPreference = 'Stop'
if (-not $LegacyRepo -or -not $ModelCache) {
    throw 'Pass -LegacyRepo (old hybrid-search checkout) and -ModelCache (existing FastEmbed cache).'
}
$LegacyRepo = (Resolve-Path -LiteralPath $LegacyRepo).Path
$ModelCache = (Resolve-Path -LiteralPath $ModelCache).Path
if (-not (Test-Path -LiteralPath "$LegacyRepo/scripts/team/check_dense.py")) { throw 'Missing check_dense.py.' }
$out = Join-Path $PSScriptRoot 'evidence'
New-Item -ItemType Directory -Force -Path $out | Out-Null
Start-Transcript -Path (Join-Path $out 'II03_qdrant_check.txt') -Force | Out-Null
try {
    $names = @(docker ps -a --format '{{.Names}}')
    if ($LASTEXITCODE -ne 0) { throw 'Cannot access Docker. Run in your normal Windows PowerShell with Docker Desktop open.' }
    if (-not $Container) {
        $running = @(docker ps --format '{{.Names}}')
        foreach ($candidate in @('team13-web-qdrant', 'topic3-team13-final-volume-db')) {
            if ($candidate -in $running) { $Container = $candidate; break }
        }
        if (-not $Container -and 'topic3-team13-final-volume-db' -in $names) { $Container = 'topic3-team13-final-volume-db' }
    }
    if (-not $Container -or $Container -notin $names) { throw 'Final Qdrant container not found. Restore team13-final.zip into a NEW named volume first; do not overwrite an existing volume.' }
    $raw = docker inspect $Container
    if ($LASTEXITCODE -ne 0) { throw 'Cannot inspect Qdrant container.' }
    $info = (($raw -join "`n") | ConvertFrom-Json)[0]
    $mount = @($info.Mounts | Where-Object Destination -eq '/qdrant/storage')
    if ($mount.Count -ne 1 -or $mount[0].Type -ne 'volume') { throw 'Qdrant storage must use a Docker named volume.' }
    # Never start a second Qdrant process against a volume already in use.
    $users = @(docker ps --filter "volume=$($mount[0].Name)" --format '{{.Names}}')
    if (@($users | Where-Object { $_ -ne $Container }).Count) { throw 'Another running container uses this volume. Select that container explicitly.' }
    if (-not $info.State.Running) {
        docker start $Container | Out-Null
        if ($LASTEXITCODE -ne 0) { throw 'Cannot start Qdrant.' }
    }
    Write-Host "Container: $Container; storage: named volume $($mount[0].Name)"
    $dockerArgs = @('--rm','--network',"container:$Container",'-w','/project',
        '-e','PYTHONPATH=/project/src','-e','HF_HUB_OFFLINE=1',
        '-e','FASTEMBED_CACHE_PATH=/model-cache','-e','QDRANT_URL=http://127.0.0.1:6333',
        '-e','QDRANT_COLLECTION=team_docs_final',
        '--mount',"type=bind,source=$LegacyRepo,target=/project,readonly",
        '--mount',"type=bind,source=$ModelCache,target=/model-cache")
    $countCheck = "import json,urllib.request; d=json.load(urllib.request.urlopen('http://127.0.0.1:6333/collections/team_docs_final')); n=d['result']['points_count']; print('team_docs_final:',n,'points'); assert n==14022, 'Expected 14022 points'"
    $ready = $false
    for ($attempt = 0; $attempt -lt 10; $attempt++) {
        docker run @dockerArgs --entrypoint python $Image -c $countCheck
        if ($LASTEXITCODE -eq 0) { $ready = $true; break }
        Start-Sleep -Seconds 2
    }
    if (-not $ready) { throw 'Collection readiness or point count check failed.' }
    docker run @dockerArgs --entrypoint python $Image scripts/team/check_dense.py team_docs_final
    if ($LASTEXITCODE -ne 0) { throw 'Dense verification FAILED; task II03 is not complete.' }
    Write-Host 'II03 PASS: 14022 points; named volume; check_dense.py OK.'
} finally { Stop-Transcript | Out-Null }
