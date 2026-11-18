# Builds the agent into a single Windows program: dist\integrity-agent.exe
# Run from anywhere:  powershell -File tools\build_agent.ps1
#
# --onefile   everything (Python, psutil, our code) in one .exe: nothing to install
# --console   keeps a console window so the candidate sees what is being recorded
# --paths .   lets PyInstaller find the `agent` package from the project root
# --add-data  bundles the fallback signatures list next to the code (see agent/config.py)
$ErrorActionPreference = "Stop"
Set-Location (Split-Path -Parent $PSScriptRoot)

& .\.venv\Scripts\python.exe -m PyInstaller --noconfirm --clean --onefile --console `
    --name integrity-agent --paths . `
    --add-data "server/signatures.json;server" `
    agent/main.py

if (Test-Path dist\integrity-agent.exe) {
    $size = [math]::Round((Get-Item dist\integrity-agent.exe).Length / 1MB, 1)
    Write-Host "Built dist\integrity-agent.exe ($size MB)"
} else {
    throw "Build failed: dist\integrity-agent.exe was not created"
}
