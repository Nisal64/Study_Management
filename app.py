

# app.py
# Main entry point.
#only UI code.
# Connects to database through DatabaseManager.
import streamlit as st
from datetime import date, datetime,timedelta
from database_supabase import DatabaseManager
from config import APP_NAME, APP_ICON, EVENT_TYPES, REPEAT_TYPES, LLM_PROVIDERS
from settings import load_settings, save_settings
from utils import today_str, days_until, format_date, get_urgency, get_subject_by_id, format_date_full, calculate_end_time, format_seconds_short, calculate_streak
import os
import base64
import hashlib
import secrets
import urllib.parse
from dotenv import load_dotenv
from supabase import create_client, ClientOptions

load_dotenv()

st.set_page_config(
    page_title=APP_NAME,
    page_icon=APP_ICON,
    layout="wide",
    initial_sidebar_state="expanded",
)

# ── AUTH ──────────────────────────────────────────────────────
# Google OAuth via Supabase, using PKCE flow so the auth code
# comes back as ?code=... (readable by Streamlit) instead of
# #access_token=... (which only the browser can see).
#
# REDIRECT_URL must match the URL Streamlit is actually served at.
# Locally that's http://localhost:8501; on Streamlit Cloud it's
# https://<app>.streamlit.app. Set REDIRECT_URL in the env (or in
# the Streamlit Cloud secrets panel) to override the default.
REDIRECT_URL = os.environ.get("REDIRECT_URL", "http://localhost:8501")

# The supabase client is @st.cache_resource (process-global) so
# the same instance serves every session. Needed for the
# exchange_code_for_session call on callback, but we do NOT rely
# on its internal PKCE storage — see below.
@st.cache_resource
def get_supabase_client():
    return create_client(
        os.environ["SUPABASE_URL"],
        os.environ["SUPABASE_KEY"],
        options=ClientOptions(flow_type="pkce"),
    )

supabase = get_supabase_client()

# ── PKCE, our way ─────────────────────────────────────────────
# supabase-py's built-in PKCE flow stores the verifier in a single
# fixed-key slot in the client's in-memory storage. On Streamlit Cloud
# that slot gets clobbered by reruns and concurrent sessions, so the
# verifier in storage at callback time no longer matches the challenge
# baked into the OAuth URL — and the exchange fails with
# "code challenge does not match previously saved code verifier".
#
# Fix: generate ONE verifier for the process lifetime (cached via
# @st.cache_resource so all sessions see the same value), build the
# OAuth URL ourselves with its derived challenge, and pass the same
# verifier explicitly to exchange_code_for_session (supabase-py's
# signature accepts "code_verifier" and only falls back to storage
# lookup when not supplied). Reusing one verifier is slightly less
# strict than textbook PKCE but equivalent to the localhost/dev
# behaviour and plenty for a demo app.
@st.cache_resource
def get_pkce_verifier() -> str:
    """One random verifier per process, reused across every login flow."""
    return secrets.token_urlsafe(64)

def build_oauth_url(verifier: str) -> str:
    """Build the Supabase /authorize URL by hand using our own verifier."""
    challenge = (
        base64.urlsafe_b64encode(
            hashlib.sha256(verifier.encode("ascii")).digest()
        )
        .rstrip(b"=")
        .decode("ascii")
    )
    params = {
        "provider": "google",
        "code_challenge": challenge,
        "code_challenge_method": "s256",
        "redirect_to": REDIRECT_URL,
    }
    return (
        f"{os.environ['SUPABASE_URL']}/auth/v1/authorize?"
        + urllib.parse.urlencode(params)
    )

pkce_verifier = get_pkce_verifier()

# Step 1: if Google just redirected back with ?code=..., exchange
# it for a session. Pass our verifier explicitly so supabase-py
# doesn't even touch its internal storage.
if "code" in st.query_params and "user" not in st.session_state:
    try:
        resp = supabase.auth.exchange_code_for_session({
            "auth_code": st.query_params["code"],
            "code_verifier": pkce_verifier,
        })
        st.session_state["user"] = resp.user
        st.query_params.clear()
        st.rerun()
    except Exception as e:
        st.query_params.clear()
        st.error(f"Login failed: {e}")

# Step 2: if there's no user in session, show the login screen
# and stop — nothing below this runs until the user is in.
if "user" not in st.session_state:
    st.title("🔐 Study Planner Login")
    st.info("Please log in with Google to continue.")

    # st.link_button is Streamlit's native external-link button — it
    # navigates the top-level window correctly even on Streamlit Cloud,
    # where markdown-rendered <a target="_top"> sometimes gets its
    # target attribute stripped by the HTML sanitizer.
    st.link_button(
        "Login with Google",
        build_oauth_url(pkce_verifier),
        use_container_width=False,
        type="primary",
    )
    st.stop()

# DATABASE — one instance per user, stored in session state
# so it persists across Streamlit reruns. It's scoped to the
# logged-in user_id, so every query is automatically filtered
# to that user's rows only.
if "db" not in st.session_state:
    st.session_state.db = DatabaseManager(
        user_id=st.session_state["user"].id,
    )
    st.session_state.db.create_tables()
    # migrate handles adding new columns to existing databases
    st.session_state.db.migrate()

# shortcut for database instance
db = st.session_state.db

# PAGES — placeholders

def page_today() -> None:
    """
    Today page — shows today's tasks and timer.
    Fetches all data from database on every load.
    """
    import time

    st.title("Today")
    st.caption(format_date_full(today_str()))

    # fetch data once — passed to helpers
    subjects = db.get_subjects()
    tasks    = db.get_tasks()

    # separate tasks by type
    study_tasks = [
        t for t in tasks
        if t["task_type"] != "quick" and not t["completed"]
    ]
    quick_tasks = [t for t in tasks if t["task_type"] == "quick"]
    deadline_tasks = sorted(
        [t for t in tasks if t["deadline"] and not t["completed"]],
        key=lambda t: t["deadline"],
    )

    # ── timer session state setup ──
    if "timer_task_id" not in st.session_state:
        st.session_state.timer_task_id    = None
    if "timer_start_time" not in st.session_state:
        st.session_state.timer_start_time = None
    if "timer_db_session_id" not in st.session_state:
        # stores the database timer_session id
        # so we can update it on stop
        st.session_state.timer_db_session_id = None

    # ── active timer banner ──
    if st.session_state.timer_task_id is not None:
        _render_timer_banner(tasks=tasks)

    st.divider()

    # ── main layout ──
    left, right = st.columns([2, 1])

    with left:
        _render_study_tasks(
            study_tasks=study_tasks,
            subjects=subjects,
        )
        st.divider()
        _render_quick_tasks(
            quick_tasks=quick_tasks,
            subjects=subjects,
        )

    with right:
        _render_deadline_panel(
            deadline_tasks=deadline_tasks,
            subjects=subjects,
        )

    # auto rerun every second while timer is active
    if st.session_state.timer_task_id is not None:
        time.sleep(1)
        st.rerun()

