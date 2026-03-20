import streamlit as st
# app.py
# Main entry point. Only UI code lives here.
# Think of this as the "View" in MVC.

import streamlit as st
from config import APP_NAME, APP_ICON, COLORS, SUBJECTS

# PAGE CONFIG — must be the very first Streamlit call
st.set_page_config(
    page_title=APP_NAME,
    page_icon=APP_ICON,
    layout="wide",
    initial_sidebar_state="expanded",
)
# FAKE DATA — prototype only, replaced by DB in Phase 2 
FAKE_TASKS = [
    {
        "id": 1,
        "title": "Final Project Presentation",
        "subject_id": 2,
        "type": "assignment",
        "deadline": "2026-03-14",
        "daily_minutes": 60,
        "completed": False,
        "total_tracked": 4200,
    },
    {
        "id": 2,
        "title": "Database Exam Study",
        "subject_id": 1,
        "type": "exam",
        "deadline": "2026-04-14",
        "daily_minutes": 120,
        "completed": False,
        "total_tracked": 7200,
    },
    {
        "id": 3,
        "title": "Math Assignment 3",
        "subject_id": 3,
        "type": "assignment",
        "deadline": "2026-03-05",
        "daily_minutes": 45,
        "completed": False,
        "total_tracked": 2700,
    },
    {
        "id": 4,
        "title": "Email Prof about extension",
        "subject_id": 1,
        "type": "quick",
        "deadline": None,
        "daily_minutes": 0,
        "completed": False,
        "total_tracked": 0,
    },
]
# SIDEBAR
def render_sidebar():
    with st.sidebar:
        st.markdown(f"## {APP_ICON} {APP_NAME}")
        st.divider()

        # Navigation
        pages = ["Today", "Schedule", "Plan", "Chat"]
        icons  = ["◉", "▦", "◈", "◆", "💬"]

        # Store current page in session state
        if "page" not in st.session_state:
            st.session_state.page = "Today"

        for icon, page in zip(icons, pages):
            if st.button(f"{icon}  {page}", use_container_width=True, key=f"nav_{page}"):
                st.session_state.page = page

        st.divider()
        st.caption("Phase 1 — Prototype")

# PAGES — one function per page

