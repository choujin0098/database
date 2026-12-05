# LibriNova Public Library

Flask UI backed by the tables in `library_management.sql`. The app reads the live MySQL catalog and copy availability; it never substitutes demo records when the database is unavailable.

## Run locally

1. Create and activate a Python virtual environment.
2. Install dependencies: `python -m pip install -r requirements.txt`.
3. Initialize the MySQL database with your existing `library_management.sql` file (the app does not execute SQL files).
4. Set connection values in your shell, without placing credentials in source files:

   ```powershell
   $env:DB_HOST = "127.0.0.1"
   $env:DB_PORT = "3306"
   $env:DB_USER = "your_mysql_user"
   $env:DB_PASSWORD = "your_mysql_password"
   $env:DB_NAME = "harbor_library"
   $env:FLASK_SECRET_KEY = "replace-with-a-random-local-secret"
   $env:LIBRARIAN_PASSWORD = "set-a-private-staff-password"
   python app.py
   ```

   Defaults are `127.0.0.1:3306`, user `root`, empty password, database `harbor_library`. Set `FLASK_SECRET_KEY` to a private random value before deployment.

5. Open `http://127.0.0.1:5000`.

## Current scope

The live UI includes all five report screenshot areas: operations dashboard, searchable/filterable/paginated catalog, member registration, circulation checkout, and reservation queue with fine summary reports. The catalog is public; the dashboard and staff actions require staff sign-in. Staff sign-in checks an active `staff.employee_number` in MySQL and a separately configured `LIBRARIAN_PASSWORD` environment variable. Book details and visitor information are also available. Registration, checkout, reservations, and reporting use existing MySQL tables; checkout updates loan and copy state in one transaction. Database connection errors return an explanatory 503 page rather than sample data.

The schema has no password field; the staff password therefore stays in the server environment and is not stored in MySQL. Set a private `FLASK_SECRET_KEY` and `LIBRARIAN_PASSWORD` before running the application. The schema also does not define renewal limits, so loan renewal is not exposed.
