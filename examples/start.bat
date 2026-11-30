@echo off
chcp 65001 >nul
title tlflow
set "PYTHONPATH=%~dp0..\src"
set "PYTHONIOENCODING=utf-8"
set "PY=python"
"%PY%" -m tlflow start %*
echo.
pause