def page_today():
    import time
    from datetime import date, datetime

    st.title("Today")
    st.caption(datetime.now().strftime("%A, %B %d, %Y"))

    # ── Timer session state setup ──
    if "timer_task_id" not in st.session_state:
        st.session_state.timer_task_id = None
    if "timer_start_time" not in st.session_state:
        st.session_state.timer_start_time = None
    if "timer_accumulated" not in st.session_state:
        # stores seconds accumulated before pausing
        st.session_state.timer_accumulated = {}

    def start_timer(task_id):
        st.session_state.timer_task_id = task_id
        st.session_state.timer_start_time = time.time()

    def stop_timer():
        if st.session_state.timer_task_id is not None:
            elapsed = time.time() - st.session_state.timer_start_time
            task_id = st.session_state.timer_task_id
            prev = st.session_state.timer_accumulated.get(task_id, 0)
            st.session_state.timer_accumulated[task_id] = prev + int(elapsed)
        st.session_state.timer_task_id = None
        st.session_state.timer_start_time = None

    def get_elapsed(task_id):
        accumulated = st.session_state.timer_accumulated.get(task_id, 0)
        if st.session_state.timer_task_id == task_id:
            live = int(time.time() - st.session_state.timer_start_time)
            return accumulated + live
        return accumulated

    def format_time(seconds):
        hrs  = seconds // 3600
        mins = (seconds % 3600) // 60
        secs = seconds % 60
        if hrs > 0:
            return f"{hrs}h {mins:02d}m {secs:02d}s"
        return f"{mins:02d}m {secs:02d}s"

    # ── Active timer banner at the top ──
    if st.session_state.timer_task_id is not None:
        active_task = next((t for t in FAKE_TASKS if t["id"] == st.session_state.timer_task_id), None)
        if active_task:
            elapsed = get_elapsed(active_task["id"])
            with st.container(border=True):
                col1, col2, col3 = st.columns([3, 1, 1])
                with col1:
                    st.markdown(f"⏱️ **Tracking:** {active_task['title']}")
                with col2:
                    st.markdown(f"### {format_time(elapsed)}")
                with col3:
                    if st.button("⏹ Stop", use_container_width=True, type="primary"):
                        stop_timer()
                        st.rerun()
        st.divider()

    # ── Layout ──
    left, right = st.columns([2, 1])

    # ── LEFT: Study Tasks ──
    with left:
        st.markdown("#### 📋 Study Tasks")

        study_tasks = [t for t in FAKE_TASKS if t["type"] != "quick" and not t["completed"]]

        for task in study_tasks:
            subject      = next((s for s in SUBJECTS if s["id"] == task["subject_id"]), None)
            subject_name = subject["name"] if subject else "Unknown"
            is_active    = st.session_state.timer_task_id == task["id"]
            elapsed      = get_elapsed(task["id"])

            if task["deadline"]:
                deadline_date = datetime.strptime(task["deadline"], "%Y-%m-%d").date()
                days_left = (deadline_date - date.today()).days
                if days_left <= 3:
                    urgency = "🔴"
                elif days_left <= 7:
                    urgency = "🟠"
                else:
                    urgency = "🟢"
                deadline_text = f"{urgency} {days_left} days left"
            else:
                deadline_text = "No deadline"

            with st.container(border=True):
                col1, col2 = st.columns([3, 1])

                with col1:
                    st.markdown(f"**{task['title']}**")
                    st.caption(f"{subject_name}  ·  {task['daily_minutes']} min/day  ·  {deadline_text}")
                    if elapsed > 0:
                        st.caption(f"⏱ Session time: {format_time(elapsed)}")

                with col2:
                    if is_active:
                        if st.button("⏹ Stop", key=f"stop_{task['id']}", use_container_width=True, type="primary"):
                            stop_timer()
                            st.rerun()
                    else:
                        if st.button("▶ Start", key=f"start_{task['id']}", use_container_width=True):
                            start_timer(task["id"])
                            st.rerun()

        st.divider()

        # ── Quick Tasks ──
        st.markdown("#### ⚡ Quick Tasks")
        quick_tasks = [t for t in FAKE_TASKS if t["type"] == "quick"]

        for task in quick_tasks:
            subject      = next((s for s in SUBJECTS if s["id"] == task["subject_id"]), None)
            subject_name = subject["name"] if subject else "Unknown"

            with st.container(border=True):
                col1, col2 = st.columns([4, 1])
                with col1:
                    if task["completed"]:
                        st.markdown(f"~~{task['title']}~~  `{subject_name}`")
                    else:
                        st.markdown(f"{task['title']}  `{subject_name}`")
                with col2:
                    label = "✓ Done" if task["completed"] else "Mark Done"
                    st.button(label, key=f"quick_{task['id']}", use_container_width=True)

    # ── RIGHT: Deadlines ──
    with right:
        st.markdown("#### 🗓 Upcoming Deadlines")

        deadline_tasks = [t for t in FAKE_TASKS if t["deadline"] and not t["completed"]]
        deadline_tasks.sort(key=lambda t: t["deadline"])

        for task in deadline_tasks:
            subject       = next((s for s in SUBJECTS if s["id"] == task["subject_id"]), None)
            subject_name  = subject["name"] if subject else "Unknown"
            deadline_date = datetime.strptime(task["deadline"], "%Y-%m-%d").date()
            days_left     = (deadline_date - date.today()).days

            with st.container(border=True):
                st.markdown(f"**{task['title']}**")
                st.caption(f"{subject_name}  ·  {deadline_date.strftime('%b %d')}")
                if days_left <= 3:
                    st.error(f"{days_left} days left")
                elif days_left <= 7:
                    st.warning(f"{days_left} days left")
                else:
                    st.success(f"{days_left} days left")

    # ── Auto rerun every second while timer is active ──
    if st.session_state.timer_task_id is not None:
        time.sleep(1)
        st.rerun()
def page_schedule():
    from datetime import date, timedelta, datetime

    st.title("Schedule")
    st.caption("Your 5-day study overview")

    # Generate next 5 days
    today = date.today()
    days = [today + timedelta(days=i) for i in range(5)]

    # Create 5 columns — one per day
    cols = st.columns(5)

    study_tasks = [t for t in FAKE_TASKS if t["type"] != "quick" and not t["completed"]]

    for i, (col, day) in enumerate(zip(cols, days)):
        with col:
            # Header
            if i == 0:
                st.markdown(f"### {day.strftime('%a')}")
                st.markdown(f"**{day.strftime('%d')}** ← today")
            else:
                st.markdown(f"### {day.strftime('%a')}")
                st.markdown(f"**{day.strftime('%d')}**")

            st.divider()

            # Tasks for this day
            total_minutes = 0
            for task in study_tasks:
                subject = next((s for s in SUBJECTS if s["id"] == task["subject_id"]), None)
                subject_name = subject["short"] if subject else "?"

                with st.container(border=True):
                    st.caption(subject_name)
                    st.markdown(f"**{task['title']}**")
                    st.caption(f"{task['daily_minutes']} min")

                total_minutes += task["daily_minutes"]

            st.divider()
            hours = total_minutes // 60
            mins = total_minutes % 60
            if hours > 0:
                st.caption(f"Total: {hours}h {mins}m")
            else:
                st.caption(f"Total: {mins}m")

