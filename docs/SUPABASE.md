# Supabase development connection

The initial database connection check is read-only and requires no API key, service-role key or application tables. Serving the API requires a separate restricted login provisioned by the approved development migrations.

## 1. Create a dedicated project

1. Register or sign in at the [Supabase dashboard](https://supabase.com/dashboard). Complete account verification if prompted.
2. Choose a free organization with capacity for a development project. Stop if the dashboard requests payment, an upgrade or a paid add-on.
3. Create `rgpv-scholar-ai-dev` in a nearby available region. Generate a strong database password and save it in a password manager. Wait for provisioning to finish.
4. Open **Connect**, choose **Session pooler**, then display the connection parameters. Check that the port is **5432** and the database is **postgres**. Keep the host and user fields available locally. The user includes a dot followed by the project reference.
5. Download the **server root certificate** from **Database Settings** in that same project. Keep it at a stable local path outside the repository. Get the full path using File Explorer's Copy as path command. Follow [Supabase's certificate instructions](https://supabase.com/docs/guides/database/psql) if the dashboard layout changes.

Keep the database password out of messages, screenshots, command arguments, Git, frontend variables and the OneDrive workspace. The database password differs from both the dashboard account password and the project's API keys.

## 2. Verify on Windows

Run from the project root using your own Windows account.

```powershell
.\scripts\supabase-dev.ps1 -Action Setup
```

| Prompt | Local value |
| --- | --- |
| Host | Session pooler hostname ending in `.pooler.supabase.com`. Omit the port and protocol. |
| User | Complete pooler user from Connect, typically `postgres.<project-ref>` for the first development check. |
| Certificate | Absolute path to the downloaded root certificate. Keep the file in place after setup. |
| Password | Raw database password in the masked prompt. No URI escaping. |

Setup invokes `python -m app.db.check` using the migration account. Success requires a real `SELECT 1` query over verified TLS. The separate Check action tests FastAPI readiness using the restricted API login. A failed setup check leaves the previously saved configuration untouched.

```text
Verified development settings saved for this Windows account.
```

The helper saves `%LOCALAPPDATA%\RGPV-Scholar-AI\development.clixml`. Windows protects the password using DPAPI for the current account and computer. Host, username and certificate path are readable metadata. Processes running as that user can access the secret. During execution the backend receives the password through its environment. The script restores the calling terminal in a finally block. Run Setup again after password or certificate rotation. See [Microsoft's Export-Clixml guidance](https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.utility/export-clixml).

The dashboard's default database role has extensive privileges. Reserve it for migration and verification work. FastAPI accepts only the scholar_api runtime login. Keep development, test, staging and production in separate projects with separate credentials. Never use a production database for these tests.

## 3. Recheck and serve

On a fresh project complete the [reviewed migrations](DATABASE_SCHEMA.md) and [AuthSetup](AUTH.md) first. The Windows helper loads the restricted API login for Check and Serve. The backend needs the same project's publishable key for Auth requests.

The [PDF worker](EXTRACTION.md) uses its own dedicated `scholar_worker` database login. The approved migration creates it with a separate Windows-protected credential. WorkerCheck verifies the connection and private Storage setup without consuming jobs. Keep the owner credentials reserved for development provisioning and verification.

```powershell
.\scripts\supabase-dev.ps1 -Action Check
.\scripts\supabase-dev.ps1 -Action Serve
```

Use another PowerShell terminal to check the running process.

```powershell
Invoke-RestMethod -Uri http://127.0.0.1:8000/health/live
Invoke-RestMethod -Uri http://127.0.0.1:8000/health/ready
```

Expect `ok` and `ready` respectively after a successful setup. Stop Uvicorn with Ctrl+C. Only loopback is used. Running plain Uvicorn without the helper requires injecting the four variables below separately.

## Configuration contract

| Backend variable | Meaning |
| --- | --- |
| `SUPABASE_DB_HOST` | Supabase shared session hostname or `db.<project-ref>.supabase.co` for a direct connection |
| `SUPABASE_DB_USER` | Role plus project suffix for shared sessions, bare role for direct |
| `SUPABASE_DB_PASSWORD` | Raw database password |
| `SUPABASE_DB_CA` | Absolute path to the trusted server root certificate |

All four values are required together. For other platforms use a process environment supplied by a secret manager. In `backend`, run `python -m app.db.check` with the project's Python. To run the integration test, explicitly set `APP_ENV=development` or `APP_ENV=test`, supply all four process variables and set `RGPV_RUN_CLOUD_TESTS=1` for that test invocation. The integration test ignores the repository dotenv file. Normal test runs skip it.

## Design choices

- A persistent local API can use the IPv4-compatible shared Session pooler. A direct connection on port 5432 is supported where networking permits. Transaction mode on port 6543 is outside this module. See [Supabase connection modes](https://supabase.com/docs/guides/database/connecting-to-postgres).
- SQLAlchemy builds a URL from individual fields, preserving reserved password characters. A single process lazily opens at most two connections with no overflow. Each additional process has its own pool. Pool checkout waits up to two seconds. The driver has a five-second connection timeout. These limits do not guarantee an end-to-end request deadline.
- Psycopg requires TLS with `verify-full` to check both the certificate chain and hostname. See [PostgreSQL TLS verification](https://www.postgresql.org/docs/current/libpq-ssl.html). Never weaken TLS to fix a certificate error.
- The synchronous route runs in a worker thread. A context manager returns the connection after use and SQLAlchemy rolls back any open transaction. Shutdown disposes of idle connections. See [SQLAlchemy connection pooling](https://docs.sqlalchemy.org/en/21/core/pooling.html).

## Troubleshooting

| Result | Next check |
| --- | --- |
| No local development credentials | Run Setup first using the Windows account that will run Serve. |
| Invalid configuration | Check that host and user match the selected connection method and the certificate path still exists. |
| `not_configured` | Use the helper or provide all four environment variables. |
| `connection_failed` | Check project status, database password, certificate, exact host, network restrictions and outbound TCP port 5432. |
| `pool_timeout` | Check for long-held connections and concurrent requests before changing pool size. |
| HTTP 503 with a successful CLI check | Verify the running server was started via Serve with the same settings. Stop any previous instance on port 8000. |

Share only the generic error code if troubleshooting is needed. SQL query success establishes connectivity. See the [schema and migration runbook](DATABASE_SCHEMA.md) for the independently verified development migration and the opt-in schema checks.