def _render_timer_banner(tasks: list[dict]) -> None:
    """
    Renders the active timer banner at top of Today page.
    Shows task name, elapsed time, and stop button.
    Only shown when a timer is running.
    """
    import time
    from utils import format_seconds

    active_task = next(
        (t for t in tasks
         if t["id"] == st.session_state.timer_task_id),
        None,
    )

    if not active_task:
        return

    elapsed = int(time.time() - st.session_state.timer_start_time)

    with st.container(border=True):
        col1, col2, col3 = st.columns([3, 1, 1])

        with col1:
            st.markdown(f"⏱️ **Tracking:** {active_task['title']}")

        with col2:
            st.markdown(f"### {format_seconds(seconds=elapsed)}")

        with col3:
            if st.button(
                "⏹ Stop",
                use_container_width=True,
                type="primary",
                key="stop_banner",
            ):
                _stop_timer()
                st.rerun()


def _start_timer(task_id: int) -> None:
    """
    Starts the timer for a task.
    Records start time in session state and
    creates a timer session row in the database.

    Args:
        task_id: which task to start timing
    """
    import time
    from utils import now_str

    # stop any running timer first
    if st.session_state.timer_task_id is not None:
        _stop_timer()

    # record start in session state
    st.session_state.timer_task_id    = task_id
    st.session_state.timer_start_time = time.time()

    # create timer session in database — returns session id
    session_id = db.start_timer_session(
        task_id=task_id,
        start_time=now_str(),
    )
    # store session id so stop_timer can update it
    st.session_state.timer_db_session_id = session_id


def _stop_timer() -> None:
    """
    Stops the active timer.
    Calculates duration and saves to database.
    Clears timer state.
    """
    import time
    from utils import now_str

    if st.session_state.timer_task_id is None:
        return

    elapsed = int(time.time() - st.session_state.timer_start_time)

    # save end time and duration to database
    db.stop_timer_session(
        session_id=st.session_state.timer_db_session_id,
        end_time=now_str(),
        duration_seconds=elapsed,
    )

    # clear timer state
    st.session_state.timer_task_id       = None
    st.session_state.timer_start_time    = None
    st.session_state.timer_db_session_id = None


def _render_study_tasks(
    study_tasks: list[dict],
    subjects: list[dict],
) -> None:
    """
    Renders the study tasks section on Today page.
    Shows deadline urgency and timer controls.

    Args:
        study_tasks: non-quick incomplete tasks
        subjects:    all subjects for name lookup
    """
    import time
    from utils import format_seconds, format_seconds_short

    st.markdown("#### 📋 Study Tasks")

    if not study_tasks:
        st.info("No study tasks yet. Add some in the Plan page!")
        return

    for task in study_tasks:
        subject      = get_subject_by_id(
            subjects=subjects,
            subject_id=task["subject_id"],
        )
        subject_name = subject["name"] if subject else "Unknown"
        is_active    = st.session_state.timer_task_id == task["id"]

        # calculate deadline urgency
        if task["deadline"]:
            days_left = days_until(date_str=task["deadline"])
            urgency   = get_urgency(days_left=days_left)
            urgency_icons = {
                "high":   "🔴",
                "medium": "🟠",
                "low":    "🟢",
                "none":   "🟢",
            }
            deadline_text = (
                f"{urgency_icons[urgency]} "
                f"{days_left} days left"
            )
        else:
            deadline_text = "No deadline"

        # get total tracked time for this task
        total_tracked = db.get_total_tracked(task_id=task["id"])

        # calculate live elapsed if this task is active
        if is_active:
            elapsed = int(
                time.time() - st.session_state.timer_start_time
            )
            tracked_display = format_seconds(
                seconds=total_tracked + elapsed
            )
        else:
            tracked_display = format_seconds_short(
                seconds=total_tracked
            )

        with st.container(border=True):
            col1, col2 = st.columns([3, 1])

            with col1:
                st.markdown(f"**{task['title']}**")
                st.caption(
                    f"{subject_name}  ·  "
                    f"{task['daily_minutes']} min/day  ·  "
                    f"{deadline_text}"
                )
                if total_tracked > 0 or is_active:
                    st.caption(f"⏱ Total studied: {tracked_display}")

            with col2:
                if is_active:
                    if st.button(
                        "⏹ Stop",
                        key=f"stop_{task['id']}",
                        use_container_width=True,
                        type="primary",
                    ):
                        _stop_timer()
                        st.rerun()
                else:
                    if st.button(
                        "▶ Start",
                        key=f"start_{task['id']}",
                        use_container_width=True,
                    ):
                        _start_timer(task_id=task["id"])
                        st.rerun()


def _render_quick_tasks(
    quick_tasks: list[dict],
    subjects: list[dict],
) -> None:
    """
    Renders the quick tasks section on Today page.
    Click to mark done — saves to database immediately.

    Args:
        quick_tasks: tasks with type 'quick'
        subjects:    all subjects for name lookup
    """
    st.markdown("#### ⚡ Quick Tasks")

    if not quick_tasks:
        st.info("No quick tasks.")
        return

    for task in quick_tasks:
        subject      = get_subject_by_id(
            subjects=subjects,
            subject_id=task["subject_id"],
        )
        subject_name = subject["name"] if subject else "Unknown"

        with st.container(border=True):
            col1, col2 = st.columns([4, 1])

            with col1:
                if task["completed"]:
                    st.markdown(
                        f"~~{task['title']}~~  `{subject_name}`"
                    )
                else:
                    st.markdown(
                        f"{task['title']}  `{subject_name}`"
                    )

            with col2:
                label = "✓ Done" if task["completed"] else "Mark Done"
                if st.button(
                    label,
                    key=f"quick_{task['id']}",
                    use_container_width=True,
                ):
                    db.mark_task_complete(
                        task_id=task["id"],
                        # toggle completion status
                        completed=not task["completed"],
                    )
                    st.rerun()


def _render_deadline_panel(
    deadline_tasks: list[dict],
    subjects: list[dict],
) -> None:
    """
    Renders upcoming deadlines panel on the right.
    Sorted by nearest deadline first.

    Args:
        deadline_tasks: incomplete tasks with deadlines
        subjects:       all subjects for name lookup
    """
    st.markdown("#### 🗓 Upcoming Deadlines")

    if not deadline_tasks:
        st.info("No upcoming deadlines.")
        return

    for task in deadline_tasks:
        subject      = get_subject_by_id(
            subjects=subjects,
            subject_id=task["subject_id"],
        )
        subject_name = subject["name"] if subject else "Unknown"
        days_left    = days_until(date_str=task["deadline"])
        urgency      = get_urgency(days_left=days_left)

        with st.container(border=True):
            st.markdown(f"**{task['title']}**")
            st.caption(
                f"{subject_name}  ·  "
                f"{format_date(date_str=task['deadline'])}"
            )
            if urgency == "high":
                st.error(f"{days_left} days left")
            elif urgency == "medium":
                st.warning(f"{days_left} days left")
            else:
                st.success(f"{days_left} days left")








