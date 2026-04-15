# AISpec Registry Server

The registry server is the central hub of the AISpec ecosystem. It provides:

- **Publisher registration** with JWT-based authentication
- **Inference proxying** — publishers call Claude through this server; end users need zero AI credentials
- **Spec hosting** — upload, search, and download `.aispec` files

The `ANTHROPIC_API_KEY` lives on the registry server only. Publishers pay for their users' installs via a credit balance. End users install specs without ever setting up an API account.

---

## Quick start

### 1. Install dependencies

```bash
cd registry/
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

### 2. Set environment variables

```bash
export ANTHROPIC_API_KEY="sk-ant-..."          # Required
export JWT_SECRET="$(openssl rand -hex 32)"    # Required — generate once, keep secret
export DATABASE_URL="sqlite:///./aispec_registry.db"  # Optional, this is the default
```

> **Tip:** Copy `.env.example` to `.env` and fill in the values, then load it with
> `export $(cat .env | xargs)` or use a tool like `python-dotenv`.

### 3. Run the server

```bash
uvicorn server:app --host 0.0.0.0 --port 8000
```

For production, add `--workers 4` (requires a non-SQLite DATABASE_URL for multi-process safety):

```bash
uvicorn server:app --host 0.0.0.0 --port 8000 --workers 4
```

The interactive API docs are available at `http://localhost:8000/docs` once running.

---

## Environment variables

| Variable | Required | Default | Description |
|---|---|---|---|
| `ANTHROPIC_API_KEY` | Yes | — | Anthropic API key for inference proxying |
| `JWT_SECRET` | Yes | — | Random secret for signing publisher JWTs. Generate with `openssl rand -hex 32` |
| `DATABASE_URL` | No | `sqlite:///./aispec_registry.db` | SQLAlchemy database URL. Use `postgresql://user:pass@host/db` for production |

---

## Switching to PostgreSQL

```bash
export DATABASE_URL="postgresql://aispec:password@localhost:5432/aispec_registry"
```

Tables are created automatically on startup via SQLAlchemy. No migrations needed for a fresh install.

---

## API overview

| Method | Path | Auth | Description |
|---|---|---|---|
| `GET` | `/health` | None | Liveness check |
| `POST` | `/v1/publishers/register` | None | Create publisher account, get JWT |
| `GET` | `/v1/publishers/{publisher_id}/balance` | None | Check credit balance |
| `POST` | `/v1/inference` | Publisher JWT (body) | Proxy inference to Claude |
| `POST` | `/v1/specs/publish` | Publisher JWT (form) | Upload a `.aispec` file |
| `GET` | `/v1/specs/search?q=...` | None | Search published specs |
| `GET` | `/v1/specs/{publisher_id}/{spec_id}` | None | Download a spec file |

Full interactive documentation: `http://localhost:8000/docs`

---

## Publisher workflow

```bash
# 1. Register
curl -X POST http://localhost:8000/v1/publishers/register \
  -H "Content-Type: application/json" \
  -d '{"email": "you@example.com", "publisher_id": "acme", "domain": "example.com"}'

# → save the returned "token" value

# 2. Upload a spec
curl -X POST http://localhost:8000/v1/specs/publish \
  -F "publisher_token=<your-token>" \
  -F "spec_name=my-app" \
  -F "spec_version=1.0.0" \
  -F "description=My application installer" \
  -F "platforms=macos,windows" \
  -F "file=@my-app.aispec"

# 3. Run inference (from an .aispec executor)
curl -X POST http://localhost:8000/v1/inference \
  -H "Content-Type: application/json" \
  -d '{
    "publisher_token": "<your-token>",
    "messages": [{"role": "user", "content": "What platform am I on?"}],
    "system": "You are an install assistant.",
    "max_tokens": 256
  }'
```

---

## Credits

New publishers receive **500 free inference credits** on registration. Each successful inference call deducts 1 credit. Credits are consumed only on successful API calls — errors do not count against your balance.

---

## Storage layout

```
registry/
├── server.py                 ← FastAPI application
├── models.py                 ← SQLAlchemy ORM models
├── auth.py                   ← JWT helpers
├── requirements.txt
├── aispec_registry.db        ← SQLite database (auto-created)
└── specs/                    ← uploaded .aispec files
    └── <publisher_id>/
        └── <spec-name>-<uuid>/
            └── <file>.aispec
```

---

## Docker (optional)

```dockerfile
FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
EXPOSE 8000
CMD ["uvicorn", "server:app", "--host", "0.0.0.0", "--port", "8000"]
```

```bash
docker build -t aispec-registry .
docker run -p 8000:8000 \
  -e ANTHROPIC_API_KEY=sk-ant-... \
  -e JWT_SECRET=your-secret \
  -v $(pwd)/data:/app/data \
  aispec-registry
```

---

## Security notes

- **JWT_SECRET** must be a strong random value. Regenerating it invalidates all existing publisher tokens.
- The `ANTHROPIC_API_KEY` is never returned in any API response.
- Publisher tokens do not expire by default. If a token is compromised, disable the publisher account in the database (`UPDATE publishers SET credit_balance = 0 WHERE publisher_id = '...'`).
- For production, run behind a TLS-terminating reverse proxy (nginx, Caddy, Cloudflare).
- The `/v1/inference` endpoint hard-caps `max_tokens` at 4096 to limit runaway costs.
