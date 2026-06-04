@echo off
title CENTRAL - Vientos Sin Fronteras
color 0A
echo ========================================
echo   CENTRAL - Vientos Sin Fronteras
echo   Fase 2 - Copa Robotica Educabot 2026
echo ========================================
echo.

:: Obtener IP local
for /f "tokens=2 delims=:" %%a in ('ipconfig ^| findstr /C:"Direcci"') do set "IP=%%a"
if "%IP%"=="" for /f "tokens=2 delims=:" %%a in ('ipconfig ^| findstr /C:"IPv4"') do set "IP=%%a"
set IP=%IP: =%
if "%IP%"=="" set IP=localhost

echo [INFO] IP del servidor: %IP%
echo [INFO] Iniciando Central (WebSocket + Web Server + Dashboard)...
echo.

:: Generar ZIPs para los roles
echo [INFO] Generando paquetes de instalacion...
python servidor_web.py --generate-zips --central %IP%
if %ERRORLEVEL% NEQ 0 (
    echo [ERROR] No se pudieron generar los ZIPs
)

:: Iniciar Central (incluye servidor web integrado)
python central.py

echo.
pause
