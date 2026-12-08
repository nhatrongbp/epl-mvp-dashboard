$ErrorActionPreference = "Stop"

$ProjectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $ProjectRoot

Write-Host "Setting up venv in: $ProjectRoot"

if (Test-Path "venv") {
    Write-Host "Removing old venv..."
    Remove-Item -Recurse -Force "venv"
}

Write-Host "Creating venv..."
python -m venv venv
if (-not $?) { exit 1 }

Write-Host "Installing dependencies..."
& "venv\Scripts\python.exe" -m pip install --upgrade pip
& "venv\Scripts\python.exe" -m pip install -r requirements.txt
if (-not $?) { exit 1 }

Write-Host ""
Write-Host "Done. Run the app from this folder:"
Write-Host "  venv\Scripts\streamlit run app.py"
Write-Host ""
Write-Host "Optional: fetch data from the command line first:"
Write-Host "  venv\Scripts\python fetch_data.py"