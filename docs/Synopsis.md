# Grade Report System — College Academic Management System

## Abstract
The Grade Report System is a local, browser-based academic management prototype for organizing student profiles, subjects, marks, attendance, assessments, teacher feedback and grade reports. It provides administrator, teacher and student roles. Teachers can record academic information and review performance summaries, while each student account is linked to an individual student record and can retrieve only that student's academic information. SQLite provides local persistence.

## Problem Statement
Academic records are often maintained across registers and separate spreadsheets. Re-entering marks, tracking attendance, reviewing assessments and preparing student reports can require repetitive manual work and may introduce inconsistent records or calculation errors. A unified application can organize these tasks, validate entries and make student-level information easier to review.

## Objectives
- Maintain student, subject and user records.
- Provide individual student accounts with student-specific report access.
- Allow authorized staff to enter and update subject-wise marks in bulk.
- Validate marks against the maximum marks configured for a subject.
- Calculate total obtained, total maximum, percentage and project-configured grade.
- Record daily attendance as Present, Absent or Late.
- Create assessments and store individual assessment scores.
- Record teacher feedback and improvement areas.
- Provide basic analytics and threshold-based student alerts for faculty review.
- Import student/marks records and export marks/attendance registers using CSV.

## Scope and Roles
- **Administrator:** create/delete student records, add/delete subjects, import students and review all student records.
- **Teacher:** enter/update marks, import marks, mark attendance, create assessments, enter assessment scores, add feedback, review analytics and export CSV registers.
- **Student:** view their own grade report, attendance history, assessment scores and teacher feedback.
- **Boundary:** local single-computer prototype; not integrated with JECRC systems and not intended for public internet deployment.

## Technology Stack
- Python 3 standard library — HTTP server, application logic, validation, JSON and CSV.
- SQLite — local relational persistence.
- HTML5, CSS3, JavaScript — browser interface and client-side rendering.
- Windows batch and PowerShell — project launcher and first-run portable Python setup.

## Functional Overview
1. Administrator signs in and maintains students and subjects.
2. A student account is created and linked to the student's database ID.
3. Teacher selects a student and enters subject marks, or imports marks using the supported CSV format.
4. The backend validates marks against the maximum mark for each subject and saves or updates the student-subject record.
5. The report module calculates totals, percentage and grade when all configured subjects have marks.
6. Teacher can record attendance, create assessments, enter assessment scores and save student-specific feedback.
7. Analytics calculate completed-report class average and identify threshold conditions for human review.
8. Student signs in to view only their own report, attendance, assessment scores and feedback.
9. Authorized staff can export marks and attendance registers as CSV.

## Data Model
- **Students:** id, roll_no, name, class_name, semester, email, created_at.
- **Users:** id, username, password_hash, role, student_id.
- **Subjects:** id, code, name, max_marks.
- **Marks:** id, student_id, subject_id, marks_obtained, updated_at.
- **Attendance:** id, student_id, attendance_date, status, marked_by, updated_at.
- **Assessments:** id, title, subject_id, max_marks, due_date, created_at.
- **Assessment Scores:** id, assessment_id, student_id, marks, updated_at.
- **Remarks:** id, student_id, teacher_id, term, strengths, improvement, comment, updated_at.

Unique constraints prevent duplicate roll numbers, subject codes, student-subject marks, student-date attendance and student-assessment score pairs.

## Grade Rule
Percentage is calculated as total marks obtained divided by the sum of configured maximum subject marks, multiplied by 100. A report remains Pending until marks exist for all subjects in the catalogue. The sample grade scale is A+ ≥90, A ≥80, B ≥70, C ≥60, D ≥50 and F below 50. This is a project-defined example, not the official JECRC grading policy. Assessment scores are currently tracked separately and are not included in the main grade-report percentage.

## Analytics Rules
Attendance percentage treats Present and Late as attended; Absent is not counted as attended. The dashboard flags attendance below 75% or a completed report percentage below 50%. These are simple configurable threshold rules for teacher review, not AI predictions or automated academic decisions.

## Non-Functional Considerations
- Simple responsive browser interface.
- Local persistence using SQLite.
- Input validation, database constraints and role checks.
- Student-level filtering for personal academic data.
- CSV import/export to support spreadsheet workflows.

## Limitations and Future Enhancements
The prototype is local-only, uses in-memory sessions and uses unsalted SHA-256 password hashes with predictable initial student passwords. It has no self-service password reset, HTTPS, audit logging, automated backup, public hosting, native XLSX/PDF export or institutional integration. Future work includes modern password hashing, credential reset, secure hosting, persistent sessions, audit logs, backup/restore, approved grade configuration, weighted assessments, richer analytics and institutional integration.

## Team
Aman Gupta (CSAI-29), Aditya Jain, Aditya Silu, Aditya Agrawal and Ajar Vyas.  
Class Coordinator: Nikita Agrawal.

## Design Diagrams Included
- DFD Context Diagram, Level 0 DFD and Level 1 DFD.
- UML Use Case, Class, Object, Activity, Sequence and Package diagrams.

## Prototype Status
The included application implements student and subject management, individual student login, bulk marks entry/update, mark-range validation, grade report calculation, role-aware views, attendance, assessments and scores, teacher remarks, basic analytics, CSV import/export and local SQLite persistence. It is an academic demonstration prototype, not an official institutional ERP or production-secure service.
