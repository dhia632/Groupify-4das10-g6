@echo off
chcp 65001 >nul
title Token pour Swagger
echo.
echo  Pour qui voulez-vous un token ?
echo    1 = teacher1 (enseignant)
echo    2 = student1 (etudiant)
echo.
choice /c 12 /n /m "Tapez 1 ou 2 : "
if errorlevel 2 (set "QUI=student1") else (set "QUI=teacher1")
powershell -NoProfile -ExecutionPolicy Bypass -Command "$ErrorActionPreference='Stop'; try { $r = Invoke-RestMethod -Method Post -Uri 'http://localhost:8180/realms/groupify/protocol/openid-connect/token' -Body @{grant_type='password'; client_id='angular-frontend'; username=$env:QUI; password=$env:QUI}; Set-Clipboard -Value $r.access_token } catch { Write-Host $_.Exception.Message; exit 1 }"
if errorlevel 1 (
  echo.
  echo  ERREUR : Keycloak ne repond pas. Lancez d'abord LANCER-MOI-SEULE.bat et attendez 1 minute.
  echo.
  pause
  exit /b 1
)
echo.
echo  Token de %QUI% copie. Dans Swagger : Authorize, puis Ctrl+V, puis Authorize.
echo  Il est valable 30 minutes.
start http://localhost:8080/swagger-ui.html
echo.
pause
