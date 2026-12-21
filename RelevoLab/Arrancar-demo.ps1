param([int]$Port = 8000, [switch]$Fresh)

$ErrorActionPreference = 'Stop'
Push-Location -LiteralPath $PSScriptRoot
try {
    $py = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
    if (!(Test-Path -LiteralPath $py -PathType Leaf)) {
        python -m venv .venv
        if ($LASTEXITCODE) { exit $LASTEXITCODE }
    }
    & $py -m pip install --disable-pip-version-check -r requirements.txt
    if ($LASTEXITCODE) { exit $LASTEXITCODE }
    if ($Fresh) {
        $env:RELEVOLAB_DB = Join-Path $PSScriptRoot ('instance\demo-' + [guid]::NewGuid().ToString('N') + '.sqlite3')
    }
    & $py -m relevolab --demo --port $Port
    exit $LASTEXITCODE
}
finally {
    Pop-Location
}
