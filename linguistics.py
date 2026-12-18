"""Linguistics layer: phonetics/phonology, morphology, syntax, semantics, pragmatics + your own pronunciation library.

Order used by the engine when a sentence is not an exact command:
  library      your personal 'heard = meant' pronunciation list           (custom lexicon)
  phonology    sound-alike snapping with confusable-sound costs           (phonetics + phonology)
  morphology   opens/opened/opening -> open ; increasing -> increase      (word forms)
  semantics    synonyms -> concepts (raise/boost/louder -> UP, VOLUME)    (meaning)
  syntax       concepts + order + negation + amounts -> a frame           (structure)
  pragmatics   'it', 'again', 'too loud', 'did you mean...?'              (context & intent)
"""
import re

from rapidfuzz import fuzz, process

from matcher import normalize, number_from_words

PH = re.compile(r"\{(\w+)\}")
VOWELS = set("aeiou")

# ---------------------------------------------------------------- phonology: confusable sounds
_GROUPS = [set("bp"), set("dt"), set("gk"), set("kq"), set("ck"), set("vw"), set("fv"),
           set("sz"), set("sc"), set("mn"), set("lr"), set("jy"), set("xs")]
CONF = {}
for _g in _GROUPS:
    for _a in _g:
        for _b in _g:
            if _a != _b:
                CONF[(_a, _b)] = 0.45
for _a in VOWELS:
    for _b in VOWELS:
        if _a != _b:
            CONF[(_a, _b)] = 0.5


def _indel(c):
    return 0.6 if c in VOWELS else 0.4 if c == "h" else 1.0


def wsim(a, b):
    """Similarity 0-100 where swapping confusable sounds (b/p, v/w, k/g, vowels...) costs less."""
    if a == b:
        return 100.0
    if not a or not b:
        return 0.0
    prev = [0.0]
    for cb in b:
        prev.append(prev[-1] + _indel(cb))
    for ca in a:
        cur = [prev[0] + _indel(ca)]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + _indel(ca), cur[j - 1] + _indel(cb),
                           prev[j - 1] + (0 if ca == cb else CONF.get((ca, cb), 1.0))))
        prev = cur
    return max(0.0, 100 * (1 - prev[-1] / max(len(a), len(b))))


_SK = [("ph", "f"), ("ck", "k"), ("chr", "kr"), ("ch", "x"), ("sh", "x"), ("th", "t"), ("dh", "d"),
       ("gh", ""), ("kn", "n"), ("wr", "r"), ("qu", "kw"), ("x", "ks")]
_VOICE = str.maketrans({"b": "p", "d": "t", "g": "k", "z": "s", "v": "f", "w": "f", "c": "k", "q": "k"})


def skeleton(w):
    """Consonant skeleton: voicing neutralised (b=p, d=t, g=k...), vowels dropped. chrome ~ gromo ~ crome."""
    w = re.sub(r"c(?=[eiy])", "s", w.lower())
    for a, b in _SK:
        w = w.replace(a, b)
    w = w.translate(_VOICE)
    if not w:
        return w
    w = w[0] + re.sub(r"[aeiouyh]", "", w[1:])
    return re.sub(r"(.)\1+", r"\1", w)


def pw_sim(a, b):
    s = wsim(a, b)
    if len(a) >= 4 and len(b) >= 4:
        s = max(s, 0.6 * s + 0.4 * wsim(skeleton(a), skeleton(b)))
    return s


# ---------------------------------------------------------------- morphology
IRREG = {"went": "go", "gone": "go", "going": "go", "ran": "run", "made": "make", "took": "take",
         "taken": "take", "began": "begin", "got": "get", "said": "say"}


def stem(w, vocab=()):
    if w in IRREG:
        return IRREG[w]
    if len(w) <= 3:
        return w
    for suf in ("ing", "ed", "es", "s", "er", "est", "ly"):
        if w.endswith(suf) and len(w) - len(suf) >= 3:
            b = w[:-len(suf)]
            for cand in (b, b + "e", b[:-1] if b[-1] == b[-2] else None):
                if cand and cand in vocab:
                    return cand
            if suf in ("ing", "ed", "es") or (suf == "s" and not w.endswith("ss")):
                return b
    return w


