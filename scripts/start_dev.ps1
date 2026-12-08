param(
    [switch]$WithGpuWorkers = $true
)

$ErrorActionPreference = "Stop"
$Root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$LogDir = Join-Path $Root "tmp\dev_logs"
$PidFile = Join-Path $Root "tmp\dev_pids.json"
New-Item -ItemType Directory -Force -Path $LogDir | Out-Null

Write-Host "[1/4] Starting Docker (Postgres + Redis)..." -ForegroundColor Cyan
Push-Location $Root
docker compose up -d | Out-Host

Write-Host "[2/4] Running Alembic migrations..." -ForegroundColor Cyan
uv --directory services/api run alembic upgrade head | Out-Host

$procs = @()

function Start-ServiceProcess {
    param([string]$Name, [string]$Exe, [string[]]$ArgList, [string]$WorkDir)
    $outLog = Join-Path $LogDir "$Name.out.log"
    $errLog = Join-Path $LogDir "$Name.err.log"
    $p = Start-Process -FilePath $Exe -ArgumentList $ArgList -WorkingDirectory $WorkDir `
        -WindowStyle Minimized -RedirectStandardOutput $outLog -RedirectStandardError $errLog -PassThru
    Write-Host "  Started $Name (PID $($p.Id))" -ForegroundColor Green
    return @{ name = $Name; pid = $p.Id }
}

Write-Host "[3/4] Starting API, Workers, and Web UI..." -ForegroundColor Cyan
$procs += Start-ServiceProcess -Name "api" -Exe "uv" `
    -ArgList @("--directory", "services/api", "run", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8000") `
    -WorkDir $Root

$procs += Start-ServiceProcess -Name "video_worker" -Exe "uv" `
    -ArgList @("--directory", "workers/video_worker", "run", "celery", "-A", "video_worker.celery_app", "worker", "--pool=solo", "--loglevel=INFO", "-Q", "media,export", "-n", "media@%h") `
    -WorkDir $Root

if ($WithGpuWorkers) {
    $procs += Start-ServiceProcess -Name "asr_worker" -Exe "uv" `
        -ArgList @("--directory", "workers/asr_worker", "run", "celery", "-A", "asr_worker.celery_app", "worker", "--pool=solo", "--loglevel=INFO", "-Q", "asr", "-n", "asr@%h") `
        -WorkDir $Root

    $procs += Start-ServiceProcess -Name "ocr_worker" -Exe "uv" `
        -ArgList @("--directory", "workers/ocr_worker", "run", "celery", "-A", "ocr_worker.celery_app", "worker", "--pool=solo", "--loglevel=INFO", "-Q", "ocr", "-n", "ocr@%h") `
        -WorkDir $Root
}

$procs += Start-ServiceProcess -Name "web" -Exe "npm.cmd" `
    -ArgList @("--prefix", "apps/web", "run", "dev") `
    -WorkDir $Root

$procs | ConvertTo-Json | Set-Content -Path $PidFile -Encoding UTF8
Pop-Location

Write-Host "[4/4] All services launched! Logs: $LogDir" -ForegroundColor Cyan
Write-Host "Open http://localhost:3000 in your browser. Run .\scripts\stop_dev.ps1 to stop all." -ForegroundColor Yellow
