@echo off
cd /d "%~dp0"
echo  Ceci efface TOUTES les donnees de demonstration (bases MySQL et Keycloak de ce projet).
choice /c ON /m "Continuer : O = oui, N = non"
if errorlevel 2 exit /b
docker compose down -v
echo.
echo  Fait. Relancez LANCER.bat.
pause
