"""Desktop notification when a run finishes. Best effort: it never raises."""
import os
import shutil
import subprocess
import sys

_WINDOWS_TOAST = r"""
$ErrorActionPreference = 'Stop'
[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] | Out-Null
$t = [Windows.UI.Notifications.ToastNotificationManager]::GetTemplateContent([Windows.UI.Notifications.ToastTemplateType]::ToastText02)
$n = $t.GetElementsByTagName('text')
$n.Item(0).AppendChild($t.CreateTextNode($env:ORG_TITLE)) | Out-Null
$n.Item(1).AppendChild($t.CreateTextNode($env:ORG_MSG)) | Out-Null
$toast = [Windows.UI.Notifications.ToastNotification]::new($t)
$id = '{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\WindowsPowerShell\v1.0\powershell.exe'
[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier($id).Show($toast)
"""


def send(title, message):
    try:
        if sys.platform.startswith("win"):
            env = dict(os.environ, ORG_TITLE=title, ORG_MSG=message)    # passed as variables, never pasted into code
            r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", _WINDOWS_TOAST],
                               env=env, capture_output=True, timeout=20, creationflags=0x08000000)
            return r.returncode == 0
        if sys.platform == "darwin":
            script = f'display notification "{message}" with title "{title}"'
            return subprocess.run(["osascript", "-e", script], capture_output=True, timeout=10).returncode == 0
        if shutil.which("notify-send"):
            return subprocess.run(["notify-send", title, message], capture_output=True, timeout=10).returncode == 0
    except Exception:      # noqa: BLE001
        pass
    return False


def describe(stats, review_count):
    parts = []
    moved = stats["moved"]
    if moved:
        parts.append(f"{moved} file{'s' if moved != 1 else ''} moved")
    if review_count:
        parts.append(f"{review_count} subtitle{'s' if review_count != 1 else ''} to review")
    if stats["failed"]:
        parts.append(f"{stats['failed']} failed")
    return ", ".join(parts) or "Nothing to organize"
