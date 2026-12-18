"""Core engine: microphone -> voice detection -> Whisper (offline) -> wake word -> command -> action."""
import collections
import copy
import json
import os
import queue
import re
import threading
import time
import traceback
import webbrowser
from pathlib import Path
from urllib.parse import quote_plus

from rapidfuzz import fuzz

from app_index import AppIndex
from linguistics import Linguist
from matcher import Matcher, normalize, number_from_words
import writing
from nlp import Semantic, detect_intent, sim

os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")

BASE = Path(__file__).resolve().parent
CONFIG_PATH = BASE / "config.json"
COMMANDS_PATH = BASE / "commands.json"
LEXICON_PATH = BASE / "lexicon.json"

DEFAULT_CONFIG = {
    "wake_word": "jarvis",
    "wake_aliases": ["travis", "jarvas", "service"],
    "mode": "wake_word",              # wake_word | push_to_talk | always
    "push_to_talk_key": "f9",
    "toggle_hotkey": "ctrl+alt+j",    # pause / resume listening from anywhere
    "model": "small.en",              # tiny.en | base.en | small.en | distil-small.en | small (multilingual)
    "language": "en",                 # only used with multilingual models; null = auto
    "mic_device": None,               # null = Windows default microphone
    "speak_replies": True,
    "voice_rate": 185,
    "voice_volume": 1.0,
    "fuzzy_threshold": 80,            # 50-100: lower = more forgiving, higher = stricter
    "confirm_dangerous": True,
    "unknown_fallback": "say_sorry",  # say_sorry | web_search
    "follow_up_seconds": 7,
    "silence_ms": 700,
    "vad_aggressiveness": 2,          # 0-3: higher filters more background noise
    "beep": True,
    "n8n_webhook_url": "",            # e.g. http://localhost:5678/webhook/voice
    "numbers_keep_after_click": False,  # re-scan the screen after each click (chain clicks)
    "numbers_timeout": 60,             # seconds before number labels disappear
    "numbers_hotkey": "ctrl+alt+n",    # toggle number labels from the keyboard
    "linguistic_layer": True,          # phonology/morphology/syntax/semantics/pragmatics
    "suggest_threshold": 62,           # "did you mean...?" sensitivity (lower = suggests more)
    "auto_learn": True,                # remember corrections you confirm
    "dictation_silence_ms": 1000,      # longer pause before a dictated sentence is typed (fewer mid-sentence cuts)
    "dictation_punctuation": True,     # say comma / full stop / new line / bullet point
    "dictation_log": True,             # also save everything you dictate to Documents/voice_dictation.txt
    "semantic_matching": True,        # understands different wordings (needs fastembed)
    "semantic_threshold": 0.72,
    "apps": {}, "folders": {}, "websites": {},
}

NO = {"no", "nope", "nah", "cancel", "never mind", "neither", "none"}
YES = {"yes", "yeah", "yep", "yup", "sure", "confirm", "do it", "go ahead", "proceed", "ok", "okay"}
HALLUCINATIONS = {"you", "thank you", "thanks for watching", "bye", "thank you for watching", "so"}


def load_json(path, default):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return default
    except Exception:
        traceback.print_exc()
        return default


def save_json(path, data):
    tmp = str(path) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    os.replace(tmp, path)


def list_mics():
    try:
        import sounddevice as sd
        return [(i, d["name"]) for i, d in enumerate(sd.query_devices()) if d["max_input_channels"] > 0]
    except Exception:
        return []


