from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs
import json, sqlite3, secrets, hashlib, os, csv, io, webbrowser, threading, re, base64, uuid
from datetime import datetime
from pathlib import Path

BASE = Path(__file__).resolve().parent
DB = BASE / "grade_report.db"
UPLOADS_DIR = BASE / "uploads" / "timetables"
HOST, PORT = "127.0.0.1", 8765
SESSIONS = {}
MAX_UPLOAD_BYTES = 5 * 1024 * 1024
DEFAULT_TIMINGS = [
    {"period": 1, "start": "09:00", "end": "09:50"},
    {"period": 2, "start": "09:55", "end": "10:45"},
    {"period": 3, "start": "10:55", "end": "11:45"},
    {"period": 4, "start": "11:50", "end": "12:40"},
    {"period": 5, "start": "13:30", "end": "14:20"},
    {"period": 6, "start": "14:25", "end": "15:15"},
]

STUDENT_ORDER_SQL = """
ORDER BY CASE WHEN sec.id IS NULL THEN 1 ELSE 0 END,
         sec.class_name, sec.semester, sec.name, LOWER(st.name), st.roll_no
"""


def connect():
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys=ON")
    return con


def hashpw(p):
    salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", p.encode("utf-8"), salt.encode("utf-8"), 120_000).hex()
    return f"pbkdf2_sha256${salt}${dk}"


def verify_pw(p, stored):
    if not stored:
        return False
    if stored.startswith("pbkdf2_sha256$"):
        parts = stored.split("$")
        if len(parts) != 3:
            return False
        _, salt, expected = parts
        dk = hashlib.pbkdf2_hmac("sha256", p.encode("utf-8"), salt.encode("utf-8"), 120_000).hex()
        return secrets.compare_digest(dk, expected)
    legacy = hashlib.sha256(p.encode("utf-8")).hexdigest()
    return secrets.compare_digest(legacy, stored)


def student_username(name, roll):
    return re.sub(r"[^a-z0-9]+", ".", name.lower()).strip(".") or "student"


def student_password(name):
    first = (name.strip().split() or ["student"])[0].lower()
    first = "".join(ch for ch in first if ch.isalnum()) or "student"
    return first + "123"


def can_edit_timetable(c, user, section_id):
    """Single permission check for timetable editing: section's CC teacher only (HOD is blocked)."""
    if not user or user["role"] != "teacher":
        return False
    sec = c.execute("SELECT cc_teacher_id FROM sections WHERE id=?", (section_id,)).fetchone()
    return bool(sec and sec["cc_teacher_id"] == user["id"])


def teacher_assigned_pairs(c, teacher_id):
    return c.execute(
        """SELECT ta.id, ta.subject_id, ta.section_id,
                  s.code AS subject_code, s.name AS subject_name, s.max_marks,
                  sec.class_name, sec.name AS section_name, sec.semester
           FROM teacher_assignments ta
           JOIN subjects s ON s.id = ta.subject_id
           LEFT JOIN sections sec ON sec.id = ta.section_id
           WHERE ta.teacher_id = ?
           ORDER BY s.code, sec.class_name, sec.semester, sec.name""",
        (teacher_id,),
    ).fetchall()


def teacher_can_access_subject_section(c, teacher_id, subject_id, section_id):
    rows = c.execute(
        "SELECT section_id FROM teacher_assignments WHERE teacher_id=? AND subject_id=?",
        (teacher_id, subject_id),
    ).fetchall()
    if not rows:
        return False
    return any(r["section_id"] is None or r["section_id"] == section_id for r in rows)


def teacher_can_access_section(c, teacher_id, section_id):
    rows = c.execute(
        "SELECT section_id FROM teacher_assignments WHERE teacher_id=?",
        (teacher_id,),
    ).fetchall()
    cc = c.execute("SELECT 1 FROM sections WHERE id=? AND cc_teacher_id=?", (section_id, teacher_id)).fetchone()
    if cc:
        return True
    if not rows:
        return False
    return any(r["section_id"] is None or r["section_id"] == section_id for r in rows)


def validate_magic_bytes(ext, data):
    if ext == ".pdf":
        return data.startswith(b"%PDF-")
    if ext == ".png":
        return data.startswith(b"\x89PNG\r\n\x1a\n")
    if ext in (".jpg", ".jpeg"):
        return data.startswith(b"\xff\xd8\xff")
    return False


