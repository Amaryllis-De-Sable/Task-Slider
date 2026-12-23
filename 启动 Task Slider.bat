@echo off
chcp 65001 >nul
cd /d "%~dp0"
if not exist ".venv\Scripts\pythonw.exe" (
  echo [Task Slider] 未找到 .venv，请先创建虚拟环境并安装依赖：
  echo   uv venv --python 3.12 .venv
  echo   uv pip install -r requirements.txt
  pause
  exit /b 1
)
start "" ".venv\Scripts\pythonw.exe" app.py
