$ErrorActionPreference = "SilentlyContinue"
$Root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$PidFile = Join-Path $Root "tmp\dev_pids.json"

if (Test-Path $PidFile) {
    $items = Get-Content $PidFile -Raw | ConvertFrom-Json
    foreach ($item in $items) {
        $p = Get-Process -Id $item.pid -ErrorAction SilentlyContinue
        if ($p) {
            Write-Host "Stopping $($item.name) (PID $($item.pid))..." -ForegroundColor Yellow
            & taskkill /PID $item.pid /T /F | Out-Null
        }
    }
    Remove-Item $PidFile -Force
    Write-Host "All dev processes stopped." -ForegroundColor Green
} else {
    Write-Host "No dev_pids.json found." -ForegroundColor Gray
}
