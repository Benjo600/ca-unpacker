@echo off
setlocal EnableExtensions DisableDelayedExpansion
cd /d "%~dp0" || goto fail

rem Match the Python version used by the Windows installer workflow.
rem Keep packaging dependencies in this checkout's virtual environment.
set "PY=%~dp0.venv\Scripts\python.exe"
if exist "%PY%" goto check_python
if exist "%~dp0.venv" (
  echo The existing .venv is incomplete. Rename it and rerun this script.
  goto fail
)

set "BOOTSTRAP="
set "BOOTSTRAP_ARGS="
py -3.13 -c "import sys; sys.exit(sys.version_info[:2] != (3, 13))" >nul 2>&1
if not errorlevel 1 (
  set "BOOTSTRAP=py"
  set "BOOTSTRAP_ARGS=-3.13"
)
if not defined BOOTSTRAP (
  python -c "import sys; sys.exit(sys.version_info[:2] != (3, 13))" >nul 2>&1
  if not errorlevel 1 set "BOOTSTRAP=python"
)
if not defined BOOTSTRAP (
  echo Python 3.13 was not found. Install Python 3.13 from python.org with the py launcher or add it to PATH, then rerun.
  goto fail
)

echo Creating the local .venv with Python 3.13...
"%BOOTSTRAP%" %BOOTSTRAP_ARGS% -m venv "%~dp0.venv"
if errorlevel 1 (
  echo Could not create .venv. Check the error above; rename any incomplete .venv before retrying.
  goto fail
)

:check_python
"%PY%" -c "import sys; sys.exit(sys.version_info[:2] != (3, 13))" >nul 2>&1
if errorlevel 1 (
  echo The local .venv cannot run Python 3.13. Rename it, install Python 3.13 if needed, and rerun.
  goto fail
)
"%PY%" -m pip --version >nul 2>&1
if errorlevel 1 (
  echo The local .venv has no working pip. Rename it and rerun to create a fresh environment.
  goto fail
)

echo Using "%PY%"

set "APP_VERSION="
for /f "delims=" %%v in ('call "%PY%" -c "from apps.version import APP_VERSION; print(APP_VERSION)"') do set "APP_VERSION=%%v"
if not defined APP_VERSION (
  echo Could not read APP_VERSION from apps.version. Refusing to build an unversioned installer.
  goto fail
)
echo App version %APP_VERSION%

"%PY%" -m pip install -q -r requirements-build.txt
if errorlevel 1 goto fail

rem Deterministic build inputs: fixed hash seed and the source commit time.
set "PYTHONHASHSEED=0"
set "SOURCE_DATE_EPOCH="
for /f "delims=" %%e in ('git -C "%~dp0." log -1 --format^=%%ct 2^>nul') do set "SOURCE_DATE_EPOCH=%%e"
if not defined SOURCE_DATE_EPOCH set "SOURCE_DATE_EPOCH=1767225600"

echo Building CAUnpacker.exe ...
"%PY%" -m PyInstaller --noconfirm --clean CAUnpacker.spec
if errorlevel 1 goto fail

echo Building CAUnpackerUpdater.exe ...
"%PY%" -m PyInstaller --noconfirm --clean CAUnpackerUpdater.spec
if errorlevel 1 goto fail
if not exist "dist\CAUnpackerUpdater.exe" (
  echo Updater helper was not built.
  goto fail
)
copy /y "dist\CAUnpackerUpdater.exe" "dist\CAUnpacker\CAUnpackerUpdater.exe" >nul
if errorlevel 1 goto fail

echo Writing the application integrity manifest ...
"%PY%" scripts\build_manifest.py --root dist\CAUnpacker --version %APP_VERSION%
if errorlevel 1 goto fail

set "ISCC="
if exist "%LocalAppData%\Programs\Inno Setup 6\ISCC.exe" set "ISCC=%LocalAppData%\Programs\Inno Setup 6\ISCC.exe"
if exist "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if exist "%ProgramFiles%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles%\Inno Setup 6\ISCC.exe"

if not defined ISCC (
  echo Inno Setup 6 not found. Install it from https://jrsoftware.org/isinfo.php
  goto fail
)

echo Building one-file installer...
if exist "dist\CAUnpacker-Build-Receipt.json" del /q "dist\CAUnpacker-Build-Receipt.json"
if exist "dist\CAUnpacker-Build-Receipt.json" goto fail
"%ISCC%" /DAppVersion=%APP_VERSION% "installer\ca-unpacker.iss"
if errorlevel 1 goto fail

"%PY%" installer\build_receipt.py --version "%APP_VERSION%" --compiler "%ISCC%" --candidate "dist\CAUnpacker-Setup.exe" --output "dist\CAUnpacker-Build-Receipt.json"
if errorlevel 1 goto fail

if exist "dist\CAUnpacker-Windows.zip" del /q "dist\CAUnpacker-Windows.zip"
"%PY%" -c "from zipfile import ZipFile, ZIP_DEFLATED; z=ZipFile('dist/CAUnpacker-Windows.zip','w',ZIP_DEFLATED); z.write('dist/CAUnpacker-Setup.exe', 'CAUnpacker-Setup.exe'); z.close()"
if errorlevel 1 goto fail

echo.
echo Unsigned candidate for local testing: dist\CAUnpacker-Setup.exe
echo Build input receipt: dist\CAUnpacker-Build-Receipt.json
echo This script did not publish or copy files to the public site.
echo Do not distribute a candidate before publisher signature verification and release approval.
exit /b 0

:fail
echo Build failed.
exit /b 1
