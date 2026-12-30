$v='C:\Program Files\Oracle\VirtualBox\VBoxManage.exe'; $L='C:\VMs\logs\cycles.jsonl'; $C='C:\VMs\logs\samples.csv'
'utc,phase,cycle,target,http,ms' | Set-Content $C -Encoding ASCII
function Rec($o){ ($o | ConvertTo-Json -Compress -Depth 4) | Add-Content $L }
function State { (& $v showvminfo OBTEST-HAOS --machinereadable | Select-String '^VMState=').Line -replace 'VMState=|"','' }
function Free { [int]((Get-CimInstance Win32_OperatingSystem).FreePhysicalMemory/1KB) }
function Hit($u){ $x=(curl.exe -s -m 5 -o NUL -w '%{http_code} %{time_total}' $u) -split ' '; ,@($x[0],([double]($x[1] -replace ',','.')*1000)) }
function Phase($ph,$i,$n){ $st=State; $f=Free; $cpu=@(); $T=@{openbridge='http://127.0.0.1:18765/';z2m='http://127.0.0.1:8080/'}; if($ph -eq 'on'){$T.ha='http://127.0.0.1/manifest.json'}; $R=@{}; foreach($k in $T.Keys){$R[$k]=@()}; $bad=0
 $buf=@(); 1..$n | % { foreach($k in $T.Keys){ $h=Hit $T[$k]; if($h[0] -ne '200'){$bad++}; $R[$k]+=$h[1]; $buf+="$((Get-Date).ToUniversalTime().ToString('o')),$ph,$i,$k,$($h[0]),$([math]::Round($h[1],2))" }; Start-Sleep -Milliseconds 60 }; $buf | Add-Content $C -Encoding ASCII
 $o=@{t=(Get-Date -f s);test="vm_$ph";cycle=$i;state=$st;n=$n;bad=$bad;free_mb=$f}; foreach($k in $R.Keys){ $s=$R[$k] | sort; $o[$k]=@{p50=[math]::Round($s[[int]([math]::Ceiling($n*0.5))-1],1);p95=[math]::Round($s[[int]([math]::Ceiling($n*0.95))-1],1);p99=[math]::Round($s[[int]([math]::Ceiling($n*0.99))-1],1);max=[math]::Round($s[-1],1);over50=@($s | ? {$_ -gt 50}).Count} }; Rec $o }
function WaitHA($name,$t){ $bad=0;$ok=$false; while(((Get-Date)-$t).TotalSeconds -lt 240){ if((Hit http://127.0.0.1:18765/)[0] -ne '200'){$bad++}; if((Hit http://127.0.0.1/manifest.json)[0] -eq '200'){$ok=$true;break}; Start-Sleep -Milliseconds 500 }; Rec @{t=(Get-Date -f s);test=$name;ha_back=$ok;seconds=[math]::Round(((Get-Date)-$t).TotalSeconds,1);openbridge_failed_probes=$bad} }
foreach($i in 1..3){ Phase 'on' $i 150
 $t=Get-Date; & $v controlvm OBTEST-HAOS savestate 2>&1 | Out-Null; Rec @{t=(Get-Date -f s);test='savestate';cycle=$i;state=(State);seconds=[math]::Round(((Get-Date)-$t).TotalSeconds,1)}
 Start-Sleep 8; Phase 'off' $i 150
 $t=Get-Date; Start-ScheduledTask OBTEST_HAOS_VM; WaitHA 'resume' $t; Start-Sleep 20 }
foreach($k in 1..2){
 & $v controlvm OBTEST-HAOS keyboardputstring 'exit'; & $v controlvm OBTEST-HAOS keyboardputscancode 1c 9c; Start-Sleep 8
 & $v controlvm OBTEST-HAOS keyboardputstring 'host shutdown'; $t=Get-Date; & $v controlvm OBTEST-HAOS keyboardputscancode 1c 9c
 while((State) -ne 'poweroff' -and ((Get-Date)-$t).TotalSeconds -lt 120){ Start-Sleep 1 }
 $st=State; Rec @{t=(Get-Date -f s);test='clean_shutdown_ha_cli';try=$k;state=$st;seconds=[math]::Round(((Get-Date)-$t).TotalSeconds,1)}
 & $v controlvm OBTEST-HAOS screenshotpng C:\VMs\logs\sd.png 2>&1 | Out-Null
 if($st -ne 'poweroff'){break}
 Start-Sleep 5; $t=Get-Date; Start-ScheduledTask OBTEST_HAOS_VM; WaitHA 'cold_start' $t; Start-Sleep 25 }
Rec @{t=(Get-Date -f s);test='done';state=(State);free_mb=(Free)}
