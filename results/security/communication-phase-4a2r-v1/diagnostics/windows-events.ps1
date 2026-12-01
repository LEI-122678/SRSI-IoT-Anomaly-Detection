param([string]$Partial,[string]$Destination,[string]$Recovery)
$logs=@('System','Application','Microsoft-Windows-NetworkProfile/Operational','Microsoft-Windows-WLAN-AutoConfig/Operational','Microsoft-Windows-Windows Defender/Operational','Microsoft-Windows-Windows Firewall With Advanced Security/Firewall')
$report=@()
$sources=@((Join-Path $Partial 'failure.json'),(Join-Path $Partial 'recovery_failure.json'))
if ($Recovery) { $sources+=Join-Path $Recovery '16-transformer-C0-r2-outcome.json' }
foreach ($file in $sources) {
    $item=Get-Item -LiteralPath $file
    $time=$item.LastWriteTimeUtc
    $row=@()
    foreach ($log in $logs) {
        try {
            $catalog=Get-WinEvent -ListLog $log -ErrorAction Stop
            $enabled=$catalog.IsEnabled
        } catch {
            $row+=@{log=$log;state='unavailable';query_error_id=$_.FullyQualifiedErrorId}
            continue
        }
        try {
            $events=@(Get-WinEvent -FilterHashtable @{LogName=$log;StartTime=$time.AddSeconds(-120);EndTime=$time.AddSeconds(120)} -ErrorAction Stop)
            $grouped=@($events | Group-Object -Property ProviderName,Id | ForEach-Object {
                $t=@($_.Group.TimeCreated | Sort-Object)
                @{provider=$_.Group[0].ProviderName;id=$_.Group[0].Id;count=$_.Count;
                  first_utc=$t[0].ToUniversalTime().ToString('o');last_utc=$t[-1].ToUniversalTime().ToString('o')}
            })
            $row+=@{log=$log;enabled=$enabled;state='queried';providers=$grouped;events=$events.Count}
        } catch {
            if ($_.FullyQualifiedErrorId -like 'NoMatchingEventsFound*') {
                $row+=@{log=$log;enabled=$enabled;state='queried';events=0}
            } else {
                $row+=@{log=$log;enabled=$enabled;state='query_error';query_error_id=$_.FullyQualifiedErrorId}
            }
        }
    }
    $report+=@{source=$item.Name;reference_utc=$time.ToString('o');radius_seconds=120;logs=$row}
}
$report | ConvertTo-Json -Depth 7 | Set-Content -LiteralPath $Destination -Encoding utf8
