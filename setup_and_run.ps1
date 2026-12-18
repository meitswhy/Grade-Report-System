$ErrorActionPreference = 'Stop'
$ProjectDir = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $ProjectDir

# The app uses only Python's standard library: HTTP server, SQLite, JSON, CSV, etc.
# Download a private, portable Python runtime into this project folder when needed.
$PythonVersion = '3.13.9'
$RuntimeDir = Join-Path $ProjectDir '.runtime'
$PythonExe = Join-Path $RuntimeDir 'python.exe'
$Archive = Join-Path $env:TEMP "python-embed-$PythonVersion-amd64.zip"
$DownloadUrl = "https://www.python.org/ftp/python/$PythonVersion/python-$PythonVersion-embed-amd64.zip"

try {
    if (-not (Test-Path $PythonExe)) {
        Write-Host ''
        Write-Host 'FIRST-TIME SETUP: Downloading the portable Python runtime...' -ForegroundColor Cyan
        Write-Host 'This is saved inside the project folder; no Python installation is needed.'
        New-Item -ItemType Directory -Force -Path $RuntimeDir | Out-Null
        Invoke-WebRequest -Uri $DownloadUrl -OutFile $Archive -UseBasicParsing
        Expand-Archive -LiteralPath $Archive -DestinationPath $RuntimeDir -Force
        Remove-Item -LiteralPath $Archive -Force -ErrorAction SilentlyContinue
        if (-not (Test-Path $PythonExe)) {
            throw 'Python runtime extraction did not produce python.exe.'
        }
        Write-Host 'Portable Python is ready.' -ForegroundColor Green
    }

    Write-Host ''
    Write-Host 'Starting Grade Report System...' -ForegroundColor Green
    Write-Host 'Your browser should open automatically at http://127.0.0.1:8765'
    Write-Host 'Keep this window open while using the project. Close it to stop the server.'
    Write-Host ''
    & $PythonExe (Join-Path $ProjectDir 'server.py')
    if ($LASTEXITCODE -ne 0) {
        throw "The application stopped with exit code $LASTEXITCODE."
    }
}
catch {
    Write-Host ''
    Write-Host "SETUP / STARTUP ERROR: $($_.Exception.Message)" -ForegroundColor Red
    Write-Host 'Check your internet connection on the first run, then double-click RUN_PROJECT.bat again.'
    exit 1
}
finally {
    if (Test-Path $Archive) { Remove-Item -LiteralPath $Archive -Force -ErrorAction SilentlyContinue }
}
