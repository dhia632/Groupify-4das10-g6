# Demande un jeton Keycloak de test et le copie dans le presse-papiers (rien de secret n'est affiche).
# Exemple : powershell -ExecutionPolicy Bypass -File jeton.ps1 teacher1
param([string]$Utilisateur = "teacher1")
$realm = Get-Content "$PSScriptRoot\..\..\gamification-service\keycloak\groupify-realm.json" -Raw -Encoding UTF8 | ConvertFrom-Json
$compte = $realm.users | Where-Object { $_.username -eq $Utilisateur }
if (-not $compte) { Write-Host "Utilisateur inconnu : $Utilisateur"; exit 1 }
$corps = @{ client_id = "angular-frontend"; grant_type = "password"; username = $Utilisateur; password = $compte.credentials[0].value }
$reponse = Invoke-RestMethod -Method Post -Uri "http://localhost:8180/realms/groupify/protocol/openid-connect/token" -Body $corps
Set-Clipboard -Value $reponse.access_token
Write-Host "Jeton de $Utilisateur copie. Valable $([math]::Round($reponse.expires_in / 60)) minutes."
