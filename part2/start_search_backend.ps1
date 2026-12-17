param(
    [Parameter(Mandatory=$true)][string]$LegacyRepo,
    [Parameter(Mandatory=$true)][string]$ModelCache,
    [string]$Container='topic3-team13-final-volume-db',
    [int]$Port=8016
)
$ErrorActionPreference='Stop'
$LegacyRepo=(Resolve-Path -LiteralPath $LegacyRepo).Path
$ModelCache=(Resolve-Path -LiteralPath $ModelCache).Path
$raw=docker inspect $Container
if ($LASTEXITCODE -ne 0) { throw 'Open Docker Desktop and check the final Qdrant container.' }
$info=(($raw -join "`n") | ConvertFrom-Json)[0]
$mount=@($info.Mounts | Where-Object Destination -eq '/qdrant/storage')
if ($mount.Count -ne 1 -or $mount[0].Type -ne 'volume') { throw 'Expected a named-volume Qdrant container.' }
$users=@(docker ps --filter "volume=$($mount[0].Name)" --format '{{.Names}}')
if (@($users | Where-Object {$_ -ne $Container}).Count) { throw 'Another running container uses this storage. Select that container instead.' }
if (-not $info.State.Running) {
    docker start $Container | Out-Null
    if ($LASTEXITCODE -ne 0) { throw 'Cannot start Qdrant.' }
}
# Reuse its existing network namespace; publish only the retrieval service to localhost.
# Docker cannot publish ports with --network container:, so use a separate bridge.
$network='topic3-report-network'
$nets=@(docker network ls --format '{{.Name}}')
if ($LASTEXITCODE -ne 0) { throw 'Cannot list Docker networks.' }
if ($network -notin $nets) {
    docker network create $network | Out-Null
    if ($LASTEXITCODE -ne 0) { throw 'Cannot create backend network.' }
}
if ($network -notin @($info.NetworkSettings.Networks.PSObject.Properties.Name)) {
    docker network connect $network $Container
    if ($LASTEXITCODE -ne 0) { throw 'Cannot connect Qdrant to backend network.' }
}
$argsDocker=@('--rm','--network',$network,'-p',"127.0.0.1:${Port}:8000",'-w','/project',
    '-e','PYTHONPATH=/project/src','-e','HF_HUB_OFFLINE=1','-e','FASTEMBED_CACHE_PATH=/model-cache',
    '-e',"QDRANT_URL=http://${Container}:6333",'-e','QDRANT_COLLECTION=team_docs_final',
    '-e','HYBRID_RERANK_CANDIDATES=10','-e','HYBRID_RERANK_PASSAGE_TOKENS=256',
    '--mount',"type=bind,source=$LegacyRepo,target=/project,readonly",
    '--mount',"type=bind,source=$ModelCache,target=/model-cache")
Write-Host "Hybrid API: http://127.0.0.1:$Port . Keep this terminal open."
docker run @argsDocker --entrypoint python hybrid-finance:da-index -m hybrid_search.cli serve --host 0.0.0.0 --port 8000
if ($LASTEXITCODE -ne 0) { throw 'Search backend stopped with an error.' }
