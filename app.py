# app.py
# Main entry point. Only UI code lives here.
# Connects to database through DatabaseManager.
# No SQL here — all data operations go through database.py

# top of app.py
import streamlit as st
from datetime import date, datetime,timedelta
from database import DatabaseManager
from config import APP_NAME, APP_ICON, EVENT_TYPES, REPEAT_TYPES
from utils import today_str, days_until, format_date, get_urgency, get_subject_by_id, format_date_full, calculate_end_time
# 
# PAGE CONFIG — must be first Streamlit call
# 
st.set_page_config(
    page_title=APP_NAME,
    page_icon=APP_ICON,
    layout="wide",
    initial_sidebar_state="expanded",
)

# DATABASE — one instance for whole app
# stored in session state so it persists
# across Streamlit reruns
# 
if "db" not in st.session_state:
    st.session_state.db = DatabaseManager()
    st.session_state.db.create_tables()
    # migrate handles adding new columns to existing databases
    st.session_state.db.migrate()
     # seed default task types on first run
    st.session_state.db.seed_task_types()

# shortcut so we don't type st.session_state.db everywhere
db = st.session_state.db

def get_task_type_names() -> list[str]:
    """
    Returns task type names as a plain list of strings.
    Loaded from database so custom types are included.
    Used in dropdowns throughout the app.
    """
    return [t["name"] for t in db.get_task_types()]
# 
# SIDEBAR
# 
def render_sidebar() -> None:
    """
    Renders the sidebar navigation.
    Stores current page in session state.
    """
    with st.sidebar:
        st.markdown(f"## {APP_ICON} {APP_NAME}")
        st.divider()

        pages = ["Today", "Schedule", "Plan", "Chat"]
        icons  = ["◉", "▦", "◈", "💬"]

        if "page" not in st.session_state:
            st.session_state.page = "Today"

        for icon, page in zip(icons, pages):
            if st.button(
                f"{icon}  {page}",
                use_container_width=True,
                key=f"nav_{page}",
            ):
                st.session_state.page = page

        st.divider()
        st.caption("Phase 2 — Real Data")

# 
# PAGES — placeholders for now
# 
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

# def _render_schedule_day(
#     current_date,
#     today,
#     tasks: list[dict],
#     subjects: list[dict],
# ) -> None:
#     """
#     Renders a single day column on the schedule page.
#     Shows tasks that are active on this day — meaning
#     the day is between today and the task deadline.

#     Args:
#         current_date: the date this column represents
#         today:        today's date for highlighting
#         tasks:        all tasks from database
#         subjects:     all subjects for color lookup
#     """
#     from datetime import datetime

#     is_today    = current_date == today
#     date_str    = current_date.strftime("%Y-%m-%d")
#     day_name    = current_date.strftime("%a")
#     day_number  = current_date.strftime("%d")
#     month_short = current_date.strftime("%b")

#     # highlight today's column header
#     if is_today:
#         st.markdown(
#             f"<div style='text-align:center;"
#             f"background:#4F6D7A;color:white;"
#             f"border-radius:8px;padding:6px;'>"
#             f"<b>{day_name}</b><br>"
#             f"<span style='font-size:1.3em'><b>{day_number}</b></span><br>"
#             f"<small>{month_short}</small>"
#             f"</div>",
#             unsafe_allow_html=True,
#         )
#     else:
#         st.markdown(
#             f"<div style='text-align:center;"
#             f"padding:6px;'>"
#             f"<b>{day_name}</b><br>"
#             f"<span style='font-size:1.3em'>{day_number}</span><br>"
#             f"<small>{month_short}</small>"
#             f"</div>",
#             unsafe_allow_html=True,
#         )

#     st.markdown("")

#     # filter tasks that are active on this day
#     # a task is active if current_date is before or on its deadline
#     # and current_date is today or in the future
#     day_tasks = []
#     for task in tasks:
#         if task["completed"]:
#             continue
#         if not task["deadline"]:
#             continue

#         deadline = datetime.strptime(
#             task["deadline"], "%Y-%m-%d"
#         ).date()

#         # show task on this day if deadline is today or later
#         if current_date <= deadline:
#             day_tasks.append(task)

#     if not day_tasks:
#         st.markdown(
#             "<div style='text-align:center;"
#             "color:#aaa;font-size:0.8em;'>"
#             "—"
#             "</div>",
#             unsafe_allow_html=True,
#         )
#         return

#     # render each task as a colored pill
#     for task in day_tasks:
#         subject = get_subject_by_id(
#             subjects=subjects,
#             subject_id=task["subject_id"],
#         )

#         color        = subject["color"] if subject else "#888"
#         subject_name = subject["short_code"] if subject else "?"
#         days_left    = days_until(date_str=task["deadline"])

#         # urgent tasks get a red border
#         border = (
#             "2px solid #C06C84"
#             if get_urgency(days_left=days_left) == "high"
#             else f"1px solid {color}"
#         )

