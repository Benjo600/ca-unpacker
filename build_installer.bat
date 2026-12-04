@echo off
setlocal
cd /d "%~dp0"

set "PY=C:\Users\Admin\AppData\Local\Programs\Python\Python313\python.exe"
if exist "%~dp0.venv\Scripts\python.exe" set "PY=%~dp0.venv\Scripts\python.exe"

echo Using %PY%

for /f "delims=" %%v in ('call "%PY%" -c "from apps.version import APP_VERSION; print(APP_VERSION)"') do set "APP_VERSION=%%v"
if not defined APP_VERSION (
  echo Could not read APP_VERSION from apps.version. Refusing to build an unversioned installer.
  goto fail
)
echo App version %APP_VERSION%

"%PY%" -m pip install -q -r requirements.txt pyinstaller
if errorlevel 1 goto fail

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

set "ISCC="
if exist "%LocalAppData%\Programs\Inno Setup 6\ISCC.exe" set "ISCC=%LocalAppData%\Programs\Inno Setup 6\ISCC.exe"
if exist "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if exist "%ProgramFiles%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles%\Inno Setup 6\ISCC.exe"

if not defined ISCC (
  echo Inno Setup 6 not found. Install it from https://jrsoftware.org/isinfo.php
  goto fail
)

echo Building one-file installer...
"%ISCC%" /DAppVersion=%APP_VERSION% "installer\ca-unpacker.iss"
if errorlevel 1 goto fail

if exist "dist\CAUnpacker-Windows.zip" del /q "dist\CAUnpacker-Windows.zip"
"%PY%" -c "from zipfile import ZipFile, ZIP_DEFLATED; z=ZipFile('dist/CAUnpacker-Windows.zip','w',ZIP_DEFLATED); z.write('dist/CAUnpacker-Setup.exe', 'CAUnpacker-Setup.exe'); z.close()"
if errorlevel 1 goto fail

echo.
echo Unsigned candidate for local testing: dist\CAUnpacker-Setup.exe
echo This script did not publish or copy files to the public site.
echo Do not distribute a candidate before publisher signature verification and release approval.
exit /b 0

:fail
echo Build failed.
exit /b 1