NEG = {"don't", "dont", "not", "never", "without", "doesn't"}
STOPWORDS = {"the", "and", "for", "you", "can", "could", "would", "please", "this", "that", "with", "from", "have",
             "what", "when", "where", "which", "there", "their", "them", "then", "than", "into", "just", "like",
             "some", "your", "about", "also", "here", "does", "will", "are", "was", "were", "been", "its", "it's",
             "now", "how", "who", "why", "all", "any", "out", "off", "bit", "lot", "little", "much", "more"}

# ---------------------------------------------------------------- default lexicon (user-editable, saved in lexicon.json)
DEFAULT_LEXICON = {
    "pronunciations": {"crome": "chrome", "gromo": "chrome", "grome": "chrome", "krome": "chrome",
                       "chrom": "chrome", "note pad": "notepad", "you tube": "youtube",
                       "what's app": "whatsapp", "power point": "powerpoint", "calc": "calculator"},
    "concepts": {
        "UP": ["up", "increase", "raise", "boost", "higher", "rise", "crank", "turn up", "pump up", "louder up"],
        "DOWN": ["down", "decrease", "lower", "reduce", "drop", "lessen", "turn down", "dim"],
        "MUTE": ["mute", "silence", "silent", "shush", "unmute"],
        "SET": ["set", "change", "adjust"],
        "PLAY": ["play", "resume", "continue", "start playing"],
        "PAUSE": ["pause", "hold"],
        "NEXT": ["next", "skip", "forward"],
        "PREVIOUS": ["previous", "back", "last", "rewind"],
        "MINIMIZE": ["minimize", "minimise", "shrink", "hide window"],
        "MAXIMIZE": ["maximize", "maximise", "enlarge", "expand"],
        "SCROLL": ["scroll", "page"],
        "LOCK": ["lock", "secure"],
        "NEW": ["new", "another", "fresh"],
        "CLOSE": ["close", "quit", "exit", "kill", "end"],
        "VOLUME": ["volume", "sound", "audio", "loudness", "speaker", "speakers"],
        "MEDIA": ["media", "music", "song", "track", "video", "audio track", "playback"],
        "SCREENSHOT": ["screenshot", "screen shot", "snapshot", "screen capture"],
        "WINDOW": ["window", "app window"],
        "TAB": ["tab", "tabs"],
        "COMPUTER": ["computer", "pc", "laptop", "machine", "system", "screen"],
    },
    "compound": {"louder": ["UP", "VOLUME"], "quieter": ["DOWN", "VOLUME"], "softer": ["DOWN", "VOLUME"]},
    "frames": [
        "UP VOLUME -> Volume up", "DOWN VOLUME -> Volume down", "MUTE VOLUME -> Mute / unmute",
        "MUTE * -> Mute / unmute", "SET VOLUME -> Set volume", "SCREENSHOT * -> Take a screenshot",
        "PLAY MEDIA -> Play / pause media", "PAUSE MEDIA -> Play / pause media", "PAUSE * -> Play / pause media",
        "NEXT MEDIA -> Next track", "PREVIOUS MEDIA -> Previous track", "LOCK COMPUTER -> Lock the computer",
        "LOCK * -> Lock the computer", "MINIMIZE WINDOW -> Minimize window", "MAXIMIZE WINDOW -> Maximize window",
        "CLOSE WINDOW -> Close window", "CLOSE TAB -> Close tab", "NEW TAB -> New tab",
        "SCROLL DOWN -> Scroll down", "SCROLL UP -> Scroll up"],
    "indirect": {"too loud": "Volume down", "so loud": "Volume down", "too noisy": "Volume down",
                 "can't hear": "Volume up", "cant hear": "Volume up", "cannot hear": "Volume up",
                 "too quiet": "Volume up", "too low": "Volume up", "barely hear": "Volume up"},
    "choices": {},
    "terms": [],
}

