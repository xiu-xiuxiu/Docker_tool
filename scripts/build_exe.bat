@echo off
setlocal

pushd "%~dp0.."

python -m pip install -r scripts\requirements-dev.txt
if errorlevel 1 exit /b 1

python -m PyInstaller --noconfirm --clean --onefile --windowed --name docker_start_tool --specpath build --workpath build --distpath dist src\app.py
if errorlevel 1 exit /b 1

copy /Y dist\docker_start_tool.exe docker_start_tool.exe >nul
if errorlevel 1 exit /b 1

echo.
echo Build complete. EXE path: docker_start_tool.exe

popd