# University Records System

Flask application for managing university student records, enrollments, grades, user accounts, roles, and security audit events. The project demonstrates server-side role-based and record-level access control.

**Live Demo (Render):** <https://bigassignmentinfosecyes.onrender.com/login>

## Requirements

- Python 3.12 or newer
- Dependencies listed in `source/requirements.txt`

## Run locally

From the repository root, create and activate a virtual environment, then install dependencies:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r source/requirements.txt
```

Set a unique Flask secret before starting the app. The application refuses to start without `SECRET_KEY`.

```powershell
$env:SECRET_KEY = "replace-with-a-random-local-secret"
python source/app.py
```

Open <http://127.0.0.1:5000>. The app initializes the SQLite database and inserts demo data when the configured database has no `users` table. By default, local data is stored in `database/university_records.db`. To use another database file:

```powershell
$env:URS_DB_PATH = "D:\path\to\university_records.db"
python source/app.py
```

> `database/schema.sql` drops and recreates tables. Do not run schema initialization against a database whose data you need to keep.

## Demo accounts

All seeded accounts use password `password` for local demonstration only. Change demo credentials before exposing an instance publicly. One account is intentionally disabled for access-control testing.
| Username | Role(s) | Status |
|---|---|---|
| `admin1` | System Administrator | Active |
| `auditor1` | Security Auditor | Active |
| `registrar1` | Registrar | Active |
| `lecturer_tu` | Lecturer | Active |
| `lecturer_other` | Lecturer | Active |
| `student_phong` | Student | Active |
| `student_quan` | Student | Active |
| `student_khanh` | Student | Active |
| `student_disabled` | Student | Disabled |
| `lecturer_auditor` | Lecturer, Security Auditor | Active |

Users can change their own password from the dashboard. Passwords are stored as bcrypt hashes and cannot be retrieved in plaintext.

## Roles and features

- **Student:** view own grades and update own contact information.
- **Lecturer:** view assigned course rosters and update grades only for assigned courses. Grade updates recalculate `total_score` and `letter_grade`.
- **Registrar:** view student records and create enrollments. Registrars cannot modify grades.
- **Security Auditor:** read audit logs only.
- **System Administrator:** create users, assign/remove roles, and enable/disable accounts. Administrator access does not automatically include academic records.

Protected routes enforce permissions server-side. POST forms require CSRF tokens. Database operations use parameterized queries. HTML output is escaped. Sensitive operations are written to an append-only audit log with password and token redaction.

## Tests

Run the project security test script from the repository root:

```powershell
python tests/test_security.py
```

The script runs 30 security checks covering authentication, authorization, ownership, injection, validation, and audit-log protections. These tests are a standalone script; `pytest` does not discover them as pytest test functions.

## Deploy to Render

The repository-root `render.yaml` defines a Render Blueprint:

- Root directory: `source`
- Build command: `pip install -r requirements.txt`
- Start command: `gunicorn app:app`
- SQLite path: `/var/data/university_records.db`
- Persistent disk mount: `/var/data`

Create or update a Blueprint in Render using the branch containing `render.yaml`. A regular Web Service does not automatically adopt Blueprint settings; review/apply the Blueprint configuration in Render. The SQLite disk keeps database data across deploys, but local database contents and local password changes are not copied to Render. A newly initialized Render database uses the demo accounts from `database/seed-data.sql`.

## Project layout

```text
source/       Flask application, database helpers, audit logger, dependencies
 database/       SQLite schema and seed data
 tests/          Security test plan and executable security tests
evidence/        Screenshots supporting security tests
contribution/    Individual contribution statements
README.md        Setup, operation, testing, and deployment instructions
Requirement.md   Assignment specification
```