def init_db():
    UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
    with connect() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS sections(
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          class_name TEXT NOT NULL DEFAULT 'CSAI',
          name TEXT NOT NULL,
          semester INTEGER NOT NULL CHECK(semester BETWEEN 1 AND 8),
          cc_teacher_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
          UNIQUE(class_name, name, semester)
        );
        CREATE TABLE IF NOT EXISTS students(
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          roll_no TEXT NOT NULL UNIQUE, name TEXT NOT NULL,
          class_name TEXT NOT NULL DEFAULT 'CSAI',
          semester INTEGER NOT NULL CHECK(semester BETWEEN 1 AND 8),
          email TEXT DEFAULT '', created_at TEXT NOT NULL,
          section_id INTEGER REFERENCES sections(id) ON DELETE SET NULL
        );
        CREATE TABLE IF NOT EXISTS subjects(
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          code TEXT NOT NULL UNIQUE, name TEXT NOT NULL,
          max_marks REAL NOT NULL DEFAULT 100 CHECK(max_marks > 0)
        );
        CREATE TABLE IF NOT EXISTS users(
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          username TEXT NOT NULL UNIQUE, password_hash TEXT NOT NULL,
          role TEXT NOT NULL CHECK(role IN ('hod','teacher','student')),
          name TEXT DEFAULT '',
          subject TEXT DEFAULT '',
          student_id INTEGER UNIQUE REFERENCES students(id) ON DELETE CASCADE
        );
        CREATE TABLE IF NOT EXISTS teacher_assignments(
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          teacher_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
          subject_id INTEGER NOT NULL REFERENCES subjects(id) ON DELETE CASCADE,
          section_id INTEGER REFERENCES sections(id) ON DELETE CASCADE
        );
        CREATE UNIQUE INDEX IF NOT EXISTS idx_ta_uniq
          ON teacher_assignments(teacher_id, subject_id, COALESCE(section_id, 0));
        CREATE TABLE IF NOT EXISTS teacher_subjects(
          teacher_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
          subject_id INTEGER NOT NULL REFERENCES subjects(id) ON DELETE CASCADE,
          PRIMARY KEY (teacher_id, subject_id)
        );
        CREATE TABLE IF NOT EXISTS marks(
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          student_id INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,
          subject_id INTEGER NOT NULL REFERENCES subjects(id) ON DELETE CASCADE,
          marks_obtained REAL NOT NULL CHECK(marks_obtained >= 0),
          updated_at TEXT NOT NULL,
          UNIQUE(student_id, subject_id)
        );
        CREATE TABLE IF NOT EXISTS attendance(
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          student_id INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,
          attendance_date TEXT NOT NULL, status TEXT NOT NULL CHECK(status IN ('Present','Absent','Late')),
          marked_by INTEGER, updated_at TEXT NOT NULL,
          UNIQUE(student_id,attendance_date)
        );
        CREATE TABLE IF NOT EXISTS assessments(
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          title TEXT NOT NULL, subject_id INTEGER NOT NULL REFERENCES subjects(id) ON DELETE CASCADE,
          max_marks REAL NOT NULL CHECK(max_marks>0), due_date TEXT DEFAULT '',
          created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS assessment_scores(
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          assessment_id INTEGER NOT NULL REFERENCES assessments(id) ON DELETE CASCADE,
          student_id INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,
          marks REAL NOT NULL CHECK(marks>=0), updated_at TEXT NOT NULL,
          UNIQUE(assessment_id,student_id)
        );
        CREATE TABLE IF NOT EXISTS remarks(
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          student_id INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,
          teacher_id INTEGER, term TEXT NOT NULL DEFAULT 'Current',
          strengths TEXT DEFAULT '', improvement TEXT DEFAULT '', comment TEXT DEFAULT '',
          updated_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS timetable_slots(
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          section_id INTEGER NOT NULL REFERENCES sections(id) ON DELETE CASCADE,
          day INTEGER NOT NULL CHECK(day BETWEEN 0 AND 5),
          period INTEGER NOT NULL CHECK(period >= 1),
          subject_id INTEGER REFERENCES subjects(id) ON DELETE SET NULL,
          teacher_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
          room TEXT DEFAULT '',
          start_time TEXT DEFAULT '',
          end_time TEXT DEFAULT '',
          UNIQUE(section_id, day, period)
        );
        CREATE TABLE IF NOT EXISTS timetable_meta(
          section_id INTEGER PRIMARY KEY REFERENCES sections(id) ON DELETE CASCADE,
          published INTEGER NOT NULL DEFAULT 0,
          period_timings TEXT DEFAULT '',
          updated_by TEXT DEFAULT '',
          updated_at TEXT DEFAULT ''
        );
        CREATE TABLE IF NOT EXISTS timetable_files(
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          section_id INTEGER NOT NULL REFERENCES sections(id) ON DELETE CASCADE,
          filename TEXT NOT NULL,
          stored_name TEXT NOT NULL,
          mime_type TEXT NOT NULL,
          size_bytes INTEGER NOT NULL,
          uploaded_by TEXT NOT NULL,
          uploaded_at TEXT NOT NULL
        );
        """)

        # Additive column migrations on existing tables
        st_cols = [r["name"] for r in c.execute("PRAGMA table_info(students)").fetchall()]
        if "section_id" not in st_cols:
            c.execute("ALTER TABLE students ADD COLUMN section_id INTEGER REFERENCES sections(id) ON DELETE SET NULL")

        tbl = c.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='users'").fetchone()
        if tbl and "'hod'" not in (tbl["sql"] or ""):
            c.execute("PRAGMA foreign_keys=OFF")
            cols = [r["name"] for r in c.execute("PRAGMA table_info(users)").fetchall()]
            has_name = "name" in cols
            has_subj = "subject" in cols
            c.execute("""CREATE TABLE users_new(
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              username TEXT NOT NULL UNIQUE, password_hash TEXT NOT NULL,
              role TEXT NOT NULL CHECK(role IN ('hod','teacher','student')),
              name TEXT DEFAULT '',
              subject TEXT DEFAULT '',
              student_id INTEGER UNIQUE REFERENCES students(id) ON DELETE CASCADE
            )""")
            for r in c.execute("SELECT * FROM users").fetchall():
                uname = "hod" if r["username"] == "admin" else r["username"]
                role = "hod" if r["role"] == "admin" else r["role"]
                pw = hashpw("hod123") if r["username"] == "admin" else r["password_hash"]
                nm = r["name"] if has_name else ("Head of Department" if role == "hod" else "")
                sb = r["subject"] if has_subj else ""
                c.execute("INSERT INTO users_new(id,username,password_hash,role,name,subject,student_id) VALUES(?,?,?,?,?,?,?)",
                          (r["id"], uname, pw, role, nm, sb, r["student_id"]))
            c.execute("DROP TABLE users")
            c.execute("ALTER TABLE users_new RENAME TO users")
            c.execute("PRAGMA foreign_keys=ON")
        else:
            u_cols = [r["name"] for r in c.execute("PRAGMA table_info(users)").fetchall()]
            if "name" not in u_cols:
                c.execute("ALTER TABLE users ADD COLUMN name TEXT DEFAULT ''")
            if "subject" not in u_cols:
                c.execute("ALTER TABLE users ADD COLUMN subject TEXT DEFAULT ''")

        c.execute("INSERT OR IGNORE INTO users(username,password_hash,role,name) VALUES(?,?,?,?)",
                  ("hod", hashpw("hod123"), "hod", "Head of Department"))
        c.execute("INSERT OR IGNORE INTO users(username,password_hash,role,name) VALUES(?,?,?,?)",
                  ("teacher", hashpw("teacher123"), "teacher", "Default Teacher"))

        # Migrate legacy users.subject string into teacher_assignments
        for t in c.execute("SELECT id, subject FROM users WHERE role='teacher' AND COALESCE(subject,'') != ''").fetchall():
            subj_str = t["subject"].strip()
            code_part = subj_str.split("·")[0].strip().upper()
            sub = c.execute("SELECT id FROM subjects WHERE UPPER(code)=? OR UPPER(name)=?", (code_part, subj_str.upper())).fetchone()
            if sub:
                c.execute(
                    "INSERT OR IGNORE INTO teacher_assignments(teacher_id, subject_id, section_id) VALUES(?,?,NULL)",
                    (t["id"], sub["id"]),
                )

        # Ensure default teacher has at least one assignment if none exist and subjects exist
        default_t = c.execute("SELECT id FROM users WHERE username='teacher' AND role='teacher'").fetchone()
        if default_t and not c.execute("SELECT 1 FROM teacher_assignments WHERE teacher_id=?", (default_t["id"],)).fetchone():
            first_sub = c.execute("SELECT id FROM subjects ORDER BY id LIMIT 1").fetchone()
            if first_sub:
                c.execute("INSERT OR IGNORE INTO teacher_assignments(teacher_id, subject_id, section_id) VALUES(?,?,NULL)",
                          (default_t["id"], first_sub["id"]))

        # Migrate teacher_assignments into teacher_subjects
        c.execute("INSERT OR IGNORE INTO teacher_subjects(teacher_id, subject_id) SELECT DISTINCT teacher_id, subject_id FROM teacher_assignments")

        demo = c.execute("SELECT id FROM students WHERE roll_no='DEMO-001'").fetchone()
        if demo:
            c.execute("DELETE FROM students WHERE id=?", (demo["id"],))
        c.execute("DELETE FROM users WHERE username='student' AND role='student'")
        c.commit()


def grade(pct):
    if pct >= 90: return "A+"
    if pct >= 80: return "A"
    if pct >= 70: return "B"
    if pct >= 60: return "C"
    if pct >= 50: return "D"
    return "F"


def report_for(c, sid):
    student = c.execute(
        """SELECT st.*, sec.name AS section_name, sec.class_name AS sec_class, sec.semester AS sec_sem
           FROM students st LEFT JOIN sections sec ON sec.id = st.section_id
           WHERE st.id=?""",
        (sid,),
    ).fetchone()
    if not student:
        return None
    rows = c.execute(
        """SELECT s.id AS subject_id, s.code, s.name, s.max_marks, m.marks_obtained
           FROM subjects s LEFT JOIN marks m ON m.subject_id=s.id AND m.student_id=?
           ORDER BY s.name""",
        (sid,),
    ).fetchall()
    total_obt = sum(float(r["marks_obtained"] or 0) for r in rows)
    total_max = sum(float(r["max_marks"]) for r in rows)
    pct = (total_obt / total_max * 100) if total_max else 0
    complete = all(r["marks_obtained"] is not None for r in rows) and len(rows) > 0
    return {
        "student": dict(student),
        "subjects": [dict(r) for r in rows],
        "total_obtained": round(total_obt, 2),
        "total_max": round(total_max, 2),
        "percentage": round(pct, 2) if complete else None,
        "grade": grade(pct) if complete else "Pending",
        "status": "Complete" if complete else "Pending",
    }


def fetch_sorted_students(c, section_id=None):
    where = ""
    params = []
    if section_id == "unassigned":
        where = "WHERE st.section_id IS NULL"
    elif section_id is not None and str(section_id).isdigit():
        where = "WHERE st.section_id = ?"
        params.append(int(section_id))
    sql = f"""
        SELECT st.*, sec.name AS section_name,
               CASE WHEN sec.id IS NULL THEN 'Unassigned'
                    ELSE sec.class_name || ' · Sec ' || sec.name || ' (Sem ' || sec.semester || ')' END AS section_label
        FROM students st
        LEFT JOIN sections sec ON sec.id = st.section_id
        {where}
        {STUDENT_ORDER_SQL}
    """
    return [dict(r) for r in c.execute(sql, params).fetchall()]


def get_timetable_payload(c, user, section_id):
    sec = c.execute(
        """SELECT sec.*, u.name AS cc_name, u.username AS cc_username
           FROM sections sec LEFT JOIN users u ON u.id = sec.cc_teacher_id
           WHERE sec.id = ?""",
        (section_id,),
    ).fetchone()
    if not sec:
        return None
    meta = c.execute("SELECT * FROM timetable_meta WHERE section_id=?", (section_id,)).fetchone()
    published = bool(meta["published"]) if meta else False
    timings = DEFAULT_TIMINGS
    if meta and meta["period_timings"]:
        try:
            parsed = json.loads(meta["period_timings"])
            if isinstance(parsed, list) and parsed:
                timings = parsed
        except Exception:
            pass
    files = [
        dict(f)
        for f in c.execute(
            "SELECT id, section_id, filename, mime_type, size_bytes, uploaded_by, uploaded_at FROM timetable_files WHERE section_id=? ORDER BY id DESC",
            (section_id,),
        ).fetchall()
    ]
    if user["role"] == "student" and not published:
        return {
            "section": dict(sec),
            "published": False,
            "can_edit": False,
            "slots": [],
            "period_timings": timings,
            "updated_by": meta["updated_by"] if meta else "",
            "updated_at": meta["updated_at"] if meta else "",
            "files": [],
            "current_file": None,
        }
    slots = [
        dict(r)
        for r in c.execute(
            """SELECT ts.*, s.code AS subject_code, s.name AS subject_name,
                      u.username AS teacher_username, COALESCE(NULLIF(u.name,''), u.username) AS teacher_name
               FROM timetable_slots ts
               LEFT JOIN subjects s ON s.id = ts.subject_id
               LEFT JOIN users u ON u.id = ts.teacher_id
               WHERE ts.section_id = ?
               ORDER BY ts.day, ts.period""",
            (section_id,),
        ).fetchall()
    ]
    return {
        "section": dict(sec),
        "published": published,
        "can_edit": can_edit_timetable(c, user, section_id),
        "slots": slots,
        "period_timings": timings,
        "updated_by": meta["updated_by"] if meta else "",
        "updated_at": meta["updated_at"] if meta else "",
        "files": files,
        "current_file": files[0] if files else None,
    }


class Handler(BaseHTTPRequestHandler):
    server_version = "GradeReport/3.0"

    def log_message(self, *args):
        pass

    def send_json(self, data, status=200, extra=None):
        b = json.dumps(data).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(b)))
        self.send_header("Cache-Control", "no-store")
        if extra:
            for k, v in extra.items():
                self.send_header(k, v)
        self.end_headers()
        self.wfile.write(b)

    def body(self):
        n = int(self.headers.get("Content-Length", "0"))
        return json.loads(self.rfile.read(n) or b"{}")

    def user(self):
        raw_cookie = self.headers.get("Cookie", "")
        token = ""
        for part in raw_cookie.split(";"):
            part = part.strip()
            if part.startswith("grs_session="):
                token = part[len("grs_session="):]
                break
        return SESSIONS.get(token)

    def require(self, roles=None):
        u = self.user()
        if not u:
            self.send_json({"error": "Please sign in."}, 401)
            return None
        if roles and u["role"] not in roles:
            self.send_json({"error": "You do not have permission for this action."}, 403)
            return None
        return u

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path
        params = parse_qs(parsed.query)
        if path == "/":
            data = (BASE / "static/index.html").read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return
        if path.startswith("/static/"):
            fp = (BASE / path.lstrip("/")).resolve()
            if (BASE / "static").resolve() in fp.parents and fp.exists() and fp.is_file():
                ext_map = {
                    ".css": "text/css; charset=utf-8",
                    ".js": "application/javascript; charset=utf-8",
                    ".woff2": "font/woff2",
                    ".svg": "image/svg+xml",
                }
                typ = ext_map.get(fp.suffix.lower(), "application/octet-stream")
                data = fp.read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", typ)
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
                return
            self.send_json({"error": "Not found"}, 404)
            return
        if path == "/api/me":
            u = self.user()
            self.send_json({"user": u})
            return
        u = self.require()
        if not u:
            return
        with connect() as c:
            if path == "/api/dashboard":
                n = c.execute("SELECT COUNT(*) FROM students").fetchone()[0]
                t = c.execute("SELECT COUNT(*) FROM users WHERE role='teacher'").fetchone()[0]
                s = c.execute("SELECT COUNT(*) FROM subjects").fetchone()[0]
                sec_cnt = c.execute("SELECT COUNT(*) FROM sections").fetchone()[0]
                m = c.execute("SELECT COUNT(*) FROM marks").fetchone()[0]
                possible = n * s
                avg = c.execute("SELECT AVG(marks_obtained) FROM marks").fetchone()[0]
                self.send_json({
                    "students": n, "teachers": t, "subjects": s, "sections": sec_cnt,
                    "marks_entered": m, "marks_expected": possible,
                    "average": round(avg or 0, 2),
                })
            elif path == "/api/sections":
                if u["role"] == "student":
                    st = c.execute("SELECT section_id FROM students WHERE id=?", (u["student_id"],)).fetchone()
                    if not st or not st["section_id"]:
                        self.send_json([])
                        return
                    rows = c.execute(
                        """SELECT sec.*, COALESCE(NULLIF(u.name,''), u.username, '') AS cc_name,
                                  COALESCE(u.username, '') AS cc_username,
                                  (SELECT COUNT(*) FROM students s WHERE s.section_id = sec.id) AS student_count
                           FROM sections sec LEFT JOIN users u ON u.id = sec.cc_teacher_id
                           WHERE sec.id = ?""",
                        (st["section_id"],),
                    ).fetchall()
                else:
                    rows = c.execute(
                        """SELECT sec.*, COALESCE(NULLIF(u.name,''), u.username, '') AS cc_name,
                                  COALESCE(u.username, '') AS cc_username,
                                  (SELECT COUNT(*) FROM students s WHERE s.section_id = sec.id) AS student_count
                           FROM sections sec LEFT JOIN users u ON u.id = sec.cc_teacher_id
                           ORDER BY sec.class_name, sec.semester, sec.name"""
                    ).fetchall()
                self.send_json([dict(r) for r in rows])
            elif path == "/api/students":
                if u["role"] == "student":
                    rows = c.execute(
                        """SELECT st.*, sec.name AS section_name,
                                  CASE WHEN sec.id IS NULL THEN 'Unassigned'
                                       ELSE sec.class_name || ' · Sec ' || sec.name || ' (Sem ' || sec.semester || ')' END AS section_label
                           FROM students st LEFT JOIN sections sec ON sec.id = st.section_id
                           WHERE st.id=?""",
                        (u["student_id"],),
                    ).fetchall()
                    self.send_json([dict(r) for r in rows])
                else:
                    sec_filter = params.get("section_id", [None])[0]
                    self.send_json(fetch_sorted_students(c, sec_filter))
            elif path == "/api/teachers":
                if u["role"] != "hod":
                    self.send_json({"error": "Only HOD can view teacher accounts."}, 403)
                    return
                rows = c.execute("SELECT id,username,name,role,subject FROM users WHERE role='teacher' ORDER BY LOWER(COALESCE(NULLIF(name,''), username)), username").fetchall()
                out = []
                for r in rows:
                    d = dict(r)
                    d["assignments"] = [dict(a) for a in teacher_assigned_pairs(c, r["id"])]
                    d["cc_sections"] = [dict(s) for s in c.execute("SELECT id, class_name, name, semester FROM sections WHERE cc_teacher_id=? ORDER BY class_name, semester, name", (r["id"],)).fetchall()]
                    out.append(d)
                self.send_json(out)
            elif path == "/api/teacher-assignments":
                if u["role"] == "student":
                    self.send_json({"error": "Not allowed for student accounts."}, 403)
                    return
                if u["role"] == "teacher":
                    self.send_json([dict(a) for a in teacher_assigned_pairs(c, u["id"])])
                else:
                    rows = c.execute(
                        """SELECT ta.id, ta.teacher_id, ta.subject_id, ta.section_id,
                                  COALESCE(NULLIF(u.name,''), u.username) AS teacher_name, u.username AS teacher_username,
                                  s.code AS subject_code, s.name AS subject_name,
                                  sec.class_name, sec.name AS section_name, sec.semester
                           FROM teacher_assignments ta
                           JOIN users u ON u.id = ta.teacher_id
                           JOIN subjects s ON s.id = ta.subject_id
                           LEFT JOIN sections sec ON sec.id = ta.section_id
                           ORDER BY LOWER(teacher_name), s.code, sec.class_name, sec.semester, sec.name"""
                    ).fetchall()
                    self.send_json([dict(r) for r in rows])
            elif path == "/api/subjects":
                self.send_json([dict(r) for r in c.execute("SELECT * FROM subjects ORDER BY code, name").fetchall()])
            elif path == "/api/reports":
                if u["role"] == "hod":
                    self.send_json({"error": "HOD does not have access to marks reports."}, 403)
                    return
                if u["role"] == "student":
                    ids = [u["student_id"]]
                else:
                    sec_filter = params.get("section_id", [None])[0]
                    ids = [s["id"] for s in fetch_sorted_students(c, sec_filter)]
                self.send_json([report_for(c, i) for i in ids if i])
            elif path == "/api/marks":
                if u["role"] == "hod":
                    self.send_json({"error": "HOD does not have access to marks."}, 403)
                    return
                self.send_json({"error": "Use /api/reports to read marks."}, 404)
            elif path == "/api/attendance":
                if u["role"] == "hod":
                    self.send_json({"error": "HOD does not have access to attendance."}, 403)
                    return
                day = params.get("date", [datetime.now().date().isoformat()])[0]
                if u["role"] == "student":
                    rows = c.execute("SELECT attendance_date,status FROM attendance WHERE student_id=? ORDER BY attendance_date DESC", (u["student_id"],)).fetchall()
                else:
                    rows = c.execute(
                        """SELECT a.*, st.name, st.roll_no, st.section_id
                           FROM attendance a
                           JOIN students st ON st.id = a.student_id
                           LEFT JOIN sections sec ON sec.id = st.section_id
                           WHERE attendance_date=?
                           ORDER BY CASE WHEN sec.id IS NULL THEN 1 ELSE 0 END, sec.class_name, sec.semester, sec.name, LOWER(st.name), st.roll_no""",
                        (day,),
                    ).fetchall()
                self.send_json([dict(r) for r in rows])
            elif path == "/api/assessments":
                if u["role"] == "hod":
                    self.send_json({"error": "HOD does not have access to assignments."}, 403)
                    return
                if u["role"] == "teacher":
                    rows = c.execute(
                        """SELECT DISTINCT a.*, s.name AS subject_name, s.code
                           FROM assessments a
                           JOIN subjects s ON s.id = a.subject_id
                           JOIN teacher_assignments ta ON ta.subject_id = s.id AND ta.teacher_id = ?
                           ORDER BY a.due_date DESC, a.id DESC""",
                        (u["id"],),
                    ).fetchall()
                else:
                    rows = c.execute(
                        """SELECT a.*, s.name AS subject_name, s.code
                           FROM assessments a JOIN subjects s ON s.id = a.subject_id
                           ORDER BY a.due_date DESC, a.id DESC"""
                    ).fetchall()
                if u["role"] == "student":
                    result = []
                    for a in rows:
                        score = c.execute("SELECT marks FROM assessment_scores WHERE assessment_id=? AND student_id=?", (a["id"], u["student_id"])).fetchone()
                        item = dict(a)
                        item["my_marks"] = score["marks"] if score else None
                        result.append(item)
                    rows = result
                self.send_json([dict(r) for r in rows])
            elif path == "/api/assessment-scores":
                if u["role"] == "hod":
                    self.send_json({"error": "HOD does not have access to assignment scores."}, 403)
                    return
                aid = int(params.get("assessment_id", ["0"])[0])
                if u["role"] == "student":
                    rows = c.execute("SELECT student_id,marks FROM assessment_scores WHERE assessment_id=? AND student_id=?", (aid, u["student_id"])).fetchall()
                else:
                    rows = c.execute("SELECT student_id,marks FROM assessment_scores WHERE assessment_id=?", (aid,)).fetchall()
                self.send_json([dict(r) for r in rows])
            elif path == "/api/remarks":
                if u["role"] == "student":
                    rows = c.execute("SELECT term,strengths,improvement,comment,updated_at FROM remarks WHERE student_id=? ORDER BY id DESC", (u["student_id"],)).fetchall()
                else:
                    rows = c.execute(
                        """SELECT r.*, st.name, st.roll_no
                           FROM remarks r JOIN students st ON st.id = r.student_id
                           ORDER BY r.updated_at DESC"""
                    ).fetchall()
                self.send_json([dict(r) for r in rows])
            elif path == "/api/analytics":
                if u["role"] == "student":
                    ids = [u["student_id"]]
                else:
                    sec_filter = params.get("section_id", [None])[0]
                    ids = [s["id"] for s in fetch_sorted_students(c, sec_filter)]
                analytics = []
                for sid in ids:
                    rep = report_for(c, sid)
                    if not rep:
                        continue
                    att = c.execute("SELECT COUNT(*) total,SUM(CASE WHEN status IN ('Present','Late') THEN 1 ELSE 0 END) attended FROM attendance WHERE student_id=?", (sid,)).fetchone()
                    pct = round((att["attended"] or 0) / att["total"] * 100, 1) if att["total"] else None
                    analytics.append({
                        "student": rep["student"],
                        "percentage": rep["percentage"],
                        "grade": rep["grade"],
                        "attendance": pct,
                        "alert": (pct is not None and pct < 75) or (rep["percentage"] is not None and rep["percentage"] < 50),
                    })
                self.send_json({
                    "students": analytics,
                    "class_average": round(sum(x["percentage"] for x in analytics if x["percentage"] is not None) / max(1, sum(x["percentage"] is not None for x in analytics)), 1),
                    "low_attendance": sum(x["attendance"] is not None and x["attendance"] < 75 for x in analytics),
                    "needs_attention": sum(x["alert"] for x in analytics),
                })
            elif path == "/api/my-class":
                if u["role"] != "teacher":
                    self.send_json({"error": "Only teachers can access My Class."}, 403)
                    return
                secs = c.execute("SELECT * FROM sections WHERE cc_teacher_id=? ORDER BY class_name, semester, name", (u["id"],)).fetchall()
                result = []
                for sec in secs:
                    roster = fetch_sorted_students(c, sec["id"])
                    monitoring = []
                    for st in roster:
                        rep = report_for(c, st["id"])
                        att = c.execute("SELECT COUNT(*) total,SUM(CASE WHEN status IN ('Present','Late') THEN 1 ELSE 0 END) attended FROM attendance WHERE student_id=?", (st["id"],)).fetchone()
                        att_pct = round((att["attended"] or 0) / att["total"] * 100, 1) if att["total"] else None
                        monitoring.append({
                            "student": st,
                            "percentage": rep["percentage"] if rep else None,
                            "grade": rep["grade"] if rep else "Pending",
                            "attendance": att_pct,
                            "alert": (att_pct is not None and att_pct < 75) or (rep and rep["percentage"] is not None and rep["percentage"] < 50),
                        })
                    tt = get_timetable_payload(c, u, sec["id"])
                    result.append({
                        "section": dict(sec),
                        "roster": roster,
                        "monitoring": monitoring,
                        "low_attendance": [m for m in monitoring if m["attendance"] is not None and m["attendance"] < 75],
                        "timetable": tt,
                    })
                self.send_json({"sections": result})
            elif path == "/api/timetable":
                if u["role"] == "hod":
                    self.send_json({"error": "HOD does not have access to timetables."}, 403)
                    return
                if u["role"] == "student":
                    st = c.execute("SELECT section_id FROM students WHERE id=?", (u["student_id"],)).fetchone()
                    if not st or not st["section_id"]:
                        self.send_json({"section": None, "published": False, "can_edit": False, "slots": [], "period_timings": DEFAULT_TIMINGS, "files": [], "current_file": None})
                        return
                    sid = st["section_id"]
                else:
                    raw_sid = params.get("section_id", [None])[0]
                    if raw_sid and str(raw_sid).isdigit():
                        sid = int(raw_sid)
                    else:
                        first_sec = c.execute("SELECT id FROM sections ORDER BY class_name, semester, name LIMIT 1").fetchone()
                        if not first_sec:
                            self.send_json({"section": None, "published": False, "can_edit": u["role"] == "hod", "slots": [], "period_timings": DEFAULT_TIMINGS, "files": [], "current_file": None})
                            return
                        sid = first_sec["id"]
                payload = get_timetable_payload(c, u, sid)
                if not payload:
                    self.send_json({"error": "Section not found."}, 404)
                    return
                self.send_json(payload)
            elif path == "/api/timetable/file":
                if u["role"] == "hod":
                    self.send_json({"error": "HOD does not have access to timetable files."}, 403)
                    return
                fid = int(params.get("id", ["0"])[0])
                f = c.execute("SELECT * FROM timetable_files WHERE id=?", (fid,)).fetchone()
                if not f:
                    self.send_json({"error": "File not found."}, 404)
                    return
                if u["role"] == "student":
                    st = c.execute("SELECT section_id FROM students WHERE id=?", (u["student_id"],)).fetchone()
                    meta = c.execute("SELECT published FROM timetable_meta WHERE section_id=?", (f["section_id"],)).fetchone()
                    if not st or st["section_id"] != f["section_id"] or not (meta and meta["published"]):
                        self.send_json({"error": "You do not have permission to access this timetable file."}, 403)
                        return
                fp = (UPLOADS_DIR / f["stored_name"]).resolve()
                if UPLOADS_DIR.resolve() not in fp.parents or not fp.exists():
                    self.send_json({"error": "File missing on disk."}, 404)
                    return
                data = fp.read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", f["mime_type"])
                self.send_header("Content-Disposition", f'inline; filename="{f["filename"]}"')
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
                return
            elif path == "/api/export-attendance":
                if u["role"] in ("student", "hod"):
                    self.send_json({"error": "Attendance export is only available to teachers."}, 403)
                    return
                rows = c.execute(
                    """SELECT st.roll_no, st.name, COALESCE(sec.name,'Unassigned') AS section, a.attendance_date, a.status
                       FROM attendance a
                       JOIN students st ON st.id = a.student_id
                       LEFT JOIN sections sec ON sec.id = st.section_id
                       ORDER BY a.attendance_date, CASE WHEN sec.id IS NULL THEN 1 ELSE 0 END, sec.name, LOWER(st.name), st.roll_no"""
                ).fetchall()
                buf = io.StringIO()
                w = csv.writer(buf)
                w.writerow(["Roll No", "Student", "Section", "Date", "Status"])
                w.writerows([tuple(r) for r in rows])
                b = buf.getvalue().encode("utf-8-sig")
                self.send_response(200)
                self.send_header("Content-Type", "text/csv; charset=utf-8")
                self.send_header("Content-Disposition", 'attachment; filename="attendance_export.csv"')
                self.send_header("Content-Length", str(len(b)))
                self.end_headers()
                self.wfile.write(b)
                return
            elif path == "/api/export":
                if u["role"] in ("student", "hod"):
                    self.send_json({"error": "Marks export is only available to teachers."}, 403)
                    return
                rows = c.execute(
                    """SELECT st.roll_no, st.name, st.class_name, st.semester, COALESCE(sec.name,'Unassigned') AS section,
                              s.code, s.name AS subject, m.marks_obtained, s.max_marks
                       FROM marks m
                       JOIN students st ON st.id = m.student_id
                       LEFT JOIN sections sec ON sec.id = st.section_id
                       JOIN subjects s ON s.id = m.subject_id
                       ORDER BY CASE WHEN sec.id IS NULL THEN 1 ELSE 0 END, sec.name, LOWER(st.name), st.roll_no, s.code"""
                ).fetchall()
                buf = io.StringIO()
                w = csv.writer(buf)
                w.writerow(["Roll No", "Student", "Class", "Semester", "Section", "Subject Code", "Subject", "Marks", "Maximum Marks"])
                w.writerows([tuple(r) for r in rows])
                b = buf.getvalue().encode("utf-8-sig")
                self.send_response(200)
                self.send_header("Content-Type", "text/csv; charset=utf-8")
                self.send_header("Content-Disposition", 'attachment; filename="grade_report_export.csv"')
                self.send_header("Content-Length", str(len(b)))
                self.end_headers()
                self.wfile.write(b)
                return
            else:
                self.send_json({"error": "Not found"}, 404)

    def do_POST(self):
        path = urlparse(self.path).path
        try:
            data = self.body()
        except Exception:
            self.send_json({"error": "Invalid request data."}, 400)
            return
        if path == "/api/login":
            with connect() as c:
                row = c.execute("SELECT * FROM users WHERE username=?", (data.get("username", "").strip(),)).fetchone()
                if not row or not verify_pw(data.get("password", ""), row["password_hash"]):
                    self.send_json({"error": "Incorrect username or password."}, 401)
                    return
                if not row["password_hash"].startswith("pbkdf2_sha256$"):
                    c.execute("UPDATE users SET password_hash=? WHERE id=?", (hashpw(data.get("password", "")), row["id"]))
                    c.commit()
                assignments = [dict(a) for a in teacher_assigned_pairs(c, row["id"])] if row["role"] == "teacher" else []
                cc_sections = [dict(s) for s in c.execute("SELECT id, class_name, name, semester FROM sections WHERE cc_teacher_id=?", (row["id"],)).fetchall()] if row["role"] == "teacher" else []
            token = secrets.token_urlsafe(32)
            SESSIONS[token] = {
                "id": row["id"],
                "username": row["username"],
                "name": row["name"] or row["username"],
                "role": row["role"],
                "student_id": row["student_id"],
                "subject": row["subject"] or "",
                "assignments": assignments,
                "cc_sections": cc_sections,
            }
            self.send_json({"user": SESSIONS[token]}, 200, {"Set-Cookie": f"grs_session={token}; HttpOnly; SameSite=Strict; Path=/"})
            return
        if path == "/api/logout":
            raw_cookie = self.headers.get("Cookie", "")
            for part in raw_cookie.split(";"):
                part = part.strip()
                if part.startswith("grs_session="):
                    SESSIONS.pop(part[len("grs_session="):], None)
            self.send_json({"ok": True}, 200, {"Set-Cookie": "grs_session=; Max-Age=0; Path=/; HttpOnly"})
            return

        u = self.require()
        if not u:
            return
        try:
            with connect() as c:
                if path == "/api/sections":
                    if u["role"] != "hod":
                        self.send_json({"error": "Only HOD can manage sections."}, 403)
                        return
                    cname = data.get("class_name", "CSAI").strip().upper() or "CSAI"
                    name = data.get("name", "").strip().upper()
                    sem = int(data.get("semester", 0))
                    cc_id = data.get("cc_teacher_id")
                    cc_id = int(cc_id) if cc_id not in (None, "", 0, "0") else None
                    if not name or sem < 1 or sem > 8:
                        raise ValueError("Enter section name (e.g. A) and semester 1–8.")
                    if cc_id and not c.execute("SELECT 1 FROM users WHERE id=? AND role='teacher'", (cc_id,)).fetchone():
                        raise ValueError("Selected Class Coordinator must be a valid teacher.")
                    c.execute("INSERT INTO sections(class_name, name, semester, cc_teacher_id) VALUES(?,?,?,?)",
                              (cname, name, sem, cc_id))
                    c.commit()
                    self.send_json({"ok": True, "message": f"Section {cname} · {name} (Sem {sem}) created."})
                elif path == "/api/sections/cc":
                    if u["role"] != "hod":
                        self.send_json({"error": "Only HOD can assign a Class Coordinator."}, 403)
                        return
                    sec_id = int(data["section_id"])
                    cc_id = data.get("cc_teacher_id")
                    cc_id = int(cc_id) if cc_id not in (None, "", 0, "0") else None
                    if cc_id and not c.execute("SELECT 1 FROM users WHERE id=? AND role='teacher'", (cc_id,)).fetchone():
                        raise ValueError("Selected Class Coordinator must be a valid teacher.")
                    c.execute("UPDATE sections SET cc_teacher_id=? WHERE id=?", (cc_id, sec_id))
                    c.commit()
                    self.send_json({"ok": True, "message": "Class Coordinator updated."})
                elif path == "/api/students":
                    if u["role"] != "hod":
                        self.send_json({"error": "Only HOD can manage student records."}, 403)
                        return
                    roll = data.get("roll_no", "").strip()
                    name = data.get("name", "").strip()
                    sem = int(data.get("semester", 0))
                    sec_id = data.get("section_id")
                    sec_id = int(sec_id) if sec_id not in (None, "", 0, "0") else None
                    if not roll or not name or sem < 1 or sem > 8:
                        raise ValueError("Enter roll number, name and semester 1–8.")
                    c.execute(
                        """INSERT INTO students(roll_no,name,class_name,semester,email,created_at,section_id)
                           VALUES(?,?,?,?,?,?,?)""",
                        (roll, name, data.get("class_name", "CSAI").strip() or "CSAI", sem, data.get("email", "").strip(),
                         datetime.now().isoformat(timespec="minutes"), sec_id),
                    )
                    sid = c.execute("SELECT last_insert_rowid()").fetchone()[0]
                    username = student_username(name, roll)
                    if c.execute("SELECT 1 FROM users WHERE username=?", (username,)).fetchone():
                        suffix = re.sub(r"[^a-z0-9]+", "", roll.lower()) or str(sid)
                        username = f"{username}.{suffix}"
                    password = student_password(name)
                    c.execute("INSERT INTO users(username,password_hash,role,name,student_id) VALUES(?,?,?,?,?)",
                              (username, hashpw(password), "student", name, sid))
                    c.commit()
                    self.send_json({
                        "ok": True,
                        "username": username,
                        "password": password,
                        "name": name,
                        "message": f"Student added. Login username: {username} | password: {password}",
                    })
                elif path == "/api/students/assign-section":
                    if u["role"] != "hod":
                        self.send_json({"error": "Only HOD can move students between sections."}, 403)
                        return
                    sids = [int(x) for x in data.get("student_ids", [])]
                    sec_id = data.get("section_id")
                    sec_id = int(sec_id) if sec_id not in (None, "", 0, "0", "unassigned") else None
                    if not sids:
                        raise ValueError("Select at least one student.")
                    if sec_id and not c.execute("SELECT 1 FROM sections WHERE id=?", (sec_id,)).fetchone():
                        raise ValueError("Selected section does not exist.")
                    for sid in sids:
                        c.execute("UPDATE students SET section_id=? WHERE id=?", (sec_id, sid))
                    c.commit()
                    self.send_json({"ok": True, "message": f"Updated section for {len(sids)} student(s)."})
                elif path == "/api/teachers":
                    if u["role"] != "hod":
                        self.send_json({"error": "Only HOD can add teachers."}, 403)
                        return
                    name = data.get("name", "").strip()
                    username = data.get("username", "").strip().lower()
                    password = data.get("password", "")
                    subject_id = data.get("subject_id")
                    section_id = data.get("section_id")
                    if not name or not username or len(password) < 3:
                        raise ValueError("Enter teacher name, username and password (at least 3 characters).")
                    subj_label = ""
                    sub_id_int = int(subject_id) if subject_id not in (None, "", 0, "0") else None
                    sec_id_int = int(section_id) if section_id not in (None, "", 0, "0") else None
                    if sub_id_int:
                        sub = c.execute("SELECT id, code, name FROM subjects WHERE id=?", (sub_id_int,)).fetchone()
                        if not sub:
                            raise ValueError("Selected subject not found.")
                        subj_label = f"{sub['code']} · {sub['name']}"
                    c.execute("INSERT INTO users(username,password_hash,role,name,subject) VALUES(?,?,?,?,?)",
                              (username, hashpw(password), "teacher", name, subj_label))
                    tid = c.execute("SELECT last_insert_rowid()").fetchone()[0]
                    if sub_id_int:
                        c.execute("INSERT INTO teacher_assignments(teacher_id, subject_id, section_id) VALUES(?,?,?)",
                                  (tid, sub_id_int, sec_id_int))
                        c.execute("INSERT OR IGNORE INTO teacher_subjects(teacher_id, subject_id) VALUES(?,?)",
                                  (tid, sub_id_int))
                    c.commit()
                    self.send_json({"ok": True, "message": f"Teacher added. Login username: {username} | password: {password}"})
                elif path == "/api/teacher-assignments":
                    if u["role"] != "hod":
                        self.send_json({"error": "Only HOD can assign subjects to teachers."}, 403)
                        return
                    tid = int(data["teacher_id"])
                    sub_id = int(data["subject_id"])
                    sec_id = data.get("section_id")
                    sec_id = int(sec_id) if sec_id not in (None, "", 0, "0") else None
                    if not c.execute("SELECT 1 FROM users WHERE id=? AND role='teacher'", (tid,)).fetchone():
                        raise ValueError("Select a valid teacher.")
                    if not c.execute("SELECT 1 FROM subjects WHERE id=?", (sub_id,)).fetchone():
                        raise ValueError("Select a valid subject.")
                    if sec_id and not c.execute("SELECT 1 FROM sections WHERE id=?", (sec_id,)).fetchone():
                        raise ValueError("Select a valid section.")
                    c.execute("INSERT INTO teacher_assignments(teacher_id, subject_id, section_id) VALUES(?,?,?)",
                              (tid, sub_id, sec_id))
                    c.execute("INSERT OR IGNORE INTO teacher_subjects(teacher_id, subject_id) VALUES(?,?)",
                              (tid, sub_id))
                    c.commit()
                    self.send_json({"ok": True, "message": "Subject assignment saved."})
                elif path == "/api/teacher-subjects":
                    if u["role"] != "hod":
                        self.send_json({"error": "Only HOD can assign subjects to teachers."}, 403)
                        return
                    tid = int(data["teacher_id"])
                    sub_id = int(data["subject_id"])
                    if not c.execute("SELECT 1 FROM users WHERE id=? AND role='teacher'", (tid,)).fetchone():
                        raise ValueError("Select a valid teacher.")
                    if not c.execute("SELECT 1 FROM subjects WHERE id=?", (sub_id,)).fetchone():
                        raise ValueError("Select a valid subject.")
                    c.execute("INSERT OR IGNORE INTO teacher_subjects(teacher_id, subject_id) VALUES(?,?)", (tid, sub_id))
                    c.execute("INSERT OR IGNORE INTO teacher_assignments(teacher_id, subject_id, section_id) VALUES(?,?,NULL)", (tid, sub_id))
                    c.commit()
                    self.send_json({"ok": True, "message": "Subject assigned to teacher."})
                elif path == "/api/attendance":
                    if u["role"] != "teacher":
                        self.send_json({"error": "Only teachers can mark attendance."}, 403)
                        return
                    day = data.get("date", "")
                    datetime.strptime(day, "%Y-%m-%d")
                    entries = data.get("records", [])
                    if not entries:
                        raise ValueError("No attendance records supplied.")
                    for item in entries:
                        sid = int(item["student_id"])
                        status = item["status"]
                        if status not in ("Present", "Absent", "Late"):
                            raise ValueError("Invalid attendance status.")
                        st = c.execute("SELECT section_id FROM students WHERE id=?", (sid,)).fetchone()
                        if not st:
                            raise ValueError("Student not found.")
                        if st["section_id"] is not None and not teacher_can_access_section(c, u["id"], st["section_id"]):
                            self.send_json({"error": "You are not assigned to mark attendance for this student's section."}, 403)
                            return
                        c.execute(
                            """INSERT INTO attendance(student_id,attendance_date,status,marked_by,updated_at) VALUES(?,?,?,?,?)
                               ON CONFLICT(student_id,attendance_date) DO UPDATE SET status=excluded.status,marked_by=excluded.marked_by,updated_at=excluded.updated_at""",
                            (sid, day, status, u["id"], datetime.now().isoformat(timespec="minutes")),
                        )
                    c.commit()
                    self.send_json({"ok": True, "saved": len(entries), "message": f"Attendance saved for {len(entries)} students."})
                elif path == "/api/assessments":
                    if u["role"] != "teacher":
                        self.send_json({"error": "Only teachers can create assignments."}, 403)
                        return
                    title = data.get("title", "").strip()
                    sub = int(data.get("subject_id", 0))
                    mx = float(data.get("max_marks", 0))
                    if not title or mx <= 0 or not c.execute("SELECT 1 FROM subjects WHERE id=?", (sub,)).fetchone():
                        raise ValueError("Enter an assignment title, subject and valid maximum marks.")
                    if not c.execute("SELECT 1 FROM teacher_assignments WHERE teacher_id=? AND subject_id=?", (u["id"], sub)).fetchone():
                        self.send_json({"error": "You are not assigned to this subject."}, 403)
                        return
                    c.execute("INSERT INTO assessments(title,subject_id,max_marks,due_date,created_at) VALUES(?,?,?,?,?)",
                              (title, sub, mx, data.get("due_date", ""), datetime.now().isoformat(timespec="minutes")))
                    c.commit()
                    self.send_json({"ok": True, "message": "Assignment created."})
                elif path == "/api/assessment-scores":
                    if u["role"] != "teacher":
                        self.send_json({"error": "Only teachers can enter assignment scores."}, 403)
                        return
                    aid = int(data["assessment_id"])
                    entries = data.get("scores", [])
                    a = c.execute("SELECT subject_id, max_marks FROM assessments WHERE id=?", (aid,)).fetchone()
                    if not a:
                        raise ValueError("Assignment not found.")
                    for item in entries:
                        sid = int(item["student_id"])
                        mark = float(item["marks"])
                        if mark < 0 or mark > a["max_marks"]:
                            raise ValueError(f"Marks must be between 0 and {a['max_marks']}.")
                        st = c.execute("SELECT section_id FROM students WHERE id=?", (sid,)).fetchone()
                        if not st:
                            raise ValueError("Student not found.")
                        if not teacher_can_access_subject_section(c, u["id"], a["subject_id"], st["section_id"]):
                            self.send_json({"error": "You are not assigned to this subject/section."}, 403)
                            return
                        c.execute(
                            """INSERT INTO assessment_scores(assessment_id,student_id,marks,updated_at) VALUES(?,?,?,?)
                               ON CONFLICT(assessment_id,student_id) DO UPDATE SET marks=excluded.marks,updated_at=excluded.updated_at""",
                            (aid, sid, mark, datetime.now().isoformat(timespec="minutes")),
                        )
                    c.commit()
                    self.send_json({"ok": True, "message": f"Saved {len(entries)} assignment scores."})
                elif path == "/api/remarks":
                    if u["role"] not in ("hod", "student"):
                        self.send_json({"error": "Only students and HOD can submit feedback."}, 403)
                        return
                    sid = u["student_id"] if u["role"] == "student" else int(data["student_id"])
                    term = data.get("term", "Current").strip()
                    if not c.execute("SELECT 1 FROM students WHERE id=?", (sid,)).fetchone():
                        raise ValueError("Student not found.")
                    c.execute(
                        "INSERT INTO remarks(student_id,teacher_id,term,strengths,improvement,comment,updated_at) VALUES(?,?,?,?,?,?,?)",
                        (sid, u["id"], term, data.get("strengths", "").strip(), data.get("improvement", "").strip(),
                         data.get("comment", "").strip(), datetime.now().isoformat(timespec="minutes")),
                    )
                    c.commit()
                    self.send_json({"ok": True, "message": "Feedback saved."})
                elif path == "/api/import-students":
                    if u["role"] != "hod":
                        self.send_json({"error": "Only HOD can import student records."}, 403)
                        return
                    lines = data.get("csv", "").strip().splitlines()
                    reader = csv.DictReader(lines)
                    required = {"name", "roll_no", "class_name", "semester"}
                    if not reader.fieldnames or not required.issubset(set(x.strip() for x in reader.fieldnames)):
                        raise ValueError("CSV headers required: name,roll_no,class_name,semester")
                    added = 0
                    for row in reader:
                        name = row.get("name", "").strip()
                        roll = row.get("roll_no", "").strip()
                        cname = (row.get("class_name", "CSAI").strip() or "CSAI").upper()
                        sem = int(row.get("semester", "0"))
                        sec_name = row.get("section", "").strip().upper()
                        if not name or not roll or sem < 1 or sem > 8:
                            raise ValueError("Each row needs name, roll number and semester 1–8.")
                        sec_id = None
                        if sec_name:
                            sec = c.execute("SELECT id FROM sections WHERE class_name=? AND name=? AND semester=?", (cname, sec_name, sem)).fetchone()
                            if not sec:
                                c.execute("INSERT INTO sections(class_name,name,semester) VALUES(?,?,?)", (cname, sec_name, sem))
                                sec_id = c.execute("SELECT last_insert_rowid()").fetchone()[0]
                            else:
                                sec_id = sec["id"]
                        c.execute(
                            "INSERT INTO students(roll_no,name,class_name,semester,email,created_at,section_id) VALUES(?,?,?,?,?,?,?)",
                            (roll, name, cname, sem, row.get("email", "").strip(), datetime.now().isoformat(timespec="minutes"), sec_id),
                        )
                        sid = c.execute("SELECT last_insert_rowid()").fetchone()[0]
                        username = student_username(name, roll)
                        if c.execute("SELECT 1 FROM users WHERE username=?", (username,)).fetchone():
                            username += "." + (re.sub(r"[^a-z0-9]+", "", roll.lower()) or str(sid))
                        c.execute("INSERT INTO users(username,password_hash,role,name,student_id) VALUES(?,?,?,?,?)",
                                  (username, hashpw(student_password(name)), "student", name, sid))
                        added += 1
                    c.commit()
                    self.send_json({"ok": True, "message": f"Imported {added} students with individual accounts.", "added": added})
                elif path == "/api/import-marks":
                    if u["role"] != "teacher":
                        self.send_json({"error": "Only teachers can import marks."}, 403)
                        return
                    reader = csv.DictReader(data.get("csv", "").strip().splitlines())
                    required = {"roll_no", "subject_code", "marks"}
                    if not reader.fieldnames or not required.issubset(set(x.strip() for x in reader.fieldnames)):
                        raise ValueError("CSV headers required: roll_no,subject_code,marks")
                    count = 0
                    now = datetime.now().isoformat(timespec="minutes")
                    for row in reader:
                        st = c.execute("SELECT id, section_id FROM students WHERE roll_no=?", (row.get("roll_no", "").strip(),)).fetchone()
                        sub = c.execute("SELECT id, max_marks FROM subjects WHERE code=?", (row.get("subject_code", "").strip().upper(),)).fetchone()
                        mark = float(row.get("marks", ""))
                        if not st or not sub:
                            raise ValueError("Every row must reference an existing roll number and subject code.")
                        if not teacher_can_access_subject_section(c, u["id"], sub["id"], st["section_id"]):
                            self.send_json({"error": f"You are not assigned to {row.get('subject_code')} for {row.get('roll_no')}'s section."}, 403)
                            return
                        if mark < 0 or mark > sub["max_marks"]:
                            raise ValueError(f"Marks for {row.get('roll_no')} / {row.get('subject_code')} exceed the subject maximum.")
                        c.execute(
                            """INSERT INTO marks(student_id,subject_id,marks_obtained,updated_at) VALUES(?,?,?,?)
                               ON CONFLICT(student_id,subject_id) DO UPDATE SET marks_obtained=excluded.marks_obtained,updated_at=excluded.updated_at""",
                            (st["id"], sub["id"], mark, now),
                        )
                        count += 1
                    c.commit()
                    self.send_json({"ok": True, "message": f"Imported {count} marks records."})
                elif path == "/api/subjects":
                    if u["role"] != "hod":
                        self.send_json({"error": "Only HOD can manage subjects."}, 403)
                        return
                    code = data.get("code", "").strip().upper()
                    name = data.get("name", "").strip()
                    mx = float(data.get("max_marks", 100))
                    if not code or not name or mx <= 0:
                        raise ValueError("Enter subject code, name and a valid maximum mark.")
                    c.execute("INSERT INTO subjects(code,name,max_marks) VALUES(?,?,?)", (code, name, mx))
                    c.commit()
                    self.send_json({"ok": True})
                elif path in ("/api/marks", "/api/marks/bulk"):
                    if u["role"] != "teacher":
                        self.send_json({"error": "Only teachers can enter marks."}, 403)
                        return
                    sid = int(data["student_id"])
                    st = c.execute("SELECT id, section_id FROM students WHERE id=?", (sid,)).fetchone()
                    if not st:
                        raise ValueError("Select a valid student.")
                    entries = data.get("marks", []) if path.endswith("/bulk") else [
                        {"subject_id": data["subject_id"], "marks_obtained": data["marks_obtained"]}
                    ]
                    if not entries:
                        raise ValueError("Enter at least one subject mark.")
                    now = datetime.now().isoformat(timespec="minutes")
                    for entry in entries:
                        sub = int(entry["subject_id"])
                        mark = float(entry["marks_obtained"])
                        mx = c.execute("SELECT max_marks FROM subjects WHERE id=?", (sub,)).fetchone()
                        if not mx or mark < 0 or mark > mx["max_marks"]:
                            raise ValueError(f"Marks must be between 0 and {mx['max_marks'] if mx else 'the subject maximum'}.")
                        if not teacher_can_access_subject_section(c, u["id"], sub, st["section_id"]):
                            self.send_json({"error": "You are not assigned to this subject for the student's section."}, 403)
                            return
                        c.execute(
                            """INSERT INTO marks(student_id,subject_id,marks_obtained,updated_at) VALUES(?,?,?,?)
                               ON CONFLICT(student_id,subject_id) DO UPDATE SET marks_obtained=excluded.marks_obtained,updated_at=excluded.updated_at""",
                            (sid, sub, mark, now),
                        )
                    c.commit()
                    self.send_json({"ok": True, "saved": len(entries), "message": f"Saved {len(entries)} subject mark(s)."})
                elif path == "/api/timetable/slot":
                    sec_id = int(data["section_id"])
                    if not can_edit_timetable(c, u, sec_id):
                        self.send_json({"error": "Only the section Class Coordinator or HOD can edit this timetable."}, 403)
                        return
                    day = int(data["day"])
                    period = int(data["period"])
                    if day < 0 or day > 5 or period < 1:
                        raise ValueError("Day must be 0–5 (Mon–Sat) and period >= 1.")
                    sub_id = int(data["subject_id"]) if data.get("subject_id") not in (None, "", 0, "0") else None
                    tid = int(data["teacher_id"]) if data.get("teacher_id") not in (None, "", 0, "0") else None
                    room = data.get("room", "").strip()
                    start_t = data.get("start_time", "").strip()
                    end_t = data.get("end_time", "").strip()
                    if tid:
                        conflict = c.execute(
                            """SELECT sec.class_name, sec.name, sec.semester
                               FROM timetable_slots ts JOIN sections sec ON sec.id = ts.section_id
                               WHERE ts.teacher_id=? AND ts.day=? AND ts.period=? AND ts.section_id!=?""",
                            (tid, day, period, sec_id),
                        ).fetchone()
                        if conflict:
                            self.send_json(
                                {"error": f"Teacher conflict: already scheduled in {conflict['class_name']} Sec {conflict['name']} (Sem {conflict['semester']}) at that day and period."},
                                409,
                            )
                            return
                    c.execute(
                        """INSERT INTO timetable_slots(section_id, day, period, subject_id, teacher_id, room, start_time, end_time)
                           VALUES(?,?,?,?,?,?,?,?)
                           ON CONFLICT(section_id, day, period) DO UPDATE SET
                             subject_id=excluded.subject_id, teacher_id=excluded.teacher_id,
                             room=excluded.room, start_time=excluded.start_time, end_time=excluded.end_time""",
                        (sec_id, day, period, sub_id, tid, room, start_t, end_t),
                    )
                    now = datetime.now().isoformat(timespec="minutes")
                    c.execute(
                        """INSERT INTO timetable_meta(section_id, published, period_timings, updated_by, updated_at)
                           VALUES(?, 0, '', ?, ?)
                           ON CONFLICT(section_id) DO UPDATE SET updated_by=excluded.updated_by, updated_at=excluded.updated_at""",
                        (sec_id, u["username"], now),
                    )
                    c.commit()
                    self.send_json({"ok": True, "message": "Timetable slot saved."})
                elif path == "/api/timetable/meta":
                    sec_id = int(data["section_id"])
                    if not can_edit_timetable(c, u, sec_id):
                        self.send_json({"error": "Only the section Class Coordinator or HOD can edit this timetable."}, 403)
                        return
                    existing = c.execute("SELECT * FROM timetable_meta WHERE section_id=?", (sec_id,)).fetchone()
                    published = int(bool(data.get("published", existing["published"] if existing else 0)))
                    timings = data.get("period_timings")
                    timings_json = json.dumps(timings) if timings is not None else (existing["period_timings"] if existing else "")
                    now = datetime.now().isoformat(timespec="minutes")
                    c.execute(
                        """INSERT INTO timetable_meta(section_id, published, period_timings, updated_by, updated_at)
                           VALUES(?,?,?,?,?)
                           ON CONFLICT(section_id) DO UPDATE SET
                             published=excluded.published, period_timings=excluded.period_timings,
                             updated_by=excluded.updated_by, updated_at=excluded.updated_at""",
                        (sec_id, published, timings_json, u["username"], now),
                    )
                    c.commit()
                    self.send_json({"ok": True, "message": "Timetable published." if published else "Timetable saved as draft."})
                elif path == "/api/timetable/import":
                    sec_id = int(data["section_id"])
                    if not can_edit_timetable(c, u, sec_id):
                        self.send_json({"error": "Only the section Class Coordinator or HOD can import this timetable."}, 403)
                        return
                    reader = csv.DictReader(data.get("csv", "").strip().splitlines())
                    required = {"day", "period", "subject_code", "teacher_username", "room"}
                    if not reader.fieldnames or not required.issubset(set(x.strip() for x in reader.fieldnames)):
                        raise ValueError("CSV headers required: day,period,subject_code,teacher_username,room")
                    count = 0
                    for row in reader:
                        day = int(row["day"])
                        period = int(row["period"])
                        if day < 0 or day > 5 or period < 1:
                            raise ValueError("Day must be 0–5 and period >= 1.")
                        sub = c.execute("SELECT id FROM subjects WHERE code=?", (row.get("subject_code", "").strip().upper(),)).fetchone()
                        tchr = c.execute("SELECT id FROM users WHERE username=? AND role='teacher'", (row.get("teacher_username", "").strip().lower(),)).fetchone()
                        tid = tchr["id"] if tchr else None
                        if tid:
                            conflict = c.execute(
                                """SELECT sec.class_name, sec.name, sec.semester
                                   FROM timetable_slots ts JOIN sections sec ON sec.id = ts.section_id
                                   WHERE ts.teacher_id=? AND ts.day=? AND ts.period=? AND ts.section_id!=?""",
                                (tid, day, period, sec_id),
                            ).fetchone()
                            if conflict:
                                self.send_json(
                                    {"error": f"Conflict on day {day} period {period}: teacher already in {conflict['class_name']} Sec {conflict['name']}."},
                                    409,
                                )
                                return
                        c.execute(
                            """INSERT INTO timetable_slots(section_id, day, period, subject_id, teacher_id, room)
                               VALUES(?,?,?,?,?,?)
                               ON CONFLICT(section_id, day, period) DO UPDATE SET
                                 subject_id=excluded.subject_id, teacher_id=excluded.teacher_id, room=excluded.room""",
                            (sec_id, day, period, sub["id"] if sub else None, tid, row.get("room", "").strip()),
                        )
                        count += 1
                    now = datetime.now().isoformat(timespec="minutes")
                    c.execute(
                        """INSERT INTO timetable_meta(section_id, published, period_timings, updated_by, updated_at)
                           VALUES(?, 0, '', ?, ?)
                           ON CONFLICT(section_id) DO UPDATE SET updated_by=excluded.updated_by, updated_at=excluded.updated_at""",
                        (sec_id, u["username"], now),
                    )
                    c.commit()
                    self.send_json({"ok": True, "message": f"Imported {count} timetable slot(s)."})
                elif path == "/api/timetable/upload":
                    sec_id = int(data["section_id"])
                    if not can_edit_timetable(c, u, sec_id):
                        self.send_json({"error": "Only the section Class Coordinator or HOD can upload an official timetable."}, 403)
                        return
                    fname = Path(data.get("filename", "")).name
                    ext = Path(fname).suffix.lower()
                    if ext not in (".pdf", ".png", ".jpg", ".jpeg"):
                        raise ValueError("Only PDF, PNG, or JPG files are allowed.")
                    b64 = data.get("data_b64", "")
                    if "," in b64:
                        b64 = b64.split(",", 1)[1]
                    raw = base64.b64decode(b64)
                    if len(raw) > MAX_UPLOAD_BYTES:
                        raise ValueError("File exceeds 5 MB limit.")
                    if not validate_magic_bytes(ext, raw):
                        raise ValueError("File contents do not match the declared file extension.")
                    UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
                    stored = f"sec{sec_id}_{uuid.uuid4().hex}{ext}"
                    (UPLOADS_DIR / stored).write_bytes(raw)
                    mime_map = {".pdf": "application/pdf", ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg"}
                    now = datetime.now().isoformat(timespec="minutes")
                    c.execute(
                        "INSERT INTO timetable_files(section_id, filename, stored_name, mime_type, size_bytes, uploaded_by, uploaded_at) VALUES(?,?,?,?,?,?,?)",
                        (sec_id, fname, stored, mime_map[ext], len(raw), u["username"], now),
                    )
                    c.commit()
                    self.send_json({"ok": True, "message": f"Uploaded official timetable: {fname}."})
                else:
                    self.send_json({"error": "Not found"}, 404)
        except sqlite3.IntegrityError:
            self.send_json({"error": "A record with that unique value already exists."}, 409)
        except (ValueError, KeyError, TypeError) as e:
            self.send_json({"error": str(e) or "Invalid input."}, 400)

    def do_DELETE(self):
        path = urlparse(self.path).path
        u = self.require()
        if not u:
            return
        try:
            data = self.body()
            with connect() as c:
                if path == "/api/timetable/slot":
                    sec_id = int(data["section_id"])
                    if not can_edit_timetable(c, u, sec_id):
                        self.send_json({"error": "Only the section Class Coordinator or HOD can edit this timetable."}, 403)
                        return
                    c.execute("DELETE FROM timetable_slots WHERE section_id=? AND day=? AND period=?",
                              (sec_id, int(data["day"]), int(data["period"])))
                    c.commit()
                    self.send_json({"ok": True})
                    return
                if u["role"] != "hod":
                    self.send_json({"error": "Only HOD can delete these records."}, 403)
                    return
                if path == "/api/students":
                    c.execute("DELETE FROM students WHERE id=?", (int(data["id"]),))
                elif path == "/api/teachers":
                    c.execute("DELETE FROM users WHERE id=? AND role='teacher'", (int(data["id"]),))
                elif path == "/api/teacher-assignments":
                    c.execute("DELETE FROM teacher_assignments WHERE id=?", (int(data["id"]),))
                elif path == "/api/subjects":
                    c.execute("DELETE FROM subjects WHERE id=?", (int(data["id"]),))
                elif path == "/api/sections":
                    c.execute("DELETE FROM sections WHERE id=?", (int(data["id"]),))
                else:
                    self.send_json({"error": "Not found"}, 404)
                    return
                c.commit()
            self.send_json({"ok": True})
        except Exception as e:
            self.send_json({"error": str(e)}, 400)


def main():
    init_db()
    url = f"http://{HOST}:{PORT}"
    print("Grade Report System is running at", url)
    threading.Timer(1.0, lambda: webbrowser.open(url)).start()
    ThreadingHTTPServer((HOST, PORT), Handler).serve_forever()


if __name__ == "__main__":
    main()
