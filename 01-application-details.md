# 01 — Application Details

> **Read this file first.** It describes what to build and why. `02-tech-stack.md` covers the technical design, `03-features.md` the detailed feature specs, `04-deployment.md` how to deploy. If anything conflicts, this file wins.

## Your Role

You are a senior full-stack engineer. Build a complete, working, production-quality web application as described across these four files. Do not skip features, do not invent extra features, and leave no placeholders or TODOs in the final code.

## Product Summary

**Working name:** ResumeFit *(rename freely; keep the name in one config constant)*

ResumeFit compares a **resume** with a **job description (JD)** and tells the user how well the candidate fits the role. The user uploads a resume, provides a JD, and gets a structured report in seconds.

## Who Uses It

| Audience | Who | What they get |
|---|---|---|
| **Candidate** | Students and working professionals | Honest, second-person advice: how competitive they are and what to improve. |
| **Recruiter** | Anyone screening a candidate | Third-person, hiring-style assessment: shortlist / interview / reject guidance and what to probe. |

Both use the **same page and the same report**. A simple toggle on the page ("I'm a Candidate / Recruiter") only changes the wording of the verdict. There are **no accounts**.

## The Core Flow

1. User opens the site (one page).
2. User picks **Candidate** or **Recruiter**.
3. User provides:
   - **Resume**: file upload only (`.pdf` or `.docx`).
   - **Job description**: pasted text, or file upload (`.pdf`, `.docx`, `.txt`).
4. User presses **Analyze**.
5. The page shows a report with exactly these five things:
   1. **Match percentage** (0–100%) for the role.
   2. **Matched skills.**
   3. **Missing skills.**
   4. **Weaknesses** of the candidate for this role.
   5. **Final verdict.**
6. User can press **Start new analysis** to clear the page and begin again.

## What This App Is *Not* (Hard Scope Limits)

The application is **stateless**. Do **not** build or add any of these:

- No database of any kind (no MySQL, SQLite, Postgres, Redis, Firebase, etc.).
- No login, sign-up, passwords, sessions or user profiles.
- No chat history, no list of previous analyses.
- No saved/previously uploaded files. Uploaded files are processed **in memory** and discarded; nothing is written to disk and no resume text is logged.
- No payments, admin panel, analytics dashboards, notifications, or resume builder.

Refreshing the page clears the report. That is expected behaviour.

## Hard Input Rules (Non-Negotiable)

**Resume**
- Allowed: `.pdf`, `.docx` only.
- The resume **cannot** be pasted as text. The text box is for the JD only.
- Anything else (jpg, png, txt, doc, zip, etc.) is rejected with exactly:
  **`Please upload the Resume in valid format`**
- **Scanned resumes are supported.** A scanned PDF, or a DOCX whose content is pictures of a resume, is accepted and read automatically with OCR (done through Gemini, see `02-tech-stack.md`). OCR is only a fallback when normal text extraction finds too little text. A standalone image file is still rejected as above. The same applies to JD files (PDF/DOCX).

**Job Description**
- Allowed: pasted text, or file upload in `.pdf`, `.docx`, `.txt`.
- Any other file type is rejected with exactly:
  **`Please upload the Job description in valid format`**

Both checks run in the browser (instant feedback) **and** on the server (real enforcement; it verifies actual file content, not just the extension).

## Architecture in One Picture

```
Browser ──► Frontend: static HTML/CSS/JS  (hosted on Vercel)
   │
   └──fetch──► Backend: FastAPI API        (hosted on Render)
                    │
                    └──► Gemini API  (analysis + OCR for scanned files)
```

- Frontend and backend are **two separate deployments** in one repository (`frontend/` and `backend/`).
- The browser calls the backend directly over HTTPS; the backend allows the frontend's origin via CORS.
- The Gemini API key lives only on the backend.

## Frontend Design Direction

This matters as much as the functionality. **The UI must not look AI-generated.** Think of a calm, well-edited tool made by a small human team, closer to a good note-taking app or a printed report than a SaaS template.

