"""Finds the apps installed on this PC (Start menu + Store apps) so no paths need typing."""
import json
import os
import subprocess
from pathlib import Path

SKIP = ("uninstall", "readme", "release notes", "documentation", "license", "manual", "help", "website", "visit ")
NOWIN = getattr(subprocess, "CREATE_NO_WINDOW", 0)


class AppIndex:
    def __init__(self, cache_path):
        self.path = Path(cache_path)
        self.apps = {}
        try:
            self.apps = json.loads(self.path.read_text(encoding="utf-8"))
        except Exception:
            pass

    def refresh(self):
        found = {}
        roots = [Path(os.environ.get("ProgramData", "")) / "Microsoft/Windows/Start Menu/Programs",
                 Path(os.environ.get("APPDATA", "")) / "Microsoft/Windows/Start Menu/Programs"]
        for root in roots:
            if not root.is_dir():
                continue
            for p in root.rglob("*.lnk"):
                name = p.stem.lower().strip()
                if name and not any(s in name for s in SKIP):
                    found.setdefault(name, str(p))
        try:  # Microsoft Store / UWP apps (Settings, Calculator, Photos, WhatsApp from Store...)
            ps = ("[Console]::OutputEncoding=[Text.Encoding]::UTF8; "
                  "Get-StartApps | Select-Object Name,AppID | ConvertTo-Json -Compress")
            r = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True,
                               timeout=90, creationflags=NOWIN)
            data = json.loads(r.stdout.decode("utf-8", "replace") or "[]")
            if isinstance(data, dict):
                data = [data]
            for a in data:
                name = str(a.get("Name", "")).lower().strip()
                if name and a.get("AppID") and not any(s in name for s in SKIP):
                    found.setdefault(name, "shell:AppsFolder\\" + a["AppID"])
        except Exception:
            pass
        if found:
            self.apps = found
            try:
                self.path.write_text(json.dumps(found, indent=1), encoding="utf-8")
            except Exception:
                pass
        return len(self.apps)