def page_dashboard() -> None:
    """
    Dashboard page — study analytics and progress tracking.
    Shows metrics, charts, and study patterns.
    """
    import pandas as pd
    import altair as alt
    from config import COLORS

    st.title("Dashboard")
    st.caption("Your study analytics and progress")

    # ── Fetch all dashboard data ──
    daily_data       = db.get_study_time_by_date(days=365)
    subject_data     = db.get_study_time_by_subject()
    task_stats       = db.get_task_completion_stats()
    planned_actual   = db.get_planned_vs_actual()
    patterns_data    = db.get_study_patterns()
    today_seconds    = db.get_today_study_time()

    total_seconds = sum(row["total_seconds"] for row in daily_data)
    streak = calculate_streak(daily_data)
    total_tasks = task_stats["completed"] + task_stats["pending"]

    # ── Section 1: Summary Metrics ──
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Total Study Time", format_seconds_short(total_seconds))
    c2.metric("Current Streak", f"{streak} day{'s' if streak != 1 else ''}")
    c3.metric("Tasks Completed", f"{task_stats['completed']} / {total_tasks}" if total_tasks > 0 else "0")
    c4.metric("Today", format_seconds_short(today_seconds))

    st.divider()

    # ── Section 2: Study Time Over Time ──
    st.markdown("#### Study Time Over Time")

    range_option = st.radio(
        "Time range",
        ["Last 7 days", "Last 30 days", "All time"],
        horizontal=True,
        label_visibility="collapsed",
    )
    range_days = {"Last 7 days": 7, "Last 30 days": 30, "All time": 365}[range_option]
    filtered_daily = db.get_study_time_by_date(days=range_days)

    if filtered_daily:
        df_daily = pd.DataFrame(filtered_daily)
        df_daily["date"] = pd.to_datetime(df_daily["study_date"])
        df_daily["hours"] = df_daily["total_seconds"] / 3600

        # fill zero-days
        all_dates = pd.date_range(
            end=pd.Timestamp.today().normalize(),
            periods=range_days,
            freq="D",
        )
        df_daily = (
            df_daily.set_index("date")
            .reindex(all_dates, fill_value=0)
            .reset_index()
            .rename(columns={"index": "date"})
        )
        if "hours" not in df_daily.columns:
            df_daily["hours"] = 0.0

        chart = (
            alt.Chart(df_daily)
            .mark_bar(cornerRadiusTopLeft=3, cornerRadiusTopRight=3)
            .encode(
                x=alt.X("date:T", title="Date"),
                y=alt.Y("hours:Q", title="Hours"),
                color=alt.value(COLORS["accent"]),
                tooltip=[
                    alt.Tooltip("date:T", title="Date", format="%b %d"),
                    alt.Tooltip("hours:Q", title="Hours", format=".1f"),
                ],
            )
        )
        st.altair_chart(chart, use_container_width=True)
    else:
        st.info("Start tracking study time to see your progress here.")

    st.divider()

    # ── Section 3 + 4: Subject Breakdown & Task Progress ──
    left, right = st.columns(2)

    with left:
        st.markdown("#### Time Per Subject")
        if subject_data:
            df_subj = pd.DataFrame(subject_data)
            df_subj["hours"] = df_subj["total_seconds"] / 3600

            color_scale = alt.Scale(
                domain=df_subj["subject_name"].tolist(),
                range=df_subj["subject_color"].tolist(),
            )
            chart = (
                alt.Chart(df_subj)
                .mark_bar(cornerRadiusEnd=3)
                .encode(
                    x=alt.X("hours:Q", title="Hours"),
                    y=alt.Y("subject_name:N", sort="-x", title=""),
                    color=alt.Color("subject_name:N", scale=color_scale, legend=None),
                    tooltip=[
                        alt.Tooltip("subject_name:N", title="Subject"),
                        alt.Tooltip("hours:Q", title="Hours", format=".1f"),
                    ],
                )
            )
            st.altair_chart(chart, use_container_width=True)
        else:
            st.info("No study time recorded yet.")

    with right:
        st.markdown("#### Task Progress")
        if total_tasks > 0:
            completion_pct = task_stats["completed"] / total_tasks
            st.metric("Completed", f"{task_stats['completed']} of {total_tasks}")
            st.progress(completion_pct)
            st.caption(f"{completion_pct:.0%} complete")

            st.metric("Pending", task_stats["pending"])
        else:
            st.info("No tasks created yet.")

    st.divider()

    # ── Section 5: Planned vs Actual ──
    st.markdown("#### Planned vs Actual")
    if planned_actual:
        rows = []
        for task in planned_actual:
            planned_hrs = (task["daily_minutes"] or 0) / 60
            actual_hrs = task["actual_seconds"] / 3600
            rows.append({"task": task["title"], "Planned (daily)": planned_hrs, "Actual (total)": actual_hrs})

        df_pa = pd.DataFrame(rows)
        df_melted = df_pa.melt(
            id_vars=["task"],
            value_vars=["Planned (daily)", "Actual (total)"],
            var_name="type",
            value_name="hours",
        )
        chart = (
            alt.Chart(df_melted)
            .mark_bar(cornerRadiusTopLeft=3, cornerRadiusTopRight=3)
            .encode(
                x=alt.X("task:N", title="", axis=alt.Axis(labelAngle=-45)),
                y=alt.Y("hours:Q", title="Hours"),
                color=alt.Color(
                    "type:N",
                    scale=alt.Scale(
                        domain=["Planned (daily)", "Actual (total)"],
                        range=[COLORS["muted"], COLORS["accent"]],
                    ),
                    title="",
                ),
                xOffset="type:N",
                tooltip=[
                    alt.Tooltip("task:N", title="Task"),
                    alt.Tooltip("type:N", title="Type"),
                    alt.Tooltip("hours:Q", title="Hours", format=".1f"),
                ],
            )
        )
        st.altair_chart(chart, use_container_width=True)
    else:
        st.info("No active tasks to compare.")

    st.divider()

    # ── Section 6: Study Patterns ──
    st.markdown("#### Study Patterns")
    if patterns_data:
        df_patterns = pd.DataFrame(patterns_data)

        day_names = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"]
        left_col, right_col = st.columns(2)

        with left_col:
            st.markdown("##### By Day of Week")
            df_dow = df_patterns.groupby("day_of_week", as_index=False)["total_seconds"].sum()
            df_dow["hours"] = df_dow["total_seconds"] / 3600
            df_dow["day"] = df_dow["day_of_week"].map(lambda x: day_names[x])

            chart = (
                alt.Chart(df_dow)
                .mark_bar(cornerRadiusTopLeft=3, cornerRadiusTopRight=3)
                .encode(
                    x=alt.X("day:N", sort=day_names, title=""),
                    y=alt.Y("hours:Q", title="Hours"),
                    color=alt.value(COLORS["accent"]),
                    tooltip=[
                        alt.Tooltip("day:N", title="Day"),
                        alt.Tooltip("hours:Q", title="Hours", format=".1f"),
                    ],
                )
            )
            st.altair_chart(chart, use_container_width=True)

        with right_col:
            st.markdown("##### By Time of Day")
            df_hour = df_patterns.groupby("hour", as_index=False)["total_seconds"].sum()
            df_hour["hours"] = df_hour["total_seconds"] / 3600
            df_hour["time"] = df_hour["hour"].map(
                lambda h: f"{h % 12 or 12} {'AM' if h < 12 else 'PM'}"
            )

            chart = (
                alt.Chart(df_hour)
                .mark_bar(cornerRadiusTopLeft=3, cornerRadiusTopRight=3)
                .encode(
                    x=alt.X("hour:O", title="Hour", axis=alt.Axis(labelExpr="datum.value % 12 == 0 ? '12' : datum.value % 12")),
                    y=alt.Y("hours:Q", title="Hours"),
                    color=alt.value(COLORS["success"]),
                    tooltip=[
                        alt.Tooltip("time:N", title="Time"),
                        alt.Tooltip("hours:Q", title="Hours", format=".1f"),
                    ],
                )
            )
            st.altair_chart(chart, use_container_width=True)
    else:
        st.info("Start tracking study time to see your patterns.")


