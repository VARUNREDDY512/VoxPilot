"""Turns what you said into a command (fuzzy matching, tolerant of small recognition errors)."""
import re
from rapidfuzz import fuzz

PH = re.compile(r"\{(\w+)\}")
_FILLER = re.compile(r"\b(?:please|pls|plz|percent|kindly)\b")
_LEAD = re.compile(r"^(?:(?:hey|ok|okay)\s+)?(?:(?:can|could|would|will)\s+you\s+)?")

_UNITS = {w: i for i, w in enumerate(
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen "
    "fifteen sixteen seventeen eighteen nineteen".split())}
_TENS = {"twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60,
         "seventy": 70, "eighty": 80, "ninety": 90}


def normalize(text):
    t = (text or "").lower().replace("%", " percent ")
    t = re.sub(r"[^\w\s']", " ", t)
    t = _FILLER.sub(" ", t)
    t = re.sub(r"\s+", " ", t).strip()
    return _LEAD.sub("", t).strip()


def parse_number(s):
    if s is None:
        return None
    m = re.search(r"\d+", str(s))
    if m:
        return int(m.group())
    total, found = 0, False
    for w in str(s).lower().replace("-", " ").split():
        if w in _UNITS:
            total += _UNITS[w]; found = True
        elif w in _TENS:
            total += _TENS[w]; found = True
        elif w == "hundred":
            total = max(total, 1) * 100; found = True
    return total if found else None


def number_from_words(s):
    """Strict: returns an int only if the WHOLE text is a number ('12', 'twenty one')."""
    s = str(s).lower().replace("-", " ").strip()
    if re.fullmatch(r"\d{1,3}", s):
        return int(s)
    toks = [t for t in s.split() if t != "and"]
    if not toks:
        return None
    total = 0
    for t in toks:
        if t in _UNITS:
            total += _UNITS[t]
        elif t in _TENS:
            total += _TENS[t]
        elif t == "hundred":
            total = max(total, 1) * 100
        else:
            return None
    return total


def recover_raw(raw, arg, to_end):
    """Give the argument back with the original capitalisation/punctuation."""
    words = arg.split()
    if not raw or not words:
        return arg
    pat = r"\W+".join(re.escape(w) for w in words)
    m = re.search(pat + (r"\W*$" if to_end else ""), raw, re.I)
    if not m:
        return arg
    return raw[m.start():m.end()].strip() if not to_end else raw[m.start():].strip()


class Matcher:
    def __init__(self, commands):
        self.entries = []
        for cmd in commands:
            if not cmd.get("enabled", True):
                continue
            for ph in cmd.get("phrases", []):
                m = PH.search(ph)
                if m:
                    self.entries.append((cmd, m.group(1), normalize(ph[:m.start()]), normalize(ph[m.end():])))
                else:
                    self.entries.append((cmd, None, normalize(ph), ""))

    def match(self, text, raw=None, threshold=80):
        """Return (command, args, score) or None."""
        text = normalize(text)
        if not text:
            return None
        words = text.split()
        best, best_rank = None, None
        for cmd, name, pre, post in self.entries:
            if name is None:
                score, args, exact, lit = fuzz.ratio(text, pre), {}, 1, len(pre)
            else:
                pn, qn = len(pre.split()) if pre else 0, len(post.split()) if post else 0
                if (not pre and not post) or len(words) < pn + qn + 1:
                    continue
                parts = []
                if pre:
                    parts.append(fuzz.ratio(" ".join(words[:pn]), pre))
                if post:
                    parts.append(fuzz.ratio(" ".join(words[-qn:]), post))
                score = min(parts)
                if (pre and len(pre) <= 4 and fuzz.ratio(" ".join(words[:pn]), pre) < 100) or \
                   (post and len(post) <= 4 and fuzz.ratio(" ".join(words[-qn:]), post) < 100):
                    continue      # short command words must match exactly ('hit', 'go to'...)
                arg = " ".join(words[pn:len(words) - qn])
                args = {name: recover_raw(raw, arg, qn == 0)}
                exact, lit = 0, len(pre) + len(post)
            if score < threshold:
                continue
            rank = (round(score), exact, lit)
            if best_rank is None or rank > best_rank:
                best, best_rank = (cmd, args, score), rank
        return best
