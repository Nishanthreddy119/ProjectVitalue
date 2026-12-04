# start.ps1 — bring up the whole of Vitalue with one command.
#
#     cd vitalue
#     .\start.ps1
#
# Opens two PowerShell windows:
#     Vitalue API     backend, with the virtual environment already active
#     Vitalue Mobile  Expo, ready to scan
#
# Both windows stay open after the process stops, so if something fails you can
# read the error instead of watching a window vanish. Close a window, or press
# Ctrl+C inside it, to stop that half.

$ErrorActionPreference = "Stop"

$root    = $PSScriptRoot
$backend = Join-Path $root "backend"
$mobile  = Join-Path $root "mobile"
$venv    = Join-Path $backend ".venv\Scripts\Activate.ps1"

# ---------------------------------------------------------------- checks ----
# Fail here, with a sentence that says what to do, rather than in a window that
# disappears two seconds after it opens.

if (-not (Test-Path $backend)) { throw "No backend folder at $backend. Run this from the vitalue folder." }
if (-not (Test-Path $mobile))  { throw "No mobile folder at $mobile." }
if (-not (Test-Path $venv))    { throw "No virtual environment at $venv. Create it with:  cd backend; python -m venv .venv" }

if (-not (Test-Path (Join-Path $backend ".env"))) {
    Write-Host "  WARNING: backend\.env is missing." -ForegroundColor Yellow
    Write-Host "           The server will fall back to development defaults and" -ForegroundColor Yellow
    Write-Host "           reset codes will print to the log instead of being emailed." -ForegroundColor Yellow
    Write-Host ""
}

if (-not (Test-Path (Join-Path $mobile "node_modules"))) {
    Write-Host "  WARNING: mobile\node_modules is missing. Run 'npm install' in mobile first." -ForegroundColor Yellow
    Write-Host ""
}

# ------------------------------------------------------------- the windows --
# -NoExit keeps each window alive. Single-quoted strings are expanded here by
# PowerShell before being handed to the new process, so the paths are literal.

$apiCommand = @"
`$host.UI.RawUI.WindowTitle = 'Vitalue API'
Set-Location '$backend'
& '$venv'
Write-Host 'Starting the Vitalue API on port 8000 ...' -ForegroundColor Cyan
Write-Host ''
python -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
"@

$mobileCommand = @"
`$host.UI.RawUI.WindowTitle = 'Vitalue Mobile'
Set-Location '$mobile'
Write-Host 'Starting Expo. Scan the QR code with the iPhone camera.' -ForegroundColor Cyan
Write-Host ''
npx expo start
"@

Start-Process powershell -ArgumentList "-NoExit", "-Command", $apiCommand
Start-Sleep -Seconds 2        # let the API bind its port before Expo prints the QR
Start-Process powershell -ArgumentList "-NoExit", "-Command", $mobileCommand

Write-Host ""
Write-Host "  Vitalue is starting in two windows." -ForegroundColor Green
Write-Host ""
Write-Host "    Vitalue API      http://localhost:8000/health" -ForegroundColor Gray
Write-Host "    Vitalue Mobile   scan the QR code with the iPhone camera" -ForegroundColor Gray
Write-Host ""
Write-Host "  Phone and laptop must be on the same Wi-Fi." -ForegroundColor DarkGray
Write-Host "  Close a window, or Ctrl+C inside it, to stop that half." -ForegroundColor DarkGray
Write-Host ""