def page_schedule() -> None:
    """
    Schedule page — Google Calendar style weekly view.
    Uses streamlit-calendar to display tasks and fixed events
    as time blocks.
    """
    from streamlit_calendar import calendar as st_calendar
    from utils import build_calendar_events

    st.title("Schedule")

    # fetch data
    subjects = db.get_subjects()
    tasks = db.get_tasks()
    fixed_events = db.get_fixed_events()

    # convert DB data into calendar events
    events = build_calendar_events(
        tasks=tasks,
        fixed_events=fixed_events,
        subjects=subjects,
    )

    # calendar config
    calendar_options = {
        "initialView": "timeGridWeek",
        "slotMinTime": "05:00:00",
        "slotMaxTime": "23:00:00",
        "headerToolbar": {
            "left": "prev,next today",
            "center": "title",
            "right": "timeGridWeek,timeGridDay,dayGridMonth",
        },
        "slotDuration": "00:30:00",
        "navLinks": True,
        "editable": False,
        "selectable": False,
    }

    # # render calendar
    # state = st_calendar(
    #     events=events,
    #     options=calendar_options,
    #     key="schedule_calendar",
    # )
    custom_css = """
        .fc-theme-standard td,
        .fc-theme-standard th,
        .fc-theme-standard .fc-scrollgrid {
            border-color: rgba(255, 255, 255, 0.05);
        }
        .fc-timegrid-slot {
            border-bottom: none !important;
        }
        .fc-timegrid-slot-minor {
            border-top: none !important;
        }
        .fc .fc-timegrid-col.fc-day-today {
            background: rgba(255, 255, 255, 0.03);
        }
        .fc-event {
            border: none !important;
            border-radius: 6px !important;
        }
    """

    # render calendar
    state = st_calendar(
        events=events,
        options=calendar_options,
        custom_css=custom_css,
        key="schedule_calendar",
    )

def page_plan() -> None:
    """
    Plan page — manage tasks and subjects.
    Fetches data once here and passes down to helper functions.
    """
    st.title("Plan")
    st.caption("Manage your tasks and subjects")

    # fetch once here — passed to helpers to avoid multiple DB calls
    subjects = db.get_subjects()
    tasks    = db.get_tasks()
    fixed_events = db.get_fixed_events()

    # tabs must be created inside the function that uses them
    tab1, tab2, tab3 = st.tabs(["📋 Tasks", "📚 Subjects","📅 Fixed Events"])

    with tab1:
        _render_add_task_form(subjects=subjects)
        _render_quick_task_form(subjects=subjects)
        st.divider()
        _render_task_list(subjects=subjects, tasks=tasks)

    with tab2:
        _render_add_subject_form()
        st.divider()
        _render_subject_list(subjects=subjects)

    with tab3:
        _render_add_fixed_event_form(subjects=subjects)
        st.divider()
        _render_fixed_event_list(
            subjects=subjects,
            fixed_events=fixed_events,
        )

def _render_add_task_form(subjects: list[dict]) -> None:
    """
    Renders the add task form.
    Subject & Type selectors live outside the form so the
    popover for adding new types works (can't nest inside st.form).
    Includes day picker, time picker, and conflict check.
    Saves new task and scheduled sessions to database on submit.
    """
    if not subjects:
        st.warning("Add a subject first before creating tasks.")
        return

    with st.expander("➕ Add New Task", expanded=False):

        # ── Subject, Type, and "+ add type" — OUTSIDE the form ──
        # popover cannot be nested inside st.form
        subject_names    = [s["name"] for s in subjects]
        selected_subject = st.selectbox(
            "Subject",
            subject_names,
            key="add_task_subject",
        )



        # ── Main form ──
        with st.form("add_task_form"):

            title = st.text_input(
                "Task name",
                placeholder="e.g. Study for Database Exam",
            )

            is_quick = False

            deadline       = None
            daily_minutes  = 0
            scheduled_days = None
            scheduled_time = None

            if not is_quick:
                col3, col4 = st.columns(2)
                with col3:
                    deadline = st.date_input(
                        "Deadline",
                        min_value=date.today(),
                    )
                with col4:
                    daily_minutes = st.number_input(
                        "Daily study time (min)",
                        min_value=5,
                        max_value=480,
                        value=60,
                        step=5,
                    )

                st.markdown("**Study Schedule**")
                st.caption("Which days and time do you want to study this?")

                # day picker — checkboxes in a row
                # stored as "Mon,Wed,Fri" in database
                days_of_week = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
                day_cols     = st.columns(7)
                selected_days = []

                for i, day in enumerate(days_of_week):
                    with day_cols[i]:
                        if st.checkbox(
                            day,
                            key=f"add_day_{day}",
                        ):
                            selected_days.append(day)

                scheduled_time = st.time_input(
                    "Study time",
                    value=None,
                    help="What time of day do you want to study this task?",
                )

                if selected_days:
                    scheduled_days = ",".join(selected_days)

            submitted = st.form_submit_button(
                "Add Task",
                use_container_width=True,
            )

            if submitted:
                if not title.strip():
                    st.error("Please enter a task name.")
                    return

                subject = next(
                    s for s in subjects
                    if s["name"] == selected_subject
                )

                # check conflicts for each selected day before saving
                # only check if user picked days and a time
                if not is_quick and selected_days and scheduled_time:
                    time_str  = scheduled_time.strftime("%H:%M")
                    conflicts = []

                    for day in selected_days:
                        # find next occurrence of this weekday
                        today_date = date.today()
                        days_map   = {
                            "Mon": 0, "Tue": 1, "Wed": 2,
                            "Thu": 3, "Fri": 4, "Sat": 5, "Sun": 6,
                        }
                        target_weekday = days_map[day]
                        days_ahead     = (
                            target_weekday - today_date.weekday() + 7
                        ) % 7
                        next_date = today_date + timedelta(
                            days=days_ahead if days_ahead > 0 else 7
                        )

                        day_conflicts = db.check_conflicts(
                            date=str(next_date),
                            start_time=time_str,
                            duration_mins=daily_minutes,
                        )
                        if day_conflicts:
                            conflicts.append({
                                "day":       day,
                                "conflicts": day_conflicts,
                            })

                    if conflicts:
                        for c in conflicts:
                            for item in c["conflicts"]:
                                if item["type"] == "fixed_event":
                                    st.error(
                                        f"❌ {c['day']} at {time_str} "
                                        f"conflicts with: {item['title']}"
                                    )
                                else:
                                    st.error(
                                        f"❌ {c['day']} at {time_str} "
                                        f"conflicts with an existing session"
                                    )
                        return

                # no conflicts — save the task
                time_str_save = (
                    scheduled_time.strftime("%H:%M")
                    if scheduled_time else None
                )

                success = db.add_task(
                    title=title.strip(),
                    subject_id=subject["id"],
                    task_type="assignment",
                    deadline=str(deadline) if deadline else None,
                    daily_minutes=daily_minutes,
                    scheduled_days=scheduled_days,
                    scheduled_time=time_str_save,
                )

                if success:
                    st.success(f"✅ '{title}' added!")
                    st.rerun()
                else:
                    st.error("Something went wrong. Try again.")


