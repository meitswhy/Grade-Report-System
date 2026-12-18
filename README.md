# Grade Report System — College Academic Management System

**JECRC Foundation · Department of Computer Science and Engineering–AI**  
**Project team:** Aman Gupta, Aditya Jain, Aditya Silu, Aditya Agrawal and Ajar Vyas

A local, browser-based academic management prototype that brings student records, teacher management, subject setup, marks entry, attendance, assignments, analytics and student feedback into one role-based workspace.

The project is implemented with **Python 3 (standard library), SQLite, HTML5, CSS3 and JavaScript**. It runs on a Windows computer and opens in a browser. It does not require third-party Python packages.

---

## 1. What the system does

The application provides three role-based workspaces:

| Role | Main capabilities |
|---|---|
| **HOD** | Create and delete sections; assign Class Coordinators (CC); register, bulk-move and delete students (with optional `section` CSV import); add teachers and assign multiple `(subject, section)` pairs; manage subjects; edit/publish section timetables; submit and review student feedback; view analytics & alerts. |
| **Teacher** | Enter or update marks and import marks CSV (scoped to assigned subject-section pairs); mark daily attendance (`P > A > L` tap/keyboard); create assignments and enter scores; if assigned as a section's CC, manage **My class** (roster, `< 75%` alerts, monitoring) and edit/publish that section's timetable (with conflict detection and official PDF/PNG/JPG upload). |
| **Student** | Sign in with an individual account to view their report-card dashboard (subject bars with 50%/75% thresholds, attendance ring, upcoming assignments), published section timetable (with today highlight, live now/next indicator, and official timetable download), attendance heat strip, and submit/view student feedback. |

### Main modules

1. **Sections & Class Coordinator (HOD / CC)** — Create `(class_name, name, semester)` sections, assign one CC teacher per section, and move students individually or in bulk. CCs get a dedicated **My class** workspace.
2. **Teacher subject-section assignments (HOD)** — Assign multiple `(subject, section)` pairs per teacher via `teacher_assignments`. Teachers only see and edit marks, attendance, and assignments for their assigned pairs.
3. **Student directory and accounts (HOD)** — Students are grouped by section (with `Unassigned` last) and sorted alphabetically by name then roll number in SQL. Each student gets an individual login account.
4. **Marks ledger (Teacher)** — Inline ledger editing with `Tab` navigation, instant max-marks validation, and an inline SVG class-distribution histogram.
5. **Attendance register (Teacher / Student)** — Tap-to-cycle `P > A > L` or keyboard `P`/`A`/`L` + `ArrowDown`, "Mark all present" shortcut, live running counts, and a student attendance heat strip.
6. **Assignments (Teacher / Student)** — Create assignments for assigned subjects and record scores grouped by section.
7. **Section-wise timetable (HOD / CC / Student)** — Weekly Mon–Sat grid with draggable subject chips, configurable period timings, teacher conflict detection across sections, Draft/Publish toggle, CSV import, and official PDF/PNG/JPG upload (stored under `uploads/timetables/` with history).
8. **Performance analytics & `Ctrl+K` command palette** — Section-filtered monitoring list flagging attendance `< 75%` or marks `< 50%`, plus `Ctrl+K` quick jump to any student, section, or page.
9. **Student feedback (Student / HOD)** — Students submit and review their own feedback; HOD can record and review feedback across students.
10. **Offline typography & theme** — Bundled `Newsreader`, `Inter`, and `JetBrains Mono` `.woff2` fonts in `static/fonts/`, dark/light theme toggle, mobile student bottom nav, and A4 print stylesheet.

> **Important calculation detail:** Overall percentage and grade indicators in Analytics are calculated from the subject marks saved in the Marks Entry module. Assignment scores are maintained and displayed separately.

---

## 2. Run the project on Windows

