#!/usr/bin/env bash
# Сборка ROAAS под macOS -> dist/ROAAS.app
set -e
cd "$(dirname "$0")"

python3 -m pip install --upgrade pyinstaller -r requirements.txt
rm -rf build dist
python3 -m PyInstaller roaas.spec --noconfirm

echo
echo "Готово: dist/ROAAS.app"
echo "Если macOS пишет «повреждено» — снять карантин:"
echo '  xattr -rd com.apple.quarantine "dist/ROAAS.app"'
echo "Или: ПКМ на .app -> Открыть -> Открыть"