def _render_task_list(subjects: list[dict], tasks: list[dict]) -> None:
    """
    Renders the full task list with filters.
    Edit and delete buttons connect to database.
    """
    from datetime import date, datetime
    from utils import days_until, format_date, get_urgency

    if not tasks:
        st.info("No tasks yet. Add one above!")
        return

    # ── Edit form — shows when edit button clicked ──
    if st.session_state.get("editing_task_id"):
        _render_edit_task_form(subjects=subjects)
        st.divider()

    # ── Task list: regular tasks first, quick tasks at the bottom ──
    regular_tasks = [t for t in tasks if t["task_type"] != "quick"]
    quick_tasks   = [t for t in tasks if t["task_type"] == "quick"]

    for section_tasks, label in [
        (regular_tasks, "📋 Tasks"),
        (quick_tasks,   "⚡ Quick Tasks"),
    ]:
        if not section_tasks:
            continue

        st.markdown(f"**{label}**")

        for task in section_tasks:
            from utils import get_subject_by_id
            subject      = get_subject_by_id(
                subjects=subjects,
                subject_id=task["subject_id"],
            )
            subject_name = subject["name"] if subject else "Unknown"

            with st.container(border=True):
                col1, col2, col3, col4 = st.columns([3, 1, 1, 1])

                with col1:
                    if task["completed"]:
                        st.markdown(f"~~**{task['title']}**~~")
                    else:
                        st.markdown(f"**{task['title']}**")
                    st.caption(subject_name)

                with col2:
                    if task["deadline"]:
                        days_left = days_until(date_str=task["deadline"])
                        urgency   = get_urgency(days_left=days_left)
                        if urgency == "high":
                            st.error(f"{days_left}d left")
                        elif urgency == "medium":
                            st.warning(f"{days_left}d left")
                        else:
                            st.success(f"{days_left}d left")
                    else:
                        st.caption("—")

                with col3:
                    # quick tasks don't need editing — delete only
                    if task["task_type"] != "quick":
                        if st.button(
                            "✏️ Edit",
                            key=f"edit_{task['id']}",
                            use_container_width=True,
                        ):
                            st.session_state.editing_task_id = task["id"]
                            st.rerun()

                with col4:
                    if st.button(
                        "🗑️ Delete",
                        key=f"del_{task['id']}",
                        use_container_width=True,
                    ):
                        db.delete_task(task_id=task["id"])
                        st.toast(f"'{task['title']}' deleted.")
                        st.rerun()

        st.divider()

def _render_edit_task_form(subjects: list[dict]) -> None:
    """
    Renders the edit form for a task.
    Only shown when editing_task_id is set in session state.
    Includes day picker, time picker, and conflict check.
    Pre-fills all fields with existing task values.

    Args:
        subjects: list of subjects from database
                  passed in to avoid fetching twice
    """
    task = db.get_task_by_id(
        task_id=st.session_state.editing_task_id,
    )

    if not task:
        st.session_state.editing_task_id = None
        return

    st.markdown("#### ✏️ Editing Task")

    # parse existing scheduled days from database
    # stored as "Mon,Wed,Fri" — split back into list
    existing_days = (
        task["scheduled_days"].split(",")
        if task["scheduled_days"] else []
    )

    with st.form("edit_task_form"):

        new_title = st.text_input(
            "Task name",
            value=task["title"],
        )

        subject_names         = [s["name"] for s in subjects]
        current_subject_index = next(
            (i for i, s in enumerate(subjects)
             if s["id"] == task["subject_id"]),
            0,
        )
        new_subject = st.selectbox(
            "Subject",
            subject_names,
            index=current_subject_index,
        )

        col3, col4 = st.columns(2)
        with col3:
            current_deadline = datetime.strptime(
                task["deadline"], "%Y-%m-%d"
            ).date() if task["deadline"] else date.today()
            new_deadline = st.date_input(
                "Deadline",
                value=current_deadline,
                min_value=date.today(),
            )
        with col4:
            new_daily_minutes = st.number_input(
                "Daily study time (min)",
                min_value=5,
                max_value=480,
                value=task["daily_minutes"] if task["daily_minutes"] else 60,
                step=5,
            )

        st.markdown("**Study Schedule**")
        st.caption("Which days and time do you want to study this?")

        # day picker — pre-tick existing days
        days_of_week      = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
        day_cols          = st.columns(7)
        new_selected_days = []

        for i, day in enumerate(days_of_week):
            with day_cols[i]:
                if st.checkbox(
                    day,
                    value=day in existing_days,
                    key=f"edit_day_{day}",
                ):
                    new_selected_days.append(day)

        # parse existing time — convert "10:00" back to time object
        existing_time = None
        if task["scheduled_time"]:
            existing_time = datetime.strptime(
                task["scheduled_time"], "%H:%M"
            ).time()

        new_scheduled_time = st.time_input(
            "Study time",
            value=existing_time,
            help="What time of day do you want to study this task?",
        )

        col_save, col_cancel = st.columns(2)
        with col_save:
            save = st.form_submit_button(
                "💾 Save Changes",
                use_container_width=True,
            )
        with col_cancel:
            cancel = st.form_submit_button(
                "✕ Cancel",
                use_container_width=True,
            )

        if save:
            if not new_title.strip():
                st.error("Please enter a task name.")
                return

            subject = next(
                s for s in subjects if s["name"] == new_subject
            )

            # only check conflicts for newly added days
            # no need to recheck days that were already scheduled
            new_days_to_check = [
                d for d in new_selected_days
                if d not in existing_days
            ]

            if new_days_to_check and new_scheduled_time:
                time_str  = new_scheduled_time.strftime("%H:%M")
                conflicts = []

                for day in new_days_to_check:
                    days_map = {
                        "Mon": 0, "Tue": 1, "Wed": 2,
                        "Thu": 3, "Fri": 4, "Sat": 5, "Sun": 6,
                    }
                    target_weekday = days_map[day]
                    days_ahead     = (
                        target_weekday - date.today().weekday() + 7
                    ) % 7
                    next_date = date.today() + timedelta(
                        days=days_ahead if days_ahead > 0 else 7
                    )

                    day_conflicts = db.check_conflicts(
                        date=str(next_date),
                        start_time=time_str,
                        duration_mins=new_daily_minutes,
                    )
                    if day_conflicts:
                        conflicts.append({
                            "day":       day,
                            "conflicts": day_conflicts,
                        })

                if conflicts:
                    for c in conflicts:
                        for item in c["conflicts"]:
                            if item["type"] == "fixed_event":
                                st.error(
                                    f"❌ {c['day']} at {time_str} "
                                    f"conflicts with: {item['title']}"
                                )
                            else:
                                st.error(
                                    f"❌ {c['day']} at {time_str} "
                                    f"conflicts with an existing session"
                                )
                    return

            new_scheduled_days = (
                ",".join(new_selected_days)
                if new_selected_days else None
            )
            time_str_save = (
                new_scheduled_time.strftime("%H:%M")
                if new_scheduled_time else None
            )

            success = db.update_task(
                task_id=task["id"],
                title=new_title.strip(),
                subject_id=subject["id"],
                task_type=task["task_type"],
                deadline=str(new_deadline) if new_deadline else None,
                daily_minutes=new_daily_minutes,
                scheduled_days=new_scheduled_days,
                scheduled_time=time_str_save,
            )

            if success:
                st.success("✅ Task updated!")
                st.session_state.editing_task_id = None
                st.rerun()
            else:
                st.error("Something went wrong. Try again.")

        if cancel:
            st.session_state.editing_task_id = None
            st.rerun()

