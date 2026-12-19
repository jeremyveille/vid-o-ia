# Exécuter ce script en tant qu'Administrateur pour prolonger AutoShutdown21h à 23h45
$trigger = New-ScheduledTaskTrigger -Daily -At 23:45
Set-ScheduledTask -TaskName AutoShutdown21h -Trigger $trigger | Out-Null
Write-Host "AutoShutdown21h prolonge avec succes a 23:45 !" -ForegroundColor Green
Get-ScheduledTaskInfo -TaskName AutoShutdown21h | Format-List TaskName,NextRunTime
