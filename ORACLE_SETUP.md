# Running EDU System on Oracle Autonomous Database

This version stores the platform data and every school's data in Oracle. Each school gets its own
Oracle user (its "database"), created automatically when the developer adds the school.

## 1. Prerequisites
- An Autonomous Database (19c or later). Download its **wallet** (Database Connection > Download wallet).
- The **ADMIN** username and password for that database.
- Python 3.11+ on the server.

## 2. Configure the server
Copy `backend/.env.example` to `backend/.env` and fill in:

| Variable | Value |
|---|---|
| `ORACLE_PLATFORM_USER` / `ORACLE_PLATFORM_PASSWORD` | platform owner created in step 3 |
| `ORACLE_USER` / `ORACLE_PASSWORD` | ADMIN (used only to create school users) |
| `ORACLE_DSN` | a service name from the wallet's `tnsnames.ora`, e.g. `edudb_high` |
| `ORACLE_WALLET_DIR` | folder where you unzipped the wallet |
| `ORACLE_WALLET_PASSWORD` | the wallet password you set when downloading it |
| `ORACLE_TABLESPACE` | `DATA` |
| `DB_CREDENTIAL_ENCRYPTION_KEY` | generate once: `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"` |

Keep `.env` out of Git. Do not paste the ADMIN password into chat or tickets; rotate it if it has been shared.

## 3. Create the platform user (once, as ADMIN)
Run this in SQL Developer Web or SQL*Plus, replacing the password:

```sql
CREATE USER EDU_PLATFORM IDENTIFIED BY "Replace-With-A-Strong-Password-1"
  DEFAULT TABLESPACE DATA QUOTA UNLIMITED ON DATA;
GRANT CREATE SESSION, CREATE TABLE, CREATE VIEW, CREATE SEQUENCE,
      CREATE TRIGGER, CREATE PROCEDURE TO EDU_PLATFORM;
```

Put the same username and password into `ORACLE_PLATFORM_USER` and `ORACLE_PLATFORM_PASSWORD`.

## 4. Install and start
```bash
cd backend
python -m venv venv
source venv/bin/activate            # Windows: venv\Scripts\activate
pip install -r requirements.txt
python app.py                       # development: creates the platform tables on first start
```

Production: create the platform tables once, then run gunicorn as before:
```bash
cd backend
python -c "from app import app; from utils.auth import db; app.app_context().push(); db.create_all()"
gunicorn -c gunicorn_conf.py wsgi:app
```

## 5. Create the developer account
Use the existing `backend/create_developer.py`, then sign in at `/developer/login`.

## 6. Add a school
In the developer console, use **Create school**. The backend:
1. creates Oracle user `EDU_SCH_<NAME>` with a generated password and only the privileges a school owner needs,
2. applies `backend/db/tenant_schema_oracle.sql` (72 tables, 87 foreign keys, indexes, checks, triggers),
3. stores the password encrypted, visible to the developer through **Reveal** (audited),
4. creates the first Super Admin.

If any step fails, the Oracle user is dropped again.

## 7. Verify
- `python tests/test_oracle_provisioning.py` passes (no database needed).
- Create a test school. `SELECT COUNT(*) FROM all_tables WHERE owner = 'EDU_SCH_<NAME>';` returns 72 or more.
- Log in with mixed case (for example `Admin@School.COM`). Login is case-insensitive on Oracle now.

## Known limits in this version
- **Bring-your-own-database** (moving a school to its own external server) is MySQL-only and is turned off on Oracle.
- `backend/scripts/migrate_to_tenant_databases.py` and `cleanup_exam_duplicates.py` were written for MySQL and are not ported.
- Text fields are `VARCHAR2(4000)`. Inputs longer than 4000 characters are rejected by the database.
- `tests/test_db_connections.py` is MySQL-specific and is not run on Oracle.
- The MySQL dump is an older snapshot. Column changes made in the models after that dump are applied by `create_all` when a school is created.
