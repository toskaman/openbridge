"""The W6 host scripts must not destroy a broker configuration or start two servers.

The PowerShell functions are run where a PowerShell is available (GitHub's Ubuntu and Windows
runners have one); elsewhere only the text of the scripts is checked.
"""
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[2] / 'scripts_w6'
INSTALL = SCRIPTS / 'w6_install_openbridge_host.ps1'
HARDEN = SCRIPTS / 'harden-openbridge-host.ps1'
PWSH = shutil.which('pwsh') or shutil.which('powershell')


def text(path):
    return path.read_text(encoding='utf-8')


def function(path, name):
    """Source of a top-level PowerShell function (closing brace in column 0)."""
    return re.search(rf'(?ms)^function {re.escape(name)}\(.*?^\}}', text(path)).group(0)


class W6HostScriptsTest(unittest.TestCase):
    def test_existing_mosquitto_configuration_is_never_overwritten(self):
        src = text(INSTALL)
        writes = re.findall(r'(?m)^.*(?:Set-Content|Out-File|WriteAllText).*(?:mosquitto\.conf|\$mqConfPath).*$', src)
        self.assertEqual(len(writes), 1, writes)
        kept, default = src.split('if ($null -ne $mqOwnConf) {', 1)[1].split('\n} else {\n', 1)
        self.assertNotIn('$mqConf ', kept)
        self.assertTrue(default.lstrip().startswith('Set-Content -Path $mqConfPath -Value $mqConf '))
        # read before the Mosquitto setup runs, which may itself write that file
        self.assertLess(src.index('ReadAllBytes($mqConfPath)'), src.index('Mosquitto install failed'))

    def test_each_script_refuses_the_server_task_of_the_other_before_any_change(self):
        for path, other, first_change in (
                (INSTALL, 'OpenBridge-Server', 'New-Item -ItemType Directory'),
                (HARDEN, 'OpenBridgeServer_Boot', '& powercfg /change')):
            with self.subTest(path=path.name):
                src = text(path)
                self.assertRegex(src, rf'''(?i)\$otherServerTask = ['"]{other}['"]''')
                guard = src.lower().index('if ($hasotherservertask -and -not ($replaceservertask -and ')
                self.assertLess(guard, src.index(first_change))
                self.assertRegex(src[guard:guard + 600], r'throw |exit 2')
                removal = src.lower().index('unregister-scheduledtask -taskname $otherservertask')
                self.assertLess(removal, src.index('\n' + ('Register' if path is INSTALL else '    Register') + '-ScheduledTask'))

    def test_every_wrapper_uses_the_one_data_folder_and_the_monitor_gets_the_z2m_config(self):
        src = text(INSTALL)
        self.assertEqual(src.count('"set `"OPENBRIDGE_DATA_DIR=$DataDir`""'), 3)
        self.assertNotIn('if not defined OPENBRIDGE_DATA_DIR', src)
        self.assertIn(r'--daemon --z2m-config `"$Z2mDir\data\configuration.yaml`""', src)
        self.assertNotIn(r'$env:LOCALAPPDATA\OpenBridge",', text(HARDEN).split('$ErrorActionPreference')[0])

    def test_no_anonymised_placeholder_is_left_in_code(self):
        for path in SCRIPTS.glob('*.ps1'):
            self.assertNotRegex(text(path), r'<W6_[A-Z_]+>', path.name)

    def run_ps(self, script):
        done = subprocess.run([PWSH, '-NoProfile', '-NonInteractive', '-Command', script],
                              capture_output=True, text=True, timeout=120)
        return done.returncode, done.stdout.strip(), done.stderr

    @unittest.skipUnless(PWSH, 'no PowerShell here')
    def test_every_script_parses(self):
        for path in sorted(SCRIPTS.glob('*.ps1')):
            code, out, err = self.run_ps(
                "$e = $null; [void][Management.Automation.Language.Parser]::ParseFile("
                f"'{path}', [ref]$null, [ref]$e); $e | ForEach-Object {{ $_.ToString() }}")
            self.assertEqual((code, out), (0, ''), f'{path.name}: {out}{err}')

    @unittest.skipUnless(PWSH, 'no PowerShell here')
    def test_config_lines_and_data_folder_choice(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            (tmp / 'shipped.conf').write_text('# comments only\n\n  # listener\n', encoding='utf-8')
            (tmp / 'lan.conf').write_text('# LAN\nlistener 1883 192.168.1.28\nallow_anonymous false\n', encoding='utf-8')
            fn = function(INSTALL, 'Get-ConfigLines')
            for name, count in (('shipped.conf', 0), ('lan.conf', 2), ('missing.conf', 0)):
                self.assertEqual(self.run_ps(f"{fn}\n@(Get-ConfigLines '{tmp / name}').Count")[1], str(count), name)
            (tmp / 'user').mkdir()
            (tmp / 'user' / 'tuya.json').write_text('{}', encoding='utf-8')
            for path, line in ((INSTALL, 'set "OPENBRIDGE_DATA_DIR=D:\\ob"'),
                               (HARDEN, "$env:OPENBRIDGE_DATA_DIR = 'D:\\ob'")):
                fn = function(path, 'Resolve-DataDir')
                launcher = tmp / 'launcher'
                launcher.write_text(line + '\n', encoding='utf-8')
                call = f"{fn}\nResolve-DataDir "
                self.assertEqual(self.run_ps(call + f"'E:\\x' '{launcher}' '{tmp}'")[1], 'E:\\x')
                self.assertEqual(self.run_ps(call + f"'' '{launcher}' '{tmp / 'user'}'")[1], 'D:\\ob')
                code, _out, err = self.run_ps(call + f"'' '{tmp / 'none'}' '{tmp / 'user'}'")
                self.assertNotEqual(code, 0)
                self.assertIn('Nothing was changed', err)
                self.assertEqual(self.run_ps(call + f"'' '{tmp / 'none'}' '{tmp / 'none'}'")[1],
                                 'C:\\ProgramData\\OpenBridge')


if __name__ == '__main__':
    unittest.main()
