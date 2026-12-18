"""Writing helpers: spoken punctuation for dictation + a rule-based resume bullet coach (works offline)."""
import re

# ---------------------------------------------------------------- dictation: spoken punctuation / formatting
_PUNCT = [
    (r"\bnew paragraph\b", "\n\n"), (r"\bnew line\b", "\n"), (r"\bbullet point\b", "\n• "),
    (r"\bfull stop\b|\bperiod\b", "."), (r"\bcomma\b", ","), (r"\bquestion mark\b", "?"),
    (r"\bexclamation (?:mark|point)\b", "!"), (r"\bsemicolon\b", ";"), (r"\bcolon\b", ":"),
    (r"\b(?:open|left) bracket\b", "("), (r"\b(?:close|right) bracket\b", ")"), (r"\bhyphen\b|\bdash\b", " - "),
]


def punctuate(t):
    for pat, rep in _PUNCT:
        t = re.sub(pat, rep, t, flags=re.I)
    t = re.sub(r"\n\s*\n(?=• )", "\n", t)
    t = re.sub(r"•\s+", "• ", t)
    t = re.sub(r"\s+([,.;:?!)])", r"\1", t)
    t = re.sub(r"(\()\s+", r"\1", t)
    t = re.sub(r"[ \t]*\n[ \t]*", "\n", t)
    t = re.sub(r"([,.;:?!])\1+", r"\1", t)
    t = re.sub(r"(^|[.?!]\s+|\n(?:• )?)([a-z])", lambda m: m.group(1) + m.group(2).upper(), t)
    return t.strip(" ")


# ---------------------------------------------------------------- resume coach
VERBS = {w: g for w, g in (x.split(":") for x in (
    "built:building developed:developing designed:designing implemented:implementing automated:automating "
    "reduced:reducing increased:increasing improved:improving optimized:optimizing streamlined:streamlining "
    "led:leading managed:managing created:creating launched:launching delivered:delivering analyzed:analyzing "
    "resolved:resolving migrated:migrating integrated:integrating engineered:engineering deployed:deploying "
    "trained:training mentored:mentoring negotiated:negotiating generated:generating accelerated:accelerating "
    "consolidated:consolidating eliminated:eliminating boosted:boosting cut:cutting saved:saving scaled:scaling "
    "spearheaded:spearheading coordinated:coordinating collaborated:collaborating validated:validating "
    "tested:testing debugged:debugging documented:documenting presented:presenting redesigned:redesigning "
    "refactored:refactoring achieved:achieving supported:supporting executed:executing leveraged:leveraging "
    "authored:authoring initiated:initiating shortened:shortening raised:raising lowered:lowering "
    "doubled:doubling tripled:tripling grew:growing won:winning secured:securing earned:earning").split())}

_WEAK = [(re.compile(p, re.I), r) for p, r in [
    (r"^(?:was |were )?(?:working on|worked on|work on)\s+", "Developed "),
    (r"^(?:was |were )?(?:responsible for|in charge of)\s+", "Managed "),
    (r"^(?:helped|help|assisted|was helping)(?: with| to| in)?\s+", "Supported "),
    (r"^(?:made|make|making)\s+", "Created "),
    (r"^(?:did|performed)\s+", "Executed "),
    (r"^(?:handled|dealt with|handling)\s+", "Managed "),
    (r"^(?:used|using)\s+", "Leveraged "),
    (r"^(?:fixed|fix|solved|solve)\s+", "Resolved "),
    (r"^(?:was part of|part of|took part in)\s+", "Collaborated on "),
    (r"^(?:wrote|write)\s+", "Authored "),
    (r"^(?:started|start)\s+", "Initiated "),
]]
_LEAD = re.compile(r"^(?:(?:i|we|it|this|which|that|and|so|then|also)\s+)+", re.I)

METRIC_IDEAS = [
    "Time: hours or days saved, or speed improved by a percent.",
    "Money: cost saved or revenue gained, in rupees or dollars.",
    "Scale: how many users, records, requests or team members.",
    "Quality: error rate, defects or accuracy changed by a percent.",
    "Frequency: how often, per day, per week or per release.",
]
RESUME_QUESTIONS = [
    "What did you do? Start with the action, like: built an automated sales report.",
    "What was the goal or problem? Start with to, like: to cut manual work. Or say skip.",
    "Which tools or methods did you use? Say skip if none.",
    "What was the measurable result? Include numbers, like: reduced reporting time by 40 percent.",
]


def has_metric(text):
    return bool(re.search(r"\d|\btwice\b|\bdouble[d]?\b|\btriple[d]?\b|\bhalf\b", text, re.I))


def _clean(s):
    return _LEAD.sub("", (s or "").strip().strip(".!, "))


def upgrade(action):
    """Swap weak openers for strong verbs. Returns (text, status) status: True upgraded, False already strong, None unknown."""
    a = _clean(action)
    if not a:
        return a, None
    for rx, rep in _WEAK:
        m = rx.match(a)
        if m:
            return rep + a[m.end():], True
    first = a.split()[0].lower()
    a = a[0].upper() + a[1:]
    return a, (False if (first in VERBS or first.endswith("ed")) else None)


def _gerund(act):
    w = act.split()
    if w and w[0].lower() in VERBS:
        return " ".join([VERBS[w[0].lower()]] + w[1:])
    return None


def compose(action, goal="", tools="", result=""):
    """Return resume-bullet variants (strong verb + context + measurable result)."""
    act, _ = upgrade(action)
    goal, tools, res = _clean(goal), _clean(tools), _clean(result)
    res = re.sub(r"^(?:resulting in|resulted in|which resulted in|leading to|led to)\s+", "", res, flags=re.I)
    base = act
    if tools:
        base += " " + tools if tools.lower().startswith(("using ", "in ", "with ")) else " using " + tools
    if goal:
        base += " " + (goal if goal.lower().startswith("to ") else "to " + goal)
    if not res:
        return [base + ", [add result: e.g. reducing X by N%]"]
    out, fw = [], res.split()[0].lower()
    if fw in VERBS:
        out.append(f"{base}, {VERBS[fw]} {' '.join(res.split()[1:])}")
        g = _gerund(act)
        if g:
            out.append(f"{res[0].upper() + res[1:]} by {g}" + (f" using {tools}" if tools and not tools.lower().startswith(('using ', 'in ', 'with ')) else (f" {tools}" if tools else "")))
    else:
        out.append(f"{base}, resulting in {res}")
    return out


def improve(text):
    """Quick fix for one sentence: stronger verb + metric reminder. Returns (bullet, tips)."""
    act, status = upgrade(text)
    tips = []
    if status is None:
        tips.append("Start with a strong action verb such as built, led, reduced or automated.")
    if not has_metric(act):
        tips.append("Add a number: how much, how many, how fast or how often.")
        act += ", [add result: e.g. reducing X by N%]"
    if len(act.split()) > 30:
        tips.append("Shorten it: aim for 1-2 lines (under about 25 words).")
    return act, tips
