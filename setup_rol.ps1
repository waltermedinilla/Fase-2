<#
.SYNOPSIS
  Setup agente - Vientos Sin Fronteras
.NOTES
  Si la ventana se cierra sola: usar INSTALAR.bat en vez de este archivo.
#>
param()

$SCRIPT_DIR = Split-Path -Parent $MyInvocation.MyCommand.Definition
$LOG = Join-Path $SCRIPT_DIR "setup_log.txt"

function Log($msg, $color = "White") {
    Write-Host $msg -ForegroundColor $color
    Add-Content -Path $LOG -Value $msg -Encoding UTF8
}
function Separador { Log "-------------------------------------------" "DarkGray" }
function Pausa {
    Write-Host ""
    Write-Host "Presiona Enter para cerrar..." -ForegroundColor Cyan
    Read-Host | Out-Null
}
function Fallar($motivo) {
    Log ""
    Log "=== ERROR FATAL ===" "Red"
    Log "  $motivo" "Red"
    Log ""
    Log "  Revisar el archivo: $LOG" "Yellow"
    Pausa
    exit 1
}

# Log inicial
"" | Set-Content -Path $LOG -Encoding UTF8
$ts = Get-Date -Format "yyyy-MM-dd HH:mm:ss"
Add-Content -Path $LOG -Value "=== Setup iniciado: $ts ===" -Encoding UTF8
Add-Content -Path $LOG -Value "Carpeta: $SCRIPT_DIR" -Encoding UTF8

# Detectar rol
$configPath = Join-Path $SCRIPT_DIR "config_rol.json"
$ROL = "Desconocido"
$SERVER_HOST = "IP_CENTRAL"
if (Test-Path $configPath) {
    try {
        $cfg = Get-Content $configPath -Raw | ConvertFrom-Json
        $ROL = $cfg.rol
        $SERVER_HOST = $cfg.server_host
    } catch {}
}

Clear-Host
Log "==========================================" "Cyan"
Log "  Vientos Sin Fronteras - Setup Agente" "Cyan"
Log "==========================================" "Cyan"
Log "  Rol:      $ROL" "Green"
Log "  Servidor: $SERVER_HOST" "DarkGray"
Log "  Log:      $LOG" "DarkGray"
Separador

# --- PASO 1: Permisos ---
Log ""
Log "[1/5] Verificando permisos..." "Yellow"

$isAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
if ($isAdmin) {
    Log "  OK: ejecutando como Administrador" "Green"
} else {
    Log "  AVISO: no eres Administrador." "Yellow"
    Log "  Si falla la instalacion: click derecho en INSTALAR.bat" "Yellow"
    Log "  y elegir 'Ejecutar como administrador'" "Yellow"
}

$policy = Get-ExecutionPolicy -Scope CurrentUser
Log "  Execution policy: $policy" "DarkGray"
if ($policy -eq "Restricted" -or $policy -eq "Undefined") {
    try {
        Set-ExecutionPolicy RemoteSigned -Scope CurrentUser -Force
        Log "  OK: execution policy cambiada a RemoteSigned" "Green"
    } catch {
        Log "  No se pudo cambiar la policy. Intentando continuar..." "Yellow"
    }
}

# --- PASO 2: Python ---
Log ""
Log "[2/5] Verificando Python..." "Yellow"

$python = $null
foreach ($cmd in @("python", "python3", "py")) {
    if (Get-Command $cmd -ErrorAction SilentlyContinue) {
        $python = $cmd
        break
    }
}

if (-not $python) {
    Log "  ERROR: Python no encontrado en el PATH." "Red"
    Log ""
    Log "  SOLUCION:" "Yellow"
    Log "    1. Ir a https://www.python.org/downloads/" "White"
    Log "    2. Descargar Python 3.10 o superior" "White"
    Log "    3. En el instalador: MARCAR 'Add Python to PATH'" "White"
    Log "    4. Reiniciar la computadora" "White"
    Log "    5. Volver a ejecutar INSTALAR.bat" "White"
    Fallar "Python no instalado o no esta en PATH"
}

$pyVer = & $python --version 2>&1
$pyPath = (Get-Command $python).Source
Log "  OK: $pyVer" "Green"
Log "  Ruta: $pyPath" "DarkGray"
Add-Content -Path $LOG -Value "Python: $pyVer | $pyPath" -Encoding UTF8

# --- PASO 3: Actualizar pip ---
Log ""
Log "[3/5] Actualizando pip..." "Yellow"
$pipUp = & $python -m pip install --upgrade pip 2>&1
Add-Content -Path $LOG -Value ($pipUp | Out-String) -Encoding UTF8
if ($LASTEXITCODE -eq 0) {
    Log "  OK: pip actualizado" "Green"
} else {
    Log "  AVISO: no se pudo actualizar pip (puede no ser critico)" "Yellow"
}

# --- PASO 4: Instalar dependencias ---
Log ""
Log "[4/5] Instalando dependencias..." "Yellow"

$reqPath = Join-Path $SCRIPT_DIR "requirements.txt"
if (-not (Test-Path $reqPath)) {
    Fallar "No se encuentra requirements.txt. Volver a descargar el ZIP."
}

Log "  Instalando (puede tardar varios minutos la primera vez)..." "DarkGray"

$pipOut = & $python -m pip install -r "$reqPath" 2>&1
$pipText = $pipOut | Out-String
Add-Content -Path $LOG -Value $pipText -Encoding UTF8

