# Pure helper functions used across the whole project.
#
# Rules:
# - No UI code here
# - No database code here
# - No AI code here
# - Pure Python only
from datetime import date, datetime, timedelta
from config import URGENCY, COLORS



def format_seconds(seconds: int) -> str:
    """
    Converts seconds into a readable time string.
    Used on timer display where precision matters.

    Examples:
        5400 → "1h 30m 00s"
        90   → "01m 30s"
        45   → "00m 45s"

    Args:
        seconds: total seconds to format
    """
    hrs  = seconds // 3600
    mins = (seconds % 3600) // 60
    secs = seconds % 60

    if hrs > 0:
        return f"{hrs}h {mins:02d}m {secs:02d}s"
    return f"{mins:02d}m {secs:02d}s"


def format_seconds_short(seconds: int) -> str:
    """
    Converts seconds into a short readable string.
    Used on task cards where space is limited.

    Examples:
        5400 → "1h 30m"
        2700 → "45m"
        0    → "0m"

    Args:
        seconds: total seconds to format
    """
    hrs  = seconds // 3600
    mins = (seconds % 3600) // 60

    if hrs > 0:
        return f"{hrs}h {mins}m"
    return f"{mins}m"


def calculate_end_time(start_time: str, duration_mins: int) -> str:
    """
    Calculates end time given a start time and duration.
    Used in conflict checker and schedule display.

    Examples:
        "10:00" + 120 → "12:00"
        "23:00" + 90  → "00:30"

    Args:
        start_time:    time string HH:MM
        duration_mins: length in minutes
    """
    hrs, mins  = map(int, start_time.split(":"))
    total_mins = hrs * 60 + mins + duration_mins

    # use modulo to handle midnight overflow
    end_hrs  = (total_mins // 60) % 24
    end_mins = total_mins % 60

    return f"{end_hrs:02d}:{end_mins:02d}"



def today_str() -> str:
    """
    Returns today's date as a string.
    Used when creating scheduled sessions.

    Example:
        → "2026-02-25"
    """
    return date.today().strftime("%Y-%m-%d")


def now_str() -> str:
    """
    Returns current datetime as a string.
    Used when starting a timer session.

    Example:
        → "2026-02-25 10:30:00"
    """
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def days_until(date_str: str) -> int:
    """
    Returns number of days until a deadline.
    Negative means deadline has passed.
    Used in task cards for deadline countdown.

    Examples:
        "2026-03-05" → 8
        "2026-02-20" → -5 (overdue)

    Args:
        date_str: date string YYYY-MM-DD
    """
    deadline = datetime.strptime(date_str, "%Y-%m-%d").date()
    return (deadline - date.today()).days


def format_date(date_str: str) -> str:
    """
    Converts a date string into a short readable format.
    Used in task cards and schedule page.

    Example:
        "2026-03-05" → "Mar 05"

    Args:
        date_str: date string YYYY-MM-DD
    """
    return datetime.strptime(date_str, "%Y-%m-%d").strftime("%b %d")


def format_date_full(date_str: str) -> str:
    """
    Converts a date string into a full readable format.
    Used in Today page header.

    Example:
        "2026-02-25" → "Wednesday, February 25"

    Args:
        date_str: date string YYYY-MM-DD
    """
    return datetime.strptime(date_str, "%Y-%m-%d").strftime("%A, %B %d")

def get_urgency(days_left: int) -> str:
    """
    Returns urgency level based on days until deadline.
    Uses thresholds defined in config.py — never hardcoded.
    Used in Today, Plan, and Schedule pages.

    Examples:
        2  → "high"
        5  → "medium"
        10 → "low"
        20 → "none"

    Args:
        days_left: number of days until deadline
    """
    if days_left <= URGENCY["high"]:
        return "high"
    elif days_left <= URGENCY["medium"]:
        return "medium"
    elif days_left <= URGENCY["low"]:
        return "low"
    else:
        return "none"


def calculate_streak(daily_data: list[dict]) -> int:
    """
    Counts consecutive study days ending at today.
    Used by Dashboard for streak metric.

    Args:
        daily_data: list of dicts with "study_date" keys (YYYY-MM-DD)
    """
    if not daily_data:
        return 0

    studied_dates = {row["study_date"] for row in daily_data}
    streak = 0
    current = date.today()

    while current.strftime("%Y-%m-%d") in studied_dates:
        streak += 1
        current -= timedelta(days=1)

    return streak


def get_subject_by_id(
    subjects: list[dict],
    subject_id: int,
) -> dict | None:
    """
    Finds and returns a subject dict from a list by id.
    Avoids repeating this lookup logic in every page.
    Returns None if subject not found.

    Args:
        subjects:   list of subject dicts from database
        subject_id: id of the subject to find
    """
    return next(
        (s for s in subjects if s["id"] == subject_id),
        None,
    )


def build_calendar_events(
    tasks: list[dict],
    fixed_events: list[dict],
    subjects: list[dict],
    weeks: int = 4,
) -> list[dict]:
    """
    Converts tasks and fixed events from database
    into FullCalendar event dicts.
    Expands recurring items into individual date entries.
    """
    from datetime import date, timedelta, datetime

    events = []
    today = date.today()

    days_map = {
        "Mon": 0, "Tue": 1, "Wed": 2,
        "Thu": 3, "Fri": 4, "Sat": 5, "Sun": 6,
    }

    # ── expand tasks ──
    for task in tasks:
        if task["completed"]:
            continue
        if not task["scheduled_days"] or not task["scheduled_time"]:
            continue

        scheduled = task["scheduled_days"].split(",")
        time_str = task["scheduled_time"]  # "06:00"
        minutes = task["daily_minutes"] or 60

        # find subject color
        subject = next(
            (s for s in subjects if s["id"] == task["subject_id"]),
            None,
        )
        color = subject["color"] if subject else COLORS["muted"]

        # deadline as end boundary
        deadline = None
        if task["deadline"]:
            deadline = datetime.strptime(
                task["deadline"], "%Y-%m-%d"
            ).date()

        # generate events for each matching day
        for day_offset in range(weeks * 7):
            current = today + timedelta(days=day_offset)

            # stop at deadline
            if deadline and current > deadline:
                break

            day_name = current.strftime("%a")  # "Mon", "Tue" etc.
            if day_name not in scheduled:
                continue

            start_dt = f"{current}T{time_str}:00"
            # calculate end time
            start_h, start_m = map(int, time_str.split(":"))
            total_mins = start_h * 60 + start_m + minutes
            end_h = total_mins // 60
            end_m = total_mins % 60
            end_dt = f"{current}T{end_h:02d}:{end_m:02d}:00"

            events.append({
                "title": task["title"],
                "start": start_dt,
                "end": end_dt,
                "color": color,
            })

    # ── expand fixed events ──
    for fe in fixed_events:
        time_str = fe["start_time"]
        minutes = fe["duration_mins"]

        subject = next(
            (s for s in subjects if s["id"] == fe["subject_id"]),
            None,
        )
        color = subject["color"] if subject else "#FF6B6B"

        start_date = datetime.strptime(
            fe["start_date"], "%Y-%m-%d"
        ).date()
        end_date = None
        if fe["end_date"]:
            end_date = datetime.strptime(
                fe["end_date"], "%Y-%m-%d"
            ).date()

        # calculate end time string
        start_h, start_m = map(int, time_str.split(":"))
        total_mins = start_h * 60 + start_m + minutes
        end_h = total_mins // 60
        end_m = total_mins % 60
        end_time_str = f"{end_h:02d}:{end_m:02d}"

        if fe["repeat_type"] == "once":
            events.append({
                "title": f"📌 {fe['title']}",
                "start": f"{fe['start_date']}T{time_str}:00",
                "end": f"{fe['start_date']}T{end_time_str}:00",
                "color": color,
            })

        elif fe["repeat_type"] == "daily":
            for day_offset in range(weeks * 7):
                current = today + timedelta(days=day_offset)
                if current < start_date:
                    continue
                if end_date and current > end_date:
                    break
                events.append({
                    "title": f"📌 {fe['title']}",
                    "start": f"{current}T{time_str}:00",
                    "end": f"{current}T{end_time_str}:00",
                    "color": color,
                })

        elif fe["repeat_type"] == "weekly" and fe["repeat_days"]:
            repeat_on = fe["repeat_days"].split(",")
            for day_offset in range(weeks * 7):
                current = today + timedelta(days=day_offset)
                if current < start_date:
                    continue
                if end_date and current > end_date:
                    break
                if current.strftime("%a") in repeat_on:
                    events.append({
                        "title": f"📌 {fe['title']}",
                        "start": f"{current}T{time_str}:00",
                        "end": f"{current}T{end_time_str}:00",
                        "color": color,
                    })

    return events