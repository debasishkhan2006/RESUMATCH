# RESUMATCH

RESUMATCH compares a **resume** (`.pdf` or `.docx`) against a **job description** (pasted text or `.pdf` / `.docx` / `.txt`) and returns a structured fit report:

1. Match percentage (0–100%) and verdict band (`Strong Fit`, `Good Fit`, `Partial Fit`, `Not a Fit`)
2. Matched skills with evidence from the resume
3. Missing skills (`required` vs `preferred`)
4. Weaknesses for the target role
5. Final verdict tailored to **Candidate** or **Recruiter**

The app is completely **stateless**: no database, no accounts, no history, and no files saved to disk or logged. Scanned PDFs and image-based DOCX files are automatically read using Gemini OCR as a fallback when normal text extraction finds too little readable text.

## Repository Layout

```
RESUMATCH/
├── backend/         # FastAPI API (deployed on Render)
│   ├── app/
│   │   ├── main.py
│   │   ├── config.py
│   │   ├── schemas.py
│   │   ├── errors.py
│   │   ├── limits.py
│   │   ├── routers/analysis.py
│   │   ├── services/
│   │   │   ├── file_validation.py
│   │   │   ├── text_extraction.py
│   │   │   ├── ocr.py
│   │   │   ├── llm.py
│   │   │   └── scoring.py
│   │   └── prompts/
│   │       ├── analysis_system_prompt.md
│   │       └── ocr_prompt.md
│   ├── requirements.txt
│   └── .env.example
├── frontend/        # Static HTML/CSS/JS site (deployed on Vercel)
│   ├── index.html
│   ├── vercel.json
│   ├── css/
│   └── js/
├── render.yaml
└── README.md
```

## Run Locally

### Backend

```bash
cd backend
python -m venv .venv
source .venv/bin/activate     # Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -r requirements.txt
cp .env.example .env          # add your GEMINI_API_KEY
uvicorn app.main:app --reload --port 8000
```

Verify health: open `http://localhost:8000/api/health` → `{"status":"ok"}`.

### Frontend (second terminal)

```bash
cd frontend
python -m http.server 5500
```

Open `http://localhost:5500`.

## Environment Variables (`backend/.env`)

See `backend/.env.example` for all options:

| Variable | Description | Default |
|---|---|---|
| `APP_ENV` | `development` or `production` (hides `/docs`, `/redoc`, `/openapi.json` in production) | `development` |
| `GEMINI_API_KEY` | Google Gemini API key (backend only, never commit) | *(required)* |
| `GEMINI_MODEL` | Gemini model used for analysis | `gemini-3.5-flash-lite` |
| `OCR_ENABLED` | Enable Gemini OCR fallback for scanned PDFs/DOCX | `true` |
| `OCR_MODEL` | Optional model override for OCR (defaults to `GEMINI_MODEL`) | *(empty)* |
| `OCR_MAX_PAGES` | Max PDF pages sent to OCR | `10` |
| `OCR_MAX_IMAGES` | Max embedded DOCX images sent to OCR | `6` |
| `OCR_MIN_CHARS` | Minimum readable chars before triggering OCR | `150` |
| `MAX_UPLOAD_MB` | Maximum size per uploaded file | `5` |
| `ALLOWED_ORIGINS` | Comma-separated exact CORS origins (never `*`) | `http://localhost:5500,http://127.0.0.1:5500` |
| `ALLOWED_ORIGIN_REGEX` | Optional regex for preview origins | *(empty)* |
| `RATE_LIMIT_PER_MINUTE` | Per-IP rate limit on `/api/analysis` | `5` |
| `RATE_LIMIT_PER_DAY_PER_IP` | Per-IP daily analysis cap (in-memory) | `30` |
| `DAILY_ANALYSIS_CAP` | Global daily analysis cap (in-memory) | `300` |

## Deployment (Render backend + Vercel frontend)

Deploy the backend **first**, then the frontend, then update CORS on the backend.

### 1. Backend on Render

Create a new Web Service from your GitHub repo (or use `render.yaml` as a Blueprint):

- **Language / Runtime:** Python 3
- **Root Directory:** `backend`
- **Build Command:** `pip install -r requirements.txt`
- **Start Command:** `uvicorn app.main:app --host 0.0.0.0 --port $PORT --proxy-headers --forwarded-allow-ips='*'`
- **Health Check Path:** `/api/health`
- **Plan:** Free (or paid to avoid idle sleeping)

Set these environment variables in Render:

- `PYTHON_VERSION`: `3.12.8`
- `APP_ENV`: `production`
- `GEMINI_API_KEY`: your Gemini API key
- `GEMINI_MODEL`: `gemini-3.5-flash-lite`
- `ALLOWED_ORIGINS`: your Vercel URL (exact origin, e.g. `https://resumatch.vercel.app`, no trailing slash)
- `ALLOWED_ORIGIN_REGEX`: optional, e.g. `https://resumatch-.*\.vercel\.app`
- `OCR_ENABLED`: `true`
- `RATE_LIMIT_PER_MINUTE`: `5`
- `DAILY_ANALYSIS_CAP`: `300`

Confirm `https://<your-service>.onrender.com/api/health` returns `{"status":"ok"}` and `/docs` returns `404`.

### 2. Frontend on Vercel

Import the same GitHub repo in Vercel:

- **Root Directory:** `frontend`
- **Framework Preset:** Other
- **Build Command:** *(empty)*
- **Output Directory:** *(empty / `.`)*

Then update two placeholders and push:

1. In `frontend/js/config.js`, replace `https://YOUR-SERVICE.onrender.com` with your Render service URL.
2. In `frontend/vercel.json`, replace `YOUR-SERVICE.onrender.com` in `Content-Security-Policy` (`connect-src`) with your Render hostname.
3. Add your deployed Vercel origin to `ALLOWED_ORIGINS` on Render and redeploy/restart.

## Troubleshooting

| Symptom | Likely cause / fix |
|---|---|
| Browser console: *blocked by CORS policy* | `ALLOWED_ORIGINS` on Render doesn't exactly match the Vercel origin (check `https`, no trailing slash), or Render hasn't restarted after the change. |
| Console: *Refused to connect … Content Security Policy* | The Render host is missing or wrong in `connect-src` inside `frontend/vercel.json`. |
| First analysis very slow or fails once | Render free tier was asleep. Wait about a minute and click **Try again**. |
| Build fails on Render | Set `PYTHON_VERSION`; verify Root Directory is `backend`; inspect the build log for package errors. |
| `Server is busy. Please try again later.` (`LLM_FAILED`) | Missing/invalid `GEMINI_API_KEY`, wrong `GEMINI_MODEL`, Gemini API outage, or quota exhausted. Check Render logs. |
| `Too many requests` / `daily limit` | Rate limits working as designed. Adjust env vars if needed. |
| Page loads but calls `localhost` | `API_BASE_URL` in `frontend/js/config.js` still has the placeholder or wasn't pushed. |

## Exception Handling

All Gemini API failures (missing key, network error, timeout, quota/rate limit, empty/blocked output, or invalid JSON after retry) are caught cleanly and returned as HTTP `503` with:

```json
{ "error": { "code": "LLM_FAILED", "message": "Server is busy. Please try again later." } }
```

The backend never returns stack traces and never logs resume or job description content.
