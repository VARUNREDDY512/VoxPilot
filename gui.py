"""Window: live log, command editor, shortcuts editor, settings, user guide."""
import queue
import tkinter as tk
from tkinter import messagebox, scrolledtext, ttk

from engine import BASE, list_mics

HINTS = {
    "open_target": "Opens an app / folder / website from the Shortcuts tab. Value is optional: empty = use what you said ({target}).",
    "close_app": "Closes a running app. Value optional: empty = use what you said ({target}).",
    "url": "Opens a web address. Value = URL. Use {query} for spoken words, e.g. https://www.google.com/search?q={query}",
    "run": "Runs any Windows command or program. Value = command, e.g. notepad.exe C:\\todo.txt",
    "hotkey": "Presses a key combination. Value = keys joined with +, e.g. ctrl+shift+esc or win+d",
    "press_key": "Presses one key. Value optional: empty = the key you said ({key}). e.g. enter, tab, f5",
    "type": "Types text into the active window. Value = text; use {text} for the words you said.",
    "speak": "Just talks back. Value = what to say (you can use {placeholders}).",
    "wait": "Pauses (for macros). Value = seconds, e.g. 2",
    "sequence": "A macro. One step per line as  type: value   e.g.  open_target: chrome  /  wait: 2  /  hotkey: ctrl+t",
    "n8n": "Sends what you said to an n8n Webhook (POST, JSON: text/args). Value = webhook URL, or empty to use the one in Settings. If your workflow answers {\"reply\": \"...\"} it is spoken.",
    "system": "Built-in operations. Value is one of: show_numbers show_names hide_numbers volume_up volume_down mute set_volume play_pause next_track prev_track lock sleep shutdown restart cancel_shutdown screenshot empty_recycle_bin time date system_status scroll_down scroll_up click double_click right_click note start_dictation stop_listening help quit",
}
TYPES = list(HINTS)

SETTINGS = [  # key, label, kind, options
    ("wake_word", "Wake word", "text", None),
    ("wake_aliases", "Wake word alternatives (comma separated)", "list", None),
    ("mode", "Listening mode", "combo", ["wake_word", "push_to_talk", "always"]),
    ("push_to_talk_key", "Push-to-talk key", "text", None),
    ("toggle_hotkey", "Pause/resume hotkey", "text", None),
    ("model", "Speech model (restart needed)", "combo", ["tiny.en", "base.en", "small.en", "distil-small.en", "small"]),
    ("language", "Language (only for model 'small')", "text", None),
    ("mic_device", "Microphone (restart needed)", "mic", None),
    ("speak_replies", "Speak replies aloud", "bool", None),
    ("voice_rate", "Voice speed (words/min)", "int", (100, 300)),
    ("fuzzy_threshold", "Match strictness % (lower = more forgiving)", "int", (50, 100)),
    ("confirm_dangerous", "Ask before risky commands (shutdown etc.)", "bool", None),
    ("unknown_fallback", "If I don't understand", "combo", ["say_sorry", "web_search", "n8n"]),
    ("n8n_webhook_url", "n8n webhook URL", "text", None),
    ("semantic_matching", "Understand different wordings (meaning match)", "bool", None),
    ("semantic_threshold", "Meaning-match strictness (0.5-0.95)", "float", (0.5, 0.95)),
    ("follow_up_seconds", "Seconds to wait after the wake word", "int", (2, 20)),
    ("silence_ms", "Pause that ends a sentence (ms)", "int", (300, 2000)),
    ("vad_aggressiveness", "Noise filter 0-3 (higher = stricter)", "int", (0, 3)),
    ("beep", "Beep when the wake word is heard", "bool", None),
    ("dictation_silence_ms", "Dictation: pause before typing a sentence (ms)", "int", (500, 3000)),
    ("dictation_punctuation", "Dictation: say comma / full stop / new line", "bool", None),
    ("linguistic_layer", "Smart language understanding (sound/meaning/context)", "bool", None),
    ("suggest_threshold", "Did-you-mean sensitivity (lower = suggests more)", "int", (40, 90)),
    ("auto_learn", "Remember corrections I confirm", "bool", None),
    ("numbers_keep_after_click", "After clicking a number, show new numbers again", "bool", None),
    ("numbers_timeout", "Seconds before number labels disappear", "int", (10, 600)),
    ("numbers_hotkey", "Show/hide numbers hotkey", "text", None),
]


