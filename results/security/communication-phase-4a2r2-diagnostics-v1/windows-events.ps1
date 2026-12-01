param([string]$Failure,[string]$Destination)
$at=(Get-Item -LiteralPath $Failure).LastWriteTimeUtc
$logs=@('System','Application','Microsoft-Windows-NetworkProfile/Operational','Microsoft-Windows-WLAN-AutoConfig/Operational','Microsoft-Windows-Windows Defender/Operational','Microsoft-Windows-Windows Firewall With Advanced Security/Firewall')
$records=@()
foreach ($log in $logs) {
    try {
        $catalog = Get-WinEvent -ListLog $log -ErrorAction Stop
        $events = @(Get-WinEvent -FilterHashtable @{LogName=$log;StartTime=$at.AddSeconds(-120);EndTime=$at.AddSeconds(120)} -ErrorAction Stop)
        $records+=@{log=$log;enabled=$catalog.IsEnabled;status='queried';events=@($events|ForEach-Object {
            @{provider=$_.ProviderName;id=$_.Id;offset_seconds=[Math]::Round(($_.TimeCreated.ToUniversalTime()-$at).TotalSeconds,3)}
        })}
    } catch {
        if ($_.FullyQualifiedErrorId -like 'NoMatchingEventsFound*') {
            $records+=@{log=$log;enabled=$catalog.IsEnabled;status='queried';events=@()}
        } else {
            $records+=@{log=$log;status='unavailable';error_id=$_.FullyQualifiedErrorId}
        }
    }
}
@{failure_reference_utc=$at.ToString('o');radius_seconds=120;logs=$records} | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath $Destination -Encoding utf8
