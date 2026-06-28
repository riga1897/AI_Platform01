#Requires -Version 5.1
param(
    # Только Django+Celery (без npm install / npm run dev — если Node не установлен)
    [switch]$SkipFrontend,
    # Включает Django autoreloader для активной backend-разработки; Celery остается отдельным стабильным процессом.
    [switch]$DevWatch
)
# Эквивалент scripts/dev.sh для Windows PowerShell / PowerShell 7.
# Запуск: .\scripts\dev.ps1
# Без Node: .\scripts\dev.ps1 -SkipFrontend
# Backend watch mode: .\scripts\dev.ps1 -SkipFrontend -DevWatch

$ErrorActionPreference = 'Stop'

$RepoRoot = Split-Path -Parent $PSScriptRoot
Set-Location $RepoRoot

function Stop-ProcessTree {
    param([int]$ProcessId)
    if ($ProcessId -gt 0) {
        & taskkill.exe /PID $ProcessId /T /F 2>$null | Out-Null
    }
}

function Invoke-PoetryRun {
    param([string[]]$PoetryArgs)
    & poetry run @PoetryArgs
    if ($LASTEXITCODE -ne 0) {
        exit $LASTEXITCODE
    }
}

function Get-NpmExecutable {
    $fromPath = Get-Command npm -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($fromPath) {
        return $fromPath.Source
    }
    $candidates = @(
        (Join-Path $env:ProgramFiles 'nodejs\npm.cmd')
    )
    $pf86 = ${env:ProgramFiles(x86)}
    if ($pf86) {
        $candidates += (Join-Path $pf86 'nodejs\npm.cmd')
    }
    foreach ($p in $candidates) {
        if ($p -and (Test-Path -LiteralPath $p)) {
            return $p
        }
    }
    Write-Host @'
npm не найден: не в PATH и нет стандартного npm.cmd под Program Files.
Установите Node.js LTS (https://nodejs.org/), перезапустите терминал Cursor/VS Code
или выполните в этом окне: refreshenv (Chocolatey) / откройте новый PowerShell после установки.
'@ -ForegroundColor Red
    exit 1
}

Write-Host '=== Подготовка backend (миграции, суперпользователь, демо-данные, статика) ==='
# ВАЖНО: migrate должен выполниться ДО запуска Celery-воркера.
Invoke-PoetryRun @('python', 'manage.py', 'migrate', '--noinput')
Invoke-PoetryRun @('python', 'manage.py', 'create_superuser')
Invoke-PoetryRun @('python', 'manage.py', 'load_demo_data')
Write-Host '=== Сброс demo-согласий 152-ФЗ для MVP-сценария ==='
Invoke-PoetryRun @('python', 'manage.py', 'shell', '-c', @'
from electronics_network.config import app_settings
from network.management.commands.load_demo_data import DEMO_USERNAMES
from network.models import UserProfile

usernames = set(DEMO_USERNAMES)
usernames.add(app_settings.django_superuser_username or "admin")
UserProfile.objects.filter(user__username__in=usernames).update(consent_date=None)
'@)
Invoke-PoetryRun @('python', 'manage.py', 'collectstatic', '--noinput', '--clear')

Write-Host '=== Инициализация таблиц Kombu SQLAlchemy (если нужно) ==='
Invoke-PoetryRun @('python', 'manage.py', 'ensure_broker_tables')

$npmExe = $null
if (-not $SkipFrontend) {
    Write-Host '=== Установка зависимостей frontend (если нужно) ==='
    $npmExe = Get-NpmExecutable
    $frontend = Join-Path $RepoRoot 'frontend'
    $nodeModules = Join-Path $frontend 'node_modules'
    if (-not (Test-Path $nodeModules)) {
        Push-Location $frontend
        try {
            & $npmExe install
            if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
        }
        finally {
            Pop-Location
        }
    }
}
else {
    Write-Host '=== Frontend пропущен (-SkipFrontend): npm/vite не нужны ===' -ForegroundColor Yellow
}

$poetryExe = (Get-Command poetry -ErrorAction Stop).Source

$djangoArgs = @('run', 'python', 'manage.py', 'runserver', '0.0.0.0:8000')
if ($DevWatch) {
    Write-Host '=== Запуск Django (фон, порт 8000, DevWatch/autoreload) ==='
}
else {
    Write-Host '=== Запуск Django (фон, порт 8000, без autoreload) ==='
    # --noreload: без StatReloader Django работает одним процессом, без orphan-детей.
    $djangoArgs += '--noreload'
}
$djangoProc = Start-Process -FilePath $poetryExe `
    -ArgumentList $djangoArgs `
    -WorkingDirectory $RepoRoot -PassThru -NoNewWindow

Write-Host '=== Запуск Celery-воркера (фон) ==='
# Порядок запуска: migrate → ensure_broker_tables → Django → Celery-воркер.
# На Windows используем solo-pool: multiprocessing pool Celery/billiard при остановке
# часто падает с WinError 5/6 из-за закрытых дескрипторов.
$celeryProc = Start-Process -FilePath $poetryExe `
    -ArgumentList @('run', 'python', '-m', 'celery', '-A', 'electronics_network', 'worker', '--loglevel=info', '--pool=solo') `
    -WorkingDirectory $RepoRoot -PassThru -NoNewWindow

function Stop-BackgroundServices {
    Write-Host '=== Остановка процессов ==='
    if ($djangoProc) { Stop-ProcessTree -ProcessId $djangoProc.Id }
    if ($celeryProc) { Stop-ProcessTree -ProcessId $celeryProc.Id }
}

try {
    if (-not $SkipFrontend) {
        Set-Location (Join-Path $RepoRoot 'frontend')
        & $npmExe run dev
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    }
    else {
        if ($DevWatch) {
            Write-Host 'Django :8000 запущен в DevWatch, Celery работает отдельно. Остановка: Ctrl+C.' -ForegroundColor Yellow
        }
        else {
            Write-Host 'Django :8000 и Celery работают. Остановка: Ctrl+C.' -ForegroundColor Yellow
        }
        while ($true) {
            if ($djangoProc.HasExited) {
                Write-Warning 'Процесс Django завершился неожиданно.'
                exit $(if ($null -ne $djangoProc.ExitCode) { $djangoProc.ExitCode } else { 1 })
            }
            Start-Sleep -Seconds 2
        }
    }
}
finally {
    Stop-BackgroundServices
}