if ($LASTEXITCODE -ne 0) {
    Log ""
    Log "  SALIDA DE PIP (buscar la linea con ERROR):" "Red"
    $pipOut | ForEach-Object {
        $c = if ($_ -match "ERROR|error") { "Red" } elseif ($_ -match "WARNING") { "Yellow" } else { "DarkGray" }
        Log "    $_" $c
    }
    Log ""
    $pipStr = $pipText.ToLower()
    if     ($pipStr -match "ssl|certificate")            { Log "  CAUSA: problema de certificados SSL." "Yellow" }
    elseif ($pipStr -match "timeout|network|connection") { Log "  CAUSA: sin conexion a internet." "Yellow" }
    elseif ($pipStr -match "access.*denied|permission")  { Log "  CAUSA: permisos insuficientes. Usar Ejecutar como administrador." "Yellow" }
    elseif ($pipStr -match "no module named pip")        { Log "  CAUSA: pip no instalado. Ejecutar: $python -m ensurepip" "Yellow" }

    Fallar "Fallo la instalacion de dependencias (ver detalle arriba y en $LOG)"
} else {
    $instalados = $pipOut | Where-Object { $_ -match "^Successfully installed" }
    $yaEstaban  = ($pipOut | Where-Object { $_ -match "already satisfied" } | Measure-Object).Count
    if ($instalados) { Log "  $instalados" "Green" }
    if ($yaEstaban -gt 0) { Log "  ($yaEstaban paquetes ya estaban instalados)" "DarkGray" }
    Log "  OK: todas las dependencias instaladas" "Green"
}

# --- PASO 5: Verificaciones finales ---
Log ""
Log "[5/5] Verificando archivos..." "Yellow"

$archivos = @("agente.py", "agente_gui.py", "region_config.py", "acciones.py", "matcher.py", "trigger_engine.py")
$faltantes = $archivos | Where-Object { -not (Test-Path (Join-Path $SCRIPT_DIR $_)) }
if ($faltantes.Count -gt 0) {
    Log "  ERROR: archivos faltantes:" "Red"
    $faltantes | ForEach-Object { Log "    - $_" "Red" }
    Fallar "Archivos incompletos. Volver a descargar el ZIP."
} else {
    Log "  OK: todos los archivos presentes" "Green"
}

$tessPaths = @(
    "C:\Program Files\Tesseract-OCR\tesseract.exe",
    "C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
    "$env:LOCALAPPDATA\Programs\Tesseract-OCR\tesseract.exe"
)
$tessFound = $false
foreach ($p in $tessPaths) { if (Test-Path $p) { $tessFound = $true; break } }
if (-not $tessFound -and (Get-Command tesseract -ErrorAction SilentlyContinue)) { $tessFound = $true }

if ($tessFound) {
    Log "  OK: Tesseract OCR detectado" "Green"
} else {
    Log "  AVISO: Tesseract OCR no encontrado." "Yellow"
    Log "  Descargar: https://github.com/UB-Mannheim/tesseract/wiki" "White"
    Log "  (marcar idioma Spanish en la instalacion)" "White"
}

# --- RESUMEN FINAL ---
Log ""
Log "==========================================" "Green"
Log "  INSTALACION COMPLETADA" "Green"
Log "==========================================" "Green"
Log ""

switch -Wildcard ($ROL) {
    "*Panel*" {
        Log "  ROL: Operario Panel de Control" "Cyan"
        Log "  CONFIGURAR (primera vez):" "Yellow"
        Log "    $python agente.py --gui --rol ""Operario Panel"" --server $SERVER_HOST" "White"
        Log "  INICIAR:" "Yellow"
        Log "    $python agente.py --start --rol ""Operario Panel"" --server $SERVER_HOST" "White"
    }
    "*Aerogenerador*" {
        Log "  ROL: Operario Aerogenerador" "Cyan"
        Log "  CONFIGURAR (primera vez):" "Yellow"
        Log "    $python agente.py --gui --rol ""Operario Aerogenerador"" --server $SERVER_HOST" "White"
        Log "  INICIAR:" "Yellow"
        Log "    $python agente.py --start --rol ""Operario Aerogenerador"" --server $SERVER_HOST" "White"
    }
    "*cnico*" {
        Log "  ROL: Tecnico Especialista" "Cyan"
        Log "  CONFIGURAR (primera vez):" "Yellow"
        Log "    $python agente.py --gui --rol ""Tecnico"" --server $SERVER_HOST" "White"
        Log "  INICIAR:" "Yellow"
        Log "    $python agente.py --start --rol ""Tecnico"" --server $SERVER_HOST" "White"
    }
    "*Programador*" {
        Log "  ROL: Programador" "Cyan"
        Log "  CONFIGURAR (primera vez):" "Yellow"
        Log "    $python agente.py --gui --rol ""Programador"" --server $SERVER_HOST" "White"
        Log "  INICIAR:" "Yellow"
        Log "    $python agente.py --start --rol ""Programador"" --server $SERVER_HOST" "White"
    }
    "*Distribuidor*" {
        Log "  ROL: Distribuidor de Energia" "Cyan"
        Log "  CONFIGURAR (primera vez):" "Yellow"
        Log "    $python agente.py --gui --rol ""Distribuidor"" --server $SERVER_HOST" "White"
        Log "  INICIAR:" "Yellow"
        Log "    $python agente.py --start --rol ""Distribuidor"" --server $SERVER_HOST" "White"
    }
    default {
        Log "  INICIAR:" "Yellow"
        Log "    $python agente.py --start --rol ""$ROL"" --server $SERVER_HOST" "White"
    }
}

Log ""
Log "  Log guardado en: $LOG" "DarkGray"
Log ""
Pausa