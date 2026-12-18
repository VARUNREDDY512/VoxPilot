"""All the things the assistant can DO. Each action type is a do_<type> method."""
import ctypes
import datetime
import json
import urllib.request
import os
import re
import shutil
import subprocess
import time
import webbrowser
from pathlib import Path
from urllib.parse import quote_plus

from rapidfuzz import fuzz, process

from matcher import parse_number
from nlp import entity_score

VK = {"mute": 0xAD, "down": 0xAE, "up": 0xAF, "next": 0xB0, "prev": 0xB1, "play_pause": 0xB3}
KEY_ALIASES = {"page down": "pagedown", "page up": "pageup", "escape": "esc", "control": "ctrl",
               "windows": "win", "return": "enter", "back space": "backspace",
               "caps lock": "capslock", "print screen": "printscreen", "arrow up": "up",
               "arrow down": "down", "arrow left": "left", "arrow right": "right"}
PROTECTED = {"explorer.exe", "winlogon.exe", "csrss.exe", "svchost.exe", "system", "explorer", "python", "pythonw",
             "python3", "svchost", "winlogon", "csrss", "dwm", "lsass", "services"}
NOWIN = getattr(subprocess, "CREATE_NO_WINDOW", 0)
KNOWN = {
    "chrome.exe": [r"%ProgramFiles%\Google\Chrome\Application\chrome.exe",
                   r"%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe",
                   r"%LocalAppData%\Google\Chrome\Application\chrome.exe"],
    "msedge.exe": [r"%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe",
                   r"%ProgramFiles%\Microsoft\Edge\Application\msedge.exe"],
    "firefox.exe": [r"%ProgramFiles%\Mozilla Firefox\firefox.exe", r"%ProgramFiles(x86)%\Mozilla Firefox\firefox.exe"],
}


def fill(s, args, quote=False):
    def rep(m):
        v = str(args.get(m.group(1), ""))
        return quote_plus(v) if quote else v
    return re.sub(r"\{(\w+)\}", rep, s or "")


def tap_vk(code, times=1):
    for _ in range(times):
        ctypes.windll.user32.keybd_event(code, 0, 0, 0)
        ctypes.windll.user32.keybd_event(code, 0, 2, 0)
        time.sleep(0.004)


