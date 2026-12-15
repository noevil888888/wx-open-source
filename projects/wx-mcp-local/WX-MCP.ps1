# WX-MCP-Local persistence setup for Windows PowerShell 5.1+
# Public review candidate: no literal API keys, private tunnel ID or machine-specific path.
# Review locally before running. Requires a separately installed trusted Tunnel Client.
[CmdletBinding()]
param([ValidateSet('Install','Run','Start','Stop','Status')][string]$Mode='Install')
$ErrorActionPreference='Stop'
$Stage='initialization'
$ProgressPreference='SilentlyContinue'
$TaskName='WX-MCP-Local-Stitch'
$Root=Join-Path $env:LOCALAPPDATA 'WX-MCP-Local'
$Installed=Join-Path $Root 'WX-MCP.ps1'
$ConfigPath=Join-Path $Root 'settings.json'
$RuntimeSecret=Join-Path $Root 'openai-runtime.clixml'
$StitchSecret=Join-Path $Root 'stitch.clixml'
$EventLog=Join-Path $Root 'runtime-status.log'
$PSExe=Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
$Endpoint='https://stitch.googleapis.com/mcp'
function Write-StatusLog([string]$Message) {
    try {
        if ((Test-Path -LiteralPath $EventLog) -and ((Get-Item -LiteralPath $EventLog).Length -gt 1048576)) {
            Move-Item -LiteralPath $EventLog -Destination "$EventLog.old" -Force
        }
        Add-Content -LiteralPath $EventLog -Value ((Get-Date -Format 'yyyy-MM-dd HH:mm:ss')+' '+$Message) -Encoding UTF8
    } catch { }
}
function Get-Settings {
    if (-not (Test-Path -LiteralPath $ConfigPath)) { throw 'Run Setup.cmd first.' }
    Get-Content -LiteralPath $ConfigPath -Raw | ConvertFrom-Json
}
function Read-SavedKey([string]$Path) {
    $c=Import-Clixml -LiteralPath $Path
    if ($c -isnot [System.Management.Automation.PSCredential]) { throw 'Invalid credential file. Run Setup.cmd again.' }
    $v=$c.GetNetworkCredential().Password
    if ([string]::IsNullOrWhiteSpace($v)) { throw 'Empty credential. Run Setup.cmd again.' }
    return $v
}
function Ensure-Profile($Config) {
    $dir=Join-Path $env:APPDATA 'tunnel-client'
    $env:TUNNEL_CLIENT_PROFILE_DIR=$dir
    $profilePath=Join-Path $dir 'stitch.yaml'
    if (-not (Test-Path -LiteralPath $profilePath)) {
        & $Config.Exe init --sample sample_mcp_remote_no_auth --profile stitch --tunnel-id $Config.TunnelId --mcp-server-url $Endpoint --control-plane-api-key-ref 'env:CONTROL_PLANE_API_KEY' | Out-Null
        if ($LASTEXITCODE -ne 0 -or -not (Test-Path -LiteralPath $profilePath)) { throw 'Could not restore stitch.yaml.' }
        Write-StatusLog 'Missing stitch profile restored.'
    }
    $yaml=Get-Content -LiteralPath $profilePath -Raw
    $urlPattern='https://stitch\.googleapis\.com/mcp(?:/v2)?(?=["''\s]|$)'
    if (-not $yaml.Contains($Config.TunnelId) -or [regex]::Matches($yaml,$urlPattern).Count -ne 1) {
        throw 'Existing stitch.yaml does not match the configured tunnel or supported endpoint. It has been preserved; inspect it locally.'
    }
}
function Set-Shortcut([string]$Folder,[string]$Name,[string]$Action,[bool]$KeepOpen) {
    $shell=New-Object -ComObject WScript.Shell
    $lnk=$shell.CreateShortcut((Join-Path $Folder ($Name+'.lnk')))
    $lnk.TargetPath=$PSExe
    $prefix='-NoProfile -ExecutionPolicy RemoteSigned '
    if ($KeepOpen) { $prefix+='-NoExit ' }
    $lnk.Arguments=$prefix+'-File "'+$Installed+'" -Mode '+$Action
    $lnk.WorkingDirectory=$Root
    $lnk.Description='WX-MCP-Local Stitch '+$Action
    $lnk.Save()
}
function Show-Status {
    $task=Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
    if ($task) {
        $task | Select-Object TaskName,State | Format-Table -AutoSize
        Get-ScheduledTaskInfo -TaskName $TaskName | Select-Object LastRunTime,LastTaskResult,NextRunTime | Format-List
    } else { Write-Host 'Scheduled task not installed.' }
    Get-Process -Name 'tunnel-client' -ErrorAction SilentlyContinue | Select-Object Id,ProcessName | Format-Table -AutoSize
    try {
        $r=Invoke-WebRequest -Uri 'http://127.0.0.1:8080/readyz' -UseBasicParsing -TimeoutSec 5
        Write-Host ('Ready HTTP '+[int]$r.StatusCode)
        $c=Invoke-RestMethod -Uri 'http://127.0.0.1:8080/health/control-plane' -TimeoutSec 5
        Write-Host ('Control plane: '+$c.status+' / '+$c.state+'; failures: '+$c.details.consecutive_failures)
        $m=Invoke-RestMethod -Uri 'http://127.0.0.1:8080/health/mcp' -TimeoutSec 5
        Write-Host ('MCP startup probe: '+$m.details.startup_probe.state)
    } catch { Write-Host 'Health endpoint unavailable or incomplete. Check the task and local network.' }
    if (Test-Path -LiteralPath $EventLog) { Get-Content -LiteralPath $EventLog -Tail 12 }
    Write-Host 'Local admin UI: http://127.0.0.1:8080/ui'
    Write-Host 'Final check: call a read-only Stitch discovery tool in a new ChatGPT chat.'
}
try {
    switch ($Mode) {
        'Install' {
            $Stage='create installation directory'
            New-Item -ItemType Directory -Path $Root -Force | Out-Null
            $Stage='inspect existing scheduled task'
            $old=Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
            if ($old -and $old.State -eq 'Running') { throw 'Stop the existing WX-MCP task before reinstalling (use its Stop shortcut).' }
            $Stage='verify executable'
            $exe=(Read-Host 'Full path to your trusted tunnel-client.exe').Trim('"')
            if (-not (Test-Path -LiteralPath $exe -PathType Leaf) -or [IO.Path]::GetFileName($exe) -ne 'tunnel-client.exe') { throw 'tunnel-client.exe not found.' }
            $exe=(Get-Item -LiteralPath $exe).FullName
            $id=(Read-Host 'Existing tunnel ID (not an API key)').Trim()
            if ($id -notmatch '^tunnel_[A-Za-z0-9_-]+$') { throw 'Invalid tunnel ID.' }
            $cfg=[pscustomobject]@{Exe=$exe;TunnelId=$id;Profile='stitch';Endpoint=$Endpoint}
            Write-Host 'Using existing tunnel ID and stitch profile. No cloud resources will be created.'
            $replace=$true
            if ((Test-Path -LiteralPath $RuntimeSecret) -and (Test-Path -LiteralPath $StitchSecret)) {
                $replace=((Read-Host 'Encrypted keys already exist. Replace both keys? [y/N]') -match '^(y|yes)$')
            }
            if ($replace) {
                $a=Read-Host 'OpenAI Tunnel RUNTIME API key (not Admin API key)' -AsSecureString
                $b=Read-Host 'Google Stitch API key' -AsSecureString
                if ($a.Length -eq 0 -or $b.Length -eq 0) { throw 'Both API keys are required.' }
                # Export PSCredential on Windows uses DPAPI CurrentUser encryption.
                $Stage='encrypt and save OpenAI credential'
                Write-Host '[1/6] Saving encrypted credentials'
                [pscredential]::new('runtime',$a) | Export-Clixml -LiteralPath ($RuntimeSecret+'.new')
                $Stage='encrypt and save Stitch credential'
                [pscredential]::new('stitch',$b) | Export-Clixml -LiteralPath ($StitchSecret+'.new')
                $Stage='commit encrypted credential files'
                Move-Item -LiteralPath ($RuntimeSecret+'.new') -Destination $RuntimeSecret -Force
                Move-Item -LiteralPath ($StitchSecret+'.new') -Destination $StitchSecret -Force
                $a.Dispose(); $b.Dispose()
            }
            $Stage='verify DPAPI credentials'
            Write-Host '[2/6] Checking encrypted credentials'
            $null=Read-SavedKey $RuntimeSecret
            $null=Read-SavedKey $StitchSecret
            $Stage='verify existing stitch profile'
            Write-Host '[3/6] Checking Stitch profile'
            Ensure-Profile $cfg
            $Stage='write local configuration'
            $cfg | ConvertTo-Json | Set-Content -LiteralPath $ConfigPath -Encoding UTF8
            $Stage='copy installed script'
            if ($PSCommandPath -ne $Installed) { Copy-Item -LiteralPath $PSCommandPath -Destination $Installed -Force }
            $Stage='unblock installed script'
            Unblock-File -LiteralPath $Installed
            $Stage='prepare scheduled task'
            Write-Host '[4/6] Preparing Windows scheduled task'
            $user=[Security.Principal.WindowsIdentity]::GetCurrent().Name
            $args='-NoProfile -NonInteractive -WindowStyle Hidden -ExecutionPolicy RemoteSigned -File "'+$Installed+'" -Mode Run'
            $action=New-ScheduledTaskAction -Execute $PSExe -Argument $args -WorkingDirectory $Root
            $trigger=New-ScheduledTaskTrigger -AtLogOn -User $user
            $principal=New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited
            $settings=New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable -MultipleInstances IgnoreNew -ExecutionTimeLimit ([TimeSpan]::Zero) -RestartCount 5 -RestartInterval (New-TimeSpan -Minutes 1)
            $Stage='register scheduled task'
            Write-Host '[5/6] Registering Windows scheduled task'
            Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $trigger -Principal $principal -Settings $settings -Description 'WX-MCP-Local Stitch tunnel, same-user DPAPI credentials, start at logon' -Force | Out-Null
            $Stage='create optional shortcuts'
            Write-Host '[6/6] Creating shortcuts'
            foreach ($item in @(@{Name='Start';Keep=$false},@{Name='Stop';Keep=$false},@{Name='Status';Keep=$true})) {
                try { Set-Shortcut $Root ('WX-MCP '+$item.Name) $item.Name $item.Keep }
                catch { Write-Warning ('Local shortcut unavailable: '+$item.Name) }
                try {
                    $desktop=[Environment]::GetFolderPath('DesktopDirectory')
                    if ($desktop -and (Test-Path -LiteralPath $desktop)) { Set-Shortcut $desktop ('WX-MCP '+$item.Name) $item.Name $item.Keep }
                } catch { Write-Warning ('Desktop shortcut unavailable: '+$item.Name+'. Use the installed folder instead.') }
            }
            Write-Host ('Installed: '+$Root)
            if (Get-Process -Name 'tunnel-client' -ErrorAction SilentlyContinue) {
                Write-Host 'A tunnel-client process is already running. Stop the OLD foreground tunnel with Ctrl+C, then double-click WX-MCP Start. No existing process was stopped.'
            } else {
                $Stage='start scheduled task'
                Start-ScheduledTask -TaskName $TaskName
                Write-Host 'Start requested. Use WX-MCP Status after startup.'
            }
            Write-Host 'Autostart is at Windows sign-in (not before sign-in).'
        }
        'Run' {
            $cfg=Get-Settings
            Start-Sleep -Seconds 20
            if (-not (Test-Path -LiteralPath $cfg.Exe -PathType Leaf)) { throw 'Tunnel executable unavailable.' }
            if (Get-Process -Name 'tunnel-client' -ErrorAction SilentlyContinue) { throw 'Another tunnel-client process exists; refusing duplicate launch.' }
            Ensure-Profile $cfg
            $env:CONTROL_PLANE_TUNNEL_ID=$cfg.TunnelId
            $env:CONTROL_PLANE_API_KEY=Read-SavedKey $RuntimeSecret
            $env:STITCH_API_KEY=Read-SavedKey $StitchSecret
            $env:MCP_EXTRA_HEADERS='X-Goog-Api-Key: env:STITCH_API_KEY'
            $env:MCP_DISCOVERY_EXTRA_HEADERS='X-Goog-Api-Key: env:STITCH_API_KEY'
            Write-StatusLog 'Launching tunnel-client (stitch).'
            try {
                $ErrorActionPreference='Continue'
                & $cfg.Exe run --profile stitch --admin-ui.enabled *> $null
                $code=$LASTEXITCODE
            } finally {
                Remove-Item Env:CONTROL_PLANE_API_KEY,Env:STITCH_API_KEY,Env:MCP_EXTRA_HEADERS,Env:MCP_DISCOVERY_EXTRA_HEADERS -ErrorAction SilentlyContinue
                $ErrorActionPreference='Stop'
            }
            Write-StatusLog ('Tunnel process exited; code='+$code+'. Scheduler may retry.')
            exit 1
        }
        'Start' {
            $t=Get-ScheduledTask -TaskName $TaskName
            if ($t.State -eq 'Running') { Write-Host 'WX-MCP is already running.'; break }
            if (Get-Process -Name 'tunnel-client' -ErrorAction SilentlyContinue) {
                Write-Host 'An existing tunnel-client process is running. Stop the old foreground tunnel first.'
                Start-Sleep -Seconds 5
                exit 1
            }
            Start-ScheduledTask -TaskName $TaskName
            Write-Host 'Start requested. Check WX-MCP Status after startup.'
        }
        'Stop' {
            Stop-ScheduledTask -TaskName $TaskName
            Write-Host 'Stop requested for WX-MCP scheduled task only.'
            Start-Sleep -Seconds 2
            if (Get-Process -Name 'tunnel-client' -ErrorAction SilentlyContinue) {
                Write-Host 'A tunnel-client process remains. Check whether an old foreground instance is running. No unrelated process was killed.'
                Start-Sleep -Seconds 5
            }
        }
        'Status' { Show-Status }
    }
} catch {
    if ($Mode -eq 'Run') { Write-StatusLog 'Runtime setup failed. Check saved keys, profile, binary path, and duplicate processes.' }
    else {
        Write-Host ('Failed step: '+$Stage) -ForegroundColor Red
        # Do not print exception text containing private paths or configuration.
        Write-Host ('Error type: '+$_.Exception.GetType().Name)
        Write-Host ('Script line: '+$_.InvocationInfo.ScriptLineNumber)
        if ($Mode -eq 'Install') { Write-Host 'Do not delete existing credential files or cloud resources. Follow your Windows administrator policies.' }
    }
    exit 1
}
