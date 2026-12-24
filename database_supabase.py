# database_supabase.py
#
# Supabase (Postgres) version of database.py — drop-in replacement.
# Same class name, same method signatures, same return shapes.
#
# To try it:   in app.py and agent.py change
#                  from database import DatabaseManager
#              to
#                  from database_supabase import DatabaseManager
# To revert:   change the imports back and delete this file.
#
# Requires:
#   - psycopg2-binary installed
#   - SUPABASE_DB_URL in .env (see .env.example)

import logging
import os
import time
from contextlib import closing
from datetime import datetime

import psycopg2
from psycopg2.extras import RealDictCursor
from dotenv import load_dotenv

logger = logging.getLogger(__name__)
logger.setLevel(logging.DEBUG)
logger.addHandler(logging.StreamHandler())

load_dotenv()

SUPABASE_DB_URL = os.environ.get("SUPABASE_DB_URL")


def _timed(func):
    """Logs method name + total execution time."""
    def wrapper(*args, **kwargs):
        t0 = time.time()
        result = func(*args, **kwargs)
        logger.debug(f"DB CALL {func.__name__}: {time.time() - t0:.3f}s")
        return result
    return wrapper


class DatabaseManager:
    """
    Postgres (Supabase) version of the DatabaseManager.
    Every connection uses RealDictCursor so rows behave as dicts.

    Multi-user: every instance is bound to a single user_id (uuid).
    All reads are filtered by that user_id, and all writes inject it —
    so no user can see or touch another user's rows.
    """

    def __init__(self, user_id: str) -> None:
        if not SUPABASE_DB_URL:
            raise RuntimeError(
                "SUPABASE_DB_URL is not set. "
                "Add it to your .env file (see .env.example)."
            )
        if not user_id:
            raise RuntimeError(
                "DatabaseManager requires a user_id. "
                "Pass the Supabase auth user's uuid."
            )
        self.user_id = user_id

    def _get_connection(self):
        """Create and return a configured Postgres connection."""
        t0 = time.time()
        conn = psycopg2.connect(
            SUPABASE_DB_URL,
            cursor_factory=RealDictCursor,
        )
        logger.debug(f"DB CONNECT: {time.time() - t0:.3f}s")
        return conn

    def create_tables(self) -> None:
        """
        Create all tables if they don't already exist.
        Safe to call every app start. Foreign keys are on by default.
        """
        try:
            with closing(self._get_connection()) as conn:
                cursor = conn.cursor()

                cursor.execute("""
                    CREATE TABLE IF NOT EXISTS subjects (
                        id         SERIAL PRIMARY KEY,
                        user_id    UUID NOT NULL,
                        name       TEXT NOT NULL,
                        color      TEXT NOT NULL DEFAULT '#4F6D7A',
                        short_code TEXT NOT NULL
                    )
                """)

                cursor.execute("""
                    CREATE TABLE IF NOT EXISTS tasks (
                        id              SERIAL PRIMARY KEY,
                        user_id         UUID NOT NULL,
                        subject_id      INTEGER NOT NULL,
                        title           TEXT NOT NULL,
                        task_type       TEXT NOT NULL DEFAULT 'assignment',
                        deadline        TEXT,
                        daily_minutes   INTEGER NOT NULL DEFAULT 60,
                        completed       INTEGER NOT NULL DEFAULT 0,
                        scheduled_days  TEXT,
                        scheduled_time  TEXT,
                        created_at      TEXT NOT NULL DEFAULT (NOW()::text),
                        FOREIGN KEY (subject_id)
                            REFERENCES subjects(id)
                            ON DELETE CASCADE
                    )
                """)

                cursor.execute("""
                    CREATE TABLE IF NOT EXISTS fixed_events (
                        id            SERIAL PRIMARY KEY,
                        user_id       UUID NOT NULL,
                        subject_id    INTEGER,
                        title         TEXT NOT NULL,
                        event_type    TEXT NOT NULL DEFAULT 'lecture',
                        repeat_type   TEXT NOT NULL DEFAULT 'weekly',
                        repeat_days   TEXT,
                        start_date    TEXT NOT NULL,
                        end_date      TEXT,
                        start_time    TEXT NOT NULL,
                        duration_mins INTEGER NOT NULL DEFAULT 60,
                        FOREIGN KEY (subject_id)
                            REFERENCES subjects(id)
                            ON DELETE SET NULL
                    )
                """)

                cursor.execute("""
                    CREATE TABLE IF NOT EXISTS scheduled_sessions (
                        id            SERIAL PRIMARY KEY,
                        user_id       UUID NOT NULL,
                        task_id       INTEGER NOT NULL,
                        date          TEXT NOT NULL,
                        start_time    TEXT NOT NULL,
                        duration_mins INTEGER NOT NULL DEFAULT 60,
                        FOREIGN KEY (task_id)
                            REFERENCES tasks(id)
                            ON DELETE CASCADE
                    )
                """)

                cursor.execute("""
                    CREATE TABLE IF NOT EXISTS timer_sessions (
                        id               SERIAL PRIMARY KEY,
                        user_id          UUID NOT NULL,
                        task_id          INTEGER NOT NULL,
                        start_time       TEXT NOT NULL,
                        end_time         TEXT,
                        duration_seconds INTEGER DEFAULT 0,
                        FOREIGN KEY (task_id)
                            REFERENCES tasks(id)
                            ON DELETE CASCADE
                    )
                """)

                conn.commit()

        except psycopg2.Error as e:
            print(f"Error creating tables: {e}")

    def migrate(self) -> None:
        """
        No-op on Supabase — all columns are created by create_tables().
        Kept so app.py's db.migrate() call still works.
        """
        return

    # ── Subjects ────────────────────────────────────────────────

    @_timed
    def get_subjects(self) -> list[dict]:
        try:
            with closing(self._get_connection()) as conn:
                cursor = conn.cursor()
                cursor.execute(
                    "SELECT * FROM subjects WHERE user_id = %s ORDER BY name",
                    (self.user_id,),
                )
                return [dict(row) for row in cursor.fetchall()]
        except psycopg2.Error as e:
            print(f"Error fetching subjects: {e}")
            return []

    def add_subject(
        self,
        name: str,
        color: str,
        short_code: str,
    ) -> bool:
        try:
            with closing(self._get_connection()) as conn:
                cursor = conn.cursor()
                cursor.execute(
                    """
                    INSERT INTO subjects (user_id, name, color, short_code)
                    VALUES (%s, %s, %s, %s)
                    """,
                    (self.user_id, name, color, short_code),
                )
                conn.commit()
                return True
        except psycopg2.Error as e:
            print(f"Error adding subject: {e}")
            return False

    def update_subject(
        self,
        subject_id: int,
        name: str,
        color: str,
        short_code: str,
    ) -> bool:
        try:
            with closing(self._get_connection()) as conn:
                cursor = conn.cursor()
                cursor.execute(
                    """
                    UPDATE subjects
                    SET name = %s, color = %s, short_code = %s
                    WHERE id = %s AND user_id = %s
                    """,
                    (name, color, short_code, subject_id, self.user_id),
                )
                conn.commit()
                return True
        except psycopg2.Error as e:
            print(f"Error updating subject: {e}")
            return False

    def delete_subject(self, subject_id: int) -> bool:
        try:
            with closing(self._get_connection()) as conn:
                cursor = conn.cursor()
                cursor.execute(
                    "DELETE FROM subjects WHERE id = %s AND user_id = %s",
                    (subject_id, self.user_id),
                )
                conn.commit()
                return True
        except psycopg2.Error as e:
            print(f"Error deleting subject: {e}")
            return False

    # ── Tasks ───────────────────────────────────────────────────

    @_timed
    def get_tasks(self, subject_id: int = None) -> list[dict]:
        try:
            with closing(self._get_connection()) as conn:
                cursor = conn.cursor()
                if subject_id is not None:
                    cursor.execute(
                        """
                        SELECT * FROM tasks
                        WHERE user_id = %s AND subject_id = %s
                        ORDER BY deadline ASC
                        """,
                        (self.user_id, subject_id),
                    )
                else:
                    cursor.execute(
                        """
                        SELECT * FROM tasks
                        WHERE user_id = %s
                        ORDER BY deadline ASC
                        """,
                        (self.user_id,),
                    )
                return [dict(row) for row in cursor.fetchall()]
        except psycopg2.Error as e:
            print(f"Error fetching tasks: {e}")
            return []

    def get_task_by_id(self, task_id: int) -> dict | None:
        try:
            with closing(self._get_connection()) as conn:
                cursor = conn.cursor()
                cursor.execute(
                    "SELECT * FROM tasks WHERE id = %s AND user_id = %s",
                    (task_id, self.user_id),
                )
                row = cursor.fetchone()
                return dict(row) if row else None
        except psycopg2.Error as e:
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
        try:
            with closing(self._get_connection()) as conn:
                cursor = conn.cursor()
                cursor.execute(
                    """
                    INSERT INTO tasks
                        (user_id, title, subject_id, task_type,
                         deadline, daily_minutes,
                         scheduled_days, scheduled_time)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                    """,
                    (self.user_id, title, subject_id, task_type,
                     deadline, daily_minutes,
                     scheduled_days, scheduled_time),
                )
                conn.commit()
                return True
        except psycopg2.Error as e:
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
        try:
            with closing(self._get_connection()) as conn:
                cursor = conn.cursor()
                cursor.execute(
                    """
                    UPDATE tasks
                    SET title = %s, subject_id = %s, task_type = %s,
                        deadline = %s, daily_minutes = %s,
                        scheduled_days = %s, scheduled_time = %s
                    WHERE id = %s AND user_id = %s
                    """,
                    (title, subject_id, task_type,
                     deadline, daily_minutes,
                     scheduled_days, scheduled_time,
                     task_id, self.user_id),
                )
                conn.commit()
                return True
        except psycopg2.Error as e:
            print(f"Error updating task: {e}")
            return False

    def mark_task_complete(
        self,
        task_id: int,
        completed: bool,
    ) -> bool:
        try:
            with closing(self._get_connection()) as conn:
                cursor = conn.cursor()
                cursor.execute(
                    """
                    UPDATE tasks SET completed = %s
                    WHERE id = %s AND user_id = %s
                    """,
                    # Keeping INTEGER 0/1 for schema parity with the
                    # SQLite version — avoids touching callers.
                    (1 if completed else 0, task_id, self.user_id),
                )
                conn.commit()
                return True
        except psycopg2.Error as e:
            print(f"Error updating task completion: {e}")
            return False

    def delete_task(self, task_id: int) -> bool:
        try:
            with closing(self._get_connection()) as conn:
                cursor = conn.cursor()
                cursor.execute(
                    "DELETE FROM tasks WHERE id = %s AND user_id = %s",
                    (task_id, self.user_id),
                )
                conn.commit()
                return True
        except psycopg2.Error as e:
            print(f"Error deleting task: {e}")
            return False

    # ── Fixed events ────────────────────────────────────────────

    @_timed
    def get_fixed_events(self) -> list[dict]:
        try:
            with closing(self._get_connection()) as conn:
                cursor = conn.cursor()
                cursor.execute(
                    """
                    SELECT * FROM fixed_events
                    WHERE user_id = %s
                    ORDER BY start_time
                    """,
                    (self.user_id,),
                )
                return [dict(row) for row in cursor.fetchall()]
        except psycopg2.Error as e:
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
        try:
            with closing(self._get_connection()) as conn:
                cursor = conn.cursor()
                cursor.execute(
                    """
                    INSERT INTO fixed_events
                        (user_id, title, start_date, start_time, duration_mins,
                         event_type, repeat_type, repeat_days,
                         end_date, subject_id)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    """,
                    (self.user_id, title, start_date, start_time, duration_mins,
                     event_type, repeat_type, repeat_days,
                     end_date, subject_id),
                )
                conn.commit()
                return True
        except psycopg2.Error as e:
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
        try:
            with closing(self._get_connection()) as conn:
                cursor = conn.cursor()
                cursor.execute(
                    """
                    UPDATE fixed_events
                    SET title = %s, start_date = %s, start_time = %s,
                        duration_mins = %s, event_type = %s,
                        repeat_type = %s, repeat_days = %s,
                        end_date = %s, subject_id = %s
                    WHERE id = %s AND user_id = %s
                    """,
                    (title, start_date, start_time, duration_mins,
                     event_type, repeat_type, repeat_days,
                     end_date, subject_id, event_id, self.user_id),
                )
                conn.commit()
                return True
        except psycopg2.Error as e:
            print(f"Error updating fixed event: {e}")
            return False

    def delete_fixed_event(self, event_id: int) -> bool:
        try:
            with closing(self._get_connection()) as conn:
                cursor = conn.cursor()
                cursor.execute(
                    "DELETE FROM fixed_events WHERE id = %s AND user_id = %s",
                    (event_id, self.user_id),
                )
                conn.commit()
                return True
        except psycopg2.Error as e:
            print(f"Error deleting fixed event: {e}")
            return False

    # ── Scheduled sessions ──────────────────────────────────────

    def get_sessions_by_date(self, date: str) -> list[dict]:
        try:
            with closing(self._get_connection()) as conn:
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
                    WHERE scheduled_sessions.date = %s
                      AND scheduled_sessions.user_id = %s
                    ORDER BY scheduled_sessions.start_time ASC
                    """,
                    (date, self.user_id),
                )
                return [dict(row) for row in cursor.fetchall()]
        except psycopg2.Error as e:
            print(f"Error fetching sessions: {e}")
            return []

    def add_session(
        self,
        task_id: int,
        date: str,
        start_time: str,
        duration_mins: int,
    ) -> bool:
        try:
            with closing(self._get_connection()) as conn:
                cursor = conn.cursor()
                cursor.execute(
                    """
                    INSERT INTO scheduled_sessions
                        (user_id, task_id, date, start_time, duration_mins)
                    VALUES (%s, %s, %s, %s, %s)
                    """,
                    (self.user_id, task_id, date, start_time, duration_mins),
                )
                conn.commit()
                return True
        except psycopg2.Error as e:
            print(f"Error adding session: {e}")
            return False

    def delete_session(self, session_id: int) -> bool:
        try:
            with closing(self._get_connection()) as conn:
                cursor = conn.cursor()
                cursor.execute(
                    "DELETE FROM scheduled_sessions WHERE id = %s AND user_id = %s",
                    (session_id, self.user_id),
                )
                conn.commit()
                return True
        except psycopg2.Error as e:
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
        Checks scheduled_sessions and fixed_events for time overlap.
        Logic is identical to the SQLite version — only the SQL
        placeholder style changes.
        """
        try:
            with closing(self._get_connection()) as conn:
                cursor = conn.cursor()

                start_h, start_m = map(int, start_time.split(":"))
                start_total      = start_h * 60 + start_m
                end_total        = start_total + duration_mins

                conflicts = []

                cursor.execute(
                    """
                    SELECT * FROM scheduled_sessions
                    WHERE date = %s AND user_id = %s
                    """,
                    (date, self.user_id),
                )
                for session in cursor.fetchall():
                    if exclude_session_id and session["id"] == exclude_session_id:
                        continue

                    s_h, s_m = map(int, session["start_time"].split(":"))
                    s_start  = s_h * 60 + s_m
                    s_end    = s_start + session["duration_mins"]

                    if start_total < s_end and end_total > s_start:
                        conflicts.append({
                            "type":       "session",
                            "start_time": session["start_time"],
                            "duration":   session["duration_mins"],
                        })

                cursor.execute(
                    "SELECT * FROM fixed_events WHERE user_id = %s",
                    (self.user_id,),
                )
                target_date = datetime.strptime(date, "%Y-%m-%d").date()
                day_map = {
                    0: "Mon", 1: "Tue", 2: "Wed",
                    3: "Thu", 4: "Fri", 5: "Sat", 6: "Sun",
                }

                for event in cursor.fetchall():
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

        except psycopg2.Error as e:
            print(f"Error checking conflicts: {e}")
            return []

    # ── Timer sessions ──────────────────────────────────────────

    def start_timer_session(
        self,
        task_id: int,
        start_time: str,
    ) -> int | None:
        """
        Postgres has no lastrowid — use RETURNING id instead.
        """
        try:
            with closing(self._get_connection()) as conn:
                cursor = conn.cursor()
                cursor.execute(
                    """
                    INSERT INTO timer_sessions (user_id, task_id, start_time)
                    VALUES (%s, %s, %s)
                    RETURNING id
                    """,
                    (self.user_id, task_id, start_time),
                )
                new_id = cursor.fetchone()["id"]
                conn.commit()
                return new_id
        except psycopg2.Error as e:
            print(f"Error starting timer: {e}")
            return None

    def stop_timer_session(
        self,
        session_id: int,
        end_time: str,
        duration_seconds: int,
    ) -> bool:
        try:
            with closing(self._get_connection()) as conn:
                cursor = conn.cursor()
                cursor.execute(
                    """
                    UPDATE timer_sessions
                    SET end_time = %s, duration_seconds = %s
                    WHERE id = %s AND user_id = %s
                    """,
                    (end_time, duration_seconds, session_id, self.user_id),
                )
                conn.commit()
                return True
        except psycopg2.Error as e:
            print(f"Error stopping timer: {e}")
            return False

    def get_total_tracked(self, task_id: int) -> int:
        try:
            with closing(self._get_connection()) as conn:
                cursor = conn.cursor()
                # alias needed — RealDictCursor rows are dicts not tuples
                cursor.execute(
                    """
                    SELECT SUM(duration_seconds) AS total
                    FROM timer_sessions
                    WHERE task_id = %s AND user_id = %s
                    """,
                    (task_id, self.user_id),
                )
                result = cursor.fetchone()["total"]
                return result if result is not None else 0
        except psycopg2.Error as e:
            print(f"Error getting total tracked time: {e}")
            return 0

    def get_timer_sessions(self, task_id: int) -> list[dict]:
        try:
            with closing(self._get_connection()) as conn:
                cursor = conn.cursor()
                cursor.execute(
                    """
                    SELECT * FROM timer_sessions
                    WHERE task_id = %s AND user_id = %s
                    ORDER BY start_time DESC
                    """,
                    (task_id, self.user_id),
                )
                return [dict(row) for row in cursor.fetchall()]
        except psycopg2.Error as e:
            print(f"Error fetching timer sessions: {e}")
            return []

    # ── Dashboard queries ───────────────────────────────────────

    @_timed
    def get_study_time_by_date(self, days: int = 30) -> list[dict]:
        """
        SQLite version used DATE('now', '-N days'). Postgres uses
        CURRENT_DATE - integer, which subtracts N days from a date.
        """
        try:
            with closing(self._get_connection()) as conn:
                cursor = conn.cursor()
                cursor.execute(
                    """
                    SELECT
                        start_time::date AS study_date,
                        SUM(duration_seconds) AS total_seconds
                    FROM timer_sessions
                    WHERE user_id = %s
                      AND start_time::date >= CURRENT_DATE - %s::integer
                      AND duration_seconds > 0
                    GROUP BY start_time::date
                    ORDER BY study_date ASC
                    """,
                    (self.user_id, days),
                )
                return [dict(row) for row in cursor.fetchall()]
        except psycopg2.Error as e:
            print(f"Error getting study time by date: {e}")
            return []

    @_timed
    def get_study_time_by_subject(self) -> list[dict]:
        try:
            with closing(self._get_connection()) as conn:
                cursor = conn.cursor()
                cursor.execute(
                    """
                    SELECT
                        subjects.name  AS subject_name,
                        subjects.color AS subject_color,
                        SUM(timer_sessions.duration_seconds) AS total_seconds
                    FROM timer_sessions
                    JOIN tasks    ON timer_sessions.task_id = tasks.id
                    JOIN subjects ON tasks.subject_id       = subjects.id
                    WHERE timer_sessions.user_id = %s
                      AND timer_sessions.duration_seconds > 0
                    GROUP BY subjects.id, subjects.name, subjects.color
                    ORDER BY total_seconds DESC
                    """,
                    (self.user_id,),
                )
                return [dict(row) for row in cursor.fetchall()]
        except psycopg2.Error as e:
            print(f"Error getting study time by subject: {e}")
            return []

    @_timed
    def get_task_completion_stats(self) -> dict:
        try:
            with closing(self._get_connection()) as conn:
                cursor = conn.cursor()
                cursor.execute(
                    """
                    SELECT
                        SUM(CASE WHEN completed = 1 THEN 1 ELSE 0 END) AS completed,
                        SUM(CASE WHEN completed = 0 THEN 1 ELSE 0 END) AS pending
                    FROM tasks
                    WHERE user_id = %s
                      AND task_type != 'quick'
                    """,
                    (self.user_id,),
                )
                row = cursor.fetchone()
                return {
                    "completed": row["completed"] or 0,
                    "pending":   row["pending"] or 0,
                }
        except psycopg2.Error as e:
            print(f"Error getting task completion stats: {e}")
            return {"completed": 0, "pending": 0}

    @_timed
    def get_planned_vs_actual(self) -> list[dict]:
        try:
            with closing(self._get_connection()) as conn:
                cursor = conn.cursor()
                cursor.execute(
                    """
                    SELECT
                        tasks.id,
                        tasks.title,
                        tasks.daily_minutes,
                        tasks.created_at,
                        subjects.name AS subject_name,
                        COALESCE(SUM(timer_sessions.duration_seconds), 0) AS actual_seconds
                    FROM tasks
                    LEFT JOIN timer_sessions ON timer_sessions.task_id = tasks.id
                                            AND timer_sessions.duration_seconds > 0
                    JOIN subjects ON tasks.subject_id = subjects.id
                    WHERE tasks.user_id = %s
                      AND tasks.completed = 0
                      AND tasks.task_type != 'quick'
                    GROUP BY tasks.id, subjects.name
                    ORDER BY tasks.title ASC
                    """,
                    (self.user_id,),
                )
                return [dict(row) for row in cursor.fetchall()]
        except psycopg2.Error as e:
            print(f"Error getting planned vs actual: {e}")
            return []

    @_timed
    def get_study_patterns(self) -> list[dict]:
        """
        SQLite used strftime('%w', ...) and strftime('%H', ...).
        Postgres: EXTRACT(DOW|HOUR FROM timestamp).
        Both return 0=Sunday through 6=Saturday for DOW.
        """
        try:
            with closing(self._get_connection()) as conn:
                cursor = conn.cursor()
                cursor.execute(
                    """
                    SELECT
                        EXTRACT(DOW  FROM start_time::timestamp)::integer AS day_of_week,
                        EXTRACT(HOUR FROM start_time::timestamp)::integer AS hour,
                        SUM(duration_seconds) AS total_seconds
                    FROM timer_sessions
                    WHERE user_id = %s
                      AND duration_seconds > 0
                    GROUP BY day_of_week, hour
                    ORDER BY day_of_week, hour
                    """,
                    (self.user_id,),
                )
                return [dict(row) for row in cursor.fetchall()]
        except psycopg2.Error as e:
            print(f"Error getting study patterns: {e}")
            return []

    @_timed
    def get_today_study_time(self) -> int:
        try:
            with closing(self._get_connection()) as conn:
                cursor = conn.cursor()
                cursor.execute(
                    """
                    SELECT COALESCE(SUM(duration_seconds), 0) AS total
                    FROM timer_sessions
                    WHERE user_id = %s
                      AND start_time::date = CURRENT_DATE
                      AND duration_seconds > 0
                    """,
                    (self.user_id,),
                )
                return cursor.fetchone()["total"]
        except psycopg2.Error as e:
            print(f"Error getting today study time: {e}")
            return 0

    @_timed
    def get_full_context(self) -> str:
        """
        Returns the entire database state as a JSON string.
        Identical to the SQLite version — uses the public getters.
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