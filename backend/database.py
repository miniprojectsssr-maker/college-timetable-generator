"""SQLite persistence layer for College Automatic Timetable Generator."""

import json
import os
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Dict, Iterator, List, Optional

from backend.constants import (
    ALL_WEEK_DAYS,
    DEFAULT_WORKING_DAYS,
    FIXED_LUNCH_BREAK,
    FIXED_MORNING_BREAK,
    TEACHING_PERIODS,
)

DEFAULT_DB_PATH = os.environ.get(
    "TIMETABLE_DB_PATH",
    os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "timetable_generator.db"),
)


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class Database:
    def __init__(self, db_path: str = DEFAULT_DB_PATH):
        self.db_path = db_path
        db_dir = os.path.dirname(os.path.abspath(db_path))
        if db_dir and not os.path.exists(db_dir):
            os.makedirs(db_dir, exist_ok=True)
        self.init_db()

    @contextmanager
    def get_connection(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.db_path, timeout=15.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def init_db(self) -> None:
        with self.get_connection() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS schedule_config (
                    id INTEGER PRIMARY KEY CHECK (id = 1),
                    college_start TEXT NOT NULL,
                    college_end TEXT NOT NULL,
                    period_duration_minutes INTEGER NOT NULL,
                    morning_break TEXT NOT NULL,
                    lunch_break TEXT NOT NULL,
                    teaching_periods_json TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS departments (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL UNIQUE COLLATE NOCASE,
                    code TEXT DEFAULT '',
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS faculty (
                    faculty_id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    department TEXT NOT NULL,
                    subjects_can_teach_json TEXT NOT NULL DEFAULT '[]',
                    available_days_json TEXT NOT NULL DEFAULT '["Monday","Tuesday","Wednesday","Thursday","Friday"]',
                    available_periods_json TEXT NOT NULL DEFAULT '[0,1,2,3,4,5]',
                    unavailable_slots_json TEXT NOT NULL DEFAULT '[]',
                    preferences TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS subjects (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    code TEXT NOT NULL DEFAULT '',
                    name TEXT NOT NULL,
                    department TEXT NOT NULL,
                    semester INTEGER NOT NULL DEFAULT 1,
                    subject_type TEXT NOT NULL DEFAULT 'Theory',
                    default_weekly_hours INTEGER NOT NULL DEFAULT 3,
                    default_lab_duration INTEGER NOT NULL DEFAULT 2,
                    default_room_type TEXT NOT NULL DEFAULT 'Classroom',
                    preferences TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS faculty_subjects (
                    faculty_id TEXT NOT NULL,
                    subject_id INTEGER NOT NULL,
                    PRIMARY KEY (faculty_id, subject_id),
                    FOREIGN KEY (faculty_id) REFERENCES faculty(faculty_id) ON DELETE CASCADE,
                    FOREIGN KEY (subject_id) REFERENCES subjects(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS rooms (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL UNIQUE COLLATE NOCASE,
                    room_type TEXT NOT NULL DEFAULT 'Classroom',
                    department TEXT NOT NULL DEFAULT 'General',
                    capacity INTEGER NOT NULL DEFAULT 60,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS timetable_setups (
                    id TEXT PRIMARY KEY,
                    college_name TEXT NOT NULL DEFAULT '',
                    department TEXT NOT NULL DEFAULT '',
                    semester_group TEXT NOT NULL DEFAULT 'odd',
                    semesters_json TEXT NOT NULL DEFAULT '[]',
                    sections_json TEXT NOT NULL DEFAULT '{}',
                    working_days_json TEXT NOT NULL DEFAULT '["Monday","Tuesday","Wednesday","Thursday","Friday"]',
                    saturday_enabled INTEGER NOT NULL DEFAULT 0,
                    saturday_periods_json TEXT NOT NULL DEFAULT '[0,1,2,3]',
                    prefer_relaxation INTEGER NOT NULL DEFAULT 1,
                    current_step INTEGER NOT NULL DEFAULT 1,
                    status TEXT NOT NULL DEFAULT 'draft',
                    sample_outdated INTEGER NOT NULL DEFAULT 0,
                    has_manual_edits INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS setup_semesters (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    setup_id TEXT NOT NULL,
                    semester INTEGER NOT NULL,
                    UNIQUE(setup_id, semester),
                    FOREIGN KEY (setup_id) REFERENCES timetable_setups(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS setup_sections (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    setup_id TEXT NOT NULL,
                    semester INTEGER NOT NULL,
                    section_name TEXT NOT NULL,
                    UNIQUE(setup_id, semester, section_name),
                    FOREIGN KEY (setup_id) REFERENCES timetable_setups(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS subject_assignments (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    setup_id TEXT NOT NULL,
                    semester INTEGER NOT NULL,
                    section TEXT NOT NULL,
                    subject_id INTEGER NOT NULL,
                    subject_code TEXT NOT NULL,
                    subject_name TEXT NOT NULL,
                    subject_type TEXT NOT NULL,
                    weekly_hours INTEGER NOT NULL,
                    faculty_id TEXT NOT NULL,
                    faculty_name TEXT NOT NULL,
                    room_id INTEGER,
                    room_name TEXT NOT NULL DEFAULT '',
                    lab_duration INTEGER NOT NULL DEFAULT 2,
                    preferences TEXT NOT NULL DEFAULT '',
                    FOREIGN KEY (setup_id) REFERENCES timetable_setups(id) ON DELETE CASCADE,
                    FOREIGN KEY (subject_id) REFERENCES subjects(id),
                    FOREIGN KEY (faculty_id) REFERENCES faculty(faculty_id)
                );

                CREATE TABLE IF NOT EXISTS timetable_entries (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    setup_id TEXT NOT NULL,
                    semester INTEGER NOT NULL,
                    section TEXT NOT NULL,
                    day TEXT NOT NULL,
                    period_index INTEGER NOT NULL,
                    subject_id INTEGER NOT NULL,
                    subject_code TEXT NOT NULL,
                    subject_name TEXT NOT NULL,
                    subject_type TEXT NOT NULL,
                    faculty_id TEXT NOT NULL,
                    faculty_name TEXT NOT NULL,
                    room_id INTEGER,
                    room_name TEXT NOT NULL DEFAULT '',
                    is_lab INTEGER NOT NULL DEFAULT 0,
                    lab_session_id TEXT NOT NULL DEFAULT '',
                    duration INTEGER NOT NULL DEFAULT 1,
                    is_manual_edit INTEGER NOT NULL DEFAULT 0,
                    FOREIGN KEY (setup_id) REFERENCES timetable_setups(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS manual_edits (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    setup_id TEXT NOT NULL,
                    semester INTEGER NOT NULL,
                    section TEXT NOT NULL,
                    day TEXT NOT NULL,
                    period_index INTEGER NOT NULL,
                    subject_id INTEGER NOT NULL,
                    faculty_id TEXT NOT NULL,
                    room_id INTEGER,
                    lab_session_id TEXT NOT NULL DEFAULT '',
                    edited_at TEXT NOT NULL,
                    FOREIGN KEY (setup_id) REFERENCES timetable_setups(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS finalized_timetables (
                    id TEXT PRIMARY KEY,
                    setup_id TEXT NOT NULL,
                    college_name TEXT NOT NULL DEFAULT '',
                    department TEXT NOT NULL,
                    setup_snapshot_json TEXT NOT NULL,
                    entries_json TEXT NOT NULL,
                    validation_json TEXT NOT NULL,
                    workload_json TEXT NOT NULL,
                    confirmed_at TEXT NOT NULL
                );
                """
            )
            conn.execute(
                """
                INSERT OR IGNORE INTO schedule_config
                (id, college_start, college_end, period_duration_minutes, morning_break, lunch_break, teaching_periods_json)
                VALUES (1, '9:00 AM', '4:00 PM', 60, ?, ?, ?)
                """,
                (FIXED_MORNING_BREAK, FIXED_LUNCH_BREAK, json.dumps(TEACHING_PERIODS)),
            )
            # Safely migrate existing subjects table if it still has table-level UNIQUE(code, department)
            subj_meta = conn.execute(
                "SELECT sql FROM sqlite_master WHERE type='table' AND name='subjects'"
            ).fetchone()
            if subj_meta and "UNIQUE(code, department)" in (subj_meta["sql"] or ""):
                legacy_cols = {
                    row["name"]
                    for row in conn.execute("PRAGMA table_info(subjects)").fetchall()
                }
                pref_expr = "COALESCE(preferences, '')" if "preferences" in legacy_cols else "''"
                conn.commit()
                conn.execute("PRAGMA foreign_keys = OFF;")
                conn.execute("PRAGMA legacy_alter_table = ON;")
                conn.execute("ALTER TABLE subjects RENAME TO subjects_legacy_mig")
                conn.execute(
                    """
                    CREATE TABLE subjects (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        code TEXT NOT NULL DEFAULT '',
                        name TEXT NOT NULL,
                        department TEXT NOT NULL,
                        semester INTEGER NOT NULL DEFAULT 1,
                        subject_type TEXT NOT NULL DEFAULT 'Theory',
                        default_weekly_hours INTEGER NOT NULL DEFAULT 3,
                        default_lab_duration INTEGER NOT NULL DEFAULT 2,
                        default_room_type TEXT NOT NULL DEFAULT 'Classroom',
                        preferences TEXT NOT NULL DEFAULT '',
                        created_at TEXT NOT NULL,
                        updated_at TEXT NOT NULL
                    )
                    """
                )
                conn.execute(
                    f"""
                    INSERT INTO subjects (
                        id, code, name, department, semester, subject_type,
                        default_weekly_hours, default_lab_duration, default_room_type,
                        preferences, created_at, updated_at
                    )
                    SELECT
                        id, COALESCE(code, ''), name, department, semester, subject_type,
                        default_weekly_hours, default_lab_duration, default_room_type,
                        {pref_expr}, created_at, updated_at
                    FROM subjects_legacy_mig
                    """
                )
                conn.execute("DROP TABLE subjects_legacy_mig")
                conn.commit()
                conn.execute("PRAGMA legacy_alter_table = OFF;")
                conn.execute("PRAGMA foreign_keys = ON;")

            conn.execute(
                "CREATE UNIQUE INDEX IF NOT EXISTS idx_subjects_nonempty_code_dept ON subjects(LOWER(code), LOWER(department)) WHERE code != ''"
            )

            # Repair any child tables whose FOREIGN KEY was rewritten to subjects_legacy_mig during an earlier migration
            fs_meta = conn.execute(
                "SELECT sql FROM sqlite_master WHERE type='table' AND name='faculty_subjects'"
            ).fetchone()
            sa_meta = conn.execute(
                "SELECT sql FROM sqlite_master WHERE type='table' AND name='subject_assignments'"
            ).fetchone()
            needs_fs_repair = bool(fs_meta and "subjects_legacy_mig" in (fs_meta["sql"] or ""))
            needs_sa_repair = bool(sa_meta and "subjects_legacy_mig" in (sa_meta["sql"] or ""))
            if needs_fs_repair or needs_sa_repair:
                conn.commit()
                conn.execute("PRAGMA foreign_keys = OFF;")
                conn.execute("PRAGMA legacy_alter_table = ON;")
                if needs_fs_repair:
                    conn.execute("ALTER TABLE faculty_subjects RENAME TO faculty_subjects_repair")
                    conn.execute(
                        """
                        CREATE TABLE faculty_subjects (
                            faculty_id TEXT NOT NULL,
                            subject_id INTEGER NOT NULL,
                            PRIMARY KEY (faculty_id, subject_id),
                            FOREIGN KEY (faculty_id) REFERENCES faculty(faculty_id) ON DELETE CASCADE,
                            FOREIGN KEY (subject_id) REFERENCES subjects(id) ON DELETE CASCADE
                        )
                        """
                    )
                    conn.execute(
                        """
                        INSERT OR IGNORE INTO faculty_subjects (faculty_id, subject_id)
                        SELECT faculty_id, subject_id FROM faculty_subjects_repair
                        """
                    )
                    conn.execute("DROP TABLE faculty_subjects_repair")
                if needs_sa_repair:
                    sa_cols = {
                        row["name"]
                        for row in conn.execute("PRAGMA table_info(subject_assignments)").fetchall()
                    }
                    sa_pref = "COALESCE(preferences, '')" if "preferences" in sa_cols else "''"
                    conn.execute("ALTER TABLE subject_assignments RENAME TO subject_assignments_repair")
                    conn.execute(
                        """
                        CREATE TABLE subject_assignments (
                            id INTEGER PRIMARY KEY AUTOINCREMENT,
                            setup_id TEXT NOT NULL,
                            semester INTEGER NOT NULL,
                            section TEXT NOT NULL,
                            subject_id INTEGER NOT NULL,
                            subject_code TEXT NOT NULL,
                            subject_name TEXT NOT NULL,
                            subject_type TEXT NOT NULL,
                            weekly_hours INTEGER NOT NULL,
                            faculty_id TEXT NOT NULL,
                            faculty_name TEXT NOT NULL,
                            room_id INTEGER,
                            room_name TEXT NOT NULL DEFAULT '',
                            lab_duration INTEGER NOT NULL DEFAULT 2,
                            preferences TEXT NOT NULL DEFAULT '',
                            FOREIGN KEY (setup_id) REFERENCES timetable_setups(id) ON DELETE CASCADE,
                            FOREIGN KEY (subject_id) REFERENCES subjects(id),
                            FOREIGN KEY (faculty_id) REFERENCES faculty(faculty_id)
                        )
                        """
                    )
                    conn.execute(
                        f"""
                        INSERT INTO subject_assignments (
                            id, setup_id, semester, section, subject_id, subject_code,
                            subject_name, subject_type, weekly_hours, faculty_id, faculty_name,
                            room_id, room_name, lab_duration, preferences
                        )
                        SELECT
                            id, setup_id, semester, section, subject_id, subject_code,
                            subject_name, subject_type, weekly_hours, faculty_id, faculty_name,
                            room_id, room_name, lab_duration, {sa_pref}
                        FROM subject_assignments_repair
                        """
                    )
                    conn.execute("DROP TABLE subject_assignments_repair")
                conn.commit()
                conn.execute("PRAGMA legacy_alter_table = OFF;")
                conn.execute("PRAGMA foreign_keys = ON;")
            # Ensure default departments exist only as selectable suggestions? No—let's keep empty or only user-created;
            # Wait: the spec says "Do not hardcode faculty members, subjects, departments, or timetable assignments."
            # So we do NOT seed hardcoded faculty, subjects, or departments! Users add them freely.

    # ---------------- DEPARTMENTS ----------------
    def list_departments(self) -> List[Dict[str, Any]]:
        with self.get_connection() as conn:
            rows = conn.execute("SELECT * FROM departments ORDER BY name ASC").fetchall()
            return [dict(r) for r in rows]

    def _upsert_department_conn(self, conn: sqlite3.Connection, name: str, code: str = "") -> Dict[str, Any]:
        clean_name = name.strip()
        if not clean_name:
            raise ValueError("Department name is required.")
        existing = conn.execute(
            "SELECT * FROM departments WHERE LOWER(name) = LOWER(?)", (clean_name,)
        ).fetchone()
        if existing:
            if code.strip():
                conn.execute(
                    "UPDATE departments SET code = ? WHERE id = ?",
                    (code.strip(), existing["id"]),
                )
            row = conn.execute("SELECT * FROM departments WHERE id = ?", (existing["id"],)).fetchone()
            return dict(row)
        cur = conn.execute(
            "INSERT INTO departments (name, code, created_at) VALUES (?, ?, ?)",
            (clean_name, code.strip(), _now_iso()),
        )
        row = conn.execute("SELECT * FROM departments WHERE id = ?", (cur.lastrowid,)).fetchone()
        return dict(row)

    def upsert_department(self, name: str, code: str = "") -> Dict[str, Any]:
        with self.get_connection() as conn:
            return self._upsert_department_conn(conn, name, code)

    def delete_department(self, dept_id: int) -> Dict[str, Any]:
        with self.get_connection() as conn:
            row = conn.execute("SELECT * FROM departments WHERE id = ?", (dept_id,)).fetchone()
            if not row:
                raise ValueError("Department not found.")
            conn.execute("DELETE FROM departments WHERE id = ?", (dept_id,))
            return {"deleted": True, "id": dept_id}

    # ---------------- ROOMS & LABS ----------------
    def list_rooms(self) -> List[Dict[str, Any]]:
        with self.get_connection() as conn:
            rows = conn.execute("SELECT * FROM rooms ORDER BY room_type ASC, name ASC").fetchall()
            return [dict(r) for r in rows]

    def create_room(self, data: Dict[str, Any]) -> Dict[str, Any]:
        name = (data.get("name") or "").strip()
        if not name:
            raise ValueError("Room or laboratory name is required.")
        room_type = data.get("room_type") or "Classroom"
        if room_type not in ("Classroom", "Laboratory"):
            raise ValueError("Room type must be Classroom or Laboratory.")
        department = (data.get("department") or "General").strip()
        capacity = int(data.get("capacity") or 60)
        with self.get_connection() as conn:
            dup = conn.execute("SELECT id FROM rooms WHERE LOWER(name) = LOWER(?)", (name,)).fetchone()
            if dup:
                raise ValueError(f"Room or laboratory '{name}' already exists.")
            cur = conn.execute(
                "INSERT INTO rooms (name, room_type, department, capacity, created_at) VALUES (?, ?, ?, ?, ?)",
                (name, room_type, department, capacity, _now_iso()),
            )
            row = conn.execute("SELECT * FROM rooms WHERE id = ?", (cur.lastrowid,)).fetchone()
            return dict(row)

    def update_room(self, room_id: int, data: Dict[str, Any]) -> Dict[str, Any]:
        with self.get_connection() as conn:
            existing = conn.execute("SELECT * FROM rooms WHERE id = ?", (room_id,)).fetchone()
            if not existing:
                raise ValueError("Room not found.")
            name = (data.get("name") or existing["name"]).strip()
            room_type = data.get("room_type") or existing["room_type"]
            department = (data.get("department") or existing["department"]).strip()
            capacity = int(data.get("capacity") or existing["capacity"])
            dup = conn.execute(
                "SELECT id FROM rooms WHERE LOWER(name) = LOWER(?) AND id != ?", (name, room_id)
            ).fetchone()
            if dup:
                raise ValueError(f"Another room named '{name}' already exists.")
            conn.execute(
                "UPDATE rooms SET name = ?, room_type = ?, department = ?, capacity = ? WHERE id = ?",
                (name, room_type, department, capacity, room_id),
            )
            # Keep room_name synced in active setups
            conn.execute("UPDATE subject_assignments SET room_name = ? WHERE room_id = ?", (name, room_id))
            conn.execute("UPDATE timetable_entries SET room_name = ? WHERE room_id = ?", (name, room_id))
            row = conn.execute("SELECT * FROM rooms WHERE id = ?", (room_id,)).fetchone()
            return dict(row)

    def delete_room(self, room_id: int, force: bool = False) -> Dict[str, Any]:
        with self.get_connection() as conn:
            existing = conn.execute("SELECT * FROM rooms WHERE id = ?", (room_id,)).fetchone()
            if not existing:
                raise ValueError("Room not found.")
            in_final = self._check_room_in_finalized(conn, room_id)
            if in_final:
                raise ValueError(
                    f"Cannot delete '{existing['name']}': it is referenced in finalized timetable(s) ({', '.join(in_final)})."
                )
            refs = conn.execute(
                "SELECT COUNT(*) as c FROM subject_assignments WHERE room_id = ?", (room_id,)
            ).fetchone()["c"]
            if refs > 0 and not force:
                return {
                    "requires_confirmation": True,
                    "usage_count": refs,
                    "message": f"'{existing['name']}' is used in {refs} timetable assignment(s). Confirm deletion to clear room references in draft setups.",
                }
            conn.execute("UPDATE subject_assignments SET room_id = NULL, room_name = '' WHERE room_id = ?", (room_id,))
            conn.execute("UPDATE timetable_entries SET room_id = NULL, room_name = '' WHERE room_id = ?", (room_id,))
            conn.execute("DELETE FROM rooms WHERE id = ?", (room_id,))
            return {"deleted": True, "id": room_id}

    def _check_room_in_finalized(self, conn: sqlite3.Connection, room_id: int) -> List[str]:
        rows = conn.execute("SELECT id, department, entries_json FROM finalized_timetables").fetchall()
        found = []
        for r in rows:
            entries = json.loads(r["entries_json"])
            if any(e.get("room_id") == room_id for e in entries):
                found.append(f"{r['department']} ({r['id'][:8]})")
        return found

    # ---------------- FACULTY ----------------
    def _row_to_faculty(self, row: sqlite3.Row) -> Dict[str, Any]:
        d = dict(row)
        return {
            "faculty_id": d["faculty_id"],
            "name": d["name"],
            "department": d["department"],
            "subjects_can_teach": json.loads(d["subjects_can_teach_json"] or "[]"),
            "available_days": json.loads(d["available_days_json"] or "[]"),
            "available_periods": json.loads(d["available_periods_json"] or "[]"),
            "unavailable_slots": json.loads(d["unavailable_slots_json"] or "[]"),
            "preferences": d["preferences"] or "",
            "created_at": d["created_at"],
            "updated_at": d["updated_at"],
        }

    def list_faculty(self, search: str = "") -> List[Dict[str, Any]]:
        with self.get_connection() as conn:
            if search.strip():
                q = f"%{search.strip()}%"
                rows = conn.execute(
                    "SELECT * FROM faculty WHERE faculty_id LIKE ? OR name LIKE ? OR department LIKE ? ORDER BY name ASC",
                    (q, q, q),
                ).fetchall()
            else:
                rows = conn.execute("SELECT * FROM faculty ORDER BY name ASC").fetchall()
            return [self._row_to_faculty(r) for r in rows]

    def get_faculty(self, faculty_id: str) -> Optional[Dict[str, Any]]:
        with self.get_connection() as conn:
            row = conn.execute("SELECT * FROM faculty WHERE faculty_id = ?", (faculty_id,)).fetchone()
            return self._row_to_faculty(row) if row else None

    def create_faculty(self, data: Dict[str, Any]) -> Dict[str, Any]:
        name = (data.get("name") or "").strip()
        department = (data.get("department") or "").strip()
        faculty_id = (data.get("faculty_id") or "").strip()
        confirm_duplicate = bool(data.get("confirm_duplicate", False))

        if not name:
            raise ValueError("Faculty name is required.")
        if not department:
            raise ValueError("Faculty department is required.")
        if not faculty_id:
            # Generate unique ID if omitted, after checking possible duplicate name
            faculty_id = f"FAC-{uuid.uuid4().hex[:6].upper()}"

        with self.get_connection() as conn:
            dup_id = conn.execute(
                "SELECT faculty_id FROM faculty WHERE LOWER(faculty_id) = LOWER(?)", (faculty_id,)
            ).fetchone()
            if dup_id:
                raise ValueError(f"Duplicate Faculty ID '{faculty_id}'. Faculty IDs must be unique.")

            if not confirm_duplicate:
                same_name = conn.execute(
                    "SELECT faculty_id, name, department FROM faculty WHERE LOWER(name) = LOWER(?) AND LOWER(department) = LOWER(?)",
                    (name, department),
                ).fetchall()
                if same_name:
                    existing_ids = ", ".join(r["faculty_id"] for r in same_name)
                    return {
                        "duplicate_warning": True,
                        "message": f"A faculty member named '{name}' already exists in '{department}' (ID: {existing_ids}). Confirm if this is a different person.",
                        "existing": [dict(r) for r in same_name],
                    }

            available_days = data.get("available_days")
            if available_days is None:
                available_days = list(DEFAULT_WORKING_DAYS)
            available_periods = data.get("available_periods")
            if available_periods is None:
                available_periods = [0, 1, 2, 3, 4, 5]
            unavailable_slots = data.get("unavailable_slots") or []
            subjects_can_teach = data.get("subjects_can_teach") or []
            preferences = (data.get("preferences") or "").strip()
            now = _now_iso()

            conn.execute(
                """
                INSERT INTO faculty (
                    faculty_id, name, department, subjects_can_teach_json,
                    available_days_json, available_periods_json, unavailable_slots_json,
                    preferences, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    faculty_id,
                    name,
                    department,
                    json.dumps(subjects_can_teach),
                    json.dumps(available_days),
                    json.dumps([int(p) for p in available_periods]),
                    json.dumps(unavailable_slots),
                    preferences,
                    now,
                    now,
                ),
            )
            self._upsert_department_conn(conn, department)
            row = conn.execute("SELECT * FROM faculty WHERE faculty_id = ?", (faculty_id,)).fetchone()
            return {"faculty": self._row_to_faculty(row)}

    def update_faculty(self, faculty_id: str, data: Dict[str, Any]) -> Dict[str, Any]:
        with self.get_connection() as conn:
            existing = conn.execute("SELECT * FROM faculty WHERE faculty_id = ?", (faculty_id,)).fetchone()
            if not existing:
                raise ValueError(f"Faculty '{faculty_id}' not found.")
            cur = self._row_to_faculty(existing)
            name = (data.get("name") if data.get("name") is not None else cur["name"]).strip()
            department = (data.get("department") if data.get("department") is not None else cur["department"]).strip()
            if not name or not department:
                raise ValueError("Faculty name and department are required.")

            subjects_can_teach = (
                data["subjects_can_teach"] if "subjects_can_teach" in data else cur["subjects_can_teach"]
            )
            available_days = data["available_days"] if "available_days" in data else cur["available_days"]
            available_periods = (
                [int(p) for p in data["available_periods"]]
                if "available_periods" in data
                else cur["available_periods"]
            )
            unavailable_slots = (
                data["unavailable_slots"] if "unavailable_slots" in data else cur["unavailable_slots"]
            )
            preferences = (
                data["preferences"] if "preferences" in data else cur["preferences"]
            ).strip()

            conn.execute(
                """
                UPDATE faculty SET
                    name = ?, department = ?, subjects_can_teach_json = ?,
                    available_days_json = ?, available_periods_json = ?,
                    unavailable_slots_json = ?, preferences = ?, updated_at = ?
                WHERE faculty_id = ?
                """,
                (
                    name,
                    department,
                    json.dumps(subjects_can_teach),
                    json.dumps(available_days),
                    json.dumps(available_periods),
                    json.dumps(unavailable_slots),
                    preferences,
                    _now_iso(),
                    faculty_id,
                ),
            )
            # Keep faculty_name synced in active setups/entries
            conn.execute(
                "UPDATE subject_assignments SET faculty_name = ? WHERE faculty_id = ?",
                (name, faculty_id),
            )
            conn.execute(
                "UPDATE timetable_entries SET faculty_name = ? WHERE faculty_id = ?",
                (name, faculty_id),
            )
            self._upsert_department_conn(conn, department)
            row = conn.execute("SELECT * FROM faculty WHERE faculty_id = ?", (faculty_id,)).fetchone()
            return self._row_to_faculty(row)

    def delete_faculty(self, faculty_id: str, force: bool = False) -> Dict[str, Any]:
        with self.get_connection() as conn:
            existing = conn.execute("SELECT * FROM faculty WHERE faculty_id = ?", (faculty_id,)).fetchone()
            if not existing:
                raise ValueError(f"Faculty '{faculty_id}' not found.")

            # Prevent accidental deletion if used in finalized timetables
            final_rows = conn.execute("SELECT id, department, entries_json FROM finalized_timetables").fetchall()
            used_in_final = []
            for r in final_rows:
                entries = json.loads(r["entries_json"])
                if any(e.get("faculty_id") == faculty_id for e in entries):
                    used_in_final.append(f"{r['department']} ({r['id'][:8]})")
            if used_in_final:
                raise ValueError(
                    f"Cannot delete faculty '{existing['name']}' ({faculty_id}): assigned in confirmed final timetable(s): {', '.join(used_in_final)}."
                )

            draft_refs = conn.execute(
                "SELECT COUNT(*) as c FROM subject_assignments WHERE faculty_id = ?", (faculty_id,)
            ).fetchone()["c"]
            entry_refs = conn.execute(
                "SELECT COUNT(*) as c FROM timetable_entries WHERE faculty_id = ?", (faculty_id,)
            ).fetchone()["c"]

            if (draft_refs > 0 or entry_refs > 0) and not force:
                return {
                    "requires_confirmation": True,
                    "usage_count": draft_refs,
                    "message": (
                        f"Faculty '{existing['name']}' ({faculty_id}) is currently assigned in {draft_refs} active setup assignment(s). "
                        "Deleting this faculty will also remove those active assignments and mark affected sample timetables outdated."
                    ),
                }

            affected_setups = [
                r["setup_id"]
                for r in conn.execute(
                    "SELECT DISTINCT setup_id FROM subject_assignments WHERE faculty_id = ?", (faculty_id,)
                ).fetchall()
            ]
            conn.execute("DELETE FROM timetable_entries WHERE faculty_id = ?", (faculty_id,))
            conn.execute("DELETE FROM manual_edits WHERE faculty_id = ?", (faculty_id,))
            conn.execute("DELETE FROM subject_assignments WHERE faculty_id = ?", (faculty_id,))
            for sid in affected_setups:
                conn.execute(
                    "UPDATE timetable_setups SET sample_outdated = 1, status = 'outdated', updated_at = ? WHERE id = ?",
                    (_now_iso(), sid),
                )
            conn.execute("DELETE FROM faculty WHERE faculty_id = ?", (faculty_id,))
            return {"deleted": True, "faculty_id": faculty_id}

    # ---------------- SUBJECTS ----------------
    def list_subjects(self, search: str = "", department: str = "") -> List[Dict[str, Any]]:
        with self.get_connection() as conn:
            clauses = []
            params: List[Any] = []
            if search.strip():
                q = f"%{search.strip()}%"
                clauses.append("(code LIKE ? OR name LIKE ? OR department LIKE ?)")
                params.extend([q, q, q])
            if department.strip():
                clauses.append("LOWER(department) = LOWER(?)")
                params.append(department.strip())
            where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
            rows = conn.execute(
                f"SELECT * FROM subjects {where} ORDER BY semester ASC, code ASC", params
            ).fetchall()
            return [dict(r) for r in rows]

    def get_subject(self, subject_id: int) -> Optional[Dict[str, Any]]:
        with self.get_connection() as conn:
            row = conn.execute("SELECT * FROM subjects WHERE id = ?", (subject_id,)).fetchone()
            return dict(row) if row else None

    def create_subject(self, data: Dict[str, Any]) -> Dict[str, Any]:
        code = (data.get("code") or "").strip().upper()
        name = (data.get("name") or "").strip()
        department = (data.get("department") or "").strip()
        semester = int(data.get("semester") or 1)
        subject_type = data.get("subject_type") or "Theory"
        if subject_type not in ("Theory", "Lab", "Practical", "Project"):
            raise ValueError("Subject type must be Theory, Lab, Practical, or Project.")
        weekly_hours = int(data.get("default_weekly_hours") or data.get("weekly_hours") or (2 if subject_type == "Lab" else 3))
        lab_duration = int(data.get("default_lab_duration") or data.get("lab_duration") or (2 if subject_type in ("Lab", "Practical") else 1))
        default_room_type = data.get("default_room_type") or ("Laboratory" if subject_type in ("Lab", "Practical") else "Classroom")
        preferences = (data.get("preferences") or "").strip()

        if not name or not department:
            raise ValueError("Subject name and department are required.")
        if weekly_hours < 1 or weekly_hours > 20:
            raise ValueError("Weekly hours must be between 1 and 20.")

        with self.get_connection() as conn:
            if code:
                dup = conn.execute(
                    "SELECT id FROM subjects WHERE LOWER(code) = LOWER(?) AND LOWER(department) = LOWER(?)",
                    (code, department),
                ).fetchone()
                if dup:
                    raise ValueError(f"Subject code '{code}' already exists in department '{department}'.")
            now = _now_iso()
            cur = conn.execute(
                """
                INSERT INTO subjects (
                    code, name, department, semester, subject_type,
                    default_weekly_hours, default_lab_duration, default_room_type,
                    preferences, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    code,
                    name,
                    department,
                    semester,
                    subject_type,
                    weekly_hours,
                    lab_duration,
                    default_room_type,
                    preferences,
                    now,
                    now,
                ),
            )
            self._upsert_department_conn(conn, department)
            row = conn.execute("SELECT * FROM subjects WHERE id = ?", (cur.lastrowid,)).fetchone()
            return dict(row)

    def update_subject(self, subject_id: int, data: Dict[str, Any]) -> Dict[str, Any]:
        with self.get_connection() as conn:
            existing = conn.execute("SELECT * FROM subjects WHERE id = ?", (subject_id,)).fetchone()
            if not existing:
                raise ValueError("Subject not found.")
            code = (data.get("code") if data.get("code") is not None else existing["code"]).strip().upper()
            name = (data.get("name") if data.get("name") is not None else existing["name"]).strip()
            department = (data.get("department") if data.get("department") is not None else existing["department"]).strip()
            semester = int(data.get("semester") if data.get("semester") is not None else existing["semester"])
            subject_type = data.get("subject_type") or existing["subject_type"]
            weekly_hours = int(
                data.get("default_weekly_hours")
                or data.get("weekly_hours")
                or existing["default_weekly_hours"]
            )
            lab_duration = int(
                data.get("default_lab_duration")
                or data.get("lab_duration")
                or existing["default_lab_duration"]
            )
            default_room_type = data.get("default_room_type") or existing["default_room_type"]
            preferences = (data.get("preferences") if data.get("preferences") is not None else existing["preferences"]).strip()

            if not name or not department:
                raise ValueError("Subject name and department are required.")

            if code:
                dup = conn.execute(
                    "SELECT id FROM subjects WHERE LOWER(code) = LOWER(?) AND LOWER(department) = LOWER(?) AND id != ?",
                    (code, department, subject_id),
                ).fetchone()
                if dup:
                    raise ValueError(f"Another subject with code '{code}' already exists in '{department}'.")

            conn.execute(
                """
                UPDATE subjects SET
                    code = ?, name = ?, department = ?, semester = ?, subject_type = ?,
                    default_weekly_hours = ?, default_lab_duration = ?, default_room_type = ?,
                    preferences = ?, updated_at = ?
                WHERE id = ?
                """,
                (
                    code,
                    name,
                    department,
                    semester,
                    subject_type,
                    weekly_hours,
                    lab_duration,
                    default_room_type,
                    preferences,
                    _now_iso(),
                    subject_id,
                ),
            )
            # Sync display names/codes in active setup assignments and entries
            conn.execute(
                "UPDATE subject_assignments SET subject_code = ?, subject_name = ?, subject_type = ? WHERE subject_id = ?",
                (code, name, subject_type, subject_id),
            )
            conn.execute(
                "UPDATE timetable_entries SET subject_code = ?, subject_name = ?, subject_type = ? WHERE subject_id = ?",
                (code, name, subject_type, subject_id),
            )
            self._upsert_department_conn(conn, department)
            row = conn.execute("SELECT * FROM subjects WHERE id = ?", (subject_id,)).fetchone()
            return dict(row)

    def delete_subject(self, subject_id: int, force: bool = False) -> Dict[str, Any]:
        with self.get_connection() as conn:
            existing = conn.execute("SELECT * FROM subjects WHERE id = ?", (subject_id,)).fetchone()
            if not existing:
                raise ValueError("Subject not found.")

            final_rows = conn.execute("SELECT id, department, entries_json FROM finalized_timetables").fetchall()
            used_in_final = []
            for r in final_rows:
                entries = json.loads(r["entries_json"])
                if any(e.get("subject_id") == subject_id for e in entries):
                    used_in_final.append(f"{r['department']} ({r['id'][:8]})")
            if used_in_final:
                subj_disp = f"{existing['code']} - {existing['name']}" if existing["code"] else existing["name"]
                raise ValueError(
                    f"Cannot delete subject '{subj_disp}': used in confirmed final timetable(s): {', '.join(used_in_final)}."
                )

            draft_refs = conn.execute(
                "SELECT COUNT(*) as c FROM subject_assignments WHERE subject_id = ?", (subject_id,)
            ).fetchone()["c"]
            if draft_refs > 0 and not force:
                return {
                    "requires_confirmation": True,
                    "usage_count": draft_refs,
                    "message": (
                        f"Subject '{existing['code']} - {existing['name']}' is used in {draft_refs} active timetable assignment(s). "
                        "Confirm deletion to remove it from active setups."
                    ),
                }

            affected_setups = [
                r["setup_id"]
                for r in conn.execute(
                    "SELECT DISTINCT setup_id FROM subject_assignments WHERE subject_id = ?", (subject_id,)
                ).fetchall()
            ]
            conn.execute("DELETE FROM timetable_entries WHERE subject_id = ?", (subject_id,))
            conn.execute("DELETE FROM manual_edits WHERE subject_id = ?", (subject_id,))
            conn.execute("DELETE FROM subject_assignments WHERE subject_id = ?", (subject_id,))
            for sid in affected_setups:
                conn.execute(
                    "UPDATE timetable_setups SET sample_outdated = 1, status = 'outdated', updated_at = ? WHERE id = ?",
                    (_now_iso(), sid),
                )
            conn.execute("DELETE FROM subjects WHERE id = ?", (subject_id,))
            return {"deleted": True, "id": subject_id}

    # ---------------- TIMETABLE SETUPS & WORKFLOW PROGRESS ----------------
    def _row_to_setup(self, conn: sqlite3.Connection, row: sqlite3.Row) -> Dict[str, Any]:
        d = dict(row)
        setup_id = d["id"]
        assignments = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM subject_assignments WHERE setup_id = ? ORDER BY semester ASC, section ASC, id ASC",
                (setup_id,),
            ).fetchall()
        ]
        entries = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM timetable_entries WHERE setup_id = ? ORDER BY semester ASC, section ASC, day ASC, period_index ASC",
                (setup_id,),
            ).fetchall()
        ]
        for e in entries:
            e["is_lab"] = bool(e["is_lab"])
            e["is_manual_edit"] = bool(e["is_manual_edit"])
        manual_edits = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM manual_edits WHERE setup_id = ? ORDER BY id ASC", (setup_id,)
            ).fetchall()
        ]
        return {
            "id": setup_id,
            "college_name": d["college_name"],
            "department": d["department"],
            "semester_group": d["semester_group"],
            "semesters": json.loads(d["semesters_json"] or "[]"),
            "sections": json.loads(d["sections_json"] or "{}"),
            "working_days": json.loads(d["working_days_json"] or json.dumps(DEFAULT_WORKING_DAYS)),
            "saturday_enabled": bool(d["saturday_enabled"]),
            "saturday_periods": json.loads(d["saturday_periods_json"] or "[0,1,2,3]"),
            "prefer_relaxation": bool(d["prefer_relaxation"]),
            "current_step": d["current_step"],
            "status": d["status"],
            "sample_outdated": bool(d["sample_outdated"]),
            "has_manual_edits": bool(d["has_manual_edits"]),
            "assignments": assignments,
            "entries": entries,
            "manual_edits": manual_edits,
            "created_at": d["created_at"],
            "updated_at": d["updated_at"],
        }

    def get_latest_setup(self) -> Optional[Dict[str, Any]]:
        with self.get_connection() as conn:
            row = conn.execute(
                "SELECT * FROM timetable_setups ORDER BY updated_at DESC LIMIT 1"
            ).fetchone()
            return self._row_to_setup(conn, row) if row else None

    def get_setup(self, setup_id: str) -> Optional[Dict[str, Any]]:
        with self.get_connection() as conn:
            row = conn.execute("SELECT * FROM timetable_setups WHERE id = ?", (setup_id,)).fetchone()
            return self._row_to_setup(conn, row) if row else None

    def list_setups(self) -> List[Dict[str, Any]]:
        with self.get_connection() as conn:
            rows = conn.execute("SELECT * FROM timetable_setups ORDER BY updated_at DESC").fetchall()
            return [self._row_to_setup(conn, r) for r in rows]

    def save_setup_progress(self, data: Dict[str, Any]) -> Dict[str, Any]:
        setup_id = data.get("id") or uuid.uuid4().hex
        now = _now_iso()
        with self.get_connection() as conn:
            existing = conn.execute("SELECT * FROM timetable_setups WHERE id = ?", (setup_id,)).fetchone()

            college_name = (data.get("college_name") if "college_name" in data else (existing["college_name"] if existing else "")).strip()
            department = (data.get("department") if "department" in data else (existing["department"] if existing else "")).strip()
            semester_group = data.get("semester_group") if "semester_group" in data else (existing["semester_group"] if existing else "odd")
            semesters = data.get("semesters") if "semesters" in data else (json.loads(existing["semesters_json"]) if existing else [])
            sections = data.get("sections") if "sections" in data else (json.loads(existing["sections_json"]) if existing else {})
            working_days = data.get("working_days") if "working_days" in data else (json.loads(existing["working_days_json"]) if existing else list(DEFAULT_WORKING_DAYS))
            saturday_enabled = bool(data.get("saturday_enabled")) if "saturday_enabled" in data else (bool(existing["saturday_enabled"]) if existing else False)
            saturday_periods = data.get("saturday_periods") if "saturday_periods" in data else (json.loads(existing["saturday_periods_json"]) if existing else [0, 1, 2, 3])
            prefer_relaxation = bool(data.get("prefer_relaxation")) if "prefer_relaxation" in data else (bool(existing["prefer_relaxation"]) if existing else True)
            current_step = int(data.get("current_step") if "current_step" in data else (existing["current_step"] if existing else 1))

            if department:
                self._upsert_department_conn(conn, department)

            # Check whether structural inputs changed when a sample already exists
            mark_outdated = bool(data.get("mark_outdated", False))
            status = data.get("status") or (existing["status"] if existing else "draft")
            sample_outdated = bool(existing["sample_outdated"]) if existing else False
            has_manual_edits = bool(existing["has_manual_edits"]) if existing else False

            if existing and not mark_outdated:
                # Detect if inputs affecting timetable changed while entries exist
                entry_count = conn.execute(
                    "SELECT COUNT(*) as c FROM timetable_entries WHERE setup_id = ?", (setup_id,)
                ).fetchone()["c"]
                if entry_count > 0:
                    assignments_changed = False
                    if "assignments" in data and data["assignments"] is not None:
                        existing_rows = conn.execute(
                            "SELECT semester, section, subject_id, weekly_hours, faculty_id, room_id, lab_duration FROM subject_assignments WHERE setup_id = ? ORDER BY semester ASC, section ASC, subject_id ASC",
                            (setup_id,),
                        ).fetchall()
                        existing_norm = [
                            (
                                int(r["semester"]),
                                str(r["section"]).strip(),
                                int(r["subject_id"]),
                                int(r["weekly_hours"]),
                                str(r["faculty_id"]),
                                int(r["room_id"]) if r["room_id"] is not None else None,
                                int(r["lab_duration"]),
                            )
                            for r in existing_rows
                        ]
                        incoming_norm = sorted(
                            [
                                (
                                    int(a["semester"]),
                                    str(a["section"]).strip(),
                                    int(a["subject_id"]),
                                    int(a["weekly_hours"]),
                                    str(a["faculty_id"]),
                                    int(a["room_id"]) if a.get("room_id") else None,
                                    int(a.get("lab_duration") or (2 if a.get("subject_type") in ("Lab", "Practical") else 1)),
                                )
                                for a in data["assignments"]
                            ],
                            key=lambda x: (x[0], x[1], x[2]),
                        )
                        assignments_changed = existing_norm != incoming_norm

                    inputs_changed = (
                        department != existing["department"]
                        or sorted(semesters) != sorted(json.loads(existing["semesters_json"]))
                        or sections != json.loads(existing["sections_json"])
                        or working_days != json.loads(existing["working_days_json"])
                        or saturday_enabled != bool(existing["saturday_enabled"])
                        or sorted(saturday_periods) != sorted(json.loads(existing["saturday_periods_json"]))
                        or assignments_changed
                    )
                    if inputs_changed:
                        mark_outdated = True

            if mark_outdated:
                sample_outdated = True
                if status in ("sample_generated", "finalized"):
                    status = "outdated"

            if existing:
                conn.execute(
                    """
                    UPDATE timetable_setups SET
                        college_name = ?, department = ?, semester_group = ?,
                        semesters_json = ?, sections_json = ?, working_days_json = ?,
                        saturday_enabled = ?, saturday_periods_json = ?, prefer_relaxation = ?,
                        current_step = ?, status = ?, sample_outdated = ?, updated_at = ?
                    WHERE id = ?
                    """,
                    (
                        college_name,
                        department,
                        semester_group,
                        json.dumps([int(s) for s in semesters]),
                        json.dumps(sections),
                        json.dumps(working_days),
                        1 if saturday_enabled else 0,
                        json.dumps([int(p) for p in saturday_periods]),
                        1 if prefer_relaxation else 0,
                        current_step,
                        status,
                        1 if sample_outdated else 0,
                        now,
                        setup_id,
                    ),
                )
            else:
                conn.execute(
                    """
                    INSERT INTO timetable_setups (
                        id, college_name, department, semester_group,
                        semesters_json, sections_json, working_days_json,
                        saturday_enabled, saturday_periods_json, prefer_relaxation,
                        current_step, status, sample_outdated, has_manual_edits,
                        created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        setup_id,
                        college_name,
                        department,
                        semester_group,
                        json.dumps([int(s) for s in semesters]),
                        json.dumps(sections),
                        json.dumps(working_days),
                        1 if saturday_enabled else 0,
                        json.dumps([int(p) for p in saturday_periods]),
                        1 if prefer_relaxation else 0,
                        current_step,
                        status,
                        0,
                        0,
                        now,
                        now,
                    ),
                )

            # Sync normalized setup_semesters & setup_sections
            conn.execute("DELETE FROM setup_semesters WHERE setup_id = ?", (setup_id,))
            conn.execute("DELETE FROM setup_sections WHERE setup_id = ?", (setup_id,))
            for sem in semesters:
                sem_int = int(sem)
                conn.execute(
                    "INSERT OR IGNORE INTO setup_semesters (setup_id, semester) VALUES (?, ?)",
                    (setup_id, sem_int),
                )
                sec_list = sections.get(str(sem_int), sections.get(sem_int, []))
                for sec in sec_list:
                    conn.execute(
                        "INSERT OR IGNORE INTO setup_sections (setup_id, semester, section_name) VALUES (?, ?, ?)",
                        (setup_id, sem_int, str(sec).strip()),
                    )

            # Sync subject assignments if provided
            if "assignments" in data and data["assignments"] is not None:
                conn.execute("DELETE FROM subject_assignments WHERE setup_id = ?", (setup_id,))
                for a in data["assignments"]:
                    subj = conn.execute("SELECT * FROM subjects WHERE id = ?", (int(a["subject_id"]),)).fetchone()
                    fac = conn.execute("SELECT * FROM faculty WHERE faculty_id = ?", (str(a["faculty_id"]),)).fetchone()
                    room = (
                        conn.execute("SELECT * FROM rooms WHERE id = ?", (int(a["room_id"]),)).fetchone()
                        if a.get("room_id")
                        else None
                    )
                    subj_code = subj["code"] if subj else (a.get("subject_code") or "")
                    subj_name = subj["name"] if subj else (a.get("subject_name") or "")
                    subj_type = a.get("subject_type") or (subj["subject_type"] if subj else "Theory")
                    fac_name = fac["name"] if fac else (a.get("faculty_name") or "")
                    room_name = room["name"] if room else (a.get("room_name") or "")
                    lab_dur = int(a.get("lab_duration") or (2 if subj_type in ("Lab", "Practical") else 1))
                    conn.execute(
                        """
                        INSERT INTO subject_assignments (
                            setup_id, semester, section, subject_id, subject_code, subject_name,
                            subject_type, weekly_hours, faculty_id, faculty_name, room_id, room_name,
                            lab_duration, preferences
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            setup_id,
                            int(a["semester"]),
                            str(a["section"]).strip(),
                            int(a["subject_id"]),
                            subj_code,
                            subj_name,
                            subj_type,
                            int(a["weekly_hours"]),
                            str(a["faculty_id"]),
                            fac_name,
                            int(a["room_id"]) if a.get("room_id") else None,
                            room_name,
                            lab_dur,
                            (a.get("preferences") or "").strip(),
                        ),
                    )
                    if subj and fac:
                        conn.execute(
                            "INSERT OR IGNORE INTO faculty_subjects (faculty_id, subject_id) VALUES (?, ?)",
                            (fac["faculty_id"], subj["id"]),
                        )

            row = conn.execute("SELECT * FROM timetable_setups WHERE id = ?", (setup_id,)).fetchone()
            return self._row_to_setup(conn, row)

    def save_generated_entries(
        self,
        setup_id: str,
        entries: List[Dict[str, Any]],
        has_manual_edits: bool = False,
        clear_manual_edits: bool = True,
    ) -> Dict[str, Any]:
        with self.get_connection() as conn:
            conn.execute("DELETE FROM timetable_entries WHERE setup_id = ?", (setup_id,))
            if clear_manual_edits:
                conn.execute("DELETE FROM manual_edits WHERE setup_id = ?", (setup_id,))
            for e in entries:
                conn.execute(
                    """
                    INSERT INTO timetable_entries (
                        setup_id, semester, section, day, period_index,
                        subject_id, subject_code, subject_name, subject_type,
                        faculty_id, faculty_name, room_id, room_name,
                        is_lab, lab_session_id, duration, is_manual_edit
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        setup_id,
                        int(e["semester"]),
                        str(e["section"]),
                        str(e["day"]),
                        int(e["period_index"]),
                        int(e["subject_id"]),
                        str(e["subject_code"]),
                        str(e["subject_name"]),
                        str(e["subject_type"]),
                        str(e["faculty_id"]),
                        str(e["faculty_name"]),
                        int(e["room_id"]) if e.get("room_id") else None,
                        str(e.get("room_name") or ""),
                        1 if e.get("is_lab") else 0,
                        str(e.get("lab_session_id") or ""),
                        int(e.get("duration") or 1),
                        1 if e.get("is_manual_edit") else 0,
                    ),
                )
            conn.execute(
                """
                UPDATE timetable_setups
                SET status = 'sample_generated', sample_outdated = 0, has_manual_edits = ?, updated_at = ?
                WHERE id = ?
                """,
                (1 if has_manual_edits else 0, _now_iso(), setup_id),
            )
            row = conn.execute("SELECT * FROM timetable_setups WHERE id = ?", (setup_id,)).fetchone()
            return self._row_to_setup(conn, row)

    def record_manual_edit_entries(self, setup_id: str, entries: List[Dict[str, Any]]) -> Dict[str, Any]:
        now = _now_iso()
        with self.get_connection() as conn:
            conn.execute("DELETE FROM timetable_entries WHERE setup_id = ?", (setup_id,))
            conn.execute("DELETE FROM manual_edits WHERE setup_id = ?", (setup_id,))
            for e in entries:
                is_manual = bool(e.get("is_manual_edit"))
                conn.execute(
                    """
                    INSERT INTO timetable_entries (
                        setup_id, semester, section, day, period_index,
                        subject_id, subject_code, subject_name, subject_type,
                        faculty_id, faculty_name, room_id, room_name,
                        is_lab, lab_session_id, duration, is_manual_edit
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        setup_id,
                        int(e["semester"]),
                        str(e["section"]),
                        str(e["day"]),
                        int(e["period_index"]),
                        int(e["subject_id"]),
                        str(e["subject_code"]),
                        str(e["subject_name"]),
                        str(e["subject_type"]),
                        str(e["faculty_id"]),
                        str(e["faculty_name"]),
                        int(e["room_id"]) if e.get("room_id") else None,
                        str(e.get("room_name") or ""),
                        1 if e.get("is_lab") else 0,
                        str(e.get("lab_session_id") or ""),
                        int(e.get("duration") or 1),
                        1 if is_manual else 0,
                    ),
                )
                if is_manual:
                    conn.execute(
                        """
                        INSERT INTO manual_edits (
                            setup_id, semester, section, day, period_index,
                            subject_id, faculty_id, room_id, lab_session_id, edited_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            setup_id,
                            int(e["semester"]),
                            str(e["section"]),
                            str(e["day"]),
                            int(e["period_index"]),
                            int(e["subject_id"]),
                            str(e["faculty_id"]),
                            int(e["room_id"]) if e.get("room_id") else None,
                            str(e.get("lab_session_id") or ""),
                            now,
                        ),
                    )
            has_edits = any(bool(e.get("is_manual_edit")) for e in entries)
            conn.execute(
                "UPDATE timetable_setups SET has_manual_edits = ?, updated_at = ? WHERE id = ?",
                (1 if has_edits else 0, now, setup_id),
            )
            row = conn.execute("SELECT * FROM timetable_setups WHERE id = ?", (setup_id,)).fetchone()
            return self._row_to_setup(conn, row)

    def confirm_final_timetable(
        self,
        setup_id: str,
        setup_snapshot: Dict[str, Any],
        entries: List[Dict[str, Any]],
        validation: Dict[str, Any],
        workload: List[Dict[str, Any]],
    ) -> Dict[str, Any]:
        final_id = uuid.uuid4().hex
        now = _now_iso()
        with self.get_connection() as conn:
            conn.execute(
                """
                INSERT INTO finalized_timetables (
                    id, setup_id, college_name, department,
                    setup_snapshot_json, entries_json, validation_json, workload_json, confirmed_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    final_id,
                    setup_id,
                    setup_snapshot.get("college_name") or "",
                    setup_snapshot.get("department") or "",
                    json.dumps(setup_snapshot),
                    json.dumps(entries),
                    json.dumps(validation),
                    json.dumps(workload),
                    now,
                ),
            )
            conn.execute(
                "UPDATE timetable_setups SET status = 'finalized', sample_outdated = 0, updated_at = ? WHERE id = ?",
                (now, setup_id),
            )
            row = conn.execute("SELECT * FROM finalized_timetables WHERE id = ?", (final_id,)).fetchone()
            return self._row_to_finalized(row)

    def _row_to_finalized(self, row: sqlite3.Row) -> Dict[str, Any]:
        d = dict(row)
        return {
            "id": d["id"],
            "setup_id": d["setup_id"],
            "college_name": d["college_name"],
            "department": d["department"],
            "setup_snapshot": json.loads(d["setup_snapshot_json"]),
            "entries": json.loads(d["entries_json"]),
            "validation": json.loads(d["validation_json"]),
            "workload": json.loads(d["workload_json"]),
            "confirmed_at": d["confirmed_at"],
        }

    def list_finalized_timetables(self) -> List[Dict[str, Any]]:
        with self.get_connection() as conn:
            rows = conn.execute(
                "SELECT * FROM finalized_timetables ORDER BY confirmed_at DESC"
            ).fetchall()
            return [self._row_to_finalized(r) for r in rows]

    def get_finalized_timetable(self, final_id: str) -> Optional[Dict[str, Any]]:
        with self.get_connection() as conn:
            row = conn.execute("SELECT * FROM finalized_timetables WHERE id = ?", (final_id,)).fetchone()
            return self._row_to_finalized(row) if row else None

    def get_schedule_config(self) -> Dict[str, Any]:
        with self.get_connection() as conn:
            row = conn.execute("SELECT * FROM schedule_config WHERE id = 1").fetchone()
            d = dict(row)
            return {
                "college_start": d["college_start"],
                "college_end": d["college_end"],
                "period_duration_minutes": d["period_duration_minutes"],
                "morning_break": d["morning_break"],
                "lunch_break": d["lunch_break"],
                "teaching_periods": json.loads(d["teaching_periods_json"]),
                "all_days": ALL_WEEK_DAYS,
                "default_working_days": DEFAULT_WORKING_DAYS,
            }
