$log='C:\VMs\logs\display-awake.jsonl'; Remove-Item $log -EA SilentlyContinue
Add-Type -TypeDefinition @"
using System; using System.Runtime.InteropServices;
public class D {
 [StructLayout(LayoutKind.Sequential, CharSet=CharSet.Unicode)] public struct DM {
  [MarshalAs(UnmanagedType.ByValTStr, SizeConst=32)] public string name; public short sv,dv,size,extra; public int fields; public int x,y,orient,fixedout;
  public short color,duplex,yres,tt,collate; [MarshalAs(UnmanagedType.ByValTStr, SizeConst=32)] public string form;
  public short logpix; public int bpp,w,h,flags,freq,a,b,c,d,e,f,g,h2; }
 [DllImport("user32.dll",CharSet=CharSet.Unicode)] public static extern bool EnumDisplaySettingsExW(string dev,int i,ref DM dm,int fl);
 [DllImport("user32.dll",CharSet=CharSet.Unicode)] public static extern int ChangeDisplaySettingsExW(string dev,ref DM dm,IntPtr h,int fl,IntPtr p);
 [DllImport("user32.dll",CharSet=CharSet.Unicode,EntryPoint="ChangeDisplaySettingsExW")] public static extern int Reset(string dev,IntPtr dm,IntPtr h,int fl,IntPtr p);
 [DllImport("user32.dll")] public static extern bool SetProcessDPIAware();
 [DllImport("user32.dll")] public static extern int GetSystemMetrics(int i);
 [DllImport("kernel32.dll")] public static extern uint SetThreadExecutionState(uint f);
 [DllImport("user32.dll")] public static extern void mouse_event(uint f,int x,int y,uint d,IntPtr e);
 [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);
 public static DM Get(int i,int fl){ DM d=new DM(); d.size=(short)Marshal.SizeOf(typeof(DM)); if(!EnumDisplaySettingsExW(null,i,ref d,fl)) d.w=0; return d; }
}
"@
[void][D]::SetProcessDPIAware()
Add-Type -AssemblyName System.Windows.Forms,System.Drawing
function Rec($o){ $o.t=(Get-Date -f s); ($o|ConvertTo-Json -Compress) | Add-Content $log }
function Cur { $c=[D]::Get(-1,0); "$($c.w)x$($c.h)@$($c.freq) o$($c.orient)" }
function Shot($n){ $b=[Windows.Forms.SystemInformation]::VirtualScreen; $m=New-Object Drawing.Bitmap $b.Width,$b.Height; $g=[Drawing.Graphics]::FromImage($m); $g.CopyFromScreen($b.X,$b.Y,0,0,$m.Size); $m.Save("C:\VMs\logs\$n.png"); $g.Dispose();$m.Dispose(); "$($b.Width)x$($b.Height)" }
# Wake the display and keep it on during the test
[void][D]::SetThreadExecutionState([uint32]2147483651); [D]::mouse_event(1,3,3,0,[IntPtr]::Zero); [D]::mouse_event(1,-3,-3,0,[IntPtr]::Zero); Start-Sleep 6
function Colours { $b=[Windows.Forms.SystemInformation]::VirtualScreen; $m=New-Object Drawing.Bitmap $b.Width,$b.Height; $g=[Drawing.Graphics]::FromImage($m); $g.CopyFromScreen(0,0,0,0,$m.Size); $c=@{}; for($x=0;$x -lt $m.Width;$x+=40){for($y=0;$y -lt $m.Height;$y+=40){$c[$m.GetPixel($x,$y).ToArgb()]=1}}; $g.Dispose();$m.Dispose(); $c.Count }
Rec @{test='touch';sm_digitizer=[D]::GetSystemMetrics(94);sm_maximumtouches=[D]::GetSystemMetrics(95)}
$start=Cur; Rec @{test='start';mode=$start;structsize=[Runtime.InteropServices.Marshal]::SizeOf([type][D+DM])}
try {
 $all=@{}; $i=0; while($true){ $d=[D]::Get($i,0); if($d.w -eq 0){break}; $k="$($d.w)x$($d.h)@$($d.freq)"; if(-not $all[$k]){$all[$k]=$d}; $i++ }
 Rec @{test='enum';count=$i;unique=$all.Count;list=(($all.Keys|sort) -join ' ')}
 $ok=0;$ko=@(); foreach($k in $all.Keys){ $d=$all[$k]; $r=[D]::ChangeDisplaySettingsExW([NullString]::Value,[ref]$d,[IntPtr]::Zero,2,[IntPtr]::Zero); if($r -eq 0){$ok++}else{$ko+="$k=$r"} }
 Rec @{test='cds_test';ok=$ok;refused=($ko -join ' ')}
 foreach($m in @(@(2560,1600,120),@(2560,1600,100),@(1920,1200,120))){ $d=[D]::Get(-1,0); $d.w=$m[0];$d.h=$m[1];$d.freq=$m[2]; $d.fields=0x580000; Rec @{test='cds_test_high_refresh';want="$($m[0])x$($m[1])@$($m[2])";rc=[D]::ChangeDisplaySettingsExW([NullString]::Value,[ref]$d,[IntPtr]::Zero,2,[IntPtr]::Zero)} }
 foreach($k in '1920x1080@60','1280x720@60','2560x1440@60','2560x1600@60'){ if($all[$k]){ $d=$all[$k]; $r=[D]::ChangeDisplaySettingsExW([NullString]::Value,[ref]$d,[IntPtr]::Zero,0,[IntPtr]::Zero); Start-Sleep 3; Rec @{test='switch';want=$k;rc=$r;now=(Cur);captured_colours=(Colours)} } else { Rec @{test='switch';want=$k;rc='not listed'} } }
 [void][D]::Reset([NullString]::Value,[IntPtr]::Zero,[IntPtr]::Zero,0,[IntPtr]::Zero); Start-Sleep 3
 foreach($o in 1,3,2){ $d=[D]::Get(-1,0); if($o -ne 2){ $w=$d.w; if($d.w -gt $d.h){$d.w=$d.h;$d.h=$w} }; $d.orient=$o; $d.fields=0x180080; $r=[D]::ChangeDisplaySettingsExW([NullString]::Value,[ref]$d,[IntPtr]::Zero,0,[IntPtr]::Zero); Start-Sleep 3; Rec @{test='rotate';deg=($o*90);rc=$r;now=(Cur);captured_colours=(Colours)}; [void][D]::Reset([NullString]::Value,[IntPtr]::Zero,[IntPtr]::Zero,0,[IntPtr]::Zero); Start-Sleep 3 }
} finally { [void][D]::Reset([NullString]::Value,[IntPtr]::Zero,[IntPtr]::Zero,0,[IntPtr]::Zero); Start-Sleep 2; Rec @{test='restored';mode=(Cur);same=((Cur) -eq $start)} }
Rec @{test='done';mode=(Cur)}

$h=(Get-Process msedge -EA SilentlyContinue | ? { $_.MainWindowTitle -like '*HOLO*' } | select -First 1).MainWindowHandle; if($h){[void][D]::SetForegroundWindow($h)}
