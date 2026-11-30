@echo off
chcp 65001 >nul
title tlflow - 延时自动流程
cd /d "%~dp0.."

set "PY="
python -V >nul 2>nul && set "PY=python"
if not defined PY (
    echo 没找到 Python，请安装 Python 3.8+ 并勾选 Add to PATH
    pause
    exit /b 1
)

echo ==========================================
echo   tlflow 向导
echo ==========================================
echo.
"%PY%" -m tlflow wizard

echo.
pause
