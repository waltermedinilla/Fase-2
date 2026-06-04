<#
.SYNOPSIS
  Regenera todos los ZIPs de roles con los archivos mas recientes del proyecto.
.EXAMPLE
  .\regenerar_zips.ps1                           # IP queda como IP_CENTRAL
  .\regenerar_zips.ps1 -ServerIP 192.168.1.50   # Configura IP del servidor
#>
param([string]$ServerIP = "IP_CENTRAL")

$BASE    = Split-Path -Parent $MyInvocation.MyCommand.Definition
$DISTRIB = Join-Path $BASE "distrib"
$TEMP    = Join-Path $env:TEMP "vsf_zips"

Write-Host "=======================================" -ForegroundColor Cyan
Write-Host "  Regenerando ZIPs de roles" -ForegroundColor Cyan
if ($ServerIP -ne "IP_CENTRAL") {
    Write-Host "  IP del servidor: $ServerIP" -ForegroundColor Green
} else {
    Write-Host "  Uso: .\regenerar_zips.ps1 -ServerIP 192.168.x.x" -ForegroundColor Yellow
}
Write-Host "=======================================" -ForegroundColor Cyan
Write-Host ""

# Archivos Python comunes a todos los roles
$comunes = @(
    "agente.py", "agente_gui.py", "region_config.py",
    "acciones.py", "matcher.py", "trigger_engine.py",
    "requirements.txt", "setup_rol.ps1"
)

# Definicion de roles
$roles = @(
    @{
        nombre    = "Operario Panel"
        archivo   = "Operario_Panel.zip"
        extras    = @()
        configRol = "Operario Panel"
        configKey = "config_panel.json"
        readme    = "ROL: OPERARIO PANEL DE CONTROL`nServidor: $ServerIP`n`nINSTALACION:`n  Click derecho en setup_rol.ps1 -> Ejecutar como Administrador`n`nCONFIGURAR:`n  python agente.py --gui --rol ""Operario Panel"" --server $ServerIP`n`nINICIAR:`n  python agente.py --start --rol ""Operario Panel"" --server $ServerIP`n`nTAREA: Monitorear viento, transformador, alertas y energia.`nComunicar todo al equipo."
    },
    @{
        nombre    = "Operario Aerogenerador"
        archivo   = "Operario_Aerogenerador.zip"
        extras    = @()
        configRol = "Operario Aerogenerador"
        configKey = "config_aerogenerador.json"
        readme    = "ROL: OPERARIO AEROGENERADOR`nServidor: $ServerIP`n`nINSTALACION:`n  Click derecho en setup_rol.ps1 -> Ejecutar como Administrador`n`nINICIAR:`n  python agente.py --start --rol ""Operario Aerogenerador"" --server $ServerIP`n`nTAREA: Entrenar modelo ML (minimo 7 fotos por gesto)`ny orientar la turbina segun el Panel."
    },
    @{
        nombre    = "Tecnico"
        archivo   = "Tecnico.zip"
        extras    = @()
        configRol = "Técnico"
        configKey = "config_tecnico.json"
        readme    = "ROL: TECNICO ESPECIALISTA`nServidor: $ServerIP`n`nINSTALACION:`n  Click derecho en setup_rol.ps1 -> Ejecutar como Administrador`n`nINICIAR:`n  python agente.py --start --rol ""Técnico"" --server $ServerIP`n`nTAREA: Buscar fichas tecnicas en el explorador del juego.`nCarpetas: Subestacion Norte / Proyectos 1999 / Compras Q1 / ElectroCorp`n`nDatos a comunicar al Programador:`n  - Grupo vectorial (ej. Yz11)`n  - Potencia (ej. 100 MVA)`n  - Relacion de transformacion (ej. 220 kV / 33 kV)`n  - Sistema de enfriamiento (ONAN=15s / ONAF=30s)"
    },
    @{
        nombre    = "Programador"
        archivo   = "Programador.zip"
        extras    = @()
        configRol = "Programador"
        configKey = "config_programador.json"
        readme    = "ROL: PROGRAMADOR`nServidor: $ServerIP`n`nINSTALACION:`n  Click derecho en setup_rol.ps1 -> Ejecutar como Administrador`n`nINICIAR:`n  python agente.py --start --rol ""Programador"" --server $ServerIP`n`nBLOQUES CLAVE:`n  Cambiar grupo vectorial [abc] a potencia [#] MVA`n  Ajustar valor de conversion [kV1] / [kV2] kV`n    (Nominal TX-9D: 220/33  | Pico: bajar kV2, ej. 220/25)`n  Gesto 1 -> Mover derecha | Gesto 2 -> Mover izquierda`n  Activar la subestacion"
    },
    @{
        nombre    = "Distribuidor"
        archivo   = "Distribuidor.zip"
        extras    = @()
        configRol = "Distribuidor"
        configKey = "config_distribuidor.json"
        readme    = "ROL: DISTRIBUIDOR DE ENERGIA`nServidor: $ServerIP`n`nINSTALACION:`n  Click derecho en setup_rol.ps1 -> Ejecutar como Administrador`n`nINICIAR:`n  python agente.py --start --rol ""Distribuidor"" --server $ServerIP`n`nZONAS:`n  Centro 15 u/s | Este 25 (x1.6) | Oeste 25 (x1.6) | Lago 40 (x2.2)`n`nGeneradores de emergencia: solo 3 por partida.`nReservar al menos 1 para los ultimos 2 minutos.`nMeta: 4 zonas iluminadas al finalizar = +15 pts."
    }
)