### Avoid (these are the tells)
- Purple/blue/pink gradients, glow effects, glassmorphism, blurred blobs.
- Emoji as icons or decoration; sparkle icons; robot imagery.
- A big hero with a tagline and three feature cards with icons.
- Heavy drop shadows, pill-shaped everything, oversized rounded corners.
- Marketing language ("Supercharge your career with AI!").
- Gratuitous animation, confetti, typing effects, skeleton shimmer everywhere.

### Do
- **Flat, quiet, editorial.** Hairline borders (1px), small corner radius (4–6px), almost no shadows.
- **Warm neutral palette with one restrained accent colour** (deep green suggested). Colour carries meaning (matched / missing / score), not decoration.
- **Typography does the heavy lifting.** A serif for headings and the score (e.g. *Newsreader* or *Source Serif 4*) with a clean sans for UI text (e.g. *IBM Plex Sans*). Generous line-height and spacing.
- **Plain, human microcopy.** "Upload resume", "Paste the job description", "Analyze".
- The page opens straight into the tool. No marketing landing section.

### Layout (single page)

```
┌──────────────────────────────────────────────────┐
│ ResumeFit                              [sun/moon] │
├──────────────────────────────────────────────────┤
│  Compare a resume with a job description.         │
│  One plain sentence explaining what you get.      │
│                                                   │
│  I'm a   (● Candidate)  ( Recruiter )             │
│                                                   │
│  Resume                                           │
│  ┌────────────────────────────────────────────┐  │
│  │ Attach a PDF or DOCX                [Choose]│  │
│  └────────────────────────────────────────────┘  │
│  Job description                                  │
│  ┌────────────────────────────────────────────┐  │
│  │ Paste the job description here…             │  │
│  │                                   [Attach]  │  │
│  └────────────────────────────────────────────┘  │
│  [ Analyze ]     small privacy note               │
│                                                   │
│  ──────────── report appears here ──────────────  │
└──────────────────────────────────────────────────┘
```

- Single centred column, max-width ≈ 720px. Stacked on every screen size (no sidebar, no drawer).
- Must be fully usable at 360px width. Touch targets ≥ 44px.

### The Report (the most important component)

Render the report as a clean document-style card, in this order:

1. **Header line:** candidate name · job title (and company if found).
2. **Score:** a large serif number (e.g. `72%`) beside a thin horizontal bar. Bar colour follows the score band (muted red < 40, amber 40–59, olive/green 60–79, deep green ≥ 80). No speedometer, no donut chart, no neon.
3. **Verdict label** (Strong Fit / Good Fit / Partial Fit / Not a Fit) as a small tag next to the score.
4. **Matched skills:** compact tags; each shows its evidence in a tooltip or expandable line.
5. **Missing skills:** compact tags; "required" vs "preferred" distinguished by style (solid vs outlined).
6. **Weaknesses:** a short plain list.
7. **Final verdict:** 2–4 sentence paragraph plus a one-line recommendation.

Keep it scannable and printable-looking.

## Other Features (small)

- **Light / Dark mode** toggle, remembered across visits.
- **Server wake-up handling**: the free hosting tier sleeps when idle, so the page must handle a slow first request gracefully (see `03-features.md`).

That is the complete feature list.

## Quality Bar

- Works on current Chrome, Edge, Firefox, Safari, and on phones.
- Accessible: semantic HTML, labelled inputs, visible focus states, AA contrast in **both** themes, keyboard operable, `aria-live` for status and errors.
- Every async action shows a clear loading state and a clear failure state.
- No console errors, no hard-coded secrets, no dead buttons.
- No inline `<script>` or inline `<style>` blocks, so a strict Content-Security-Policy can be used (see `04-deployment.md`).

## Deliverables

1. Complete source in the folder structure from `02-tech-stack.md`.
2. `README.md` with local setup, `.env.example`, and deployment steps (Render + Vercel) from `04-deployment.md`.
3. `render.yaml` and `frontend/vercel.json` as specified in `04-deployment.md`.
4. A confirmation that the manual test checklist at the end of `03-features.md` was run.