class Engine:
    def __init__(self):
        self.events = queue.Queue()
        self.q = queue.Queue()        # raw audio frames
        self.utt_q = queue.Queue()    # utterances (audio arrays) or typed text
        self.tts_q = queue.Queue()
        self._tts_pending = 0
        self.model = None
        self.vad = None
        self.running = False
        self.paused = False
        self.dictating = False
        self.pending = None           # (command, args, time) waiting for yes/no
        self.awake_until = 0.0
        self.test_next = False
        self.last_unmatched = ""
        self.model_name = ""
        self.last_text = ""
        self.ling = Linguist()
        self.ctx = {}
        self.suggest = None
        self.flow = None
        self.last_typed = ""
        self.choice = None
        self.learn = None
        self.numbers, self.numbers_mode, self.numbers_until, self._num_timer = {}, "numbers", 0.0, None
        self.index = AppIndex(BASE / "apps_cache.json")
        self.semantic = Semantic(BASE / "models" / "embed")
        self.load_all()
        from actions import Actions
        self.actions = Actions(self)

    # ------------------------------------------------------------ config
    def load_all(self):
        cfg = copy.deepcopy(DEFAULT_CONFIG)
        cfg.update(load_json(CONFIG_PATH, {}))
        self.cfg = cfg
        self.commands = load_json(COMMANDS_PATH, [])
        self.ling.set_lexicon(load_json(LEXICON_PATH, {}))
        self.matcher = Matcher(self.commands)
        self.ling.rebuild(self.commands, self._names())
        self.prompt = self._build_prompt()

    def apply_config(self):
        """Call after cfg/commands were edited in memory (hot reload)."""
        self.matcher = Matcher(self.commands)
        self.ling.rebuild(self.commands, self._names())
        self.prompt = self._build_prompt()
        if self.semantic.model is not None:
            threading.Thread(target=self._safe_sem_build, daemon=True).start()
        if self.vad:
            try:
                self.vad.set_mode(int(self.cfg["vad_aggressiveness"]))
            except Exception:
                pass
        self.ready_status()

    def _names(self):
        n = []
        for k in ("apps", "folders", "websites"):
            n += list((self.cfg.get(k) or {}).keys())
        return n + list(self.index.apps.keys())

    def save_lexicon(self):
        save_json(LEXICON_PATH, self.ling.lex)
        self.ling._index()
        self.ling.rebuild(self.commands, self._names())

    def start_learn(self, word, n=3):
        """Pronunciation training: you say the word n times; every different way it is heard is saved."""
        self.learn = {"word": normalize(word), "left": n, "heard": [], "n": n}
        self.status(f'LEARNING "{word}": say it now (1 of {n})')

    def _learn_step(self, text):
        L = self.learn
        heard = normalize(text)
        L["heard"].append(heard)
        L["left"] -= 1
        self.log("heard", f'[LEARN] heard: "{heard or "(nothing)"}"')
        if L["left"] > 0:
            self.status(f'LEARNING "{L["word"]}": say it again ({L["n"] - L["left"] + 1} of {L["n"]})')
            return
        added = [h for h in dict.fromkeys(L["heard"]) if h and h != L["word"] and h not in self.ling.vocab]
        skipped = [h for h in dict.fromkeys(L["heard"]) if h in self.ling.vocab and h != L["word"]]
        if skipped:
            self.log("match", f'Skipped (already a command word, would cause mistakes): {", ".join(skipped)}')
        for h in added:
            self.ling.lex["pronunciations"][h] = L["word"]
        if added:
            self.save_lexicon()
            self.log("match", f'Learned: {", ".join(added)}  ->  "{L["word"]}"')
        else:
            self.log("match", f'"{L["word"]}" was always heard correctly. Nothing to learn.')
        self.learn = None
        self.emit("lexicon_changed", "")

    def save_config(self):
        save_json(CONFIG_PATH, self.cfg)
        self.apply_config()

    def save_commands(self):
        save_json(COMMANDS_PATH, self.commands)
        self.apply_config()

    def _build_prompt(self):
        """Vocabulary hint: makes Whisper far better at your app names and command words."""
        words = [self.cfg["wake_word"]] + list(self.ling.lex.get("terms") or [])[:50]
        for k in ("apps", "websites", "folders"):
            words += list((self.cfg.get(k) or {}).keys())[:25]
        for c in self.commands:
            if c.get("enabled", True) and c.get("phrases"):
                words.append(re.sub(r"\{\w+\}", "", c["phrases"][0]).strip())
        s = "Computer voice commands: " + ", ".join(dict.fromkeys(w for w in words if w))
        return s[:700]

    # ------------------------------------------------------------ events / logging
    def emit(self, kind, text):
        self.events.put((kind, text))

    def log(self, kind, text):
        self.emit(kind, text)

    def status(self, text):
        self.emit("status", text)

    def ready_status(self):
        if self.model is None:
            return
        if self.paused:
            self.status(f"Paused ({self.cfg['toggle_hotkey']} to resume)")
        elif self.flow:
            self.status("Resume helper: answer the question (say cancel to stop)")
        elif self.dictating:
            self.status("Dictating... say 'stop dictation' to finish")
        elif self.pending:
            self.status("Waiting for your answer: yes or no?")
        elif self.cfg["mode"] == "push_to_talk":
            self.status(f"Hold {self.cfg['push_to_talk_key'].upper()} and speak")
        elif self.cfg["mode"] == "always":
            self.status("Listening (no wake word)")
        else:
            self.status(f"Listening: say \"{self.cfg['wake_word']}\"")

    # ------------------------------------------------------------ lifecycle
    def start(self):
        self.running = True
        threading.Thread(target=self._tts_loop, daemon=True).start()
        threading.Thread(target=self._boot, daemon=True).start()

    def shutdown(self):
        self.running = False
        try:
            if getattr(self, "stream", None):
                self.stream.stop(); self.stream.close()
        except Exception:
            pass
        self.utt_q.put(None)
        self.tts_q.put(None)

    def _boot(self):
        try:
            self.status("Loading speech model (first start can take a minute on a hard disk)...")
            from faster_whisper import WhisperModel
            name = self.cfg["model"]
            try:
                self.model = WhisperModel(name, device="cpu", compute_type="int8",
                                          cpu_threads=4, download_root=str(BASE / "models"))
            except Exception as ex:
                self.log("error", f"Could not load model '{name}' ({ex}). Falling back to small.en")
                name = "small.en"
                self.model = WhisperModel(name, device="cpu", compute_type="int8",
                                          cpu_threads=4, download_root=str(BASE / "models"))
            self.model_name = name
            import sounddevice as sd
            self.stream = sd.RawInputStream(samplerate=16000, channels=1, dtype="int16", blocksize=480,
                                            device=self.cfg["mic_device"], callback=self._audio_cb)
            self.stream.start()
            threading.Thread(target=self._capture_loop, daemon=True).start()
            threading.Thread(target=self._stt_loop, daemon=True).start()
            try:
                import keyboard
                keyboard.add_hotkey(self.cfg["toggle_hotkey"], self.toggle_pause)
                keyboard.add_hotkey(self.cfg["numbers_hotkey"], self.toggle_numbers)
            except Exception as e:
                self.log("error", f"Global hotkey unavailable: {e}")
            self.ready_status()
            self.say("Assistant ready")
            threading.Thread(target=self.rescan_apps, daemon=True).start()
            if self.cfg.get("semantic_matching"):
                threading.Thread(target=self._load_semantic, daemon=True).start()
        except Exception:
            self.log("error", "Startup failed:\n" + traceback.format_exc())
            self.status("Startup failed. See the log.")

    def rescan_apps(self):
        try:
            n = self.index.refresh()
            self.ling.rebuild(self.commands, self._names())
            self.log("match", f"Found {n} installed apps on this PC (no manual paths needed)")
        except Exception:
            self.log("error", "App scan failed:\n" + traceback.format_exc())

    def _load_semantic(self):
        try:
            self.semantic.load(self.commands)
            self.log("match", "Semantic understanding ready (different wordings will work)")
        except Exception as ex:
            self.log("error", f"Semantic matching unavailable ({ex}). Rule-based language understanding is still active.")

    def _safe_sem_build(self):
        try:
            self.semantic.build(self.commands)
        except Exception:
            pass

    # ------------------------------------------------------------ on-screen numbers / names
    def show_numbers(self, mode="numbers"):
        try:
            from screen_labels import scan
        except Exception as ex:
            return f"Number labels need the uiautomation package ({ex})"
        self.status("Scanning the screen...")
        try:
            items, title = scan()
        except Exception as ex:
            self.log("error", f"Screen scan failed: {ex}")
            return "Sorry, I couldn't read that window"
        if "voice assistant" in (title or "").lower():
            return "Click the window you want to control first, then say show numbers."
        if not items:
            return "I couldn't find anything clickable in that window"
        self.numbers = {i["num"]: i for i in items}
        self.numbers_mode = mode
        self.numbers_until = time.time() + float(self.cfg["numbers_timeout"])
        labels = [{"x": i["left"], "y": i["top"],
                   "label": (f"{i['num']} {i['name'][:14]}" if (mode == "names" and i["name"]) else str(i["num"]))}
                  for i in items]
        self.emit("overlay_show", labels)
        if self._num_timer:
            self._num_timer.cancel()
        self._num_timer = threading.Timer(float(self.cfg["numbers_timeout"]), self.hide_numbers)
        self._num_timer.daemon = True
        self._num_timer.start()
        return f"{len(items)} items. Say a number" + (" or a name" if mode == "names" else "") + " to click."

    def hide_numbers(self):
        self.numbers = {}
        if self._num_timer:
            self._num_timer.cancel()
            self._num_timer = None
        self.emit("overlay_hide", "")

    def toggle_numbers(self):
        def work():
            if self.numbers:
                self.hide_numbers()
            else:
                self.say(self.show_numbers())
        threading.Thread(target=work, daemon=True).start()

    _SEL = re.compile(r"^(double click|right click|click on|click|select|tap|press|choose|open|hover over|hover|"
                      r"double|focus on|focus)\s+(.+)$")
    _HOMO = {"to": 2, "too": 2, "for": 4, "fore": 4, "won": 1, "ate": 8, "tu": 2}

    def handle_numbers(self, text):
        """While labels are showing: a bare number (or 'click 12', 'click save') acts on that item. True = handled."""
        if not self.numbers:
            return False
        if time.time() > self.numbers_until:
            self.hide_numbers()
            return False
        if any(fuzz.ratio(text, p) >= 85 for p in ("hide numbers", "hide names", "numbers off", "cancel", "never mind")):
            self.hide_numbers()
            return True
        if any(fuzz.ratio(text, p) >= 85 for p in ("show numbers", "refresh numbers", "update numbers", "refresh")):
            self.say(self.show_numbers("numbers"))
            return True
        if fuzz.ratio(text, "show names") >= 85:
            self.say(self.show_numbers("names"))
            return True
        act, rest, has_verb = "click", text, False
        mm = self._SEL.match(text)
        if mm:
            has_verb, rest = True, mm.group(2)
            v = mm.group(1)
            act = "double" if v.startswith("double") else "right" if v.startswith("right") else \
                "hover" if v.startswith("hover") else "click"
        rest = re.sub(r"^(?:number|no|item)\s+", "", rest.strip())
        n = self._HOMO.get(rest) if rest in self._HOMO else number_from_words(rest)
        item = self.numbers.get(n) if n is not None else None
        if n is None and (has_verb or self.numbers_mode == "names"):
            best, best_s = None, max(60, self.cfg["fuzzy_threshold"] - 15)
            for it in self.numbers.values():
                if it["name"]:
                    s = sim(rest, normalize(it["name"]))
                    if s >= best_s:
                        best, best_s = it, s
            item = best
        if not item:
            if n is not None:
                self.say(f"I don't see number {n}")
                return True
            return False
        self._act_on(item, act)
        return True

    def _act_on(self, item, act):
        self.log("match", f"{act} #{item['num']} {item['name'] or item['type']}")
        self.hide_numbers()
        time.sleep(0.2)
        pg = self.actions.pg
        x, y = item["cx"], item["cy"]
        try:
            if act == "double":
                pg.doubleClick(x, y)
            elif act == "right":
                pg.rightClick(x, y)
            elif act == "hover":
                pg.moveTo(x, y)
            else:
                pg.click(x, y)
        except Exception as ex:
            self.log("error", f"Click failed: {ex}")
            return
        if self.cfg.get("numbers_keep_after_click"):
            time.sleep(1.0)
            self.say(self.show_numbers(self.numbers_mode))

    # ------------------------------------------------------------ dictation
    def _type(self, s):
        self.actions.type_text(s)
        self.last_typed = s

    def _erase_last(self):
        n = len(self.last_typed)
        if n:
            pg = self.actions.pg
            old = pg.PAUSE
            pg.PAUSE = 0
            try:
                pg.press("backspace", presses=n, interval=0.003)
            finally:
                pg.PAUSE = old
        return n

    def dictate(self, raw, text):
        if any(fuzz.ratio(text, p) >= 80 for p in ("stop dictation", "end dictation", "stop typing", "stop dictating")):
            self.dictating = False
            self.say("Dictation off")
            return
        if text in ("scratch that", "delete that", "undo that", "remove that"):
            self._erase_last()
            self.last_typed = ""
            return
        m = re.match(r"^correct\s+(.+?)\s+(?:to|with)\s+(.+)$", text)
        if m and self.last_typed:
            wrong, right = m.group(1), m.group(2)
            mr = re.match(r"^\s*correct\s+(.+?)\s+(?:to|with)\s+(.+?)[\s.!?]*$", raw, re.I)
            if mr:
                right = mr.group(2)                      # keep your capital letters, e.g. PySpark
            new, n = re.subn(re.escape(wrong), right, self.last_typed, flags=re.I)
            if n:
                self._erase_last()
                self._type(new)
                if self.cfg.get("auto_learn", True) and wrong not in self.ling.vocab:
                    self.ling.lex["pronunciations"][wrong] = right
                    self.save_lexicon()
                    self.log("match", f'Learned: "{wrong}" -> "{right}" (fixed automatically from now on)')
                else:
                    self.log("match", f'Corrected "{wrong}" -> "{right}" (not saved: "{wrong}" is a normal command word)')
                return
        t = self.ling.apply_library(raw.strip())
        if self.cfg.get("dictation_punctuation", True):
            t = writing.punctuate(t)
        out = t if t.endswith("\n") else t + " "
        self._type(out)
        if self.cfg.get("dictation_log", True):
            try:
                p = Path.home() / "Documents" / "voice_dictation.txt"
                p.parent.mkdir(parents=True, exist_ok=True)
                with open(p, "a", encoding="utf-8") as f:
                    f.write(out)
            except Exception:
                pass

    # ------------------------------------------------------------ resume helper
    def start_resume(self):
        self.flow = {"step": 0, "data": {}, "retry": False}
        self.ready_status()
        return writing.RESUME_QUESTIONS[0]

    def flow_step(self, raw):
        f, t = self.flow, normalize(raw)
        if t in ("cancel", "stop", "never mind", "quit") or fuzz.ratio(t, "cancel") >= 85:
            self.flow = None
            self.say("Cancelled")
            return
        text = self.ling.apply_library(raw).strip()
        skip = t in ("skip", "none", "no", "nothing", "pass", "next")
        step = f["step"]
        if step == 0 and skip:
            self.say(writing.RESUME_QUESTIONS[0])
            return
        if step == 3 and not skip and not writing.has_metric(text) and not f["retry"]:
            f["retry"] = True
            self.say("I don't hear a number. Add how much, how many, how fast, or a percent. Or say skip.")
            return
        f["data"][("action", "goal", "tools", "result")[step]] = "" if skip else text
        f["step"] += 1
        if f["step"] < 4:
            self.say(writing.RESUME_QUESTIONS[f["step"]])
            return
        self.flow = None
        variants = writing.compose(**f["data"])
        for i, v in enumerate(variants[1:], 2):
            self.log("assistant", f"Option {i}: {v}")
        try:
            import pyperclip
            pyperclip.copy(variants[0])
        except Exception:
            pass
        try:
            p = Path.home() / "Documents" / "resume_bullets.txt"
            p.parent.mkdir(parents=True, exist_ok=True)
            with open(p, "a", encoding="utf-8") as fh:
                fh.write("\n".join("- " + v for v in variants) + "\n\n")
        except Exception:
            pass
        tip = "" if writing.has_metric(f["data"].get("result", "")) else " Tip: add a number to make it stronger."
        self.say(f"Here is your bullet: {variants[0]}. Copied. Say paste to insert it.{tip}")

    def start_test(self):
        self.test_next = True
        self.status("TEST: say a sentence now...")

    # ------------------------------------------------------------ pause
    def set_paused(self, value):
        self.paused = value
        self._drain()
        self.ready_status()

    def toggle_pause(self):
        self.set_paused(not self.paused)

    # ------------------------------------------------------------ audio capture
    @property
    def speaking(self):
        return self._tts_pending > 0

    def _drain(self):
        try:
            while True:
                self.q.get_nowait()
        except queue.Empty:
            pass

    def _audio_cb(self, indata, frames, t, status):
        if not self.paused and not self.speaking:
            self.q.put(bytes(indata))

    def _capture_loop(self):
        import webrtcvad
        self.vad = webrtcvad.Vad(int(self.cfg["vad_aggressiveness"]))
        FRAME_MS = 30
        ring = collections.deque(maxlen=10)
        voiced, trig, silence = [], False, 0
        ptt_buf, ptt_on = [], False
        while self.running:
            try:
                frame = self.q.get(timeout=0.3)
            except queue.Empty:
                continue
            if self.paused or self.speaking:
                ring.clear(); voiced, trig, silence, ptt_buf, ptt_on = [], False, 0, [], False
                continue
            try:
                if self.cfg["mode"] == "push_to_talk":
                    import keyboard
                    if keyboard.is_pressed(self.cfg["push_to_talk_key"]):
                        if not ptt_on:
                            self.status("Recording..."); ptt_on = True
                        ptt_buf.append(frame)
                    elif ptt_on:
                        self._emit_audio(ptt_buf); ptt_buf, ptt_on = [], False
                    continue
                is_sp = self.vad.is_speech(frame, 16000)
            except Exception:
                continue
            if not trig:
                ring.append((frame, is_sp))
                if len(ring) == ring.maxlen and sum(1 for _, s in ring if s) > 0.7 * ring.maxlen:
                    trig, voiced, silence = True, [f for f, _ in ring], 0
                    ring.clear()
                    self.status("Hearing you...")
            else:
                voiced.append(frame)
                silence = 0 if is_sp else silence + FRAME_MS
                sil = int(self.cfg["dictation_silence_ms"]) if self.dictating else int(self.cfg["silence_ms"])
                if silence >= sil or len(voiced) * FRAME_MS > (25000 if self.dictating else 15000):
                    self._emit_audio(voiced)
                    voiced, trig, silence = [], False, 0

    def _emit_audio(self, frames):
        import numpy as np
        pcm = np.frombuffer(b"".join(frames), dtype=np.int16).astype(np.float32) / 32768.0
        if len(pcm) < 16000 * 0.35:
            self.ready_status(); return
        self.utt_q.put(pcm)

    # ------------------------------------------------------------ speech to text
    def transcribe(self, pcm):
        import numpy as np
        peak = float(np.abs(pcm).max()) if len(pcm) else 0.0
        if peak < 0.01:
            return ""
        if peak < 0.3:                      # quiet microphone: boost
            pcm = pcm * min(0.5 / peak, 8.0)
        model = self.cfg["model"]
        lang = "en" if (self.model_name or model).endswith(".en") else (self.cfg.get("language") or None)
        segs, _ = self.model.transcribe(
            pcm, language=lang, beam_size=5, temperature=0.0, condition_on_previous_text=False,
            initial_prompt=self.prompt, no_speech_threshold=0.5, log_prob_threshold=-1.0)
        text = " ".join(s.text.strip() for s in segs if s.no_speech_prob < 0.6).strip()
        if normalize(text) in HALLUCINATIONS:
            return ""
        w = text.lower().split()
        if len(w) >= 8 and len(set(w)) / len(w) < 0.35:   # "open, open, open..." loops = noise, not speech
            return ""
        if len(w) > 40:
            return ""
        return text

    def _stt_loop(self):
        while self.running:
            item = self.utt_q.get()
            if item is None:
                break
            try:
                if isinstance(item, str):
                    self.log("heard", item)
                    self.handle_text(item, typed=True)
                else:
                    self.status("Transcribing...")
                    import numpy as np
                    peak = float(np.abs(item).max())
                    text = self.transcribe(item)
                    if self.learn:
                        self._learn_step(text)
                    elif self.test_next:
                        self.test_next = False
                        hint = "  (level very low: raise the mic volume or move closer)" if peak < 0.05 else ("  (TOO LOUD, distorted: lower the mic volume to about 60-70%)" if peak > 0.95 else "")
                        self.log("heard", f"[TEST] heard: \"{text or '(nothing)'}\"   mic level {peak:.0%}{hint}")
                    elif text:
                        self.log("heard", text)
                        self.handle_text(text)
            except Exception:
                self.log("error", traceback.format_exc())
            finally:
                self.ready_status()

    def submit_text(self, text):
        """Run a typed command (used by the test box in the window)."""
        if text.strip():
            self.utt_q.put(text.strip())

    # ------------------------------------------------------------ decisions
    def strip_wake(self, text):
        """Return the words after the wake word, '' if only the wake word, None if absent."""
        words = text.split()
        names = [self.cfg["wake_word"]] + list(self.cfg.get("wake_aliases") or [])
        for w in filter(None, (normalize(n) for n in names)):
            n = len(w.split())
            for i in range(0, min(3, len(words) - n + 1)):
                if fuzz.ratio(" ".join(words[i:i + n]), w) >= 80:
                    return " ".join(words[i + n:])
        return None

    def handle_text(self, raw, typed=False):
        text = normalize(raw)
        if not text:
            return
        now = time.time()

        if self.flow:
            self.flow_step(raw)
            return
        if self.dictating:
            self.dictate(raw, text)
            return

        if self.suggest:
            cmd, args, heard, t0 = self.suggest
            self.suggest = None
            if now - t0 < 15 and text in YES:
                if self.cfg.get("auto_learn", True) and heard not in cmd.get("phrases", []):
                    cmd.setdefault("phrases", []).append(heard)
                    self.save_commands()
                    self.log("match", f'Learned: "{heard}" now triggers "{cmd["name"]}"')
                self.dispatch(cmd, args, "confirmed suggestion")
                return
            if text in NO:
                self.say("OK")
                return
        if self.choice:
            opts, target, t0 = self.choice
            self.choice = None
            idx = None
            if text in ("first", "one", "1"):
                idx = 0
            elif text in ("second", "two", "2", "to"):
                idx = 1
            elif text in NO:
                self.say("OK")
                return
            else:
                scored = sorted(((sim(text, normalize(o[0])), i) for i, o in enumerate(opts)), reverse=True)
                if scored and scored[0][0] >= 65:
                    idx = scored[0][1]
            if idx is not None and idx < len(opts) and now - t0 < 20:
                name, kind, val = opts[idx]
                if self.cfg.get("auto_learn", True) and target and normalize(target) != normalize(name):
                    self.ling.lex.setdefault("choices", {})[normalize(target)] = name
                    self.save_lexicon()
                    self.log("match", f'Learned: "{target}" -> "{name}"')
                self.say(self.actions.open_candidate(kind, val, name) or f"I couldn't open {name}")
                return
        if self.pending:
            cmd, args, t0 = self.pending
            self.pending = None
            if now - t0 < 15 and text in YES:
                self.execute(cmd, args)
            else:
                self.say("Cancelled")
            return

        if self.handle_numbers(text):
            return

        mode = self.cfg["mode"]
        cmd_text = text
        if mode == "wake_word" and not typed:
            rest = self.strip_wake(text)
            if rest is None:
                if now < self.awake_until:
                    cmd_text = text
                else:
                    self.log("ignored", f"(no wake word) {raw}")
                    return
            elif rest == "":
                self.awake_until = now + float(self.cfg["follow_up_seconds"])
                self._beep()
                self.say("Yes?")
                return
            else:
                cmd_text = rest
        self.awake_until = 0.0
        self.run_command(cmd_text, raw)

    def ask_choice(self, options, target):
        """options: [(name, kind, value), ...]"""
        self.choice = (options, target, time.time())
        self.say("Did you mean " + " or ".join(o[0] for o in options) + "?")
        return None

    def command_by_name(self, name):
        for c in self.commands:
            if c.get("enabled", True) and c["name"] == name:
                return c
        return None

    def run_command(self, cmd_text, raw):
        self.last_text = cmd_text
        L, thr = self.ling, self.cfg["fuzzy_threshold"]
        lang = self.cfg.get("linguistic_layer", True)
        text, raw2 = L.apply_library(cmd_text), L.apply_library(raw)
        if text != cmd_text:
            self.log("match", f'pronunciation library: "{cmd_text}" -> "{text}"')
        if lang:
            act = L.pragmatics(text, self.ctx)
            if act and act[0] == "repeat" and self.ctx.get("cmd"):
                self.dispatch(self.ctx["cmd"], self.ctx.get("args", {}), "repeat last command")
                return
            if act and act[0] == "rewrite":
                self.log("match", f'context: "{text}" -> "{act[1]}"')
                text = raw2 = act[1]
        if lang and L.is_negated(text):
            self.log("match", "negation understood: doing nothing")
            self.say("Okay, I won't")
            return
        m = self.matcher.match(text, raw2, thr)
        if m:
            cmd, args, score = m
            self.dispatch(cmd, args, f"{cmd['name']}  ({score:.0f}%)" + (f"  {args}" if args else ""))
            return
        if lang:
            def try_meaning(t, label):
                ind = L.indirect(t)                       # pragmatics first: "too quiet" means louder
                cmd = self.command_by_name(ind) if ind else None
                if cmd:
                    self.dispatch(cmd, {}, f"implied request: {cmd['name']}")
                    return True
                r = L.interpret(t)
                cmd = self.command_by_name(r[0]) if r else None
                if cmd:
                    self.dispatch(cmd, r[1], f"{label}: {cmd['name']}" + (f"  {r[1]}" if r[1] else ""))
                    return True
                return False
            if try_meaning(text, "meaning"):
                return
            snapped = L.snap(text)
            if snapped != text:
                m = self.matcher.match(snapped, snapped, thr)
                if m:
                    self.log("match", f'sound-alike: heard "{text}", understood "{snapped}"')
                    self.dispatch(m[0], m[1], f"{m[0]['name']}  ({m[2]:.0f}%)" + (f"  {m[1]}" if m[1] else ""))
                    return
                if try_meaning(snapped, "sound-alike + meaning"):
                    self.log("match", f'(heard "{text}", understood "{snapped}")')
                    return
            orig, text = text, snapped
        if self.nlp_fallback(text):
            return
        if lang:
            sug = L.suggest(text, float(self.cfg.get("suggest_threshold", 62)))
            if sug:
                cmd, phrase, score = sug
                self.suggest = (cmd, {}, text, time.time())
                self.log("match", f'closest command: "{phrase}" ({score:.0f}%)')
                self.say(f'Did you mean "{phrase}"? Say yes or no.')
                return
        text = locals().get("orig", text)
        self.last_unmatched = text
        if self.cfg["unknown_fallback"] == "n8n" and text:
            self.log("match", "Not a built-in command: sending to n8n")
            self.say(self.actions.do_n8n(None, {"text": raw}))
        elif self.cfg["unknown_fallback"] == "web_search" and text:
            webbrowser.open("https://www.google.com/search?q=" + quote_plus(text))
            self.say("I don't know that one, so I searched the web")
        else:
            self.say("Sorry, I didn't understand: " + text)

    def dispatch(self, cmd, args, label):
        self.log("match", label)
        self.ctx.update(cmd=cmd, args=args)
        if cmd.get("confirm") and self.cfg["confirm_dangerous"]:
            self.pending = (cmd, args, time.time())
            self.say(f"Are you sure you want to {cmd['name'].lower()}? Say yes or no.")
            return
        self.execute(cmd, args)

    def nlp_fallback(self, text):
        """No exact phrase matched: understand by intent + entity, then by meaning."""
        words = text.split()
        intent = detect_intent(text)
        cands = self.actions.candidates(text, 1)
        if cands and (intent or (len(words) <= 3 and cands[0][0] >= 90)):
            intent = intent or "open"
            score, kind, val, name = cands[0]
            self.log("match", f"NLP: intent={intent}, app/site='{name}' ({score:.0f}%)")
            try:
                fn = self.actions.do_open_target if intent == "open" else self.actions.do_close_app
                reply = fn(name, {})
            except Exception as ex:
                self.log("error", f"{intent} {name} failed: {ex}")
                reply = "Sorry, that failed"
            if reply:
                self.say(reply)
            return True
        if self.cfg.get("semantic_matching") and self.semantic.ready:
            try:
                r = self.semantic.match(text)
            except Exception:
                r = None
            if r and r[1] >= float(self.cfg["semantic_threshold"]):
                self.dispatch(r[0], {}, f"{r[0]['name']}  (meaning match {r[1]:.2f})")
                return True
        return False

    def execute(self, cmd, args):
        try:
            reply = self.actions.run(cmd.get("action", {}), args)
        except Exception as e:
            self.log("error", f"{cmd['name']} failed: {e}")
            self.say("Sorry, that action failed")
            return
        if cmd.get("reply"):
            from actions import fill
            reply = fill(cmd["reply"], args)
        if reply:
            self.say(reply)

    # ------------------------------------------------------------ speech output
    def _beep(self):
        if self.cfg.get("beep"):
            try:
                import winsound
                winsound.Beep(1000, 90)
            except Exception:
                pass

    def say(self, text):
        self.log("assistant", text)
        if self.cfg["speak_replies"] and self.running:
            self._tts_pending += 1
            self.tts_q.put(text)

    def _tts_loop(self):
        while True:
            text = self.tts_q.get()
            if text is None:
                break
            try:
                import pyttsx3
                eng = pyttsx3.init()
                eng.setProperty("rate", int(self.cfg["voice_rate"]))
                eng.setProperty("volume", float(self.cfg["voice_volume"]))
                eng.say(text)
                eng.runAndWait()
                eng.stop()
            except Exception as e:
                self.log("error", f"Speech output failed: {e}")
            finally:
                time.sleep(0.25)
                self._drain()
                self._tts_pending = max(0, self._tts_pending - 1)