1. Download and extract the ZIP to a normal folder, such as the Desktop. Do not run it from inside the ZIP preview.
2. Open the extracted `Grade_Report_System` folder.
3. Double-click **`RUN_PROJECT.bat`**.
4. On first launch, the PowerShell setup script downloads a private portable Python 3.13.9 runtime into the `.runtime` folder. No separate Python installation or `pip install` is required.
5. The application starts a local server and opens **http://127.0.0.1:8765** in the default browser.
6. Keep the black PowerShell/launcher window open while using the application. Close it to stop the local server.

**First-run internet requirement:** Internet access is needed only to download the portable Python runtime the first time. Once it is present in `.runtime`, the application runs locally. Google Fonts are optional; local fallback fonts are included.

If the first-run download fails, check the internet connection and run `RUN_PROJECT.bat` again. The launcher uses Windows PowerShell, included with Windows 10/11.

### Staff demo accounts

| Role | Username | Password |
|---|---|---|
| HOD | `hod` | `hod123` |
| Teacher | `teacher` | `teacher123` |

These are demonstration credentials. They are not suitable for deployment or use with real institutional accounts.

The bundled database contains **three example subjects** (`SE301`, `DBMS301`, `DSA301`) and **no demonstration student**. You may delete or replace the example subjects and add the subjects required for your class.

---

## 3. Student login generation

When the HOD registers a student, the system creates an account linked to that student's database record.

- **Username:** full name converted to lowercase, with groups of non-alphanumeric characters replaced by dots.
- **Initial password:** first name in lowercase followed by `123`.
- **Collision handling:** if the generated username is already taken, a sanitized roll-number suffix is appended.

Examples:

| Student name | Generated username | Initial password |
|---|---|---|
| Aditya Agarwal | `aditya.agarwal` | `aditya123` |
| Aditya Silu | `aditya.silu` | `aditya123` |
| Aman Gupta | `aman.gupta` | `aman123` |

A username collision may add the student's roll number to the username. The HOD should copy the generated credentials shown after registration and share them privately with that student.

**Security note:** These predictable initial passwords are for a classroom demonstration only. The prototype does not currently provide a student self-service password-change/reset workflow. Do not reuse these credentials for sensitive or production systems.

---

## 4. Recommended demonstration workflow

### A. Set up the academic data (HOD)

1. Sign in as `hod` / `hod123`.
2. Open **Subjects** and add or review subjects and maximum marks.
3. Open **Sections** and create sections (e.g. `CSAI · A · Sem 3`, `CSAI · B · Sem 3`).
4. Open **Teachers**, create teacher accounts, assign `(subject, section)` pairs, and optionally assign one teacher as **Class Coordinator (CC)** in **Sections**.
5. Open **Students**, register students into sections (or import CSV with optional `section` column), and use bulk select to move students between sections.

### B. Show teacher & CC operations (Teacher)

1. Sign out and sign in as a teacher.
2. If assigned as a CC, open **My class** to inspect the sorted roster, `< 75%` attendance alerts, monitoring list, and section timetable.
3. Open **Marks entry**, pick a section and subject, enter marks inline in the ledger (`Tab` between rows), and observe the live distribution histogram.
4. Open **Attendance**, click **Mark all present, then fix exceptions** or use `P`/`A`/`L` + `ArrowDown`, then save.
5. Open **Timetable** (as CC or HOD), drag a subject chip into a period cell, test conflict detection if a teacher is double-booked, upload an official PDF/PNG/JPG, and click **Publish timetable**.

### C. Verify student-specific access (Student)

1. Sign out and sign in using a student's generated credentials.
2. Review the **Overview** report card (subject bars with 50%/75% lines, attendance ring, upcoming assignments).
3. Open **Timetable** to view only that student's published section timetable, today's highlight, live now/next indicator, and download the official timetable file.
4. Open **Attendance** (heat strip) and **Student feedback** (submit & view feedback).

---

## 5. CSV import and export formats

CSV files can be created or edited in Excel, LibreOffice Calc or a text editor, then saved as **CSV UTF-8**. The application currently supports CSV, not native `.xlsx` workbooks.

