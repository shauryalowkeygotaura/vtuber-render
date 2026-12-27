# Every day at 1:45 pm: lay out the reels to upload between 2 and 4 pm. Undo: Unregister-ScheduledTask "Reels to upload"
$repo = Split-Path $PSScriptRoot
$py = Join-Path (Split-Path (Get-Command python).Source) "pythonw.exe"
$act = New-ScheduledTaskAction -Execute $py -Argument "scripts\batch.py" -WorkingDirectory $repo
$set = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Minutes 40) -Priority 4   # the default (7) starves its disk reads and it hangs
Register-ScheduledTask -TaskName "Reels to upload" -Trigger @((New-ScheduledTaskTrigger -Daily -At "13:45"), (New-ScheduledTaskTrigger -Daily -At "14:45")) -Settings $set -Action $act -Force | Out-Null
Get-ScheduledTask "Reels to upload" | Get-ScheduledTaskInfo | Select-Object TaskName, NextRunTime
