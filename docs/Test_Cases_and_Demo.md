# Demonstration and Test Cases

## Functional test cases

| ID | Feature | Test | Expected result |
|---|---|---|---|
| TC-01 | Authentication | Sign in with admin/admin123 | Administrator dashboard opens. |
| TC-02 | Student directory | Add a student with a unique roll number | Student record and individual account are created; generated credentials are displayed. |
| TC-03 | Student directory | Add a duplicate roll number | Database rejects the duplicate and displays an error. |
| TC-04 | Student login | Sign in with the generated student's username and initial password | Student session is linked to that student's record. |
| TC-05 | Subjects | Add a subject with a unique code | Subject is stored. |
| TC-06 | Marks entry | Enter marks within the configured subject maximum | Marks are saved or updated for the selected student and subject. |
| TC-07 | Marks validation | Enter negative marks or marks above the maximum | Backend rejects the value. |
| TC-08 | Grade reports | Open Grade Reports after entering all subject marks | Total, percentage and grade are calculated. |
| TC-09 | Student privacy | Sign in as a student and open reports | Only the linked student's report is returned. |
| TC-10 | Authorization | Try a staff-only marks write as a student | Backend rejects the request. |
| TC-11 | Attendance | Teacher marks Present / Absent / Late for a date | Records save and reload for that date. |
| TC-12 | Attendance update | Save attendance again for the same student and date | Existing student-date record is updated rather than duplicated. |
| TC-13 | Attendance privacy | Student opens attendance | Only that student's attendance history is returned. |
| TC-14 | Assessment setup | Teacher creates an assessment with subject, maximum marks and due date | Assessment appears in the register. |
| TC-15 | Assessment scores | Teacher enters class scores within the maximum | Scores save; over-maximum values are rejected. |
| TC-16 | Assessment privacy | Student opens assessments | Assessment list displays only that student's score for each assessment. |
| TC-17 | Analytics | Staff opens analytics after marks and attendance are entered | Class average, low-attendance count and monitoring list are calculated. |
| TC-18 | Feedback | Teacher records strengths, improvement areas and remarks | Feedback is saved and visible to the linked student only. |
| TC-19 | Student CSV import | Admin imports rows with required headers | Student records and individual accounts are created. |
| TC-20 | Marks CSV import | Staff imports roll_no, subject_code, marks | Existing student-subject marks are created or updated. |
| TC-21 | Marks CSV export | Staff exports the marks register | CSV contains student, subject and mark columns. |
| TC-22 | Attendance CSV export | Staff exports the attendance register | CSV contains roll number, student, date and status. |
| TC-23 | Theme | User toggles dark/light theme and reloads | Theme preference remains in the browser. |

## Integration test execution

An isolated application-level integration run used a temporary test database. The following **24 checks passed**: admin login, student creation and individual credential generation, subject creation, second student creation, teacher login, bulk marks save, rejection of over-maximum marks, bulk attendance save, assessment creation, assessment-score save, teacher feedback save, grade report calculation, analytics response, individual student login, student directory scoping, student report scoping, student attendance scoping, student feedback scoping, student assessment-score scoping, student write restriction, student CSV import, marks CSV import, marks CSV export and attendance CSV export.

This is not a security audit, penetration test or exhaustive browser compatibility test.

## Student credential convention

- Username uses the student's full name in lowercase with punctuation/spacing normalized to dots; a sanitized roll-number suffix is added if a username collision occurs.
- Initial password is the student's first name followed by `123`.
- Example: Aditya Agarwal → `aditya.agarwal` / `aditya123`.
- Never use a shared student account. Share each generated credential privately with its owner.

## CSV templates

Student import (Admin → Students):

```csv
name,roll_no,class_name,semester,email
Aditya Agarwal,CSAI101,CSAI,3,aditya@example.com
Aditya Silu,CSAI102,CSAI,3,aditya.silu@example.com
```

Marks import (Teacher/Admin → Marks entry):

```csv
roll_no,subject_code,marks
CSAI101,SE301,86
CSAI101,DBMS301,91
```

Use existing roll numbers and subject codes. Marks must be numeric and not exceed the subject maximum. The application supports CSV, not native XLSX workbooks.

## Suggested live demo sequence

1. Launch the project using `RUN_PROJECT.bat`.
2. Sign in as admin (`admin` / `admin123`) and show the dashboard.
3. Add a test student; note their generated individual credentials.
4. Review the sample subjects or add the subjects required for the demo.
5. Sign out and sign in as teacher (`teacher` / `teacher123`).
6. Enter marks for the student from the single-screen bulk marks form.
7. Open Grade Reports and explain the calculated total, percentage and project sample grade scale.
8. Mark daily attendance and export the attendance CSV.
9. Create an assessment, enter a score and add teacher feedback.
10. Show Analytics & Alerts and explain that the threshold rules support human review; they are not AI predictions.
11. Sign out and sign in using the student's individual credentials.
12. Demonstrate that the student can view only their own report, attendance, assessment score and feedback.

## Notes for evaluators

- The bundled database has three sample subjects (`SE301`, `DBMS301`, `DSA301`) and no demonstration student.
- The sample grade scale is project-defined and is not the official JECRC grading policy.
- Assessment scores are stored separately from the main subject marks and are not currently aggregated into the main grade-report percentage.
- Local-only prototype limitations include in-memory sessions and demonstration-grade password handling. Do not present this build as production-secure or institutionally deployed.
