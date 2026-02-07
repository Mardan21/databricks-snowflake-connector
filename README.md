# Databricks ↔ Snowflake Connector

A simple web app to **sync tables from Databricks to Snowflake**. Sign in, add your Databricks and Snowflake credentials in Settings, then select tables and sync with one click. Credentials are stored encrypted per user.

**Use case:** Move data from Databricks (Unity Catalog or Delta Sharing) into Snowflake for analytics, reporting, or data sharing—without writing pipelines.

---

## What you need

- **Python 3.9+** (backend)
- **Node.js 18+** (frontend)
- **PostgreSQL** (user accounts and encrypted credentials)
- **Databricks** workspace with Unity Catalog (or Delta Sharing)
- **Snowflake** account (database, schema, warehouse)

---

## Quick start

### 1. Backend

```bash
cd backend

# Virtual environment
python -m venv venv
source venv/bin/activate   # Windows: venv\Scripts\activate

# Dependencies
pip install -e .

# Environment: copy and edit (required)
# Create a file named .env with at least:
#   DATABASE_URL=postgresql://user:password@localhost:5432/connector_db
#   JWT_SECRET_KEY=<long random string>
#   ENCRYPTION_KEY=<32-byte base64 key, e.g. from: python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())">

# Database
# Create a PostgreSQL database, then:
alembic upgrade head

# Run API (port 3001)
uvicorn connector.definitions:api --host 0.0.0.0 --port 3001
```

### 2. Frontend

```bash
cd frontend

npm install
npm run dev
```

Open **http://localhost:3000**. You should see the connector UI.

### 3. Use the app

1. **Register** (or sign in) with an email and password.
2. Go to **Settings** and add:
   - **Databricks:** workspace URL, personal access token, catalog (e.g. `samples`).
   - **Snowflake:** account, user, password (or token), database, schema, warehouse.
3. On the **dashboard**, pick the active Databricks and Snowflake accounts (if you have more than one), select tables from the tree, and click **Sync**.
4. Synced tables appear under Snowflake; data is written to your chosen database/schema.

---

## How it works

- **Auth:** Email/password stored in PostgreSQL; JWT in httpOnly cookies.
- **Credentials:** Databricks and Snowflake details are encrypted and stored per user in the database. The app never shows or logs raw tokens.
- **Sync:** Backend reads from Databricks (REST/SQL) and writes to Snowflake (connector). Sync uses the credentials you selected on the dashboard. You can have multiple Databricks and Snowflake accounts and switch between them.

---

## Backend environment (.env)

Create `backend/.env` with at least:

| Variable | Required | Description |
|----------|----------|-------------|
| `DATABASE_URL` | Yes | PostgreSQL URL, e.g. `postgresql://user:pass@localhost:5432/connector_db` |
| `JWT_SECRET_KEY` | Yes | Long random string for signing JWTs |
| `ENCRYPTION_KEY` | Yes | Fernet key (base64), e.g. from `Fernet.generate_key().decode()` |
| `REDIS_URL` | No | Redis URL for background jobs; if omitted, sync runs in-process |
| `BACKEND_URL` | No | Used by Next.js to proxy; default `http://localhost:3001` |

Do **not** commit `.env`. The app uses credentials you add in the UI (Settings), not .env, for listing and syncing tables.

---

## Frontend environment

Optional: `frontend/.env.local` with `BACKEND_URL=http://localhost:3001` if the backend is not on that URL.

---

## Project layout

- **backend/** — FastAPI app, auth, encryption, Databricks/Snowflake clients, sync logic.
- **frontend/** — Next.js app, dashboard, Settings, table tree, sync button.
- **backend/migrations/** — Alembic migrations for the database schema.

---

## Troubleshooting

- **500 when loading tables:** Check backend logs; ensure Databricks token and catalog are valid and the SQL warehouse is running if required.
- **“Authentication service unavailable”:** Backend not reachable; ensure it’s running on port 3001 and `BACKEND_URL` (if set) matches.
- **Sync fails (e.g. pandas/pyarrow):** Install backend deps with `pip install -e .` (includes `snowflake-connector-python[pandas]` and `pyarrow`).
- **No tables from Databricks:** In Settings, confirm workspace URL, token, and catalog; use a catalog that exists in your workspace (e.g. `samples` or a Marketplace catalog you created).

---

## License

Use and modify as you like. No warranty.
