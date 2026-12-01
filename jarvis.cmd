@echo off
rem Arranca JARVIS (Windows). "jarvis.cmd" = tus carpetas (si ya esta instalado) - "jarvis.cmd demo" = datos inventados.
cd /d "%~dp0"
set PY=python
where py >nul 2>nul && set PY=py
if /i "%1"=="demo" (set JARVIS_DEMO=1) else if exist mi\config.json (set JARVIS_DEMO=0) else (set JARVIS_DEMO=1)
if not exist data\demo\meta.json %PY% data\generar_demo.py
for /f %%p in ('%PY% -c "import json;print(json.load(open('mi/config.json')).get('puerto',8791))" 2^>nul') do set PORT=%%p
if "%PORT%"=="" set PORT=8791
start "" "http://localhost:%PORT%"
set PYTHONUTF8=1
%PY% agent\main.py