#         st.markdown(
#             f"<div style='"
#             f"background:{color}22;"
#             f"border:{border};"
#             f"border-left:4px solid {color};"
#             f"border-radius:6px;"
#             f"padding:4px 6px;"
#             f"margin-bottom:4px;"
#             f"font-size:0.75em;"
#             f"'>"
#             f"<b>{subject_name}</b><br>"
#             f"{task['title'][:20]}{'...' if len(task['title']) > 20 else ''}<br>"
#             f"<span style='color:{color}'>{task['daily_minutes']}min</span>"
#             f"</div>",
#             unsafe_allow_html=True,
#         )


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
        col_subj, col_type, col_add, col_del = st.columns([3, 3, 0.5, 0.5])
        with col_subj:
            subject_names    = [s["name"] for s in subjects]
            selected_subject = st.selectbox(
                "Subject",
                subject_names,
                key="add_task_subject",
            )
        with col_type:
            task_type = st.selectbox(
                "Type",
                get_task_type_names(),
                key="add_task_type",
            )
        with col_add:
            st.markdown("<br>", unsafe_allow_html=True)
            with st.popover("➕"):
                new_type_name = st.text_input(
                    "New type",
                    placeholder="e.g. project",
                    label_visibility="collapsed",
                    key="new_type_input",
                )
                if st.button(
                    "Add",
                    use_container_width=True,
                    key="add_type_btn",
                ):
                    if new_type_name.strip():
                        success = db.add_task_type(
                            name=new_type_name.strip().lower(),
                        )
                        if success:
                            st.rerun()
                        else:
                            st.error("Already exists.")
        with col_del:
            st.markdown("<br>", unsafe_allow_html=True)
            with st.popover("🗑️"):
                    custom_types = [
                        t for t in db.get_task_types()
                        if t["name"] not in ["exam", "assignment", "quick"]
                    ]
                    if not custom_types:
                        st.caption("No custom types to delete.")
                    else:
                        for t in custom_types:
                            col_name, col_btn = st.columns([2, 1])
                            with col_name:
                                st.text(t["name"])
                            with col_btn:
                                if st.button(
                                    "✕",
                                    key=f"del_type_{t['name']}",
                                    use_container_width=True,
                                ):
                                    db.delete_task_type(type_id=t["id"])
                                    st.rerun()






        

        # ── Main form ──
        with st.form("add_task_form"):

            title = st.text_input(
                "Task name",
                placeholder="e.g. Study for Database Exam",
            )

            # quick tasks only need a title and subject
            # no deadline, no schedule needed
            is_quick = task_type == "quick"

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
                    task_type=task_type,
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
    from config import TASK_TYPES
    from datetime import date, datetime
    from utils import days_until, format_date, get_urgency

    if not tasks:
        st.info("No tasks yet. Add one above!")
        return

    # ── Filters ──
    col1, col2 = st.columns([2, 1])
    with col1:
        subject_options  = ["All Subjects"] + [s["name"] for s in subjects]
        selected_subject = st.selectbox(
            "",
            subject_options,
            label_visibility="collapsed",
            key="filter_subject",
        )
    with col2:
        type_options  = ["All Types"] + get_task_type_names()
        selected_type = st.selectbox(
            "",
            type_options,
            label_visibility="collapsed",
            key="filter_type",
        )

    # apply filters
    filtered = tasks
    if selected_subject != "All Subjects":
        subject = next(
            (s for s in subjects if s["name"] == selected_subject),
            None,
        )
        if subject:
            filtered = [t for t in filtered if t["subject_id"] == subject["id"]]
    if selected_type != "All Types":
        filtered = [t for t in filtered if t["task_type"] == selected_type]

    if not filtered:
        st.info("No tasks match the selected filters.")
        return

    # ── Edit form — shows when edit button clicked ──
    if st.session_state.get("editing_task_id"):
        _render_edit_task_form(subjects=subjects)
        st.divider()

    # ── Task list grouped by type ──
    default_labels = {
        "exam":       "📚 Exam Prep",
        "assignment": "📋 Assignments & Projects",
        "quick":      "⚡ Quick Tasks",
    }
    type_labels = {}
    for name in get_task_type_names():
        type_labels[name] = default_labels.get(
            name, f"📂 {name.title()}"
        )

    for task_type, label in type_labels.items():
        tasks_of_type = [t for t in filtered if t["task_type"] == task_type]
        if not tasks_of_type:
            continue

        st.markdown(f"**{label}**")

        for task in tasks_of_type:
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
                    st.caption(f"{subject_name}  ·  {task['task_type']}")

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

        col1, col2 = st.columns(2)
        with col1:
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
        with col2:
            type_index = get_task_type_names().index(task["task_type"]) \
                if task["task_type"] in get_task_type_names() else 0
            new_type = st.selectbox(
                "Type",
                get_task_type_names(),
                index=type_index,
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
                task_type=new_type,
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
    st.title("Chat")
    st.info("🚧 Coming in Phase 3")

# 
# ROUTER
# 
def main() -> None:
    """
    Main entry point.
    Renders sidebar and routes to correct page.
    """
    render_sidebar()

    page = st.session_state.get("page", "Today")

    if page == "Today":
        page_today()
    elif page == "Schedule":
        page_schedule()
    elif page == "Plan":
        page_plan()
    elif page == "Chat":
        page_chat()

# 
# ENTRY POINT
# 
if __name__ == "__main__":
    main()
