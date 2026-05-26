@echo off
setlocal

pushd "%~dp0.."

set "APP_INTERNAL_EXE_NAME=docker_start_tool"
set "APP_ICON_FULL_PATH=%CD%\assets\docker_start.ico"

python -m pip install -r scripts\requirements-dev.txt
if errorlevel 1 exit /b 1

python -m PyInstaller --noconfirm --clean --onefile --windowed --name "%APP_INTERNAL_EXE_NAME%" --icon "%APP_ICON_FULL_PATH%" --add-data "%APP_ICON_FULL_PATH%;assets" --specpath build --workpath build --distpath dist src\app.py
if errorlevel 1 exit /b 1

powershell -NoProfile -Command "$exeName = [string]::Concat('Docker', [char]0x542F, [char]0x52A8, [char]0x5DE5, [char]0x5177); $distSource = Join-Path 'dist' ('%APP_INTERNAL_EXE_NAME%.exe'); $distTarget = Join-Path 'dist' ($exeName + '.exe'); Get-ChildItem -Path . -Filter '*.exe' -ErrorAction SilentlyContinue | Remove-Item -Force -ErrorAction SilentlyContinue; Get-ChildItem -Path 'dist' -Filter '*.exe' -ErrorAction SilentlyContinue | Where-Object { $_.Name -ne ('%APP_INTERNAL_EXE_NAME%.exe') } | Remove-Item -Force -ErrorAction SilentlyContinue; if (Test-Path $distTarget) { Remove-Item $distTarget -Force }; Rename-Item -Path $distSource -NewName ($exeName + '.exe') -Force; Copy-Item -Path $distTarget -Destination ($exeName + '.exe') -Force; Write-Host ''; Write-Host ('Build complete. EXE path: ' + $exeName + '.exe')"
if errorlevel 1 exit /b 1

popd