# VERITY: privacy-first proof of work

VERITY turns a candidate's resume, a certificate, and a GitHub repository into a verified, tamper-evident skill record. It cross-checks the three sources, gives the candidate a targeted 10-question assessment, and scores each skill with a deterministic rubric.

```
frontend/  React + Vite + TypeScript + Tailwind CSS v4
backend/   FastAPI + SQLAlchemy (PostgreSQL) + LangChain/Ollama multi-agent pipeline
```

## How it works

```mermaid
flowchart LR
  U["Upload resume + certificate, pick repo"] --> GH["Fetch repo via GitHub API"]
  GH --> S["Sentinel (deterministic, no LLM)"]
  S -- QUARANTINE --> Q["quarantined_submissions"]
  S -- CLEAN --> P{{"Parallel"}}
  P --> A1["Agent 1: Resume"]
  P --> A2["Agent 2: Certificate + pyHanko + URL check"]
  P --> A3["Agent 3: GitHub analysis"]
  A1 & A2 & A3 --> N["Name match -> certificate VERIFIED/UNVERIFIED"]
  N --> A4["Agent 4: 10 MCQs (answer key kept server-side)"]
  A4 --> DB1["assessment_sessions"]
  DB1 --> A5["Agent 5: deterministic scores + LLM narrative"]
  A5 --> DB2["candidate_records"]
```

- **Sentinel** enforces the 5 MB limit, checks PDF/PNG/JPG magic bytes, rejects PDFs with JavaScript or launch actions, extracts text with pypdf, and runs prompt-injection rules over the resume, the certificate, and the GitHub README.
- **Scoring** happens in pure Python, per skill: up to 50 points for the assessment, 35 for GitHub evidence (minus 10 if there are red flags), and 15 for a verified certificate, capped at 100. The LLM only writes the one-line description and the limitations.
- **Privacy:** the GitHub OAuth token lives only in server memory behind an HttpOnly cookie. It is never written to the database and is revoked on logout.

## Prerequisites

- Python 3.11+ (tested on 3.13)
- Node.js 20+
- PostgreSQL 14+ (local or hosted)
- [Ollama](https://ollama.com/download)
- A GitHub OAuth App

## 1. PostgreSQL

Pick one option:

**Docker (quickest):**
```powershell
docker run --name verity-postgres -e POSTGRES_PASSWORD=postgres -e POSTGRES_DB=verity -p 5432:5432 -d postgres:16
```
`DATABASE_URL=postgresql+psycopg://postgres:postgres@localhost:5432/verity`

**Native install (Windows):** install from https://www.postgresql.org/download/windows/, then:
```powershell
& "C:\Program Files\PostgreSQL\16\bin\psql.exe" -U postgres -c "CREATE DATABASE verity;"
```

**Hosted (Neon / Supabase / Render / Railway):** create a database and paste its connection string into `DATABASE_URL`. A `postgres://` URL is converted to the psycopg driver automatically. Add `?sslmode=require` if the provider needs it.

Tables are created automatically when the backend starts.

## 2. Ollama

```powershell
ollama serve            # skip if the Ollama desktop app is already running
ollama pull llama3.2:1b
```
Set `OLLAMA_MODEL` to use a different model. Larger models (for example `llama3.1:8b`) produce more reliable 10-question assessments.

## 3. GitHub OAuth App

1. Go to https://github.com/settings/developers, open **OAuth Apps**, and click **New OAuth App**.
2. Set **Homepage URL** to `http://localhost:5173`.
3. Set **Authorization callback URL** to `http://localhost:8000/api/auth/github/callback`.
4. Copy the **Client ID**, generate a **Client Secret**, and put both in `backend/.env`.

## 4. Backend

Before starting, make sure you have:
- **Python 3.11+** and **Node.js 18+**
- **PostgreSQL / Supabase connection URL** (`DATABASE_URL`)
- **Groq** (`GROQ_API_KEY`) and **NVIDIA NIM** (`NVIDIA_API_KEY`) API keys for cloud multi-agent routing
- **GitHub OAuth App** credentials (`GITHUB_CLIENT_ID`, `GITHUB_CLIENT_SECRET`)
- *(Optional)* **[Ollama](https://ollama.com/download)** running locally for automatic fallback or `LLM_MODE=ollama`

### Step 1: Clone the repository

```powershell
git clone https://github.com/5647709-source/Yantranjna-RP4.git
cd Yantranjna-RP4
```

### Step 2: Backend setup & start

**Windows (PowerShell):**
```powershell
Copy-Item backend\.env.example backend\.env
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

**macOS / Linux:**
```bash
cp backend/.env.example backend/.env
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Open `backend/.env` and fill in `DATABASE_URL`, `GROQ_API_KEY`, `NVIDIA_API_KEY`, `GITHUB_CLIENT_ID`, `GITHUB_CLIENT_SECRET`, and `SESSION_SECRET`. Then start the API server:

```powershell
uvicorn app.main:app --reload --host localhost --port 8000
```

Verify the backend at `http://localhost:8000/health` (interactive API docs are at `http://localhost:8000/docs`).

To run the backend test suite (offline, using in-memory SQLite and mocked LLM/GitHub calls):
```powershell
pip install -r requirements-dev.txt
pytest
```

## 5. Frontend

### Step 3: Frontend setup & start

Open a new terminal in the project root (`Yantranjna-RP4`):

**Windows (PowerShell):**
```powershell
Copy-Item frontend\.env.example frontend\.env
cd frontend
npm install
npm run dev
```

**macOS / Linux:**
```bash
cp frontend/.env.example frontend/.env
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173` in your browser (keep `VITE_API_BASE_URL=http://localhost:8000` in `frontend/.env` and use `localhost` rather than `127.0.0.1` so the GitHub OAuth HttpOnly session cookie works across ports).

To create a production build (runs TypeScript type-checking and outputs to `frontend/dist/`):
```powershell
npm run build
```

> Use `localhost` (not `127.0.0.1`) for both the frontend and the backend so the session cookie is shared.

## API

| Method | Path | Description |
|---|---|---|
| GET | `/health` | Health check |
| GET | `/api/auth/github/login` | Redirect to GitHub OAuth (scopes `read:user repo`) |
| GET | `/api/auth/github/callback` | Exchange the code, set the HttpOnly session cookie, redirect to the frontend |
| GET | `/api/auth/github/me` | Auth status, username, and avatar |
| GET | `/api/auth/github/repos` | The signed-in user's repositories |
| POST | `/api/auth/logout` | Clear the session and revoke the token |
| POST | `/api/analyze` | multipart: `resume`, `certificate`, `github_owner`, `github_repo` |
| POST | `/api/submit-assessment` | JSON: `session_id`, `user_answers` (`{"1": "A", ...}`) |
| GET | `/api/candidates` | Recent candidate records |
| GET | `/api/candidates/{id}` | A single candidate record |

If Ollama is unreachable or returns unusable output, the API responds with a 503 or 502 and a clear message. It never substitutes placeholder results.