def page_plan():
    from datetime import date, datetime

    st.title("Plan")
    st.caption("Manage your tasks and subjects")

    tab1, tab2 = st.tabs(["📋 Tasks", "📚 Subjects"])

    # ════════════════════════════════
    # TAB 1 — TASKS
    # ════════════════════════════════
    with tab1:

        # ── Add Task Form ──
        with st.expander("➕ Add New Task", expanded=False):
            with st.form("add_task_form"):
                st.markdown("#### New Task")

                title = st.text_input("Task name", placeholder="e.g. Study for Database Exam")

                col1, col2 = st.columns(2)
                with col1:
                    subject_names = [s["name"] for s in SUBJECTS]
                    selected_subject = st.selectbox("Subject", subject_names)
                with col2:
                    task_type = st.selectbox("Type", ["assignment", "exam", "quick"])

                if task_type != "quick":
                    col3, col4 = st.columns(2)
                    with col3:
                        deadline = st.date_input("Deadline", min_value=date.today())
                    with col4:
                        daily_minutes = st.number_input("Daily study time (min)", min_value=5, max_value=480, value=60, step=5)
                else:
                    deadline = None
                    daily_minutes = 0

                submitted = st.form_submit_button("Add Task", use_container_width=True)
                if submitted:
                    if title.strip() == "":
                        st.error("Please enter a task name.")
                    else:
                        st.success(f"✅ '{title}' added! (prototype — not saved yet)")

        st.divider()

        # ── Edit Form — only shows when a task's edit button is clicked ──
        if "editing_task" in st.session_state and st.session_state.editing_task is not None:
            task_to_edit = next((t for t in FAKE_TASKS if t["id"] == st.session_state.editing_task), None)

            if task_to_edit:
                subject = next((s for s in SUBJECTS if s["id"] == task_to_edit["subject_id"]), None)

                st.markdown("#### ✏️ Editing Task")
                with st.form("edit_task_form"):
                    new_title = st.text_input("Task name", value=task_to_edit["title"])

                    col1, col2 = st.columns(2)
                    with col1:
                        subject_names = [s["name"] for s in SUBJECTS]
                        current_subject_index = next((i for i, s in enumerate(SUBJECTS) if s["id"] == task_to_edit["subject_id"]), 0)
                        new_subject = st.selectbox("Subject", subject_names, index=current_subject_index)
                    with col2:
                        type_index = ["assignment", "exam", "quick"].index(task_to_edit["type"])
                        new_type = st.selectbox("Type", ["assignment", "exam", "quick"], index=type_index)

                    if new_type != "quick":
                        col3, col4 = st.columns(2)
                        with col3:
                            current_deadline = datetime.strptime(task_to_edit["deadline"], "%Y-%m-%d").date() if task_to_edit["deadline"] else date.today()
                            new_deadline = st.date_input("Deadline", value=current_deadline, min_value=date.today())
                        with col4:
                            new_daily = st.number_input("Daily study time (min)", min_value=5, max_value=480, value=task_to_edit["daily_minutes"], step=5)

                    col_save, col_cancel = st.columns(2)
                    with col_save:
                        save = st.form_submit_button("💾 Save Changes", use_container_width=True)
                    with col_cancel:
                        cancel = st.form_submit_button("✕ Cancel", use_container_width=True)

                    if save:
                        # Phase 2: this will update the database
                        st.success(f"✅ '{new_title}' updated! (prototype — not saved yet)")
                        st.session_state.editing_task = None
                        st.rerun()

                    if cancel:
                        st.session_state.editing_task = None
                        st.rerun()

                st.divider()

        # ── Task List ──
        st.markdown("#### Your Tasks")

        col1, col2 = st.columns([2, 1])
        with col1:
            subject_options = ["All Subjects"] + [s["name"] for s in SUBJECTS]
            selected_filter = st.selectbox("", subject_options, label_visibility="collapsed")
        with col2:
            type_filter = st.selectbox("", ["All Types", "exam", "assignment", "quick"], label_visibility="collapsed")

        # Apply filters
        filtered = FAKE_TASKS
        if selected_filter != "All Subjects":
            subj = next((s for s in SUBJECTS if s["name"] == selected_filter), None)
            if subj:
                filtered = [t for t in filtered if t["subject_id"] == subj["id"]]
        if type_filter != "All Types":
            filtered = [t for t in filtered if t["type"] == type_filter]

        type_config = {
            "exam":       "📚 Exam Prep",
            "assignment": "📋 Assignments & Projects",
            "quick":      "⚡ Quick Tasks",
        }

        for task_type, label in type_config.items():
            tasks_of_type = [t for t in filtered if t["type"] == task_type]
            if not tasks_of_type:
                continue

            st.markdown(f"**{label}**")

            for task in tasks_of_type:
                subject = next((s for s in SUBJECTS if s["id"] == task["subject_id"]), None)
                subject_name = subject["name"] if subject else "Unknown"

                is_editing = st.session_state.get("editing_task") == task["id"]

                with st.container(border=True):
                    col1, col2, col3, col4 = st.columns([3, 1, 1, 1])

                    with col1:
                        if task["completed"]:
                            st.markdown(f"~~**{task['title']}**~~")
                        else:
                            st.markdown(f"**{task['title']}**")
                        st.caption(f"{subject_name}  ·  {task['type']}")

                    with col2:
                        if task["deadline"]:
                            from datetime import date, datetime
                            deadline_date = datetime.strptime(task["deadline"], "%Y-%m-%d").date()
                            days_left = (deadline_date - date.today()).days
                            if days_left <= 3:
                                st.error(f"{days_left}d left")
                            elif days_left <= 7:
                                st.warning(f"{days_left}d left")
                            else:
                                st.success(f"{days_left}d left")
                        else:
                            st.caption("—")

                    with col3:
                        edit_label = "✏️ Editing" if is_editing else "✏️ Edit"
                        if st.button(edit_label, key=f"edit_{task['id']}", use_container_width=True):
                            st.session_state.editing_task = task["id"]
                            st.rerun()

                    with col4:
                        if st.button("🗑️ Delete", key=f"del_{task['id']}", use_container_width=True):
                            # Phase 2: delete from database
                            st.toast(f"'{task['title']}' deleted! (prototype — not saved yet)")

            st.divider()

    # ════════════════════════════════
    # TAB 2 — SUBJECTS
    # ════════════════════════════════
    with tab2:

        with st.expander("➕ Add New Subject", expanded=False):
            with st.form("add_subject_form"):
                st.markdown("#### New Subject")

                subj_name = st.text_input("Subject name", placeholder="e.g. Artificial Intelligence")

                col1, col2 = st.columns(2)
                with col1:
                    subj_color = st.color_picker("Pick a colour", "#4F6D7A")
                with col2:
                    subj_short = st.text_input("Short code", placeholder="e.g. AI", max_chars=5)

                submitted = st.form_submit_button("Add Subject", use_container_width=True)
                if submitted:
                    if subj_name.strip() == "":
                        st.error("Please enter a subject name.")
                    else:
                        st.success(f"✅ '{subj_name}' added! (prototype — not saved yet)")

        st.divider()

        st.markdown("#### Current Subjects")
        for subject in SUBJECTS:
            with st.container(border=True):
                col1, col2, col3 = st.columns([3, 1, 1])
                with col1:
                    st.markdown(f"**{subject['name']}**")
                    st.caption(f"Code: `{subject['short']}`")
                with col2:
                    st.markdown(
                        f"<div style='width:30px;height:30px;border-radius:6px;background:{subject['color']}'></div>",
                        unsafe_allow_html=True
                    )
                with col3:
                    st.button("🗑️ Delete", key=f"del_subj_{subject['id']}", use_container_width=True)
