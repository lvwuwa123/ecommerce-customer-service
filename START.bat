@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo Starting ecommerce customer service (Docker production mode)...
echo.
bash scripts/setup.sh
echo.
echo ============================================
echo  Startup finished. Access points:
echo  Frontend : http://localhost
echo  API docs : http://localhost:8000/docs
echo  MySQL    : 127.0.0.1:3307
echo ============================================
echo.
pause
