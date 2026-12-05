$ErrorActionPreference = 'Stop'
$projectPath = Split-Path -Parent $PSScriptRoot
Push-Location -LiteralPath $projectPath
try {
    $proapsPython = Join-Path $projectPath '.venv/Scripts/python.exe'
    if (-not (Test-Path -LiteralPath $proapsPython)) {
        $proapsPython = (Get-Command python -ErrorAction SilentlyContinue).Source
    }
    if (Test-Path -LiteralPath '.vendor' -PathType Container) {
        $runtime = Get-ChildItem 'C:/Program Files/WindowsApps/OpenAI.CodexPrimaryRuntime.v*' -ErrorAction SilentlyContinue |
            Sort-Object Name -Descending |
            Where-Object { Test-Path -LiteralPath (Join-Path $_.FullName 'dependencies/python/python.exe') } |
            Select-Object -First 1
        if ($runtime -and -not (Test-Path -LiteralPath '.venv/Scripts/python.exe')) {
            $proapsPython = Join-Path $runtime.FullName 'dependencies/python/python.exe'
            $env:PYTHONPATH = (Resolve-Path -LiteralPath '.vendor').Path
        }
    }
    if (-not $proapsPython -or -not (Test-Path -LiteralPath 'frontend/dist/index.html')) {
        throw 'Prepare as dependências e gere a interface seguindo o README.md.'
    }
    if (Test-Path -LiteralPath '.env' -PathType Leaf) {
        Get-Content -Encoding utf8 -LiteralPath '.env' | ForEach-Object {
            if ($_ -match '^(ELEVENLABS_(?:API_KEY|AGENT_ID|VOICE_ID|SCRIBE_MODEL)|AMD_(?:API_KEY|MODEL|MESSENGER_MODEL))=(.*)$') {
                $serviceKey = $Matches[1]
                $serviceValue = $Matches[2].Trim()
                if ($serviceValue -and -not [Environment]::GetEnvironmentVariable($serviceKey)) {
                    [Environment]::SetEnvironmentVariable($serviceKey, $serviceValue)
                }
            }
        }
    }
    Write-Host 'Abra http://127.0.0.1:8000/. Use Ctrl+C para encerrar.'
    & $proapsPython -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
} finally {
    Pop-Location
}