def page_subjects():
    st.title("Subjects")
    st.caption("Time tracked by module")
    st.info("🚧 Coming soon")

def page_chat():
    st.title("💬 Chat")
    st.caption("Talk to your AI study assistant")

    # ── Initialize chat history in session state ──
    if "messages" not in st.session_state:
        st.session_state.messages = [
            {
                "role": "assistant",
                "content": "Hey! I'm your study assistant 👋 Tell me what you need — I can help you plan sessions, set deadlines, and manage your schedule."
            }
        ]

    # ── Display chat history ──
    for message in st.session_state.messages:
        with st.chat_message(message["role"]):
            st.markdown(message["content"])

    # ── Chat input ──
    user_input = st.chat_input("e.g. Plan 2 hours of Math for tomorrow at 10am...")

    if user_input:
        # Show user message
        st.session_state.messages.append({"role": "user", "content": user_input})
        with st.chat_message("user"):
            st.markdown(user_input)

        # Fake AI response — replaced with real AI in Phase 3
        with st.chat_message("assistant"):
            response = f"Got it! You said: *'{user_input}'* — AI coming in Phase 3 🚧"
            st.markdown(response)
            st.session_state.messages.append({"role": "assistant", "content": response})

# 
# ROUTER — decides which page to show
# 
def main():
    render_sidebar()

    page = st.session_state.get("page", "Today")

    if page == "Today":
        page_today()
    elif page == "Schedule":
        page_schedule()
    elif page == "Plan":
        page_plan()
    elif page == "Subjects":
        page_subjects()
    elif page == "Chat":
        page_chat()

# 
# ENTRY POINT
# 
if __name__ == "__main__":
    main()