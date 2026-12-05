$ErrorActionPreference = "Stop"

$toolDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$root = Resolve-Path (Join-Path $toolDir "..")
$python = Join-Path $root "venv\Scripts\python.exe"
$port = 8765

if (-not (Test-Path $python)) {
    Write-Host "Không thấy $python" -ForegroundColor Red
    Write-Host "Chạy setup_venv.ps1 hoặc tạo venv theo README của repo trước." -ForegroundColor Yellow
    exit 1
}

Push-Location $root
try {
    & $python -m pip install --disable-pip-version-check -q -r (Join-Path $toolDir "requirements.txt")

    # Mở UI bằng Edge sau khi Streamlit khởi động. Nếu không có msedge trong
    # PATH thì dùng trình duyệt mặc định.
    Start-Job -ScriptBlock {
        param($url)
        Start-Sleep -Seconds 4
        try {
            Start-Process "msedge.exe" $url
        } catch {
            Start-Process $url
        }
    } -ArgumentList "http://127.0.0.1:$port" | Out-Null

    & $python -m streamlit run (Join-Path $toolDir "app.py") `
        --server.address 127.0.0.1 `
        --server.port $port `
        --server.headless true `
        --browser.gatherUsageStats false
}
finally {
    Pop-Location
}
