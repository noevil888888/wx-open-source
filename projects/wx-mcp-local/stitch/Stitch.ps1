# Experimental Stitch endpoint migration for WX MCP Local on Windows.
# Review before use. Check does not switch the endpoint or restart a task.
param([ValidateSet('Check','V2','V1')]$Mode='Check')
$ErrorActionPreference='Stop'
$ProgressPreference='SilentlyContinue'
$stage='paths'
try {
$r=Join-Path $env:LOCALAPPDATA WX-MCP-Local
$p=Join-Path $env:APPDATA 'tunnel-client\stitch.yaml'
$c=Get-Content "$r\settings.json" -Raw | ConvertFrom-Json
if (!$c.Exe -or [IO.Path]::GetFileName($c.Exe) -ne 'tunnel-client.exe' -or !(Test-Path -LiteralPath $c.Exe -PathType Leaf)) {throw 'path'}
$y=[IO.File]::ReadAllText($p)
$base='https://stitch.googleapis.com/mcp'
$rx=[regex]'https://stitch\.googleapis\.com/mcp(?:/v2)?(?=["''\s]|$)'
if (!$c.TunnelId -or !$y.Contains($c.TunnelId) -or $rx.Matches($y).Count -ne 1){throw 'profile'}
$old=$rx.Match($y).Value
Write-Host "Profile endpoint $old"
$stage='backup'
$b=Join-Path $r ('backup-'+[guid]::NewGuid())
New-Item -Type Directory -Path $b | Out-Null
# Only the profile is modified by this tool; do not duplicate credential files.
Copy-Item -LiteralPath $p -Destination $b
if((Get-FileHash -LiteralPath $p).Hash -ne (Get-FileHash -LiteralPath (Join-Path $b 'stitch.yaml')).Hash){throw 'hash'}
Write-Host "Verified local backup $b"
$need='project_list canvas_list file_get file_save conversation_send_message conversation_list conversation_list_messages'.Split(' ')
function Test-Endpoint($url,$tag){
 $h=@{'X-Goog-Api-Key'=(Import-Clixml "$r\stitch.clixml").GetNetworkCredential().Password;Accept='application/json, text/event-stream'}
 function Invoke-StitchRpc($obj){
  $resp=Invoke-WebRequest -UseBasicParsing -Method Post -Uri $url -Headers $h -ContentType 'application/json' -Body ($obj|ConvertTo-Json -Depth 12 -Compress) -TimeoutSec 30 -MaximumRedirection 0
  if($resp.Headers['Mcp-Session-Id']){$h['Mcp-Session-Id']=$resp.Headers['Mcp-Session-Id']}
  if(!$obj.id){return}
  $raw=$resp.Content
  if($raw -is [byte[]]){$raw=[Text.Encoding]::UTF8.GetString($raw)}
  if($raw -match '(?m)^data:'){$raw=($raw -split "\n" | Where-Object {$_ -match '^data:\s*\{'} | Select-Object -Last 1) -replace '^data:\s*',''}
  $msg=$raw|ConvertFrom-Json
  if($msg.error -or $msg.id -ne $obj.id -or !$msg.result){throw 'rpc'}
  return $msg.result
 }
 $init=Invoke-StitchRpc @{jsonrpc='2.0';id=1;method='initialize';params=@{protocolVersion='2025-06-18';capabilities=@{};clientInfo=@{name='WX-check';version='1.0'}}}
 $h['MCP-Protocol-Version']=$init.protocolVersion
 Invoke-StitchRpc @{jsonrpc='2.0';method='notifications/initialized'}
 $all=@();$argsList=@{};$i=1
 do{
  $i++;if($i -gt 50){throw 'pagination'}
  $page=Invoke-StitchRpc @{jsonrpc='2.0';id=$i;method='tools/list';params=$argsList}
  $all+=@($page.tools);$argsList=@{cursor=$page.nextCursor}
 }while($page.nextCursor)
 $all | Select-Object name,inputSchema | ConvertTo-Json -Depth 60 | Set-Content "$b\$tag.json" -Encoding UTF8
 Write-Host "$tag tools:" $all.Count
 if($url -eq "$base/v2"){
  $missing=@($need|Where-Object {$_ -notin $all.name})
  if($missing.Count){Write-Host 'Missing:' $missing;throw 'missing'}
 }elseif('list_projects' -notin $all.name){throw 'legacy'}
}
$target=if($Mode -eq 'V1'){$base}else{"$base/v2"}
$stage='current discovery'
try {Test-Endpoint $old current} catch {if($Mode -ne 'V1'){throw}}
$stage='target discovery'
Test-Endpoint $target candidate
if($Mode -eq 'Check' -or $old -eq $target){Write-Host 'Discovery OK. No endpoint changes.';return}
$stage='dedicated task validation'
$n='WX-MCP-Local-Stitch'
$t=Get-ScheduledTask -TaskName $n -TaskPath '\'
if($t.State -ne 'Running' -or @($t.Actions).Count -ne 1 -or !$t.Actions.Arguments.Contains("$r\WX-MCP.ps1")){throw 'task'}
if((Read-Host 'Confirm this dedicated task is idle and may be restarted [y/N]') -notmatch '^(y|yes)$'){Write-Host 'Cancelled';return}
if((Get-FileHash $p).Hash -ne (Get-FileHash "$b\stitch.yaml").Hash){throw 'changed'}
$stage='restart'
Stop-ScheduledTask -InputObject $t
try{
 Start-Sleep 3
 if((Get-ScheduledTask -TaskName $n -TaskPath '\').State -ne 'Ready'){throw 'busy'}
 [IO.File]::WriteAllText($p,$rx.Replace($y,$target),[Text.UTF8Encoding]::new($false))
 Start-ScheduledTask -InputObject $t
 # The installer delays launch by 20 seconds; allow startup before checking.
 Start-Sleep 25
 if((Get-ScheduledTask -TaskName $n -TaskPath '\').State -ne 'Running'){throw 'startup'}
 Write-Host 'Task running. Verify local health and ChatGPT discovery separately; task state does not prove connectivity.'
}catch{
 $stage='rollback'
 Stop-ScheduledTask -InputObject $t -ErrorAction SilentlyContinue
 Copy-Item "$b\stitch.yaml" $p -Force
 Start-ScheduledTask -InputObject $t
 $stage='restart failed; restored profile and requested original task'
 throw
}
}catch{Write-Host "Stopped at $stage";exit 1}
