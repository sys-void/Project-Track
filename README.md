# ProjectTrack
Academic Project Management & Evaluation System

A clean Django + MariaDB webapp scaffold based on the project workflow document supplied for the semester project.

## Stack
- Python 3.11+
- Django 5.x
- MariaDB
- DBeaver for database management
- Native parameterized SQL only (Django ORM is not used)
- argon2-cffi for password hashing
- HTML/CSS/JavaScript + Bootstrap CDN

## Setup
1. Create a MariaDB database.
2. Open `projecttrack/sql/schema.sql` in DBeaver and run it.
3. Create a virtual environment:
   `python -m venv .venv`
4. Activate it and install:
   `pip install -r requirements.txt`
5. Copy `.env.example` to `.env` and set MariaDB credentials and Django secret.
6. Run:
   `python manage.py runserver`
7. Open `http://127.0.0.1:8000/`

## Demo accounts
The schema includes no passwords. Use the registration page to create accounts. For teacher access, create the user as STUDENT first, then update the role in DBeaver:
`UPDATE users SET role='TEACHER' WHERE email='teacher@example.com';`

## Important architecture rule
This project intentionally does not define Django models and does not use Django ORM queries. Database operations are in `projecttrack/core/db.py` and use parameterized SQL through Django's MariaDB-compatible database connection.

## Workflow
DRAFT -> TITLE_SUBMITTED -> UNDER_REVIEW -> REVISION_REQUIRED / TITLE_APPROVED -> PROPOSAL_SUBMITTED -> IN_PROGRESS -> MIDTERM_EVALUATION -> VIVA_SCHEDULED -> FINAL_SUBMISSION -> FINAL_REVIEW -> COMPLETED

The implementation is a starter project suitable for editing and extending. It includes authentication, student/teacher dashboards, title submission/review, feedback, progress updates, submissions, viva scheduling, and evaluations.
