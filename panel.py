"""Fleet terminal sidebar. Rendering is pure so snapshots work without a TTY."""

import curses
import time
import unicodedata
from contextlib import suppress


def _clean(value):
    return "".join(c if c.isprintable() else " " for c in str(value or "")).strip()


def _cells(char):
    if unicodedata.combining(char):
        return 0
    return 2 if unicodedata.east_asian_width(char) in ("W", "F") else 1


def _size(text):
    return sum(map(_cells, text))


def _wrap(text, width):
    """Wrap even uninterrupted URLs and wide characters in a narrow pane."""
    width = max(2, width)
    line = ""
    used = 0
    for char in text:
        if used + _cells(char) > width:
            cut = line.rfind(" ")
            if cut >= width // 2:
                yield line[:cut]
                line = line[cut+1:]
            else:
                yield line
                line = ""
            used = _size(line)
        if char != " " or line:
            line += char
            used += _cells(char)
    if line:
        yield line


def _clip(text, width):
    if width <= 0:
        return ""
    if _size(text) <= width:
        return text
    if width < 3:
        return "…"
    return next(_wrap(text, width - 1), "") + "…"


def _pair(left, right, width):
    right = _clip(right, max(0, width - 7))
    left = _clip(left, width - _size(right) - 1)
    return left + " " * (width - _size(left) - _size(right)) + right


STATES = {
    "queued": ("○", "muted"),
    "running": ("●", "green"),
    "blocked": ("‖", "yellow"),
    "done": ("✓", "blue"),
    "failed": ("✗", "red"),
}


def _status(status):
    if status in {"failed", "error", "offline", "cancelled", "canceled", "terminated"}:
        return STATES["failed"]
    if status in {"blocked", "waiting", "attention", "needs_input", "question"}:
        return STATES["blocked"]
    if status in {"working", "running", "active", "busy", "in_progress"}:
        return STATES["running"]
    if status in {"done", "completed", "complete", "success"}:
        return STATES["done"]
    return STATES["queued"]


