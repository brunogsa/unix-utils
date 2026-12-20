BAR_CELLS = 10
BAR_FILLED = "▓"
BAR_EMPTY = "░"
BAR_CURSOR = "│"
SECONDS_PER_MINUTE = 60
MINUTES_PER_HOUR = 60
MINUTES_PER_DAY = 24 * 60
FIVE_HOUR_WINDOW_MINUTES = 300


def find_rate_limit_snapshot(state):
    snapshots = state.get("account", {}).get("rate_limits")
    if not isinstance(snapshots, list) or not snapshots:
        return None
    codex_snapshots = [
        snapshot for snapshot in snapshots
        if snapshot.get("limit_id") == "codex"
    ]
    return (codex_snapshots or snapshots)[0]


def format_countdown(seconds_left):
    minutes_left = max(0, int(seconds_left)) // SECONDS_PER_MINUTE
    days, minutes_of_day = divmod(minutes_left, MINUTES_PER_DAY)
    hours, minutes = divmod(minutes_of_day, MINUTES_PER_HOUR)
    parts = []
    if days:
        parts.append(f"{days}d")
    if days or hours:
        parts.append(f"{hours}hr")
    parts.append(f"{minutes}m")
    return " ".join(parts)


def format_usage_bar(used_percent, elapsed_fraction):
    filled_cells = min(BAR_CELLS, round(used_percent * BAR_CELLS / 100))
    cursor_cell = None
    if elapsed_fraction is not None:
        cursor_cell = min(BAR_CELLS - 1, max(0, int(elapsed_fraction * BAR_CELLS)))
    cells = []
    for cell in range(BAR_CELLS):
        if cell == cursor_cell:
            cells.append(BAR_CURSOR)
        else:
            cells.append(BAR_FILLED if cell < filled_cells else BAR_EMPTY)
    return "".join(cells)


def format_window_length(window_minutes):
    if window_minutes % MINUTES_PER_DAY == 0:
        return f"{window_minutes // MINUTES_PER_DAY}d"
    if window_minutes % MINUTES_PER_HOUR == 0:
        return f"{window_minutes // MINUTES_PER_HOUR}h"
    return f"{window_minutes}m"


def format_usage_window(window, current_time):
    """Raises ValueError when the window has no length, so the
    widget shows a warning rather than a guessed label."""
    used_percent = window["used_percent"]
    resets_at = window.get("resets_at")
    window_minutes = window.get("window_minutes")
    if not window_minutes:
        raise ValueError("rate-limit window carries no window_minutes")
    text = f"{format_window_length(window_minutes)} {round(used_percent)}%"
    if resets_at is None:
        return text
    seconds_left = resets_at - current_time()
    window_seconds = window_minutes * SECONDS_PER_MINUTE
    elapsed_fraction = 1 - seconds_left / window_seconds
    bar = format_usage_bar(used_percent, elapsed_fraction)
    return f"{text} {bar} in {format_countdown(seconds_left)}"


def order_windows_shortest_first(snapshot):
    """Present windows, shortest first, as the Claude HUD shows
    them. When any window has no length, keep Codex's own order
    so the lengthless one warns in its own slot."""
    windows = [
        window
        for window in (
            snapshot.get("primary_limit"), snapshot.get("secondary_limit")
        )
        if window is not None
    ]
    if all(window.get("window_minutes") for window in windows):
        return sorted(windows, key=lambda window: window["window_minutes"])
    return windows


def select_slot_window(windows, position):
    """Slot 0 takes only a window of exactly 300 minutes, slot 1
    the shortest other one.

    When any window has no length, none can be told from the 5h
    one, so Codex's own order decides and the lengthless one
    warns in its slot."""
    if not all(window.get("window_minutes") for window in windows):
        return windows[position] if position < len(windows) else None
    five_hour = [
        window for window in windows
        if window["window_minutes"] == FIVE_HOUR_WINDOW_MINUTES
    ]
    others = [
        window for window in windows
        if window["window_minutes"] != FIVE_HOUR_WINDOW_MINUTES
    ]
    slot_windows = [five_hour[:1], others[:1]][position]
    return slot_windows[0] if slot_windows else None


def read_usage_window_text(state, position, current_time):
    snapshot = find_rate_limit_snapshot(state)
    windows = order_windows_shortest_first(snapshot) if snapshot else []
    window = select_slot_window(windows, position)
    if window is not None:
        return format_usage_window(window, current_time)
    return None
