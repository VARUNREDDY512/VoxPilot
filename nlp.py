"""Language understanding layer: intent detection, entity snapping (phonetic + fuzzy) and optional semantic matching."""
import re
from functools import lru_cache

import numpy as np
from rapidfuzz import fuzz

try:
    import jellyfish

    @lru_cache(maxsize=4096)
    def _metaphone(w):
        return jellyfish.metaphone(w)
except Exception:  # jellyfish missing: plain fuzzy matching still works
    def _metaphone(w):
        return w

PH = re.compile(r"\{(\w+)\}")
OPEN_WORDS = {"open", "launch", "start", "run", "load", "pull", "fire", "visit", "browse", "show", "bring", "go"}
CLOSE_WORDS = {"close", "quit", "exit", "kill", "terminate", "stop", "end", "shut"}
STOP = OPEN_WORDS | CLOSE_WORDS | {
    "the", "a", "an", "my", "please", "up", "for", "me", "to", "on", "in", "app", "application", "program",
    "folder", "website", "site", "window", "and", "can", "you", "could", "it", "this", "that", "of"}
GENERIC = {"microsoft", "google", "windows", "adobe", "desktop", "classic", "edition", "free", "version", "the"}


def _phon(s):
    return " ".join(_metaphone(w) for w in s.split())


def sim(a, b):
    """Similarity 0-100 combining spelling and pronunciation."""
    s = fuzz.ratio(a, b)
    if len(a) >= 4 and len(b) >= 4:
        pa, pb = _phon(a), _phon(b)
        if len(pa) >= 2 and len(pb) >= 2:
            s = max(s, fuzz.ratio(pa, pb) * 0.92)
    return s


@lru_cache(maxsize=2048)
def _cands(name):
    name = name.lower().strip()
    words = re.findall(r"[a-z0-9']+", name)
    return tuple({name} | {w for w in words if len(w) >= 4 and w not in GENERIC})


def entity_score(text, name):
    """Best match of any 1-3 word window of `text` against `name` (or a significant word of it)."""
    words = text.lower().split()
    full = name.lower().strip()
    best = 0.0
    for n in range(1, min(3, len(words)) + 1):
        for i in range(len(words) - n + 1):
            win = words[i:i + n]
            if all(w in STOP for w in win):
                continue
            g = " ".join(win)
            for c in _cands(full):
                if n == 1 and len(g) < 4 and g != c:
                    continue
                s = sim(g, c)
                if c != full:
                    s -= 4
                best = max(best, s)
    return best


def detect_intent(text):
    for w in text.split()[:5]:
        if len(w) < 3:
            continue
        if any(fuzz.ratio(w, v) >= 85 for v in CLOSE_WORDS):
            return "close"
        if any(fuzz.ratio(w, v) >= 85 for v in OPEN_WORDS):
            return "open"
    return None


class Semantic:
    """Optional sentence-embedding matcher: 'make it louder' ~ 'volume up'. Needs `fastembed`."""
    MODEL = "sentence-transformers/all-MiniLM-L6-v2"

    def __init__(self, cache_dir):
        self.cache_dir = str(cache_dir)
        self.model = None
        self.items, self.vecs = [], None

    def _embed(self, texts):
        v = np.array(list(self.model.embed(texts)), dtype=np.float32)
        return v / (np.linalg.norm(v, axis=1, keepdims=True) + 1e-9)

    def load(self, commands):
        if self.model is None:
            from fastembed import TextEmbedding
            self.model = TextEmbedding(self.MODEL, cache_dir=self.cache_dir)
        self.build(commands)

    def build(self, commands):
        items = [(c, p) for c in commands if c.get("enabled", True)
                 for p in c.get("phrases", []) if not PH.search(p)]
        if not items:
            self.items, self.vecs = [], None
            return
        vecs = self._embed([p for _, p in items])
        self.items, self.vecs = items, vecs

    @property
    def ready(self):
        return self.model is not None and self.vecs is not None

    def match(self, text, margin=0.04):
        if not self.ready:
            return None
        sims = self.vecs @ self._embed([text])[0]
        order = np.argsort(-sims)
        best = int(order[0])
        cmd = self.items[best][0]
        for j in order[1:]:
            if self.items[int(j)][0] is not cmd:
                if sims[best] - sims[int(j)] < margin:
                    return None
                break
        return cmd, float(sims[best])