def _render_add_subject_form() -> None:
    """
    Renders the add subject form.
    Saves new subject to database on submit.
    """
    with st.expander("➕ Add New Subject", expanded=False):
        with st.form("add_subject_form"):
            subj_name = st.text_input(
                "Subject name",
                placeholder="e.g. Artificial Intelligence",
            )
            col1, col2 = st.columns(2)
            with col1:
                subj_color = st.color_picker(
                    "Pick a colour",
                    "#4F6D7A",
                )
            with col2:
                subj_short = st.text_input(
                    "Short code",
                    placeholder="e.g. AI",
                    max_chars=5,
                )

            submitted = st.form_submit_button(
                "Add Subject",
                use_container_width=True,
            )

            if submitted:
                if not subj_name.strip():
                    st.error("Please enter a subject name.")
                elif not subj_short.strip():
                    st.error("Please enter a short code.")
                else:
                    success = db.add_subject(
                        name=subj_name.strip(),
                        color=subj_color,
                        short_code=subj_short.strip().upper(),
                    )
                    if success:
                        st.success(f"✅ '{subj_name}' added!")
                        st.rerun()
                    else:
                        st.error("Something went wrong. Try again.")


def _render_quick_task_form(subjects: list[dict]) -> None:
    """
    Renders the quick task form.
    Quick tasks are simple one-off items with just
    a title and subject — no deadline or schedule.
    """
    if not subjects:
        return

    with st.expander("⚡ Add Quick Task", expanded=False):
        with st.form("quick_task_form"):

            title = st.text_input(
                "Task name",
                placeholder="e.g. Read chapter 5",
            )

            subject_names    = [s["name"] for s in subjects]
            selected_subject = st.selectbox("Subject", subject_names)

            submitted = st.form_submit_button(
                "Add Quick Task",
                use_container_width=True,
            )

            if submitted:
                if not title.strip():
                    st.error("Please enter a task name.")
                else:
                    subject = next(
                        s for s in subjects
                        if s["name"] == selected_subject
                    )
                    success = db.add_task(
                        title=title.strip(),
                        subject_id=subject["id"],
                        task_type="quick",
                        deadline=None,
                        daily_minutes=0,
                    )
                    if success:
                        st.success(f"✅ '{title}' added!")
                        st.rerun()
                    else:
                        st.error("Something went wrong. Try again.")



def _render_subject_list(subjects: list[dict]) -> None:
    """
    Renders the list of current subjects.
    Delete button removes subject and all its tasks
    via CASCADE in the database.
    """
    subjects = db.get_subjects()

    if not subjects:
        st.info("No subjects yet. Add one above!")
        return

    st.markdown("#### Current Subjects")

    for subject in subjects:
        with st.container(border=True):
            col1, col2, col3 = st.columns([3, 1, 1])

            with col1:
                st.markdown(f"**{subject['name']}**")
                st.caption(f"Code: `{subject['short_code']}`")

            with col2:
                # colour swatch using HTML
                # Streamlit has no native colour display widget
                st.markdown(
                    f"<div style='width:30px;height:30px;"
                    f"border-radius:6px;"
                    f"background:{subject['color']}'></div>",
                    unsafe_allow_html=True,
                )

            with col3:
                if st.button(
                    "🗑️ Delete",
                    key=f"del_subj_{subject['id']}",
                    use_container_width=True,
                ):
                    db.delete_subject(subject_id=subject["id"])
                    st.toast(f"'{subject['name']}' and all its tasks deleted.")
                    st.rerun()