REPEAT = {"again", "do it again", "do that again", "repeat", "repeat that", "one more time", "once more", "same again"}
MORE = {"more", "a bit more", "a little more", "even more", "little more", "bit more", "some more"}


def contains_phrase(text, pat):
    """Words of `pat` appear in order inside `text` (spelling or sound-alike)."""
    toks, idx = text.split(), 0
    for p in pat.split():
        found = False
        while idx < len(toks):
            t = toks[idx]
            idx += 1
            if t == p or fuzz.ratio(t, p) >= 85:
                found = True
                break
        if not found:
            return False
    return True


class Linguist:
    def __init__(self):
        self.lex = {k: (v.copy() if hasattr(v, "copy") else v) for k, v in DEFAULT_LEXICON.items()}
        self.vocab, self.commands, self.frames = set(), [], []
        self._index()

    # ------------------------------------------------------------ data
    def set_lexicon(self, lex):
        for k in DEFAULT_LEXICON:
            if k in (lex or {}):
                self.lex[k] = lex[k]
        self._index()

    def _index(self):
        self.word2tags = {}
        for tag, words in self.lex["concepts"].items():
            for w in words:
                self.word2tags.setdefault(normalize(w), []).append(tag)
        for w, tags in self.lex["compound"].items():
            self.word2tags[normalize(w)] = list(tags)
        self.maxn = max([len(k.split()) for k in self.word2tags] + [1])
        keys = sorted((normalize(k) for k in self.lex["pronunciations"] if normalize(k)), key=len, reverse=True)
        self.lib = {normalize(k): str(v).strip() for k, v in self.lex["pronunciations"].items() if normalize(k)}
        self.lib_re = re.compile(r"\b(?:" + "|".join(re.escape(k) for k in keys) + r")\b", re.I) if keys else None
        self.frames = []
        for line in self.lex["frames"]:
            if "->" in line:
                left, cmd = line.split("->", 1)
                tags = left.split()
                if tags:
                    self.frames.append((tags[0].upper(), (tags[1].upper() if len(tags) > 1 else "*"), cmd.strip()))

    def rebuild(self, commands, names):
        self.commands = commands
        vocab = set()
        for c in commands:
            if c.get("enabled", True):
                for p in c.get("phrases", []):
                    vocab.update(w for w in normalize(PH.sub(" ", p)).split() if len(w) >= 3)
        for n in names:
            vocab.update(w for w in normalize(n).split() if len(w) >= 3)
        for k in self.word2tags:
            vocab.update(w for w in k.split() if len(w) >= 3)
        for v in self.lib.values():
            vocab.update(normalize(v).split())
        for t in self.lex.get("terms", []):
            vocab.update(w for w in normalize(t).split() if len(w) >= 3)
        self.vocab = vocab

    # ------------------------------------------------------------ 1. personal pronunciation library
    def apply_library(self, text):
        if not text or not self.lib_re:
            return text
        def fix(m):
            v = self.lib.get(normalize(m.group(0)), m.group(0))
            return v[:1].upper() + v[1:] if m.group(0)[:1].isupper() else v
        return self.lib_re.sub(fix, text)

    # ------------------------------------------------------------ 2. phonetics + phonology: snap sound-alikes
    def _best(self, token, minscore, minlen):
        if len(token) < minlen:
            return None
        pool = process.extract(token, list(self.vocab), scorer=fuzz.ratio, limit=25)
        pool += [(w, 0, 0) for w in self.vocab if skeleton(w) == skeleton(token)][:10]
        best, best_s = None, 0.0
        for w, _, _ in pool:
            if abs(len(w) - len(token)) > 3:
                continue
            s = pw_sim(token, w)
            if s > best_s:
                best, best_s = w, s
        return best if best_s >= minscore and best != token else None

    def snap(self, text, minscore=80):
        toks, out, i = text.split(), [], 0
        while i < len(toks):
            t = toks[i]
            if i + 1 < len(toks):           # split-word errors: "note pad" -> notepad
                j = t + toks[i + 1]
                if j not in self.vocab and len(j) >= 5:
                    w = self._best(j, 92, 5)
                    if w:
                        out.append(w); i += 2
                        continue
            if t in self.vocab or t in STOPWORDS or len(t) < 4 or t.isdigit() or t.replace("'", "").isdigit():
                out.append(t)
            else:
                out.append(self._best(t, minscore, 4) or t)
            i += 1
        return " ".join(out)

    # ------------------------------------------------------------ 3-5. morphology + semantics + syntax
    def interpret(self, text):
        """Return (command_name, args, negated) or None."""
        toks, tags, i = text.split(), [], 0
        number, small, big, neg = None, False, False, False
        while i < len(toks):
            hit = False
            for n in range(min(self.maxn, 3, len(toks) - i), 0, -1):
                key = " ".join(toks[i:i + n])
                t = self.word2tags.get(key) or (self.word2tags.get(stem(key, self.vocab)) if n == 1 else None)
                if t:
                    tags += t; i += n; hit = True
                    break
            if hit:
                continue
            w = toks[i]
            if w in NEG:
                neg = True
            elif number is None and number_from_words(w) is not None:
                number = number_from_words(w)
            elif w in ("bit", "little", "slightly", "tad"):
                small = True
            elif w in ("lot", "much"):
                big = True
            i += 1
        tags = list(dict.fromkeys(tags))
        if not tags:
            return None
        best, spec = None, 0
        for a, b, cmd in self.frames:
            s = 2 if (b != "*" and a in tags and b in tags) else 1 if (b == "*" and a in tags) else 0
            if s > spec:
                best, spec = cmd, s
        if not best:
            return None
        args = {}
        amount = number if number is not None else (6 if small else 30 if big else None)
        if amount is not None:
            args["number"] = amount
        return best, args, neg

    # ------------------------------------------------------------ 6. pragmatics
    def is_negated(self, text):
        """'don't close it', 'do not mute', 'never shut down': a negative request means do nothing."""
        toks = text.split()[:3]
        return any(t in NEG for t in toks) and len(text.split()) > 1

    def indirect(self, text):
        for phrase, cmd in self.lex["indirect"].items():
            if contains_phrase(text, normalize(phrase)):
                return cmd
        return None

    def pragmatics(self, text, ctx):
        """Context: 'again', 'a bit more', 'close it'. Returns ('repeat', None) / ('rewrite', text) / None."""
        if text in REPEAT:
            return ("repeat", None)
        last = (ctx.get("cmd") or {}).get("name", "")
        if text in MORE and last.startswith("Volume"):
            return ("repeat", None)
        m = re.match(r"^(open|launch|start|close|quit|kill|exit)\s+(it|that|this|them)(?:\s+again)?$", text)
        if m and ctx.get("entity"):
            return ("rewrite", f"{m.group(1)} {ctx['entity']}")
        return None

    def suggest(self, text, threshold=62):
        """'Did you mean...?' - closest non-risky command by sound and word overlap."""
        if not text or len(text.split()) > 7:
            return None
        scores = {}
        for c in self.commands:
            if not c.get("enabled", True) or c.get("confirm"):
                continue
            for p in c.get("phrases", []):
                if PH.search(p):
                    continue
                p = normalize(p)
                s = max(pw_sim(text, p), 0.92 * fuzz.token_set_ratio(text, p))
                if s > scores.get(c["name"], (0, None, None))[0]:
                    scores[c["name"]] = (s, c, p)
        ranked = sorted(scores.values(), key=lambda x: -x[0])
        if not ranked or ranked[0][0] < threshold:
            return None
        if len(ranked) > 1 and ranked[0][0] - ranked[1][0] < 5:
            return None
        return ranked[0][1], ranked[0][2], ranked[0][0]
