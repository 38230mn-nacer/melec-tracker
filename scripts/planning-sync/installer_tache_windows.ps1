# Crée une tâche planifiée Windows (compte courant, sans droits administrateur) qui lance
# sync_planning.py chaque jour. Si le PC est éteint à l'heure prévue, la tâche s'exécute au prochain démarrage.
# Désinstaller :  Unregister-ScheduledTask -TaskName 'BriefEleve - Planning' -Confirm:$false
param([string]$Heure = "06:45")
$ErrorActionPreference = 'Stop'
$script = Join-Path $PSScriptRoot 'sync_planning.py'
$conf = Join-Path $env:USERPROFILE '.brief-eleve\planning.json'
if (-not (Test-Path $conf)) { Write-Host "Configure d'abord le lien :  py -3 `"$script`" --setup" -ForegroundColor Yellow; exit 1 }
$pyw = Get-Command pyw -ErrorAction SilentlyContinue
if ($pyw) { $exe = $pyw.Source; $arg = "-3 `"$script`"" }
else { $exe = (Get-Command pythonw -ErrorAction Stop).Source; $arg = "`"$script`"" }
$action   = New-ScheduledTaskAction -Execute $exe -Argument $arg -WorkingDirectory $PSScriptRoot
$trigger  = New-ScheduledTaskTrigger -Daily -At $Heure
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Minutes 5)
Register-ScheduledTask -TaskName 'BriefEleve - Planning' -Action $action -Trigger $trigger -Settings $settings `
  -Description 'Télécharge le lien iCal du planning (lecture seule) pour Brief élève' -Force | Out-Null
Start-ScheduledTask -TaskName 'BriefEleve - Planning'
Write-Host "Tâche créée : synchro chaque jour à $Heure (et au démarrage si l'heure est manquée). Premier lancement effectué." -ForegroundColor Green