### Import students (HOD → Students)

Required headers: `name,roll_no,class_name,semester`  
Optional header: `email`

```csv
name,roll_no,class_name,semester,email
Aditya Agarwal,CSAI101,CSAI,3,aditya@example.com
Aditya Silu,CSAI102,CSAI,3,aditya.silu@example.com
```

Each row creates a student record and an individual student account. Roll numbers must be unique. Semester must be between 1 and 8.

### Import marks (Teacher → Marks entry)

Required headers: `roll_no,subject_code,marks`

```csv
roll_no,subject_code,marks
CSAI101,SE301,86
CSAI101,DBMS301,91
CSAI102,SE301,78
```

The roll number and subject code must already exist. Marks must be numeric and between zero and that subject's maximum marks. Existing marks for the same student and subject are updated.

### Export files

- **Attendance export:** `attendance_export.csv` — roll number, student, date and attendance status.
- **Marks export:** `/api/export` (`grade_report_export.csv`) — roll number, student, class, semester, subject code, subject, marks and maximum marks.

Student accounts cannot export class-level CSV files.

---

## 6. Grade calculation

For a student with marks entered in every subject:

`Percentage = (Total marks obtained ÷ Total maximum marks) × 100`

The project currently uses this sample scale:

| Percentage | Grade |
|---:|:---:|
| 90 and above | A+ |
| 80 to below 90 | A |
| 70 to below 80 | B |
| 60 to below 70 | C |
| 50 to below 60 | D |
| Below 50 | F |

The status remains **Pending** until marks are entered for every subject currently in the subject catalogue. This is a configurable, project-defined example and **not JECRC's official grading policy**. Confirm the official grading and assessment rules with the faculty before any academic use.

---

## 7. Technical architecture

```text
HOD / Teacher / Student browser
              │
              ▼
 HTML5 + CSS3 + JavaScript interface
              │  JSON / HTTP requests
              ▼
 Python 3 standard-library HTTP server
              │
              ▼
         SQLite database
              │
   ┌──────────┼───────────────────┐
   ▼          ▼                   ▼
Students   Academic records   User accounts
           marks, subjects,   role (hod/teacher/student),
           attendance,        assigned subject,
           assessments,       student link
           scores, remarks
```

### Technology components

- **Python standard library:** local HTTP server, request handling, JSON, validation, CSV generation and application logic.
- **SQLite:** relational persistence in `grade_report.db`.
- **HTML5/CSS3/JavaScript:** responsive interface, role-specific navigation, forms, tables and theme switching.
- **Windows BAT + PowerShell:** first-run portable Python setup and launch.

### Main database tables

| Table | Purpose |
|---|---|
| `sections` | Section cohorts `(class_name, name, semester)` and optional `cc_teacher_id`. |
| `students` | Student identity, roll number, class, semester, optional email, and `section_id`. |
| `users` | Login username, PBKDF2-HMAC-SHA256 salted password hash, role (`hod`, `teacher`, `student`), full name, and optional linked `student_id`. |
| `teacher_assignments` | Many-to-many `(teacher_id, subject_id, section_id)` assignments. |
| `subjects` | Subject code, subject name and maximum marks. |
| `marks` | One main mark per student–subject pair. |
| `attendance` | One attendance status per student and date. |
| `assessments` | Assignment title, subject, maximum marks and due date. |
| `assessment_scores` | Individual student score for an assignment. |
| `remarks` | Student/HOD feedback entries (term, strengths, improvement areas and comments). |
| `timetable_slots` | Section weekly schedule (`section_id, day 0–5, period, subject_id, teacher_id, room`). |
| `timetable_meta` | Per-section `published` flag, configurable `period_timings` JSON, `updated_by`, `updated_at`. |
| `timetable_files` | History of uploaded official timetable files (`uploads/timetables/`). |

---

## 8. Validation and test coverage

