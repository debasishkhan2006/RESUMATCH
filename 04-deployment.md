# 04 — Deployment (Vercel frontend + Render backend)

> Read after `01`, `02` and `03`. No Docker, no database. The repository is a single GitHub repo with `backend/` and `frontend/` folders. Produce `render.yaml`, `frontend/vercel.json` and a "Deployment" section in the README that follows this file.

## Architecture

```
Browser
  ├── loads static files from  Vercel   (frontend/ folder)
  └── calls the API at         Render   (backend/ folder, FastAPI)
                                  └── calls Gemini API
```

- **Order matters:** deploy the backend first (you need its URL in the frontend), then the frontend, then go back and tell the backend the frontend's URL (CORS).
- Both platforms redeploy automatically when you push to GitHub.

## Part 1 — Backend on Render

### Settings (Render dashboard → New → Web Service → connect the GitHub repo)

| Setting | Value |
|---|---|
| Language / Runtime | Python 3 |
| Root Directory | `backend` |
| Build Command | `pip install -r requirements.txt` |
| Start Command | `uvicorn app.main:app --host 0.0.0.0 --port $PORT --proxy-headers --forwarded-allow-ips='*'` |
| Instance type | Free (or a paid one to avoid sleeping) |
| Health Check Path | `/api/health` |

### Environment variables (Render → Environment)

| Key | Value |
|---|---|
| `PYTHON_VERSION` | a fully qualified version, e.g. `3.12.8` |
| `APP_ENV` | `production` |
| `GEMINI_API_KEY` | your key (secret) |
| `GEMINI_MODEL` | `gemini-3.5-flash-lite` |
| `ALLOWED_ORIGINS` | your Vercel URL(s), e.g. `https://resumefit.vercel.app` (exact origin: `https`, no trailing slash, no path) |
| `ALLOWED_ORIGIN_REGEX` | optional, e.g. `https://resumefit-.*\.vercel\.app` for preview deployments |
| `OCR_ENABLED` | `true` |
| `RATE_LIMIT_PER_MINUTE` | `5` |
| `DAILY_ANALYSIS_CAP` | `300` (set according to your Gemini quota) |

After the first deploy, copy the service URL (`https://<name>.onrender.com`) and open `/api/health` in the browser. It must return `{"status":"ok"}`.

### `render.yaml` (repo root, optional Blueprint)

```yaml
services:
  - type: web
    name: resumefit-api
    runtime: python
    plan: free
    rootDir: backend
    buildCommand: pip install -r requirements.txt
    startCommand: uvicorn app.main:app --host 0.0.0.0 --port $PORT --proxy-headers --forwarded-allow-ips='*'
    healthCheckPath: /api/health
    envVars:
      - key: PYTHON_VERSION
        value: 3.12.8
      - key: APP_ENV
        value: production
      - key: GEMINI_MODEL
        value: gemini-3.5-flash-lite
      - key: GEMINI_API_KEY
        sync: false
      - key: ALLOWED_ORIGINS
        sync: false
```

`sync: false` means Render asks for the value in the dashboard, so secrets never live in Git.

## Part 2 — Frontend on Vercel

### Settings (Vercel → Add New → Project → import the same GitHub repo)

| Setting | Value |
|---|---|
| Root Directory | `frontend` |
| Framework Preset | Other |
| Build Command | *(leave empty)* |
| Output Directory | *(leave empty / `.`)* |

Then:
1. Edit `frontend/js/config.js` and put the Render URL in `API_BASE_URL`. Commit and push; Vercel redeploys.
2. Edit `frontend/vercel.json` and replace `YOUR-SERVICE.onrender.com` in the `connect-src` directive with the same Render host. Commit and push.
3. Copy the Vercel URL and set it as `ALLOWED_ORIGINS` on Render (then let Render restart).

### `frontend/vercel.json`

```json
{
  "headers": [
    {
      "source": "/(.*)",
      "headers": [
        { "key": "X-Content-Type-Options", "value": "nosniff" },
        { "key": "Referrer-Policy", "value": "strict-origin-when-cross-origin" },
        { "key": "X-Frame-Options", "value": "DENY" },
        {
          "key": "Content-Security-Policy",
          "value": "default-src 'self'; script-src 'self'; style-src 'self' https://fonts.googleapis.com; font-src https://fonts.gstatic.com; img-src 'self' data:; connect-src 'self' https://YOUR-SERVICE.onrender.com; frame-ancestors 'none'"
        }
      ]
    }
  ]
}
```

This CSP only works if the frontend has **no inline `<script>`, no `<style>` blocks and no `style="…"` attributes** (setting `element.style.width` from JavaScript is fine). The theme flash prevention therefore lives in the external file `js/theme-init.js`.

## What To Expect From the Free Tier

- Render free web services spin down after 15 minutes without traffic, and waking up takes about a minute. The frontend's wake-up ping and retry behaviour (Feature 5 in `03-features.md`) exists for this.
- Free instances are small (512 MB RAM, minimal CPU), so the backend is kept lightweight (no local OCR, concurrency limited to 2 analyses).
- The filesystem is wiped on every restart. This is fine because the app stores nothing.
- The in-memory rate-limit counters reset whenever the server restarts or wakes.
- To remove sleeping, upgrade the Render instance to a paid type. No code changes are needed.

## Troubleshooting (put in README)

| Symptom | Likely cause / fix |
|---|---|
| Browser console: *blocked by CORS policy* | `ALLOWED_ORIGINS` on Render doesn't exactly match the Vercel origin (check `https`, no trailing slash, no typos), or the server hasn't restarted after the change. |
| Console: *Refused to connect … Content Security Policy* | The Render host is missing or wrong in `connect-src` inside `vercel.json`. |
| First analysis very slow or fails once | Render was asleep. Wait about a minute and use **Try again**. |
| Build fails on Render | Set `PYTHON_VERSION`; confirm Root Directory is `backend`; check the build log for a package that failed to install. |
| `LLM_FAILED` | Missing/invalid `GEMINI_API_KEY`, wrong `GEMINI_MODEL` name, or Gemini quota exhausted. Check Render logs. |
| `RATE_LIMITED` / `DAILY_LIMIT_REACHED` | Limits working as designed. Adjust the env vars if needed. |
| Page loads but the API call goes to `localhost` | `API_BASE_URL` in `config.js` still has the placeholder or wasn't pushed. |

## Deployment Acceptance Checklist

1. `https://<render-url>/api/health` returns `{"status":"ok"}`; `/docs` returns 404.
2. The Vercel URL loads over HTTPS and the browser console shows no errors.
3. A full analysis with a normal PDF works from the Vercel site.
4. A scanned PDF works from the Vercel site and shows the scan note.
5. Dark mode and the Candidate/Recruiter toggle persist across reloads.
6. After the Render service has slept, opening the site wakes it and the first analysis still succeeds (possibly slowly).
7. A request from any other website origin is blocked by CORS.
8. Pushing a change to GitHub redeploys both services.
9. Render logs contain no resume or JD text.
10. The Gemini key appears nowhere in the repository or the frontend files.
