"""Finds clickable things in the active window (Windows UI Automation) for 'show numbers'."""
import ctypes
import time

CLICKABLE = {"ButtonControl", "HyperlinkControl", "MenuItemControl", "TabItemControl", "CheckBoxControl",
             "RadioButtonControl", "ListItemControl", "TreeItemControl", "EditControl", "ComboBoxControl",
             "SplitButtonControl", "DataItemControl", "HeaderItemControl"}


def virtual_screen():
    """(left, top, width, height) of all monitors together."""
    try:
        u = ctypes.windll.user32
        return u.GetSystemMetrics(76), u.GetSystemMetrics(77), u.GetSystemMetrics(78), u.GetSystemMetrics(79)
    except Exception:
        return 0, 0, 1920, 1080


def foreground():
    u = ctypes.windll.user32
    h = u.GetForegroundWindow()
    buf = ctypes.create_unicode_buffer(256)
    u.GetWindowTextW(h, buf, 256)
    return h, buf.value


def scan(max_items=150, budget=6.0):
    """Return (items, window_title). Each item: num, left, top, cx, cy, name, type."""
    import uiautomation as auto
    hwnd, title = foreground()
    if not hwnd:
        return [], title
    root = auto.ControlFromHandle(hwnd)
    vx, vy, vw, vh = virtual_screen()
    items, seen, t0 = [], set(), time.time()
    for c, _depth in auto.WalkControl(root, includeTop=False, maxDepth=14):
        if time.time() - t0 > budget or len(items) >= max_items * 2:
            break
        try:
            if c.ControlTypeName not in CLICKABLE or c.IsOffscreen:
                continue
            r = c.BoundingRectangle
            if r.width() < 6 or r.height() < 6 or r.right <= vx or r.bottom <= vy \
                    or r.left >= vx + vw or r.top >= vy + vh:
                continue
            name = (c.Name or "").strip()
            key = (r.left, r.top, r.right, r.bottom, name)
            if key in seen:
                continue
            seen.add(key)
            items.append({"left": r.left, "top": r.top, "cx": (r.left + r.right) // 2,
                          "cy": (r.top + r.bottom) // 2, "name": name,
                          "type": c.ControlTypeName.replace("Control", "")})
        except Exception:
            continue
    items.sort(key=lambda i: (round(i["top"] / 12), i["left"]))   # reading order
    items = items[:max_items]
    for n, i in enumerate(items, 1):
        i["num"] = n
    return items, title
