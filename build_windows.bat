@echo off
REM Сборка ROAAS под Windows -> dist\ROAAS\ROAAS.exe
cd /d "%~dp0"

python -m pip install --upgrade pyinstaller -r requirements.txt
if exist build rmdir /s /q build
if exist dist rmdir /s /q dist
python -m PyInstaller roaas.spec --noconfirm

echo.
echo Gotovo: dist\ROAAS\ROAAS.exe
echo Dlya razdachi zaarhiviruyte papku dist\ROAAS
pause
