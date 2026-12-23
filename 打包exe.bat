@echo off
chcp 65001 >nul
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo 请先创建虚拟环境并安装依赖：uv venv --python 3.12 .venv
  pause
  exit /b 1
)
.venv\Scripts\python.exe make_icon.py
.venv\Scripts\python.exe backup_data.py
.venv\Scripts\python.exe -m PyInstaller --noconfirm --clean --windowed --onedir ^
  --name "Task Slider" --icon "icons\app.ico" ^
  --exclude-module tkinter ^
  --exclude-module PySide6.QtWebEngineCore ^
  --exclude-module PySide6.QtWebEngineWidgets ^
  --exclude-module PySide6.QtQml ^
  --exclude-module PySide6.QtQuick ^
  --exclude-module PySide6.QtMultimedia ^
  --exclude-module PySide6.QtCharts ^
  --exclude-module PySide6.QtPdf ^
  app.py
echo.
if exist "dist\Task Slider\Task Slider.exe" (
  echo 打包完成：dist\Task Slider\Task Slider.exe
) else (
  echo 打包失败，请查看上方日志。
)
pause