def _render_add_fixed_event_form(subjects: list[dict]) -> None:
    """
    Renders the add fixed event form.
    Saves new fixed event to database on submit.
    Repeat days only shown when repeat type is weekly.

    Args:
        subjects: list of subjects from database
    """
    with st.expander("➕ Add Fixed Event", expanded=False):
        with st.form("add_fixed_event_form"):

            title = st.text_input(
                "Event title",
                placeholder="e.g. Database Lecture",
            )

            col1, col2 = st.columns(2)
            with col1:
                event_type = st.selectbox(
                    "Event type",
                    EVENT_TYPES,
                )
            with col2:
                # subject is optional — busy days have no subject
                subject_options = ["No subject"] + [
                    s["name"] for s in subjects
                ]
                selected_subject = st.selectbox(
                    "Subject (optional)",
                    subject_options,
                )

            col3, col4 = st.columns(2)
            with col3:
                start_date = st.date_input(
                    "Start date",
                    min_value=date.today(),
                )
            with col4:
                end_date = st.date_input(
                    "End date (optional)",
                    value=None,
                    min_value=date.today(),
                )

            col5, col6 = st.columns(2)
            with col5:
                start_time = st.time_input("Start time")
            with col6:
                duration_mins = st.number_input(
                    "Duration (min)",
                    min_value=5,
                    max_value=480,
                    value=60,
                    step=5,
                )

            repeat_type = st.selectbox(
                "Repeat",
                REPEAT_TYPES,
            )

            # day picker only shown for weekly repeat
            repeat_days   = None
            selected_days = []

            if repeat_type == "weekly":
                st.markdown("**Repeat on:**")
                days_of_week = [
                    "Mon", "Tue", "Wed",
                    "Thu", "Fri", "Sat", "Sun",
                ]
                day_cols = st.columns(7)

                for i, day in enumerate(days_of_week):
                    with day_cols[i]:
                        if st.checkbox(day, key=f"fe_add_day_{day}"):
                            selected_days.append(day)

            submitted = st.form_submit_button(
                "Add Fixed Event",
                use_container_width=True,
            )

            if submitted:
                if not title.strip():
                    st.error("Please enter an event title.")
                    return

                if repeat_type == "weekly" and not selected_days:
                    st.error("Please select at least one repeat day.")
                    return

                # find subject id if one was selected
                subject_id = None
                if selected_subject != "No subject":
                    subject = next(
                        s for s in subjects
                        if s["name"] == selected_subject
                    )
                    subject_id = subject["id"]

                if selected_days:
                    repeat_days = ",".join(selected_days)

                success = db.add_fixed_event(
                    title=title.strip(),
                    start_date=str(start_date),
                    start_time=start_time.strftime("%H:%M"),
                    duration_mins=duration_mins,
                    event_type=event_type,
                    repeat_type=repeat_type,
                    repeat_days=repeat_days,
                    end_date=str(end_date) if end_date else None,
                    subject_id=subject_id,
                )

                if success:
                    st.success(f"✅ '{title}' added!")
                    st.rerun()
                else:
                    st.error("Something went wrong. Try again.")


def _render_edit_fixed_event_form(subjects: list[dict]) -> None:
    """
    Renders the edit form for a fixed event.
    Only shown when editing_event_id is set in session state.
    Pre-fills all fields with existing event values.

    Args:
        subjects: list of subjects from database
    """
    event = next(
        (e for e in db.get_fixed_events()
         if e["id"] == st.session_state.editing_event_id),
        None,
    )

    if not event:
        st.session_state.editing_event_id = None
        return

    # parse existing repeat days
    existing_days = (
        event["repeat_days"].split(",")
        if event["repeat_days"] else []
    )

    st.markdown("#### ✏️ Editing Fixed Event")

    with st.form("edit_fixed_event_form"):

        new_title = st.text_input(
            "Event title",
            value=event["title"],
        )

        col1, col2 = st.columns(2)
        with col1:
            type_index = EVENT_TYPES.index(event["event_type"]) \
                if event["event_type"] in EVENT_TYPES else 0
            new_event_type = st.selectbox(
                "Event type",
                EVENT_TYPES,
                index=type_index,
            )
        with col2:
            subject_options = ["No subject"] + [
                s["name"] for s in subjects
            ]
            # find current subject index
            current_subject_index = 0
            if event["subject_id"]:
                subject = next(
                    (s for s in subjects
                     if s["id"] == event["subject_id"]),
                    None,
                )
                if subject:
                    current_subject_index = subject_options.index(
                        subject["name"]
                    )
            new_subject = st.selectbox(
                "Subject (optional)",
                subject_options,
                index=current_subject_index,
            )

        col3, col4 = st.columns(2)
        with col3:
            current_start = datetime.strptime(
                event["start_date"], "%Y-%m-%d"
            ).date()
            new_start_date = st.date_input(
                "Start date",
                value=current_start,
            )
        with col4:
            current_end = datetime.strptime(
                event["end_date"], "%Y-%m-%d"
            ).date() if event["end_date"] else None
            new_end_date = st.date_input(
                "End date (optional)",
                value=current_end,
            )

        col5, col6 = st.columns(2)
        with col5:
            current_time = datetime.strptime(
                event["start_time"], "%H:%M"
            ).time()
            new_start_time = st.time_input(
                "Start time",
                value=current_time,
            )
        with col6:
            new_duration = st.number_input(
                "Duration (min)",
                min_value=5,
                max_value=480,
                value=event["duration_mins"],
                step=5,
            )

        repeat_index = REPEAT_TYPES.index(event["repeat_type"]) \
            if event["repeat_type"] in REPEAT_TYPES else 0
        new_repeat_type = st.selectbox(
            "Repeat",
            REPEAT_TYPES,
            index=repeat_index,
        )

        # day picker — pre-tick existing days
        new_selected_days = []
        if new_repeat_type == "weekly":
            st.markdown("**Repeat on:**")
            days_of_week = [
                "Mon", "Tue", "Wed",
                "Thu", "Fri", "Sat", "Sun",
            ]
            day_cols = st.columns(7)

            for i, day in enumerate(days_of_week):
                with day_cols[i]:
                    if st.checkbox(
                        day,
                        value=day in existing_days,
                        key=f"fe_edit_day_{day}",
                    ):
                        new_selected_days.append(day)

        col_save, col_cancel = st.columns(2)
        with col_save:
            save = st.form_submit_button(
                "💾 Save Changes",
                use_container_width=True,
            )
        with col_cancel:
            cancel = st.form_submit_button(
                "✕ Cancel",
                use_container_width=True,
            )

        if save:
            if not new_title.strip():
                st.error("Please enter an event title.")
                return

            if new_repeat_type == "weekly" and not new_selected_days:
                st.error("Please select at least one repeat day.")
                return

            subject_id = None
            if new_subject != "No subject":
                subject = next(
                    s for s in subjects
                    if s["name"] == new_subject
                )
                subject_id = subject["id"]

            new_repeat_days = (
                ",".join(new_selected_days)
                if new_selected_days else None
            )

            success = db.update_fixed_event(
                event_id=event["id"],
                title=new_title.strip(),
                start_date=str(new_start_date),
                start_time=new_start_time.strftime("%H:%M"),
                duration_mins=new_duration,
                event_type=new_event_type,
                repeat_type=new_repeat_type,
                repeat_days=new_repeat_days,
                end_date=str(new_end_date) if new_end_date else None,
                subject_id=subject_id,
            )

            if success:
                st.success("✅ Event updated!")
                st.session_state.editing_event_id = None
                st.rerun()
            else:
                st.error("Something went wrong. Try again.")

        if cancel:
            st.session_state.editing_event_id = None
            st.rerun()