The backend checks the role for HOD-only, teacher-only and student-scoped operations, validates required fields, enforces unique usernames, student roll numbers and subject codes, and checks marks against the subject/assignment maximum. The student data endpoints filter records using the authenticated account's linked student ID.

Isolated application-level integration checks were run against a copy of `grade_report.db` in a temporary directory verifying:

- Idempotent migration on existing `grade_report.db` and automatic PBKDF2-HMAC-SHA256 hash upgrade on login.
- Offline bundled `.woff2` font serving from `/static/fonts/`.
- Bug A: HOD assigning multiple `(subject, section)` pairs to a teacher via `/api/teachers` and `/api/teacher-assignments`.
- Bug B: Student lists returned sorted by section (`Unassigned` last), case-insensitive `LOWER(name)`, and `roll_no`.
- Timetable permissions: CC teacher can edit, publish, and upload official PDFs for their section; non-CC teacher receives `403`.
- Conflict detection: scheduling the same teacher in two sections at the same day and period returns `409 Conflict`.
- Student isolation: a student in Section B cannot fetch Section A's timetable or uploaded file (`403`).

This is an application-level integration check, not a formal penetration test, independent security audit or a claim of production readiness.

---

## 9. Data storage, privacy and known limitations

- Academic data is stored in **`grade_report.db`** inside the project folder. Back up this file before replacing, moving or reinstalling the project.
- The bundled database has no student records. It contains the sample subjects listed above.
- The local server binds to `127.0.0.1` and is intended for a supervised demonstration on one computer, not public internet or multi-user institutional deployment.
- Login sessions are stored in memory and are cleared when the server stops.
- Passwords are currently hashed with unsalted SHA-256 for demonstration purposes. This is not an appropriate production password-storage scheme.
- Student initial passwords follow a predictable name-based convention; there is no self-service password reset/change feature.
- The application does not currently include HTTPS, audit logging, automated database backup, cloud hosting, native XLSX import/export, institutional SSO or integration with JECRC systems.
- Assignment scores are displayed separately and are not yet included in the main subject-grade calculation.
- Analytics use simple thresholds (attendance below 75%; completed grade percentage below 50%) and do not use machine learning or make decisions on behalf of faculty.
- Only enter records you are authorized to use. For a live institutional deployment, obtain institutional approval and implement stronger authentication, password reset, secure transport, persistent session controls, audit logs, backup/restore and appropriate privacy controls.

### Future scope

- Secure password hashing (for example, a modern password KDF), password-change/reset and credential onboarding.
- HTTPS, persistent session management, audit trails and controlled multi-user hosting.
- Scheduled backup and restore, stronger import validation and XLSX/PDF reporting.
- Configurable grading and weighted assignments aligned with the approved academic policy.
- More detailed cohort/semester analytics and faculty-reviewed intervention tracking.
- Approved integration with institutional student information systems.

---

## 10. Project files

| File/folder | Purpose |
|---|---|
| `server.py` | Python backend, SQLite schema/migration, authentication, role checks, validation, calculations, APIs and CSV routes. |
| `grade_report.db` | Local SQLite database. |
| `static/index.html` | Login screen and application pages. |
| `static/style.css` | Layout, responsive styling and dark theme. |
| `static/app.js` | Browser-side API calls, forms, tables and rendering. |
| `RUN_PROJECT.bat` | Recommended Windows launcher. |
| `setup_and_run.ps1` | Downloads portable Python on first run and starts the server. |
| `RUN_GRADE_REPORT_SYSTEM.bat` | Backward-compatible launcher shortcut. |
| `docs/Synopsis.md` | Project synopsis and module summary. |
| `docs/Test_Cases_and_Demo.md` | Test cases, integration checklist and live demo script. |
| `diagrams/` | DFD and UML diagrams in SVG format. |

**Project status:** Working local academic prototype for demonstration and evaluation. It is not an official college ERP or a production-secure institutional platform.
