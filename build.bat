@echo off
rem Builds the Windows installer and a portable exe into the release\ folder.
rem Needs Python 3.11+ and Inno Setup 6 (winget install JRSoftware.InnoSetup).
setlocal
cd /d "%~dp0"

for /f %%v in ('python -c "import version; print(version.__version__)"') do set VER=%%v
if "%VER%"=="" (echo Could not read version.py & exit /b 1)
echo Building Blockfall %VER%

python -m pip install -q -r requirements.txt pyinstaller || exit /b 1
python tools\make_icon.py || exit /b 1

rem Installed version: a folder build (starts faster than one-file).
python -m PyInstaller --noconfirm --clean --windowed --name Blockfall --icon "%CD%\assets\blockfall.ico" ^
    --specpath build --distpath dist --workpath build\work --add-data "%CD%\CHANGELOG.md;." --add-data "%CD%\assets\fonts;assets\fonts" main.py || exit /b 1

rem Portable version: a single exe you can copy anywhere (no auto-update).
python -m PyInstaller --noconfirm --onefile --windowed --name Blockfall-%VER%-portable --icon "%CD%\assets\blockfall.ico" ^
    --specpath build --distpath release --workpath build\work-portable --add-data "%CD%\CHANGELOG.md;." --add-data "%CD%\assets\fonts;assets\fonts" main.py || exit /b 1

set "ISCC="
for %%p in ("%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" "%ProgramFiles%\Inno Setup 6\ISCC.exe" "%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe") do (
    if exist %%p set "ISCC=%%~p"
)
if not defined ISCC (echo Inno Setup 6 not found. Install it: winget install JRSoftware.InnoSetup & exit /b 1)

"%ISCC%" /Q /DAppVersion=%VER% installer\blockfall.iss || exit /b 1

echo.
echo Done:
dir /b release\*.exe
endlocal
