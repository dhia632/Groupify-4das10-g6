@echo off
cd /d "%~dp0"
docker compose down
echo.
echo  Tout est arrete. Les donnees sont gardees.
pause