def _center(text, width):
    return " " * max(0, (width - _size(text)) // 2) + text


def _flow(items, width):
    """Wrap chips as units. Retain each color span in terminal cell coordinates."""
    line, spans = "", []
    for text, tone in items:
        if line and _size(line) + 2 + _size(text) > width:
            yield _center(line, width), spans
            line, spans = "", []
        if line:
            line += "  "
        spans.append((_size(line), text, tone))
        line += text
    if line:
        yield _center(line, width), spans


def _stages(workers):
    """Keep original task numbers when laying prerequisites out first."""
    numbers = {row["id"]: i for i, row in enumerate(workers, 1)}
    remaining = {}
    for i, row in enumerate(workers, 1):
        ids = row.get("depends_on")
        if not isinstance(ids, list):
            ids = []
        remaining[i] = {numbers[d] for d in ids if isinstance(d, str) and d in numbers}
    while remaining:
        ready = [n for n, deps in remaining.items() if deps.isdisjoint(remaining)]
        if not ready:
            yield True, list(remaining.items())
            return
        yield False, [(n, remaining.pop(n)) for n in ready]


def _chip(worker, number, deps, width):
    mark, tone = _status(_clean(worker.get("status")).lower())
    start = f"[{mark} {number} "
    links = " ← " + ",".join(map(str, sorted(deps))) if deps else ""
    links = _clip(links, max(0, width - _size(start) - 2))
    title = _clean(worker.get("title")) or "Task"
    title = _clip(title, width - _size(start + links) - 1)
    return start + title + links + "]", tone


def _diagram(lanes, width):
    groups = {lane["id"]: [] for lane in lanes if not lane.get("parent")}
    roots = {lane["id"]: lane for lane in lanes if not lane.get("parent")}
    for lane in lanes:
        if lane.get("parent"):
            groups.setdefault(lane["parent"], []).append(lane)
    for key, workers in groups.items():
        yield "", "normal"
        status = _clean(roots.get(key, {}).get("status")).lower() or "unknown"
        mark, tone = _status(status)
        label = _clip(f"{mark} Orchestrator · {status}", width - 4)
        rule = "─" * (_size(label) + 2)
        for line in ("┌" + rule + "┐", f"│ {label} │", "└" + rule + "┘"):
            yield _center(line, width), tone
        for index, (cycle, stage) in enumerate(_stages(workers)):
            if cycle:
                yield _center("⚠ Dependency cycle", width), "yellow"
            else:
                yield _center("↓ then" if index else "│ dispatches", width), "muted"
            chips = (_chip(workers[n - 1], n, deps, width) for n, deps in stage)
            yield from _flow(chips, width)
    if any(groups.values()):
        yield "", "normal"
        yield from _flow(((mark + " " + name, tone)
                          for name, (mark, tone) in STATES.items()), width)


def _rows(data, width):
    lanes = data.get("lanes") or []
    yield _pair("✦ FLEET", _clean(data.get("updated")), width), "head"
    if data.get("error"):
        for line in _wrap(_clean(data["error"]), width - 2):
            yield "! " + line, "red"

    def section(title):
        yield "", "normal"
        yield title + " " + "─" * (width - len(title) - 1), "cyan"

    if lanes:
        yield from _diagram(lanes, width)

    yield from section(f"LANES  {len(lanes)}")
    if not lanes:
        yield "  No lanes", "muted"
    counts = {}
    for lane in lanes:
        parent = lane.get("parent")
        status = _clean(lane.get("status")).lower() or "unknown"
        mark, tone = _status(status)
        title = _clean(lane.get("title"))
        if parent:
            counts[parent] = counts.get(parent, 0) + 1
            label = f"{counts[parent]} {title or 'Task'}"
        else:
            label = title if title and lane["id"] not in title else "Orchestrator"
        yield _pair(f"{mark} {label}", status.replace("_", " "), width), tone
        stage = _clean(lane.get("stage"))
        reason = _clean(lane.get("reason"))
        if stage or reason:
            for line in _wrap(" · ".join(filter(None, (stage, reason))), width - 4):
                yield "    " + line, "muted"

    def items(title, key, empty, marker, tone):
        yield from section(title)
        values = data.get(key) or []
        if not values:
            yield "  " + empty, "muted"
        for value in values:
            for index, line in enumerate(_wrap(_clean(value), width - 2)):
                yield ("  " if index else marker + " ") + line, tone

    yield from items("OPEN QUESTIONS", "questions", "No open questions", "?", "yellow")
    yield from items("PULL REQUESTS", "prs", "No pull requests", "↗", "normal")
    yield from section("MACHINE")
    for key in ("cpu", "ram"):
        value = data.get(key)
        count = max(1, width - 10)
        percent = min(100, max(0, value)) if value is not None else None
        filled = round((percent or 0) * count / 100)
        meter = "█" * filled + "░" * (count - filled)
        label = f"{percent:.0f}%" if percent is not None else "n/a"
        tone = "muted" if percent is None else "yellow" if percent >= 85 else "green"
        yield _pair(f"{key.upper()}  {meter}", label, width), tone

    yield from items("CRON JOBS", "cron", "No jobs scheduled", "·", "normal")


def render(data, width=44):
    """Return plain text lines for a one-time snapshot."""
    return [_clip(line, width).rstrip() for line, _ in _rows(data, width)]


def _styles():
    styles = {"normal": 0, "head": curses.A_BOLD, "muted": curses.A_DIM,
              "cyan": curses.A_BOLD, "green": curses.A_BOLD, "blue": curses.A_BOLD, "yellow": 0, "red": curses.A_BOLD}
    if curses.has_colors():
        colors = (curses.COLOR_CYAN, curses.COLOR_GREEN, curses.COLOR_YELLOW, curses.COLOR_RED, curses.COLOR_BLUE)
        with suppress(curses.error):
            curses.use_default_colors()
            for index, (name, color) in enumerate(zip(("cyan", "green", "yellow", "red", "blue"), colors), 1):
                curses.init_pair(index, color, -1)
                styles[name] |= curses.color_pair(index)
            styles["head"] = styles["cyan"] | curses.A_REVERSE
    return styles


def _main(screen, get_data):
    with suppress(curses.error):
        curses.curs_set(0)
    styles = _styles()
    start = 0
    refresh = 0
    while True:
        if time.monotonic() >= refresh:
            data = get_data()
            refresh = time.monotonic() + 1
        height, cols = screen.getmaxyx()
        width = max(1, cols - 2)
        page = max(1, height - 2)
        rows = list(_rows(data, width))
        limit = max(0, len(rows) - 1 - page)
        start = min(limit, max(0, start))
        visible = rows[:1] + rows[1+start:1+start+page]
        screen.erase()
        footer = _pair("↑↓ scroll   q quit" if limit else "q quit",
                       f"{start+1}–{start+page}/{len(rows)-1}" if limit else "", width)
        visible.extend([("", "normal")] * (height - 1 - len(visible)))
        visible.append((footer, "muted"))
        for y, (line, style) in enumerate(visible):
            with suppress(curses.error):
                if isinstance(style, list):
                    pad = len(line) - len(line.lstrip(" "))
                    for offset, text, tone in style:
                        x = pad + offset
                        screen.addstr(y, 1 + x, _clip(text, width - x), styles[tone])
                else:
                    screen.addstr(y, 1, _clip(line, width), styles[style])
        screen.refresh()
        screen.timeout(max(1, int(1000 * (refresh - time.monotonic()))))
        key = screen.getch()
        if key in (ord("q"), ord("Q"), 27):
            return
        start += {curses.KEY_DOWN: 1, ord("j"): 1, curses.KEY_UP: -1, ord("k"): -1,
                  curses.KEY_NPAGE: page, curses.KEY_PPAGE: -page,
                  curses.KEY_HOME: -start, curses.KEY_END: limit}.get(key, 0)


def run(get_data):
    """Refresh the sidebar once per second until the user quits."""
    curses.wrapper(_main, get_data)
