param(
    [switch]$Force
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$Root = Resolve-Path (Join-Path $PSScriptRoot "..")
$EnvPath = Join-Path $Root ".env"

if ((Test-Path $EnvPath) -and -not $Force) {
    Write-Host ".env уже существует. Файл не изменен."
    Write-Host "Если нужно пересоздать файл, запусти: .\scripts\setup-env.ps1 -Force"
    exit 0
}

$Content = @"
# Локальное окружение приложения.
APP_ENV=local

# Уровень логирования приложения.
LOG_LEVEL=INFO

# PostgreSQL внутри Docker Compose network.
DATABASE_URL=postgresql+psycopg://news_scor:news_scor_local_password@postgres:5432/news_scor

# Redis внутри Docker Compose network.
REDIS_URL=redis://redis:6379/0

# Вставь сюда реальный ключ OpenRouter.
# Этот файл локальный и не должен попадать в Git.
OPENROUTER_API_KEY=replace_with_openrouter_api_key

# OpenRouter OpenAI-compatible API.
OPENROUTER_BASE_URL=https://openrouter.ai/api/v1

# Модель для LLM-ранжирования новостей.
OPENROUTER_MODEL=openai/gpt-4o-mini
"@

Set-Content -Path $EnvPath -Value $Content -Encoding UTF8

Write-Host ".env создан."
Write-Host "Замени OPENROUTER_API_KEY на реальный ключ OpenRouter перед smoke-прогоном."