class App(tk.Tk):
    def __init__(self, engine):
        super().__init__()
        self.e = engine
        self.sel = None
        self.title("Voice Assistant")
        self.geometry("960x700")
        self.minsize(860, 620)
        nb = ttk.Notebook(self)
        nb.pack(fill="both", expand=True, padx=6, pady=6)
        for title, builder in (("Assistant", self._tab_main), ("Commands", self._tab_commands),
                               ("Shortcuts", self._tab_shortcuts), ("Language library", self._tab_lang), ("Settings", self._tab_settings),
                               ("User guide", self._tab_help)):
            f = ttk.Frame(nb, padding=8)
            nb.add(f, text=title)
            builder(f)
        self.protocol("WM_DELETE_WINDOW", self._close)
        self.after(150, self._poll)
        engine.start()

    # ------------------------------------------------------------ main tab
    def _tab_main(self, f):
        self.status = tk.StringVar(value="Starting...")
        ttk.Label(f, textvariable=self.status, font=("Segoe UI", 15, "bold")).pack(anchor="w")
        self.log = scrolledtext.ScrolledText(f, height=20, state="disabled", wrap="word", font=("Consolas", 10))
        self.log.pack(fill="both", expand=True, pady=8)
        for tag, color in (("heard", "#0b6bcb"), ("assistant", "#1a7f37"), ("match", "#6e7781"),
                           ("error", "#cf222e"), ("ignored", "#8c959f")):
            self.log.tag_config(tag, foreground=color)
        row = ttk.Frame(f)
        row.pack(fill="x")
        self.typed = tk.StringVar()
        ent = ttk.Entry(row, textvariable=self.typed)
        ent.pack(side="left", fill="x", expand=True)
        ent.bind("<Return>", self._send_typed)
        ttk.Button(row, text="Run typed command", command=self._send_typed).pack(side="left", padx=4)
        ttk.Button(row, text="Pause / Resume", command=self.e.toggle_pause).pack(side="left")
        row2 = ttk.Frame(f)
        row2.pack(fill="x", pady=(6, 0))
        ttk.Button(row2, text="Show numbers", command=self._numbers_button).pack(side="left")
        ttk.Button(row2, text="Microphone test", command=self.e.start_test).pack(side="left", padx=6)
        ttk.Button(row2, text="Rescan installed apps", command=lambda: __import__("threading").Thread(target=self.e.rescan_apps, daemon=True).start()).pack(side="left", padx=6)
        ttk.Button(row2, text="Teach: last unrecognised sentence...", command=self._teach).pack(side="left")
        ttk.Label(f, text="Tip: type a command above to test it without speaking (no wake word needed).",
                  foreground="#6e7781").pack(anchor="w", pady=(4, 0))

    def _teach(self):
        s = self.e.last_unmatched
        if not s:
            messagebox.showinfo("Teach", "No unrecognised sentence yet.")
            return
        names = [c["name"] for c in self.e.commands if not any("{" in p for p in c.get("phrases", []))]
        win = tk.Toplevel(self)
        win.title("Teach a phrase")
        ttk.Label(win, text=f'I heard: "{s}"\nWhich command should this phrase trigger?', padding=10).pack()
        var = tk.StringVar()
        ttk.Combobox(win, textvariable=var, values=names, state="readonly", width=44).pack(padx=10)

        def add():
            for c in self.e.commands:
                if c["name"] == var.get():
                    c.setdefault("phrases", []).append(s)
                    self.e.save_commands()
                    self._refresh_list()
                    win.destroy()
                    return
        ttk.Button(win, text="Add phrase", command=add).pack(pady=10)

    # ------------------------------------------------------------ number labels overlay
    def _hide_overlay(self):
        ov = getattr(self, "overlay", None)
        if ov is not None:
            try:
                ov.destroy()
            except Exception:
                pass
            self.overlay = None

    def _show_overlay(self, items):
        self._hide_overlay()
        try:
            from screen_labels import virtual_screen
            vx, vy, vw, vh = virtual_screen()
        except Exception:
            vx, vy, vw, vh = 0, 0, self.winfo_screenwidth(), self.winfo_screenheight()
        ov = tk.Toplevel(self)
        ov.overrideredirect(True)
        ov.attributes("-topmost", True)
        ov.geometry(f"{vw}x{vh}{vx:+d}{vy:+d}")
        key = "#010203"
        ov.configure(bg=key)
        ov.attributes("-transparentcolor", key)
        cv = tk.Canvas(ov, bg=key, highlightthickness=0)
        cv.pack(fill="both", expand=True)
        for it in items:
            t = cv.create_text(it["x"] - vx + 4, it["y"] - vy + 2, text=it["label"], anchor="nw",
                               font=("Segoe UI", 9, "bold"), fill="black")
            bb = cv.bbox(t)
            r = cv.create_rectangle(bb[0] - 3, bb[1] - 1, bb[2] + 3, bb[3] + 1, fill="#FFD400", outline="#333")
            cv.tag_lower(r, t)
        ov.update_idletasks()
        try:  # make the overlay click-through and non-activating
            import ctypes
            us = ctypes.windll.user32
            hwnd = us.GetAncestor(ov.winfo_id(), 2)
            ex = us.GetWindowLongW(hwnd, -20)
            us.SetWindowLongW(hwnd, -20, ex | 0x80000 | 0x20 | 0x08000000 | 0x80)
        except Exception:
            pass
        self.overlay = ov

    def _numbers_button(self):
        self.status.set("Switch to the window you want to control... scanning in 3 seconds")
        import threading
        self.after(3000, lambda: threading.Thread(target=lambda: self.e.say(self.e.show_numbers()), daemon=True).start())

    def _send_typed(self, *_):
        self.e.submit_text(self.typed.get())
        self.typed.set("")

    def _poll(self):
        try:
            while True:
                kind, text = self.e.events.get_nowait()
                if kind == "status":
                    self.status.set(text)
                elif kind == "quit":
                    self.after(1800, self._close)
                elif kind == "lexicon_changed":
                    self._load_lang()
                elif kind == "overlay_show":
                    self._show_overlay(text)
                elif kind == "overlay_hide":
                    self._hide_overlay()
                else:
                    prefix = {"heard": "You:        ", "assistant": "Assistant:  ", "match": "   -> ",
                              "ignored": "   ", "error": "ERROR: "}.get(kind, "")
                    self.log.config(state="normal")
                    self.log.insert("end", prefix + text + "\n", kind)
                    self.log.see("end")
                    self.log.config(state="disabled")
        except queue.Empty:
            pass
        self.after(150, self._poll)

    # ------------------------------------------------------------ commands tab
    def _tab_commands(self, f):
        left = ttk.Frame(f)
        left.pack(side="left", fill="y")
        self.lb = tk.Listbox(left, width=34, height=26, exportselection=False)
        sb = ttk.Scrollbar(left, command=self.lb.yview)
        self.lb.config(yscrollcommand=sb.set)
        self.lb.pack(side="left", fill="y")
        sb.pack(side="left", fill="y")
        self.lb.bind("<<ListboxSelect>>", self._on_select)
        btns = ttk.Frame(f)
        right = ttk.Frame(f, padding=(12, 0))
        right.pack(side="left", fill="both", expand=True)
        self.v_name, self.v_reply = tk.StringVar(), tk.StringVar()
        self.v_enabled, self.v_confirm = tk.BooleanVar(value=True), tk.BooleanVar(value=False)
        self.v_type = tk.StringVar(value="speak")
        r = 0
        ttk.Label(right, text="Name").grid(row=r, column=0, sticky="w"); r += 0
        ttk.Entry(right, textvariable=self.v_name).grid(row=r, column=1, sticky="ew"); r += 1
        ttk.Label(right, text="Phrases\n(one per line,\nuse {word} for\nvariable parts)").grid(row=r, column=0, sticky="nw")
        self.t_phrases = tk.Text(right, height=6, width=40)
        self.t_phrases.grid(row=r, column=1, sticky="ew"); r += 1
        ttk.Label(right, text="Action type").grid(row=r, column=0, sticky="w")
        cb = ttk.Combobox(right, textvariable=self.v_type, values=TYPES, state="readonly")
        cb.grid(row=r, column=1, sticky="ew"); r += 1
        cb.bind("<<ComboboxSelected>>", lambda e: self._hint())
        self.hint = ttk.Label(right, wraplength=480, foreground="#6e7781", justify="left")
        self.hint.grid(row=r, column=1, sticky="w"); r += 1
        ttk.Label(right, text="Value").grid(row=r, column=0, sticky="nw")
        self.t_value = tk.Text(right, height=6, width=40)
        self.t_value.grid(row=r, column=1, sticky="ew"); r += 1
        ttk.Label(right, text="Spoken reply\n(optional)").grid(row=r, column=0, sticky="w")
        ttk.Entry(right, textvariable=self.v_reply).grid(row=r, column=1, sticky="ew"); r += 1
        opts = ttk.Frame(right)
        opts.grid(row=r, column=1, sticky="w"); r += 1
        ttk.Checkbutton(opts, text="Enabled", variable=self.v_enabled).pack(side="left")
        ttk.Checkbutton(opts, text="Ask 'are you sure?' first", variable=self.v_confirm).pack(side="left", padx=12)
        bar = ttk.Frame(right)
        bar.grid(row=r, column=1, sticky="w", pady=8); r += 1
        ttk.Button(bar, text="Save this command", command=self._save_cmd).pack(side="left")
        ttk.Button(bar, text="+ New", command=self._new_cmd).pack(side="left", padx=6)
        ttk.Button(bar, text="Delete", command=self._del_cmd).pack(side="left")
        self.saved = ttk.Label(right, text="", foreground="#1a7f37")
        self.saved.grid(row=r, column=1, sticky="w"); r += 1
        ttk.Separator(right).grid(row=r, column=0, columnspan=2, sticky="ew", pady=8); r += 1
        ttk.Label(right, text="Test what a sentence would trigger:").grid(row=r, column=0, columnspan=2, sticky="w"); r += 1
        self.v_test = tk.StringVar()
        te = ttk.Entry(right, textvariable=self.v_test)
        te.grid(row=r, column=0, columnspan=2, sticky="ew"); r += 1
        te.bind("<Return>", lambda e: self._test_match())
        self.test_out = ttk.Label(right, text="", wraplength=520, justify="left")
        self.test_out.grid(row=r, column=0, columnspan=2, sticky="w")
        right.columnconfigure(1, weight=1)
        self._refresh_list()
        self._hint()

    def _hint(self):
        self.hint.config(text=HINTS.get(self.v_type.get(), ""))

    def _refresh_list(self):
        self.lb.delete(0, "end")
        for c in self.e.commands:
            self.lb.insert("end", ("" if c.get("enabled", True) else "[off] ") + c["name"])
        if self.sel is not None and self.sel < len(self.e.commands):
            self.lb.selection_set(self.sel)

    def _on_select(self, *_):
        idx = self.lb.curselection()
        if not idx:
            return
        self.sel = idx[0]
        c = self.e.commands[self.sel]
        self.v_name.set(c["name"])
        self.v_enabled.set(c.get("enabled", True))
        self.v_confirm.set(c.get("confirm", False))
        self.v_reply.set(c.get("reply", ""))
        self.t_phrases.delete("1.0", "end")
        self.t_phrases.insert("1.0", "\n".join(c.get("phrases", [])))
        a = c.get("action", {})
        self.v_type.set(a.get("type", "speak"))
        val = a.get("value", "")
        if a.get("type") == "sequence":
            val = "\n".join(f"{s.get('type')}: {s.get('value', '')}" for s in (val or []))
        self.t_value.delete("1.0", "end")
        self.t_value.insert("1.0", "" if val is None else str(val))
        self._hint()
        self.saved.config(text="")

    def _new_cmd(self):
        self.sel = None
        self.lb.selection_clear(0, "end")
        self.v_name.set("")
        self.v_reply.set("")
        self.v_enabled.set(True)
        self.v_confirm.set(False)
        self.v_type.set("speak")
        self.t_phrases.delete("1.0", "end")
        self.t_value.delete("1.0", "end")
        self._hint()

    def _save_cmd(self):
        name = self.v_name.get().strip()
        phrases = [p.strip() for p in self.t_phrases.get("1.0", "end").splitlines() if p.strip()]
        if not name or not phrases:
            messagebox.showwarning("Missing info", "Please give the command a name and at least one phrase.")
            return
        typ = self.v_type.get()
        raw = self.t_value.get("1.0", "end").strip()
        if typ == "sequence":
            steps = []
            for line in raw.splitlines():
                if ":" in line:
                    t, v = line.split(":", 1)
                    steps.append({"type": t.strip(), "value": v.strip()})
            value = steps
        else:
            value = raw
        action = {"type": typ}
        if value not in ("", None, []):
            action["value"] = value
        cmd = {"name": name, "enabled": self.v_enabled.get(), "phrases": phrases, "action": action}
        if self.v_reply.get().strip():
            cmd["reply"] = self.v_reply.get().strip()
        if self.v_confirm.get():
            cmd["confirm"] = True
        if self.sel is None:
            self.e.commands.append(cmd)
            self.sel = len(self.e.commands) - 1
        else:
            self.e.commands[self.sel] = cmd
        self.e.save_commands()
        self._refresh_list()
        self.saved.config(text="Saved. Active immediately.")

    def _del_cmd(self):
        if self.sel is None:
            return
        if messagebox.askyesno("Delete", f"Delete '{self.e.commands[self.sel]['name']}'?"):
            del self.e.commands[self.sel]
            self.e.save_commands()
            self._new_cmd()
            self._refresh_list()

    def _test_match(self):
        t = self.v_test.get()
        m = self.e.matcher.match(t, t, self.e.cfg["fuzzy_threshold"])
        if m:
            self.test_out.config(text=f"Matches: {m[0]['name']}   score {m[2]:.0f}%   values: {m[1] or '-'}")
        else:
            self.test_out.config(text="No match (it would say 'I didn't understand').")

    # ------------------------------------------------------------ shortcuts tab
    def _tab_shortcuts(self, f):
        ttk.Label(f, text="One per line:  spoken name = what to open (program, folder, web address or ms-settings: link). "
                          "Changes are active immediately.", wraplength=860).pack(anchor="w")
        self.sc = {}
        for key, title in (("apps", "Apps"), ("folders", "Folders"), ("websites", "Websites")):
            lf = ttk.LabelFrame(f, text=title, padding=4)
            lf.pack(fill="both", expand=True, pady=4)
            t = tk.Text(lf, height=6, font=("Consolas", 10))
            t.pack(fill="both", expand=True)
            t.insert("1.0", "\n".join(f"{k} = {v}" for k, v in (self.e.cfg.get(key) or {}).items()))
            self.sc[key] = t
        ttk.Button(f, text="Save shortcuts", command=self._save_shortcuts).pack(anchor="w")
        self.sc_msg = ttk.Label(f, text="", foreground="#1a7f37")
        self.sc_msg.pack(anchor="w")

    def _save_shortcuts(self):
        for key, t in self.sc.items():
            d = {}
            for line in t.get("1.0", "end").splitlines():
                if "=" in line:
                    k, v = line.split("=", 1)
                    if k.strip() and v.strip():
                        d[k.strip().lower()] = v.strip()
            self.e.cfg[key] = d
        self.e.save_config()
        self.sc_msg.config(text="Saved.")

    # ------------------------------------------------------------ language library tab
    def _tab_lang(self, f):
        ttk.Label(f, wraplength=880, justify="left", text=(
            "Teach the assistant how YOU sound. If it mishears a word, add it here (heard = meant), or use "
            "'Learn by speaking': type the word, press the button, then say it 3 times. Every way it gets "
            "misheard is saved automatically. Changes are active immediately.")).pack(anchor="w")
        learn = ttk.Frame(f)
        learn.pack(fill="x", pady=6)
        ttk.Label(learn, text="Word I want it to understand:").pack(side="left")
        self.v_learn = tk.StringVar()
        ttk.Entry(learn, textvariable=self.v_learn, width=22).pack(side="left", padx=6)
        ttk.Button(learn, text="Learn by speaking (3 times)",
                   command=lambda: self.v_learn.get().strip() and self.e.start_learn(self.v_learn.get().strip())).pack(side="left")
        grid = ttk.Frame(f)
        grid.pack(fill="both", expand=True)
        self.lang_boxes = {}
        specs = (("pron", "Pronunciations:  heard = meant"), ("concepts", "Word groups (meaning):  CONCEPT: word, word   |   word => CONCEPT CONCEPT"),
                 ("frames", "Sentence patterns:  CONCEPT CONCEPT -> Command name"), ("indirect", "Indirect requests:  phrase -> Command name"))
        for i, (key, title) in enumerate(specs):
            lf = ttk.LabelFrame(grid, text=title, padding=4)
            lf.grid(row=i // 2, column=i % 2, sticky="nsew", padx=3, pady=3)
            t = tk.Text(lf, height=10, width=44, font=("Consolas", 9))
            t.pack(fill="both", expand=True)
            self.lang_boxes[key] = t
        lf = ttk.LabelFrame(grid, text="Custom vocabulary: names, tools, jargon (one per line). Improves recognition while dictating, e.g. PySpark, Kubernetes, Power BI", padding=4)
        lf.grid(row=2, column=0, columnspan=2, sticky="nsew", padx=3, pady=3)
        t = tk.Text(lf, height=5, font=("Consolas", 9))
        t.pack(fill="both", expand=True)
        self.lang_boxes["terms"] = t
        for c in (0, 1):
            grid.columnconfigure(c, weight=1)
        for r in (0, 1):
            grid.rowconfigure(r, weight=1)
        ttk.Button(f, text="Save language library", command=self._save_lang).pack(anchor="w")
        self.lang_msg = ttk.Label(f, text="", foreground="#1a7f37")
        self.lang_msg.pack(anchor="w")
        self._load_lang()

    def _load_lang(self):
        lex = self.e.ling.lex
        txt = {
            "pron": "\n".join(f"{k} = {v}" for k, v in lex["pronunciations"].items()),
            "concepts": "\n".join([f"{k}: {', '.join(v)}" for k, v in lex["concepts"].items()] +
                                  [f"{w} => {' '.join(t)}" for w, t in lex["compound"].items()]),
            "frames": "\n".join(lex["frames"]),
            "indirect": "\n".join(f"{k} -> {v}" for k, v in lex["indirect"].items()),
            "terms": "\n".join(lex.get("terms", [])),
        }
        for k, t in self.lang_boxes.items():
            t.delete("1.0", "end")
            t.insert("1.0", txt[k])

    def _save_lang(self):
        b = {k: t.get("1.0", "end").splitlines() for k, t in self.lang_boxes.items()}
        lex = self.e.ling.lex
        lex["pronunciations"] = {l.split("=", 1)[0].strip().lower(): l.split("=", 1)[1].strip()
                                 for l in b["pron"] if "=" in l and l.split("=", 1)[0].strip()}
        concepts, compound = {}, {}
        for l in b["concepts"]:
            if "=>" in l:
                w, t = l.split("=>", 1)
                compound[w.strip().lower()] = [x.upper() for x in t.split()]
            elif ":" in l:
                k, v = l.split(":", 1)
                concepts[k.strip().upper()] = [x.strip().lower() for x in v.split(",") if x.strip()]
        lex["concepts"], lex["compound"] = concepts, compound
        lex["frames"] = [l.strip() for l in b["frames"] if "->" in l]
        lex["indirect"] = {l.split("->", 1)[0].strip().lower(): l.split("->", 1)[1].strip()
                           for l in b["indirect"] if "->" in l}
        lex["terms"] = [x.strip() for x in b["terms"] if x.strip()]
        self.e.save_lexicon()
        self.e.prompt = self.e._build_prompt()
        self.lang_msg.config(text="Saved. Active immediately.")

    # ------------------------------------------------------------ settings tab
    def _tab_settings(self, f):
        self.sv = {}
        mics = list_mics()
        self.mic_map = {"System default": None}
        for i, n in mics:
            self.mic_map[f"{i}: {n}"] = i
        r = 0
        for key, label, kind, opt in SETTINGS:
            ttk.Label(f, text=label).grid(row=r, column=0, sticky="w", pady=2)
            val = self.e.cfg.get(key)
            if kind == "bool":
                v = tk.BooleanVar(value=bool(val))
                w = ttk.Checkbutton(f, variable=v)
            elif kind == "combo":
                v = tk.StringVar(value=str(val))
                w = ttk.Combobox(f, textvariable=v, values=opt, state="readonly", width=26)
            elif kind in ("int", "float"):
                v = tk.StringVar(value=str(val))
                w = ttk.Spinbox(f, from_=opt[0], to=opt[1], increment=(0.01 if kind == "float" else 1), textvariable=v, width=8)
            elif kind == "list":
                v = tk.StringVar(value=", ".join(val or []))
                w = ttk.Entry(f, textvariable=v, width=40)
            elif kind == "mic":
                cur = next((k for k, i in self.mic_map.items() if i == val), "System default")
                v = tk.StringVar(value=cur)
                w = ttk.Combobox(f, textvariable=v, values=list(self.mic_map), state="readonly", width=50)
            else:
                v = tk.StringVar(value="" if val is None else str(val))
                w = ttk.Entry(f, textvariable=v, width=26)
            w.grid(row=r, column=1, sticky="w", padx=10)
            self.sv[key] = (v, kind)
            r += 1
        ttk.Button(f, text="Save settings", command=self._save_settings).grid(row=r, column=1, sticky="w", pady=10)
        self.set_msg = ttk.Label(f, text="", foreground="#1a7f37")
        self.set_msg.grid(row=r + 1, column=1, sticky="w")

    def _save_settings(self):
        try:
            for key, (v, kind) in self.sv.items():
                x = v.get()
                if kind == "int":
                    x = int(x)
                elif kind == "float":
                    x = float(x)
                elif kind == "list":
                    x = [s.strip() for s in x.split(",") if s.strip()]
                elif kind == "mic":
                    x = self.mic_map.get(x)
                elif kind == "text":
                    x = x.strip().lower() if key in ("wake_word", "push_to_talk_key", "toggle_hotkey", "numbers_hotkey") else x.strip()
                self.e.cfg[key] = x
        except ValueError:
            messagebox.showerror("Invalid value", "Please enter whole numbers in the numeric fields.")
            return
        self.e.save_config()
        self.set_msg.config(text="Saved. Model, microphone and hotkey changes apply after restarting the assistant.")

    # ------------------------------------------------------------ guide tab
    def _tab_help(self, f):
        t = scrolledtext.ScrolledText(f, wrap="word", font=("Segoe UI", 10))
        t.pack(fill="both", expand=True)
        try:
            t.insert("1.0", (BASE / "USER_GUIDE.md").read_text(encoding="utf-8"))
        except Exception:
            t.insert("1.0", "USER_GUIDE.md not found.")
        t.config(state="disabled")

    def _close(self):
        try:
            self.e.shutdown()
        finally:
            self.destroy()
