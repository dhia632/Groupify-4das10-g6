@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Groupify - ma partie seule
echo.
echo  [1/4] Verification de Docker...
docker info >nul 2>&1
if errorlevel 1 (
  echo.
  echo  Docker n'est pas demarre.
  echo  Ouvrez "Docker Desktop", attendez "Engine running", puis relancez ce fichier.
  echo.
  pause
  exit /b 1
)
echo  [2/4] Arret de l'ancienne version...
docker compose -f gamification-service\docker-compose.dev.yml down >nul 2>&1
echo  [3/4] Construction et demarrage. La premiere fois, c'est long : ne fermez pas la fenetre.
docker compose stop course-group-service course-db >nul 2>&1
docker compose up --build -d gamification-service api-gateway
if errorlevel 1 (
  echo.
  docker compose ps -a > ERREUR.txt 2>&1
  docker compose logs --no-color --tail 150 >> ERREUR.txt 2>&1
  echo  ERREUR : envoyez a Claude le fichier ERREUR.txt qui est dans ce dossier.
  echo.
  pause
  exit /b 1
)
echo  [4/4] Attente de l'enregistrement dans Eureka (60 secondes)...
timeout /t 60 /nobreak >nul
docker compose ps
start http://localhost:8761
echo.
echo  Termine. La page Eureka doit montrer API-GATEWAY et GAMIFICATION-SERVICE.
echo.
pause