class Actions:
    def __init__(self, engine):
        self.e = engine

    @property
    def cfg(self):
        return self.e.cfg

    @property
    def pg(self):
        import pyautogui
        pyautogui.PAUSE = 0.02
        return pyautogui

    # ------------------------------------------------------------ dispatcher
    def run(self, action, args):
        t = action.get("type")
        fn = getattr(self, "do_" + str(t), None)
        if not fn:
            return f"Unknown action type {t}"
        return fn(action.get("value"), args)

    # ------------------------------------------------------------ launching
    def _clean(self, target):
        t = (target or "").lower().strip(" .,!?")
        t = re.sub(r"^(?:the|my)\s+", "", t)
        return re.sub(r"\s+(?:app|application|folder|website|site|program|window)$", "", t).strip()

    def candidates(self, text, limit=4):
        """Rank everything I know (your shortcuts first, then apps found on this PC) against what you said."""
        cut = max(50, self.cfg["fuzzy_threshold"] - 5)
        out = []
        for kind in ("apps", "folders", "websites"):
            for name, val in (self.cfg.get(kind) or {}).items():
                s = entity_score(text, name) + 3
                if s >= cut:
                    out.append((s, kind, val, name))
        for name, val in self.e.index.apps.items():
            s = entity_score(text, name)
            if s >= cut:
                out.append((s, "found", val, name))
        out.sort(key=lambda x: -(x[0] + 6 * len(str(x[3]).split())))   # longer, more specific names win
        seen, res = set(), []
        for c in out:
            if str(c[2]).lower() not in seen:
                seen.add(str(c[2]).lower()); res.append(c)
        return res[:limit]

    def _app_paths(self, exe):
        try:
            import winreg
            for hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
                try:
                    with winreg.OpenKey(hive, "SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\App Paths\\" + exe) as k:
                        v = winreg.QueryValueEx(k, "")[0].strip('"')
                        if os.path.exists(v):
                            return v
                except OSError:
                    continue
        except ImportError:
            pass
        return None

    def launch(self, val):
        """Try several ways to start something. Returns (ok, error_text)."""
        v = os.path.expandvars(os.path.expanduser(str(val).strip()))
        if v.lower().startswith(("http://", "https://")):
            webbrowser.open(v)
            return True, ""
        tries = [v]
        base = os.path.basename(v).lower()
        if base.endswith(".exe") and not os.path.isabs(v):
            w = shutil.which(v)
            if w:
                tries.append(w)
            p = self._app_paths(base)
            if p:
                tries.append(p)
            tries += [os.path.expandvars(k) for k in KNOWN.get(base, []) if os.path.exists(os.path.expandvars(k))]
        err = "not found"
        for t in tries:
            try:
                os.startfile(t)
                return True, ""
            except OSError as ex:
                err = str(ex)
        if " " in v:  # "program arguments" style command
            r = subprocess.run(["cmd", "/c", "start", "", v], capture_output=True, creationflags=NOWIN)
            if r.returncode == 0:
                return True, ""
        return False, err

    def _start_menu_search(self, name):
        pg = self.pg
        pg.press("win")
        time.sleep(1.0)
        pg.write(name, interval=0.04)
        time.sleep(1.8)
        pg.press("enter")

    def open_candidate(self, kind, val, name):
        if kind == "websites":
            webbrowser.open(val)
            self.e.ctx["entity"] = name
            return f"Opening {name}"
        ok, err = self.launch(val)
        if ok:
            self.e.ctx["entity"] = name
            return f"Opening {name}"
        self.e.log("error", f"Could not start '{name}' ({val}): {err}")
        return None

    def do_open_target(self, value, args):
        target = self._clean(value or args.get("target", ""))
        if not target:
            return "What should I open?"
        cands = self.candidates(target)
        pref = (self.e.ling.lex.get("choices") or {}).get(target)      # a past "did you mean" answer
        if pref:
            cands = [c for c in cands if c[3] == pref] or cands
        elif (len(cands) > 1 and cands[0][0] < 97 and cands[1][0] >= cands[0][0] - 4
                and cands[0][3] != cands[1][3]):          # pragmatics: two equally likely apps -> ask
            return self.e.ask_choice([(c[3], c[1], c[2]) for c in cands[:2]], target)
        for score, kind, val, name in cands:
            r = self.open_candidate(kind, val, name)
            if r:
                return r
        if cands:
            return f"I found {cands[0][3]} but Windows would not start it"
        self.e.log("error", f"'{target}' is not in my shortcuts or the {len(self.e.index.apps)} apps I found. Trying Start menu search.")
        self._start_menu_search(target)
        return f"I don't know {target}, trying the Start menu"

    def do_close_app(self, value, args):
        import psutil
        target = self._clean(value or args.get("target", ""))
        if target in ("it", "that", "this", "them"):
            target = self.e.ctx.get("entity", "")
        if not target:
            return "What should I close?"
        procs = {}
        for p in psutil.process_iter(["name"]):
            n = (p.info.get("name") or "").lower()
            n = n[:-4] if n.endswith(".exe") else n
            if n and (n + ".exe") not in PROTECTED and n not in PROTECTED:
                procs.setdefault(n, []).append(p)
        pick = None
        for s, kind, val, name in self.candidates(target, 3):          # known exe names first
            b = os.path.basename(str(val)).lower()
            b = b[:-4] if b.endswith(".exe") else b
            if b in procs:
                pick = b
                break
        if not pick:
            scored = sorted(((entity_score(target, n), n) for n in procs), reverse=True)
            if scored and scored[0][0] >= 85:
                pick = scored[0][1]
        if not pick:
            return f"I couldn't find {target} running"
        for p in procs[pick]:
            try:
                p.terminate()
            except Exception:
                pass
        psutil.wait_procs(procs[pick], timeout=2)
        for p in procs[pick]:
            try:
                if p.is_running():
                    p.kill()
            except Exception:
                pass
        return f"Closed {target}"

    def do_url(self, value, args):
        webbrowser.open(fill(value, args, quote=True))
        return None

    def do_run(self, value, args):
        subprocess.Popen(fill(value, args), shell=True)
        return None

    # ------------------------------------------------------------ keyboard / mouse
    def do_hotkey(self, value, args):
        keys = [KEY_ALIASES.get(k.strip(), k.strip()) for k in fill(value, args).lower().split("+") if k.strip()]
        self.pg.hotkey(*keys)
        return None

    def do_press_key(self, value, args):
        k = (fill(value, args) if value else args.get("key", "")).lower().strip(" .,!?")
        k = KEY_ALIASES.get(k, k)
        if not k:
            return "Which key?"
        self.pg.press(k)
        return None

    def type_text(self, text):
        import pyperclip
        pyperclip.copy(text)
        self.pg.hotkey("ctrl", "v")
        time.sleep(0.15)

    def do_type(self, value, args):
        self.type_text(fill(value or "{text}", args))
        return None

    def do_n8n(self, value, args):
        """POST what you said to an n8n Webhook node. If the workflow answers {"reply": "..."} it is spoken."""
        url = (value or self.cfg.get("n8n_webhook_url") or "").strip()
        if not url:
            return "No n8n webhook address is set. Add it in Settings."
        body = json.dumps({"text": args.get("text") or self.e.last_text, "args": args,
                           "source": "voice-assistant"}).encode("utf-8")
        req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=15) as r:
                data = r.read().decode("utf-8", "replace")
        except Exception as ex:
            self.e.log("error", f"n8n call failed: {ex}")
            return "I couldn't reach n8n. Is it running?"
        try:
            reply = json.loads(data).get("reply")
        except Exception:
            reply = None
        return reply or "Sent to n8n"

    def do_speak(self, value, args):
        return fill(value, args)

    def do_wait(self, value, args):
        time.sleep(float(value or 1))
        return None

    def do_sequence(self, value, args):
        for step in value or []:
            self.run(step, args)
        return None

    # ------------------------------------------------------------ built-in system operations
    def do_system(self, value, args):
        fn = getattr(self, "op_" + str(value), None)
        if not fn:
            return f"Unknown system operation {value}"
        return fn(args)

    def op_volume_up(self, a):
        n = parse_number(a.get("number")) or 10
        tap_vk(VK["up"], max(1, n // 2)); return None

    def op_volume_down(self, a):
        n = parse_number(a.get("number")) or 10
        tap_vk(VK["down"], max(1, n // 2)); return None

    def op_mute(self, a):
        tap_vk(VK["mute"]); return None

    def op_set_volume(self, a):
        n = parse_number(a.get("number"))
        if n is None:
            return "What volume level?"
        n = max(0, min(100, n))
        tap_vk(VK["down"], 50)
        tap_vk(VK["up"], round(n / 2))
        return f"Volume {n} percent"

    def op_play_pause(self, a):
        tap_vk(VK["play_pause"]); return None

    def op_next_track(self, a):
        tap_vk(VK["next"]); return None

    def op_prev_track(self, a):
        tap_vk(VK["prev"]); return None

    def op_lock(self, a):
        ctypes.windll.user32.LockWorkStation(); return None

    def op_sleep(self, a):
        subprocess.Popen("rundll32.exe powrprof.dll,SetSuspendState 0,1,0", shell=True); return "Going to sleep"

    def op_shutdown(self, a):
        subprocess.Popen("shutdown /s /t 10", shell=True)
        return "Shutting down in ten seconds. Say cancel shutdown to stop."

    def op_restart(self, a):
        subprocess.Popen("shutdown /r /t 10", shell=True)
        return "Restarting in ten seconds. Say cancel shutdown to stop."

    def op_cancel_shutdown(self, a):
        subprocess.Popen("shutdown /a", shell=True); return "Cancelled"

    def op_screenshot(self, a):
        folder = Path.home() / "Pictures" / "Screenshots"
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / datetime.datetime.now().strftime("voice_%Y%m%d_%H%M%S.png")
        self.pg.screenshot().save(str(path))
        return "Screenshot saved in your Pictures folder"

    def op_empty_recycle_bin(self, a):
        subprocess.Popen(["powershell", "-NoProfile", "-Command", "Clear-RecycleBin -Force"],
                         creationflags=0x08000000)
        return "Emptying the recycle bin"

    def op_time(self, a):
        return "It is " + datetime.datetime.now().strftime("%I:%M %p").lstrip("0")

    def op_date(self, a):
        return "Today is " + datetime.datetime.now().strftime("%A, %d %B %Y")

    def op_system_status(self, a):
        import psutil
        cpu = psutil.cpu_percent(interval=0.6)
        ram = psutil.virtual_memory().percent
        disk = psutil.disk_usage(os.environ.get("SystemDrive", "C:") + "\\").percent
        return f"CPU is at {cpu:.0f} percent, memory {ram:.0f} percent, system drive {disk:.0f} percent full"

    def op_scroll_down(self, a):
        self.pg.scroll(-600); return None

    def op_scroll_up(self, a):
        self.pg.scroll(600); return None

    def op_click(self, a):
        self.pg.click(); return None

    def op_double_click(self, a):
        self.pg.doubleClick(); return None

    def op_right_click(self, a):
        self.pg.rightClick(); return None

    def op_note(self, a):
        text = a.get("text", "").strip()
        if not text:
            return "What should I note?"
        path = Path.home() / "Documents" / "voice_notes.txt"
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "a", encoding="utf-8") as f:
            f.write(datetime.datetime.now().strftime("[%Y-%m-%d %H:%M] ") + text + "\n")
        return "Noted"

    def op_start_dictation(self, a):
        self.e.dictating = True
        return "Dictation on. Say stop dictation when you are done."

    def op_stop_listening(self, a):
        self.e.set_paused(True)
        return f"Paused. Press {self.cfg['toggle_hotkey']} to wake me up."

    def op_show_numbers(self, a):
        return self.e.show_numbers("numbers")

    def op_show_names(self, a):
        return self.e.show_numbers("names")

    def op_hide_numbers(self, a):
        self.e.hide_numbers(); return None

    def op_start_resume(self, a):
        return self.e.start_resume()

    def op_improve_bullet(self, a):
        import writing
        bullet, tips = writing.improve(a.get("text", ""))
        try:
            import pyperclip
            pyperclip.copy(bullet)
        except Exception:
            pass
        self.e.log("assistant", "Improved: " + bullet)
        return "Improved and copied. " + (tips[0] if tips else "Looks strong.")

    def op_metric_ideas(self, a):
        import writing
        for i in writing.METRIC_IDEAS:
            self.e.log("assistant", i)
        return "Think about time saved, money saved or earned, scale, quality, and frequency. See the log for examples."

    def op_help(self, a):
        n = sum(1 for c in self.e.commands if c.get("enabled", True))
        return f"I know {n} commands. See the Commands tab or the user guide for the full list."

    def op_quit(self, a):
        self.e.emit("quit", "")
        return "Goodbye"