# ── Procesar cada rol ─────────────────────────────────────────────────────────
foreach ($rol in $roles) {
    Write-Host "Generando $($rol.archivo)..." -ForegroundColor Yellow

    # Crear carpeta temporal limpia
    $tmpDir = Join-Path $TEMP $rol.nombre
    if (Test-Path $tmpDir) { Remove-Item $tmpDir -Recurse -Force }
    New-Item -ItemType Directory -Path $tmpDir -Force | Out-Null

    # Copiar archivos comunes
    foreach ($f in $comunes) {
        $src = Join-Path $BASE $f
        if (Test-Path $src) {
            Copy-Item $src (Join-Path $tmpDir $f)
        } else {
            Write-Host "  AVISO: no encontrado: $f" -ForegroundColor Yellow
        }
    }

    # Copiar archivos extra del rol
    foreach ($f in $rol.extras) {
        $src = Join-Path $BASE $f
        if (Test-Path $src) {
            Copy-Item $src (Join-Path $tmpDir $f)
        } else {
            Write-Host "  AVISO extra: no encontrado: $f" -ForegroundColor Yellow
        }
    }

    # Crear config_rol.json
    $cfgObj = [ordered]@{
        rol              = $rol.configRol
        monitor_idx      = 0
        server_host      = $ServerIP
        server_port      = 8765
        regiones         = @()
        hotkeys          = @{}
        capture_interval = 0.5
    }
    $cfgJson = $cfgObj | ConvertTo-Json -Depth 5
    $utf8NoBom = New-Object System.Text.UTF8Encoding $false
    [System.IO.File]::WriteAllText((Join-Path $tmpDir "config_rol.json"), $cfgJson, $utf8NoBom)

    # Copiar config de regiones del rol
    $configRegPath = Join-Path $BASE "config\$($rol.configKey)"
    if (Test-Path $configRegPath) {
        Copy-Item $configRegPath (Join-Path $tmpDir "config_regiones.json")
    }

    # Crear README.txt
    $rol.readme | Set-Content (Join-Path $tmpDir "README.txt") -Encoding UTF8

    # Crear INSTALAR.bat — wrapper que nunca cierra la ventana
    $batContent = @"
@echo off
title Vientos sin Fronteras - Setup $($rol.configRol)
echo Iniciando instalacion de $($rol.configRol)...
echo.
powershell -ExecutionPolicy Bypass -NoLogo -File "%~dp0setup_rol.ps1"
echo.
echo ============================================
echo  Proceso terminado. Revisa los mensajes.
echo ============================================
pause
"@
    $batContent | Set-Content (Join-Path $tmpDir "INSTALAR.bat") -Encoding ASCII

    # Comprimir
    $zipPath = Join-Path $DISTRIB $rol.archivo
    if (Test-Path $zipPath) { Remove-Item $zipPath -Force }
    Compress-Archive -Path "$tmpDir\*" -DestinationPath $zipPath -CompressionLevel Optimal

    $size = (Get-Item $zipPath).Length
    Write-Host "  OK: $($rol.archivo) ($([math]::Round($size/1KB, 1)) KB)" -ForegroundColor Green

    # Limpiar temp
    Remove-Item $tmpDir -Recurse -Force
}

# Limpiar carpeta temp raiz si quedó vacía
if (Test-Path $TEMP) { Remove-Item $TEMP -Recurse -Force -ErrorAction SilentlyContinue }

Write-Host ""
Write-Host "=======================================" -ForegroundColor Green
Write-Host "  Todos los ZIPs regenerados" -ForegroundColor Green
Write-Host "=======================================" -ForegroundColor Green
Write-Host ""
Write-Host "Verificacion rapida:" -ForegroundColor White
Get-ChildItem $DISTRIB *.zip | ForEach-Object {
    Write-Host "  $($_.Name)  ($([math]::Round($_.Length/1KB,1)) KB)" -ForegroundColor DarkGray
}
Write-Host ""