def _render_fixed_event_list(
    subjects: list[dict],
    fixed_events: list[dict],
) -> None:
    """
    Renders the list of fixed events.
    Shows title, type, subject, time, repeat info.
    Edit and delete buttons per event.

    Args:
        subjects:     all subjects for name lookup
        fixed_events: all fixed events from database
    """
    if not fixed_events:
        st.info("No fixed events yet. Add one above!")
        return

    st.markdown("#### Your Fixed Events")

    # show edit form if editing
    if st.session_state.get("editing_event_id"):
        _render_edit_fixed_event_form(subjects=subjects)
        st.divider()

    for event in fixed_events:
        subject = next(
            (s for s in subjects if s["id"] == event["subject_id"]),
            None,
        )
        subject_name = subject["name"] if subject else "No subject"

        # build repeat info string for display
        if event["repeat_type"] == "weekly" and event["repeat_days"]:
            repeat_info = f"Every {event['repeat_days']}"
        elif event["repeat_type"] == "daily":
            repeat_info = "Every day"
        else:
            repeat_info = "Once"

        # calculate end time for display
        end_time = calculate_end_time(
            start_time=event["start_time"],
            duration_mins=event["duration_mins"],
        )

        with st.container(border=True):
            col1, col2, col3 = st.columns([3, 1, 1])

            with col1:
                st.markdown(f"**{event['title']}**")
                st.caption(
                    f"{event['event_type'].capitalize()}  ·  "
                    f"{subject_name}  ·  "
                    f"{event['start_time']} → {end_time}  ·  "
                    f"{repeat_info}"
                )

            with col2:
                if st.button(
                    "✏️ Edit",
                    key=f"edit_fe_{event['id']}",
                    use_container_width=True,
                ):
                    st.session_state.editing_event_id = event["id"]
                    st.rerun()

            with col3:
                if st.button(
                    "🗑️ Delete",
                    key=f"del_fe_{event['id']}",
                    use_container_width=True,
                ):
                    db.delete_fixed_event(event_id=event["id"])
                    st.toast(f"'{event['title']}' deleted.")
                    st.rerun()

def page_chat() -> None:
    """
    Chat page — conversational AI assistant backed by llama3 via Ollama(maybe in future will add the ablility to change thenmodel ).
    One ChatAgent instance is stored in session_state so conversation
    state persists across Streamlit reruns.
    """
    from agent import StudyAgent

    st.title("Chat")

    # reinitialise agent if settings changed since last init
    current_settings = load_settings()
    if (
        "chat_agent" not in st.session_state
        or st.session_state.get("chat_agent_settings") != current_settings
    ):
        st.session_state.chat_agent          = StudyAgent(db=st.session_state.db)
        st.session_state.chat_agent_settings = current_settings

    # initialise message display history once per session
    if "chat_messages" not in st.session_state:
        st.session_state.chat_messages = [
            {
                "role": "assistant",
                "content": (
                    "Hi! I'm your study assistant. "
                    "You can ask me things like:\n"
                    "- \"add a study session 10 AM to 11 AM\"\n"
                    "- \"add a database assignment due Friday\"\n"
                    "- \"what do I have today?\"\n"
                    "- \"what's due soon?\""
                ),
            }
        ]

    # render all previous messages
    for message in st.session_state.chat_messages:
        with st.chat_message(message["role"]):
            st.markdown(message["content"])

    # chat input — returns None until the user submits
    user_input = st.chat_input("Ask me anything about your study plan...")

    if user_input:
        # show the user's message immediately
        st.session_state.chat_messages.append(
            {"role": "user", "content": user_input}
        )
        with st.chat_message("user"):
            st.markdown(user_input)

        # get reply from agent
        with st.chat_message("assistant"):
            with st.spinner("Thinking..."):
                reply = st.session_state.chat_agent.chat(user_input)
            st.markdown(reply)

        st.session_state.chat_messages.append(
            {"role": "assistant", "content": reply}
        )

def page_settings() -> None:
    """
    Settings page — configure the AI model and API key.
    Reads current values from settings.json on load.
    Writes back to settings.json on save.
    """
    st.title("Settings")

    st.markdown("### AI Model")

    current = load_settings()
    provider_names = list(LLM_PROVIDERS.keys())
    current_provider_index = provider_names.index(current["provider"]) \
        if current["provider"] in provider_names else 0

    col1, col2 = st.columns(2)

    with col1:
        selected_provider = st.selectbox(
            "Provider",
            provider_names,
            index=current_provider_index,
            key="settings_provider",
        )

    provider_info = LLM_PROVIDERS[selected_provider]

    with col2:
        model_options = provider_info["models"]
        current_model_index = model_options.index(current["model"]) \
            if current["model"] in model_options else 0
        selected_model = st.selectbox(
            "Model",
            model_options,
            index=current_model_index,
            key="settings_model",
        )

    # if the saved model isn't in the dropdown list, pre-fill the custom field
    saved_is_custom = current["model"] not in model_options
    custom_model = st.text_input(
        "Or type a custom model name",
        value=current["model"] if saved_is_custom else "",
        placeholder="e.g. gpt-4o-2024-11-20",
        key="settings_custom_model",
    )

    if provider_info["key_label"]:
        api_key = st.text_input(
            provider_info["key_label"],
            value=current["api_key"],
            placeholder=provider_info["key_placeholder"],
            type="password",
            key="settings_api_key",
        )
    else:
        st.info("Ollama runs locally — no API key needed. Make sure Ollama is running on your machine.")
        api_key = ""

    st.divider()

    if st.button("💾 Save Settings", use_container_width=True, key="save_settings_btn"):
        final_model = custom_model.strip() if custom_model.strip() else selected_model
        save_settings(provider=selected_provider, model=final_model, api_key=api_key)
        st.success(f"Saved — {selected_provider} / {final_model}")


#
# ROUTER
def main() -> None:
    """
    Main entry point using the official st.navigation.
    This fixes alignment and active-page highlighting automatically.
    """
    st.markdown("""
        <style>
            /* Makes the navigation text bigger */
            [data-testid="stSidebarNav"] span {
                font-size: 20px !important; 
                font-weight: 600 !important;
            }
            /* Makes the icons bigger to match */
            [data-testid="stSidebarNav"] svg {
                width: 24px !important;
                height: 24px !important;
            }
        </style>
    """, unsafe_allow_html=True)
    # 1. Define the Page objects
    # This connects your functions (like page_today) to the sidebar labels
    today_pg     = st.Page(page_today,     title="Today",     icon=":material/today:")
    dashboard_pg = st.Page(page_dashboard, title="Dashboard", icon=":material/dashboard:")
    schedule_pg  = st.Page(page_schedule,  title="Schedule",  icon=":material/calendar_month:")
    plan_pg      = st.Page(page_plan,      title="Plan",      icon=":material/edit_calendar:")
    chat_pg      = st.Page(page_chat,      title="Chat",      icon=":material/forum:")
    settings_pg  = st.Page(page_settings,  title="Settings",  icon=":material/settings:")
    #2. create the navigation
    pg = st.navigation([today_pg, dashboard_pg, schedule_pg, plan_pg, chat_pg, settings_pg])



    with st.sidebar:
        st.markdown(f"## :material/school: {APP_NAME}")
        st.divider()

    pg.run()

    # Logout / user info at the bottom of the sidebar
    with st.sidebar:
        st.divider()
        st.caption(f"👤 {st.session_state['user'].email}")
        if st.button("Log out", use_container_width=True):
            supabase.auth.sign_out()
            # clear auth + db so next user starts fresh
            for key in ("user", "db"):
                st.session_state.pop(key, None)
            st.rerun()
 
if __name__ == "__main__":
    main()
