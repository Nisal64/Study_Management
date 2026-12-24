# database.py
#
# Handles ALL database operations for Study Planner.
# Pattern:  Single class — DatabaseManager
# Database: SQLite (study_planner.db)
#
# RULES:
# - No SQL anywhere else in the project
# - Always return dicts, never raw rows
# - Always use ? placeholders, never f-strings in SQL
# - Always enable foreign keys on every connection
# - Always use keyword arguments when calling methods


import sqlite3
from datetime import datetime
from config import DB_NAME

class DatabaseManager:
    """
    Single entry for all database oparations. One instance created at startups, stored in session state.

    """

    def __init__(self)-> None:
        self.db_name = DB_NAME

    def _get_connection(self) -> sqlite3.Connection:
        """cretae and returns a configured database connection.
            called internally before every operation. underscore prefix means private - only used inside this class.
        """
        conn = sqlite3.connect(self.db_name)

        #makes rows behave like dicts, ->row["titile"] not row[2]
        conn.row_factory = sqlite3.Row

        #SQLLiite disables foreign keys, must enable this 
        #on every connection otherwise CASECADE deletes wont work
        conn.execute("PRAGMA foreign_keys = ON")

        return conn
    
    def create_tables(self) -> None:
        """create all tables if they dont already exist.
        safe to call every tim the app starts 
        order matters - subjects mus be created first 
        beause all other tables rferces it vua foreign keys.
        """
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()

                #subjects first- everything lse depends on it. 
                cursor.execute("""
                    CREATE TABLE IF NOT EXISTS subjects (
                        id         INTEGER PRIMARY KEY AUTOINCREMENT,
                        name       TEXT    NOT NULL,
                        color      TEXT    NOT NULL DEFAULT '#4F6D7A',
                        short_code TEXT    NOT NULL
                    )
                """)

                #tasks depend on subjects 
                #CASEDE task deleting a subjects delets its tasks 
                cursor.execute("""
                    CREATE TABLE IF NOT EXISTS tasks (
                        id              INTEGER PRIMARY KEY AUTOINCREMENT,
                        subject_id      INTEGER NOT NULL,
                        title           TEXT    NOT NULL,
                        task_type       TEXT    NOT NULL DEFAULT 'assignment',
                        deadline        TEXT,
                        daily_minutes   INTEGER NOT NULL DEFAULT 60,
                        completed       INTEGER NOT NULL DEFAULT 0,
                        scheduled_days  TEXT,
                        scheduled_time  TEXT,
                        created_at      TEXT    NOT NULL
                                        DEFAULT (datetime('now')),
                        FOREIGN KEY (subject_id)
                            REFERENCES subjects(id)
                            ON DELETE CASCADE
                    )
                """)
                 # task types — user can add custom types
                # is_default prevents deleting built-in types
                cursor.execute("""
                    CREATE TABLE IF NOT EXISTS task_types (
                        id         INTEGER PRIMARY KEY AUTOINCREMENT,
                        name       TEXT    NOT NULL UNIQUE,
                        is_default INTEGER NOT NULL DEFAULT 0
                    )
                """)

                # fixed events — lectures, classes, busy days
                # subject_id is optional — busy days have no subject
                cursor.execute("""
                    CREATE TABLE IF NOT EXISTS fixed_events (
                        id            INTEGER PRIMARY KEY AUTOINCREMENT,
                        subject_id    INTEGER,
                        title         TEXT    NOT NULL,
                        event_type    TEXT    NOT NULL DEFAULT 'lecture',
                        repeat_type   TEXT    NOT NULL DEFAULT 'weekly',
                        repeat_days   TEXT,
                        start_date    TEXT    NOT NULL,
                        end_date      TEXT,
                        start_time    TEXT    NOT NULL,
                        duration_mins INTEGER NOT NULL DEFAULT 60,
                        FOREIGN KEY (subject_id)
                            REFERENCES subjects(id)
                            ON DELETE SET NULL
                    )
                """)

                 # scheduled sessions — AI planned study blocks
                # CASCADE means deleting a task removes its sessions
                cursor.execute("""
                    CREATE TABLE IF NOT EXISTS scheduled_sessions (
                        id            INTEGER PRIMARY KEY AUTOINCREMENT,
                        task_id       INTEGER NOT NULL,
                        date          TEXT    NOT NULL,
                        start_time    TEXT    NOT NULL,
                        duration_mins INTEGER NOT NULL DEFAULT 60,
                        FOREIGN KEY (task_id)
                            REFERENCES tasks(id)
                            ON DELETE CASCADE
                    )
                """)
                # timer sessions — actual study time recorded by user
                # separate from scheduled so we can compare planned vs actual
                cursor.execute("""
                    CREATE TABLE IF NOT EXISTS timer_sessions (
                        id               INTEGER PRIMARY KEY AUTOINCREMENT,
                        task_id          INTEGER NOT NULL,
                        start_time       TEXT    NOT NULL,
                        end_time         TEXT,
                        duration_seconds INTEGER DEFAULT 0,
                        FOREIGN KEY (task_id)
                            REFERENCES tasks(id)
                            ON DELETE CASCADE
                    )
                """)


            
            

                conn.commit()

        except sqlite3.Error as e:
            print(f"Error creating tables: {e}")

    def migrate(self) -> None:
        """
        Handles database migrations for existing databases.
        Adds new columns if they don't already exist.
        Safe to call every time the app starts — checks first.
        """
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()

                # get existing columns in tasks table
                cursor.execute("PRAGMA table_info(tasks)")
                existing_columns = [
                    row["name"] for row in cursor.fetchall()
                ]

                # add scheduled_days if missing
                if "scheduled_days" not in existing_columns:
                    cursor.execute(
                        "ALTER TABLE tasks ADD COLUMN scheduled_days TEXT"
                    )
                    print("Migration: added scheduled_days to tasks")

                # add scheduled_time if missing
                if "scheduled_time" not in existing_columns:
                    cursor.execute(
                        "ALTER TABLE tasks ADD COLUMN scheduled_time TEXT"
                    )
                    print("Migration: added scheduled_time to tasks")


                cursor.execute(
                    """
                    SELECT name FROM sqlite_master
                    WHERE type='table' AND name='task_types'
                    """
                )
                if not cursor.fetchone():
                    cursor.execute(
                        """
                        CREATE TABLE task_types (
                            id         INTEGER PRIMARY KEY AUTOINCREMENT,
                            name       TEXT    NOT NULL UNIQUE,
                            is_default INTEGER NOT NULL DEFAULT 0
                        )
                    """
                    )
                    print("Migration: created task_types table")

                conn.commit()

        except sqlite3.Error as e:
            print(f"Migration error: {e}")

    def get_subjects(self) -> list[dict]:
        """
        Returns all subjects as a list of dicts.
        Returns empty list if none exist or on error.
        """
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    "SELECT * FROM subjects ORDER BY name"
                )

                # convert Row objects to plain dicts
                return [dict(row) for row in cursor.fetchall()]

        except sqlite3.Error as e:
            print(f"Error fetching subjects: {e}")
            return []
        
    
    def add_subject(
        self,
        name: str,
        color: str,
        short_code: str,
    ) -> bool:
        """
        Inserts a new subject into the database.

        Args:
            name:       full subject name e.g. 'Database Systems'
            color:      hex color string e.g. '#4F6D7A'
            short_code: short label e.g. 'DB'

        Returns True on success, False on failure.
        """
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    """
                    INSERT INTO subjects (name, color, short_code)
                    VALUES (?, ?, ?)
                    """,
                    (name, color, short_code),
                )
                conn.commit()
                return True

        except sqlite3.Error as e:
            print(f"Error adding subject: {e}")
            return False


    def update_subject(
        self,
        subject_id: int,
        name: str,
        color: str,
        short_code: str,
    ) -> bool:
        """
        Updates an existing subject by id.
        Returns True on success, False on failure.
        """
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    """
                    UPDATE subjects
                    SET name = ?, color = ?, short_code = ?
                    WHERE id = ?
                    """,
                    (name, color, short_code, subject_id),
                )
                conn.commit()
                return True

        except sqlite3.Error as e:
            print(f"Error updating subject: {e}")
            return False
        
    def delete_subject(self, subject_id: int) -> bool:
        """
        Deletes a subject by id.
        CASCADE automatically deletes all tasks under this subject
        and all sessions under those tasks.
        Returns True on success, False on failure.
        """
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    "DELETE FROM subjects WHERE id = ?",
                    (subject_id,),
                )
                conn.commit()
                return True

        except sqlite3.Error as e:
            print(f"Error deleting subject: {e}")
            return False
        
    def get_tasks(self, subject_id: int = None) -> list[dict]:
        """
        Returns all tasks as a list of dicts.
        Optionally filter by subject_id.

        Args:
            subject_id: if provided, only returns tasks for that
                        subject. Default is None which returns all.
        """
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()

                if subject_id is not None:
                    # filter by subject when provided
                    cursor.execute(
                        """
                        SELECT * FROM tasks
                        WHERE subject_id = ?
                        ORDER BY deadline ASC
                        """,
                        (subject_id,),
                    )
                else:
                    # return all tasks sorted by nearest deadline first
                    cursor.execute(
                        "SELECT * FROM tasks ORDER BY deadline ASC"
                    )

                return [dict(row) for row in cursor.fetchall()]

        except sqlite3.Error as e:
            print(f"Error fetching tasks: {e}")
            return []
        
    def get_task_by_id(self, task_id: int) -> dict | None:
        """
        Returns a single task by id.
        Returns None if task doesn't exist or on error.

        Args:
            task_id: the id of the task to fetch
        """
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    "SELECT * FROM tasks WHERE id = ?",
                    (task_id,),
                )
                row = cursor.fetchone()

                # return None if task doesn't exist
                return dict(row) if row else None

        except sqlite3.Error as e:
            print(f"Error fetching task: {e}")
            return None
    
    def add_task(
        self,
        title: str,
        subject_id: int,
        task_type: str,
        deadline: str | None = None,
        daily_minutes: int = 60,
        scheduled_days: str | None = None,
        scheduled_time: str | None = None,
    ) -> bool:
        """
        Inserts a new task into the database.

        Args:
            title:          task name
            subject_id:     which subject this belongs to
            task_type:      'assignment', 'exam', or 'quick'
            deadline:       date string YYYY-MM-DD or None
            daily_minutes:  planned study time per day in minutes
            scheduled_days: comma separated days e.g. 'Mon,Wed,Fri'
            scheduled_time: time string HH:MM or None

        Returns True on success, False on failure.
        """
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    """
                    INSERT INTO tasks
                        (title, subject_id, task_type,
                         deadline, daily_minutes,
                         scheduled_days, scheduled_time)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (title, subject_id, task_type,
                     deadline, daily_minutes,
                     scheduled_days, scheduled_time),
                )
                conn.commit()
                return True

        except sqlite3.Error as e:
            print(f"Error adding task: {e}")
            return False
        
    def update_task(
        self,
        task_id: int,
        title: str,
        subject_id: int,
        task_type: str,
        deadline: str | None = None,
        daily_minutes: int = 60,
        scheduled_days: str | None = None,
        scheduled_time: str | None = None,
    ) -> bool:
        """
        Updates an existing task by id.
        Returns True on success, False on failure.

        Args:
            task_id:        which task to update
            scheduled_days: comma separated days e.g. 'Mon,Wed,Fri'
            scheduled_time: time string HH:MM or None
            rest:           same as add_task
        """
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    """
                    UPDATE tasks
                    SET title = ?, subject_id = ?, task_type = ?,
                        deadline = ?, daily_minutes = ?,
                        scheduled_days = ?, scheduled_time = ?
                    WHERE id = ?
                    """,
                    (title, subject_id, task_type,
                     deadline, daily_minutes,
                     scheduled_days, scheduled_time,
                     task_id),
                )
                conn.commit()
                return True

        except sqlite3.Error as e:
            print(f"Error updating task: {e}")
            return False
        
    def mark_task_complete(
        self,
        task_id: int,
        completed: bool,
    ) -> bool:
        """
        Toggles task completion status.
        Kept separate from update_task because it is
        a frequent single field operation.

        Args:
            task_id:   which task to update
            completed: True to mark done, False to unmark
        """
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    """
                    UPDATE tasks SET completed = ?
                    WHERE id = ?
                    """,
                    # SQLite stores booleans as 0/1 not True/False
                    (1 if completed else 0, task_id),
                )
                conn.commit()
                return True

        except sqlite3.Error as e:
            print(f"Error updating task completion: {e}")
            return False
        
    def delete_task(self, task_id: int) -> bool:
        """
        Deletes a task by id.
        CASCADE automatically removes all scheduled_sessions
        and timer_sessions linked to this task.
        Returns True on success, False on failure.

        Args:
            task_id: which task to delete
        """
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    "DELETE FROM tasks WHERE id = ?",
                    (task_id,),
                )
                conn.commit()
                return True

        except sqlite3.Error as e:
            print(f"Error deleting task: {e}")
            return False
        
    
    def seed_task_types(self) -> None:
        """
        Seeds the default task types on first run.
        Only inserts if they don't already exist.
        Uses INSERT OR IGNORE to prevent duplicates.
        """
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()
                default_types = ["assignment", "exam"]

                for task_type in default_types:
                    cursor.execute(
                        """
                        INSERT OR IGNORE INTO task_types
                            (name, is_default)
                        VALUES (?, 1)
                        """,
                        (task_type,),
                    )
                conn.commit()

        except sqlite3.Error as e:
            print(f"Error seeding task types: {e}")

    def get_task_types(self) -> list[dict]:
        """
        Returns all task types as a list of dicts.
        Ordered with default types first then custom.
        """
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    """
                    SELECT * FROM task_types
                    ORDER BY is_default DESC, name ASC
                    """
                )
                return [dict(row) for row in cursor.fetchall()]

        except sqlite3.Error as e:
            print(f"Error fetching task types: {e}")
            return []

    def add_task_type(self, name: str) -> bool:
        """
        Inserts a new custom task type.
        Returns False if name already exists.

        Args:
            name: type name e.g. 'project'
        """
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    """
                    INSERT INTO task_types (name, is_default)
                    VALUES (?, 0)
                    """,
                    (name.lower().strip(),),
                )
                conn.commit()
                return True

        except sqlite3.IntegrityError:
            # UNIQUE constraint failed — type already exists
            print(f"Task type '{name}' already exists")
            return False

        except sqlite3.Error as e:
            print(f"Error adding task type: {e}")
            return False

    def delete_task_type(self, type_id: int) -> bool:
        """
        Deletes a custom task type by id.
        Default types cannot be deleted — checked before query.

        Args:
            type_id: which type to delete
        """
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()

                # verify it is not a default type before deleting
                cursor.execute(
                    "SELECT is_default FROM task_types WHERE id = ?",
                    (type_id,),
                )
                row = cursor.fetchone()

                if not row:
                    return False

                if row["is_default"] == 1:
                    # never allow deleting built-in types
                    print("Cannot delete default task type")
                    return False

                cursor.execute(
                    "DELETE FROM task_types WHERE id = ?",
                    (type_id,),
                )
                conn.commit()
                return True

        except sqlite3.Error as e:
            print(f"Error deleting task type: {e}")
            return False


    
    def get_fixed_events(self) -> list[dict]:
        """
        Returns all fixed events as a list of dicts.
        Used by schedule page and conflict checker.
        """
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    "SELECT * FROM fixed_events ORDER BY start_time"
                )
                return [dict(row) for row in cursor.fetchall()]

        except sqlite3.Error as e:
            print(f"Error fetching fixed events: {e}")
            return []

    def add_fixed_event(
        self,
        title: str,
        start_date: str,
        start_time: str,
        duration_mins: int,
        event_type: str = "lecture",
        repeat_type: str = "weekly",
        repeat_days: str | None = None,
        end_date: str | None = None,
        subject_id: int | None = None,
    ) -> bool:
        """
        Inserts a new fixed event.

        Args:
            title:         event name e.g. 'Database Lecture'
            start_date:    first occurrence YYYY-MM-DD
            start_time:    time string HH:MM
            duration_mins: length in minutes
            event_type:    'lecture', 'class', 'busy', 'other'
            repeat_type:   'once', 'daily', 'weekly'
            repeat_days:   comma separated days e.g. 'Mon,Wed'
            end_date:      last occurrence YYYY-MM-DD or None
            subject_id:    optional — busy days have no subject

        Returns True on success, False on failure.
        """
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    """
                    INSERT INTO fixed_events
                        (title, start_date, start_time, duration_mins,
                         event_type, repeat_type, repeat_days,
                         end_date, subject_id)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (title, start_date, start_time, duration_mins,
                     event_type, repeat_type, repeat_days,
                     end_date, subject_id),
                )
                conn.commit()
                return True

        except sqlite3.Error as e:
            print(f"Error adding fixed event: {e}")
            return False

    def update_fixed_event(
        self,
        event_id: int,
        title: str,
        start_date: str,
        start_time: str,
        duration_mins: int,
        event_type: str = "lecture",
        repeat_type: str = "weekly",
        repeat_days: str | None = None,
        end_date: str | None = None,
        subject_id: int | None = None,
    ) -> bool:
        """
        Updates an existing fixed event by id.
        Returns True on success, False on failure.

        Args:
            event_id: which event to update
            rest:     same as add_fixed_event
        """
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    """
                    UPDATE fixed_events
                    SET title = ?, start_date = ?, start_time = ?,
                        duration_mins = ?, event_type = ?,
                        repeat_type = ?, repeat_days = ?,
                        end_date = ?, subject_id = ?
                    WHERE id = ?
                    """,
                    (title, start_date, start_time, duration_mins,
                     event_type, repeat_type, repeat_days,
                     end_date, subject_id, event_id),
                )
                conn.commit()
                return True

        except sqlite3.Error as e:
            print(f"Error updating fixed event: {e}")
            return False

    def delete_fixed_event(self, event_id: int) -> bool:
        """
        Deletes a fixed event by id.
        Returns True on success, False on failure.

        Args:
            event_id: which event to delete
        """
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    "DELETE FROM fixed_events WHERE id = ?",
                    (event_id,),
                )
                conn.commit()
                return True

        except sqlite3.Error as e:
            print(f"Error deleting fixed event: {e}")
            return False
        

    def get_sessions_by_date(self, date: str) -> list[dict]:
        """
        Returns all scheduled sessions for a specific date.
        Joins tasks and subjects so schedule page gets
        everything it needs in one query.

        Args:
            date: date string YYYY-MM-DD
        """
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    """
                    SELECT
                        scheduled_sessions.id,
                        scheduled_sessions.date,
                        scheduled_sessions.start_time,
                        scheduled_sessions.duration_mins,
                        tasks.title         AS task_title,
                        tasks.id            AS task_id,
                        subjects.name       AS subject_name,
                        subjects.color      AS subject_color,
                        subjects.short_code AS subject_short
                    FROM scheduled_sessions
                    JOIN tasks    ON scheduled_sessions.task_id = tasks.id
                    JOIN subjects ON tasks.subject_id           = subjects.id
                    WHERE scheduled_sessions.date = ?
                    ORDER BY scheduled_sessions.start_time ASC
                    """,
                    (date,),
                )
                return [dict(row) for row in cursor.fetchall()]

        except sqlite3.Error as e:
            print(f"Error fetching sessions: {e}")
            return []

    def add_session(
        self,
        task_id: int,
        date: str,
        start_time: str,
        duration_mins: int,
    ) -> bool:
        """
        Inserts a new scheduled study session.
        Always call check_conflicts() before this
        to avoid double booking.

        Args:
            task_id:       which task this session belongs to
            date:          date string YYYY-MM-DD
            start_time:    time string HH:MM
            duration_mins: length in minutes

        Returns True on success, False on failure.
        """
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    """
                    INSERT INTO scheduled_sessions
                        (task_id, date, start_time, duration_mins)
                    VALUES (?, ?, ?, ?)
                    """,
                    (task_id, date, start_time, duration_mins),
                )
                conn.commit()
                return True

        except sqlite3.Error as e:
            print(f"Error adding session: {e}")
            return False

    def delete_session(self, session_id: int) -> bool:
        """
        Deletes a scheduled session by id.
        Returns True on success, False on failure.

        Args:
            session_id: which session to delete
        """
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    "DELETE FROM scheduled_sessions WHERE id = ?",
                    (session_id,),
                )
                conn.commit()
                return True

        except sqlite3.Error as e:
            print(f"Error deleting session: {e}")
            return False

    def check_conflicts(
        self,
        date: str,
        start_time: str,
        duration_mins: int,
        exclude_session_id: int | None = None,
    ) -> list[dict]:
        """
        Checks if a time slot clashes with existing sessions
        or fixed events on a given date.

        Checks both tables:
        - scheduled_sessions → other study sessions
        - fixed_events       → lectures, classes, busy days

        Args:
            date:               date string YYYY-MM-DD
            start_time:         time string HH:MM
            duration_mins:      length of proposed session
            exclude_session_id: ignore this id when checking
                                used when editing a session

        Returns list of conflicts — empty means slot is free.
        """
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()

                # convert proposed start and end to minutes
                # for easy overlap comparison
                start_h, start_m = map(int, start_time.split(":"))
                start_total      = start_h * 60 + start_m
                end_total        = start_total + duration_mins

                conflicts = []

                # check scheduled_sessions for overlaps
                cursor.execute(
                    "SELECT * FROM scheduled_sessions WHERE date = ?",
                    (date,),
                )
                for session in cursor.fetchall():
                    # skip session being edited
                    if exclude_session_id and session["id"] == exclude_session_id:
                        continue

                    s_h, s_m = map(int, session["start_time"].split(":"))
                    s_start  = s_h * 60 + s_m
                    s_end    = s_start + session["duration_mins"]

                    # overlap if one starts before the other ends
                    if start_total < s_end and end_total > s_start:
                        conflicts.append({
                            "type":       "session",
                            "start_time": session["start_time"],
                            "duration":   session["duration_mins"],
                        })

                # check fixed_events for overlaps
                cursor.execute(
                    "SELECT * FROM fixed_events",
                )
                target_date = datetime.strptime(date, "%Y-%m-%d").date()
                day_map = {
                    0: "Mon", 1: "Tue", 2: "Wed",
                    3: "Thu", 4: "Fri", 5: "Sat", 6: "Sun",
                }

                for event in cursor.fetchall():
                    # check if event occurs on this date
                    ev_start = datetime.strptime(
                        event["start_date"], "%Y-%m-%d"
                    ).date()
                    if target_date < ev_start:
                        continue
                    ev_end = None
                    if event["end_date"]:
                        ev_end = datetime.strptime(
                            event["end_date"], "%Y-%m-%d"
                        ).date()
                    if ev_end and target_date > ev_end:
                        continue

                    if event["repeat_type"] == "once":
                        if target_date != ev_start:
                            continue
                    elif event["repeat_type"] == "weekly":
                        target_day = day_map[target_date.weekday()]
                        repeat_days = (
                            event["repeat_days"].split(",")
                            if event["repeat_days"] else []
                        )
                        if target_day not in repeat_days:
                            continue
                    # "daily" falls through — happens every day in range

                    # time overlap check
                    e_h, e_m = map(int, event["start_time"].split(":"))
                    e_start  = e_h * 60 + e_m
                    e_end    = e_start + event["duration_mins"]

                    if start_total < e_end and end_total > e_start:
                        conflicts.append({
                            "type":       "fixed_event",
                            "title":      event["title"],
                            "start_time": event["start_time"],
                            "duration":   event["duration_mins"],
                        })

                return conflicts

        except sqlite3.Error as e:
            print(f"Error checking conflicts: {e}")
            return []

    def start_timer_session(
        self,
        task_id: int,
        start_time: str,
    ) -> int | None:
        """
        Records the start of a study timer session.
        Returns the new session id so we can update
        it when the user hits stop.

        Args:
            task_id:    which task is being studied
            start_time: datetime string YYYY-MM-DD HH:MM:SS
        """
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    """
                    INSERT INTO timer_sessions (task_id, start_time)
                    VALUES (?, ?)
                    """,
                    (task_id, start_time),
                )
                conn.commit()

                # return new row id so stop_timer can find it
                return cursor.lastrowid

        except sqlite3.Error as e:
            print(f"Error starting timer: {e}")
            return None

    def stop_timer_session(
        self,
        session_id: int,
        end_time: str,
        duration_seconds: int,
    ) -> bool:
        """
        Updates a timer session with end time and duration.
        Called when user hits Stop.

        Args:
            session_id:       id returned by start_timer_session
            end_time:         datetime string YYYY-MM-DD HH:MM:SS
            duration_seconds: total seconds of the session

        Returns True on success, False on failure.
        """
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    """
                    UPDATE timer_sessions
                    SET end_time = ?, duration_seconds = ?
                    WHERE id = ?
                    """,
                    (end_time, duration_seconds, session_id),
                )
                conn.commit()
                return True

        except sqlite3.Error as e:
            print(f"Error stopping timer: {e}")
            return False

    def get_total_tracked(self, task_id: int) -> int:
        """
        Returns total seconds tracked for a task
        across all timer sessions.
        Used by Today page to show total study time.

        Args:
            task_id: which task to calculate total for
        """
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    """
                    SELECT SUM(duration_seconds)
                    FROM timer_sessions
                    WHERE task_id = ?
                    """,
                    (task_id,),
                )
                result = cursor.fetchone()[0]

                # SUM returns None if no sessions exist yet
                return result if result is not None else 0

        except sqlite3.Error as e:
            print(f"Error getting total tracked time: {e}")
            return 0

    def get_timer_sessions(self, task_id: int) -> list[dict]:
        """
        Returns all timer sessions for a specific task.
        Used to show study history per task.

        Args:
            task_id: which task to get history for
        """
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    """
                    SELECT * FROM timer_sessions
                    WHERE task_id = ?
                    ORDER BY start_time DESC
                    """,
                    (task_id,),
                )
                return [dict(row) for row in cursor.fetchall()]

        except sqlite3.Error as e:
            print(f"Error fetching timer sessions: {e}")
            return []

    def get_full_context(self) -> str:
        """
        Returns the entire database state as a JSON string.
        Injected into the LLM on every call so it always has full context.
        """
        import json

        subjects = self.get_subjects()
        subject_map = {s["id"]: s["name"] for s in subjects}

        tasks = self.get_tasks()
        events = self.get_fixed_events()

        context = {
            "subjects": [
                {"name": s["name"], "code": s["short_code"]}
                for s in subjects
            ],
            "tasks": [
                {
                    "title": t["title"],
                    "subject": subject_map.get(t["subject_id"], "unknown"),
                    "deadline": t["deadline"],
                    "scheduled_days": t["scheduled_days"],
                    "scheduled_time": t["scheduled_time"],
                    "daily_minutes": t["daily_minutes"],
                    "completed": bool(t["completed"]),
                }
                for t in tasks
            ],
            "fixed_events": [
                {
                    "title": e["title"],
                    "event_type": e["event_type"],
                    "start_date": e["start_date"],
                    "start_time": e["start_time"],
                    "duration_mins": e["duration_mins"],
                    "repeat_type": e["repeat_type"],
                    "repeat_days": e["repeat_days"],
                }
                for e in events
            ],
        }

        return json.dumps(context, indent=2)
