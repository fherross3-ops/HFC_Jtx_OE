@echo off
title Pipeline HFC OE - Automatizacion Segura
color 0A
echo ============================================================
echo  INICIANDO PROCESO AUTOMATICO HFC OE
echo ============================================================
echo.

echo [PASO 1/3] Ejecutando extraccion y conversion de datos...
python pipeline_unificado_hfc.py

if errorlevel 1 (
    echo.
    echo ERROR: El script de Python fallo. No se hara el push a Git.
    pause
    exit /b 1
)

echo.
echo [PASO 2/3] Preparando SOLO la carpeta 'data' para Git...
git add data/

echo.
echo [PASO 3/3] Sincronizando y subiendo a GitHub...

git diff --cached --quiet
if errorlevel 1 (
    echo Cambios detectados. Preparando commit...
    git commit -m "Actualizacion automatica HFC OE"
    
    echo.
    echo Sincronizando con GitHub...
    git clean -fd data/raw/ 2>nul
    git pull --rebase origin main
    git push origin main
    
    if errorlevel 1 (
        echo.
        echo ERROR: Fallo el push. Revisa tu conexion o token.
    ) else (
        echo.
        echo ============================================================
        echo  EXITO TOTAL! Datos en GitHub y Netlify actualizandose.
        echo ============================================================
    )
) else (
    echo.
    echo No hay cambios nuevos en los CSVs. No se requiere subir nada.
    echo ============================================================
)

echo.
echo Presiona cualquier tecla para salir.
pause >nul