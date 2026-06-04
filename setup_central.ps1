<#
.SYNOPSIS
  Script de instalacion para la PC Central
#>

$ErrorActionPreference = "Stop"
$SCRIPT_DIR = Split-Path -Parent $MyInvocation.MyCommand.Definition

Write-Host "========================================" -ForegroundColor Cyan
Write-Host "  Vientos Sin Fronteras - SETUP CENTRAL" -ForegroundColor Cyan
Write-Host "========================================" -ForegroundColor Cyan
Write-Host ""

# 1. Verificar Python
Write-Host "[1/4] Verificando Python..." -ForegroundColor Yellow
try {
    $pyVersion = python --version 2>&1
    Write-Host "  OK: $pyVersion" -ForegroundColor Green
} catch {
    Write-Host "  ERROR: Python no encontrado." -ForegroundColor Red
    Write-Host "  Descargar desde: https://www.python.org/downloads/" -ForegroundColor White
    exit 1
}

# 2. Instalar dependencias
Write-Host "[2/4] Instalando dependencias Python..." -ForegroundColor Yellow
$reqPath = Join-Path $SCRIPT_DIR "requirements.txt"
if (Test-Path $reqPath) {
    try {
        python -m pip install -r "$reqPath"
        Write-Host "  OK: Dependencias instaladas" -ForegroundColor Green
    } catch {
        Write-Host "  ERROR: No se pudieron instalar las dependencias" -ForegroundColor Red
        exit 1
    }
} else {
    Write-Host "  AVISO: requirements.txt no encontrado" -ForegroundColor Yellow
}

# 3. Verificar Tesseract
Write-Host "[3/4] Verificando Tesseract OCR..." -ForegroundColor Yellow
try {
    $tPath = (Get-Command tesseract -ErrorAction SilentlyContinue).Source
    if (-not $tPath) {
        $tPaths = @(
            "C:\Program Files\Tesseract-OCR\tesseract.exe",
            "C:\Program Files (x86)\Tesseract-OCR\tesseract.exe"
        )
        foreach ($p in $tPaths) { if (Test-Path $p) { $tPath = $p; break } }
    }
    if ($tPath) {
        Write-Host "  OK: Tesseract OCR detectado" -ForegroundColor Green
    } else {
        Write-Host "  AVISO: Tesseract OCR no detectado" -ForegroundColor Yellow
        Write-Host "  Descargar: https://github.com/UB-Mannheim/tesseract/wiki" -ForegroundColor White
    }
} catch {
    Write-Host "  AVISO: No se pudo verificar Tesseract" -ForegroundColor Yellow
}

# 4. Generar ZIPs
Write-Host "[4/4] Generando paquetes de instalacion para roles..." -ForegroundColor Yellow
try {
    python "$SCRIPT_DIR\servidor_web.py" --generate-zips
    Write-Host "  OK: ZIPs generados en carpeta distrib/" -ForegroundColor Green
} catch {
    Write-Host "  ERROR: No se pudieron generar los ZIPs" -ForegroundColor Red
}

Write-Host ""
Write-Host "========================================" -ForegroundColor Cyan
Write-Host "  SETUP COMPLETADO" -ForegroundColor Green
Write-Host "========================================" -ForegroundColor Cyan
Write-Host ""
Write-Host "Para INICIAR la Central:" -ForegroundColor White
Write-Host "  .\iniciar_central.bat" -ForegroundColor Yellow
Write-Host ""
Write-Host "Los roles se conectaran a:" -ForegroundColor White
Write-Host "  http://IP_DE_ESTA_PC:8080" -ForegroundColor Yellow
Write-Host ""

Read-Host "Presiona Enter para salir"
