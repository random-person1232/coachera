# Coachera*

**A coach, not just a generator.** Coachera builds a personalized, week-by-week
study plan for any goal — then works alongside you to actually finish it:
check-ins, progress tracking, and an AI coach that reshapes the schedule when
life happens.

## Architecture

```
planner/
├── frontend/   Next.js 16 + TypeScript + Tailwind v4 + shadcn/ui  → http://localhost:5001
└── backend/    FastAPI + SQLite + DeepSeek API                    → http://localhost:8000
```

- The browser only talks to the Next.js server (same origin); Next proxies
  `/api/*` and `/uploads/*` to the FastAPI backend (see
  `frontend/next.config.ts`), so there is no CORS and nothing host-specific to
  edit when deploying. Server-Sent Events stream the coach's replies.
- SQLite lives in `backend/data/coachera.db` (auto-created, git-ignored).
- **Accounts**: email + password (no email verification yet). The backend
  hashes passwords with PBKDF2 (stdlib only) and issues an opaque bearer token
  backed by a `sessions` table; the SPA stores it in `localStorage` and sends
  `Authorization: Bearer <token>` on every call. Every plan/task/week/chat/
  export endpoint is scoped to its owner — a user only ever sees their own
  plans. Coach notes (the learner profile) are stored per-user, too.

### Flow

1. **Goal** — user enters a learning goal on the landing page.
2. **Intake** — DeepSeek generates 6–8 concrete multiple-choice questions
   (every question also accepts a free-text "Other" answer).
3. **Plan** — answers feed a prompt that produces a progressive weekly
   curriculum: themes, tasks, resources, one mini-project per week, and a
   final-week capstone.
4. **Execute** — plan renders as week cards with check-offs, inline
   editing (add/edit/delete tasks and weeks), and Word (.docx) export.
5. **Coach** — a slide-in chat panel. The AI holds the full plan context and
   uses function calling to surgically edit the plan (shift workload, insert a
   calibration day, mark tasks done) while it talks to you.

## Setup

### First-time install (once)

```powershell
# Backend: virtualenv + deps + API key
cd backend
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
copy .env.example .env   # then put your DeepSeek API key in .env
cd ..

# Frontend deps
cd frontend
npm install
cd ..

# Root launcher (installs `concurrently`, used by `npm run dev` below)
npm install
```

### Run both with one command

From the repo root:

```powershell
npm run dev
```

This starts the FastAPI backend (port 8000) and the Next.js frontend (port 5001)
together, interleaving their logs in one terminal with `[API]` / `[WEB]`
prefixes. Press `Ctrl+C` once to stop both. Then open
**http://localhost:5001**.

> On startup Next.js prints a harmless "inferred your workspace root" warning —
> a side effect of the lockfile that now sits at the repo root. It does not
> affect dev or build. (Setting `turbopack.root` to silence it triggers an RSC
> bug in this Next build, so the warning is left as-is.)

### Run a service on its own

```powershell
npm run dev:backend    # FastAPI only,  port 8000
npm run dev:frontend   # Next.js only,  port 5001
```

## Secrets

The DeepSeek API key lives only in `backend/.env`, which is listed in
`.gitignore` and never committed. `backend/.env.example` documents the shape.
If a key ever leaks (e.g. pasted into a chat), rotate it at
https://platform.deepseek.com.

## API surface (backend)

All `/api/plans*` and `/api/profile` routes require `Authorization: Bearer <token>`.

| Method | Path | Purpose |
| --- | --- | --- |
| POST | `/api/auth/register` | create an account (email + password), returns a token |
| POST | `/api/auth/login` | sign in, returns a token |
| POST | `/api/auth/logout` | revoke the current token |
| GET | `/api/auth/me` | the signed-in user |
| POST | `/api/plans` | create plan, kick off question generation |
| GET | `/api/plans` | list plans with progress |
| GET | `/api/plans/{id}` | full plan (questions, weeks, tasks, progress) |
| POST | `/api/plans/{id}/answers` | submit intake answers, kick off plan generation |
| POST | `/api/plans/{id}/retry` | retry a failed generation step |
| DELETE | `/api/plans/{id}` | delete plan |
| PATCH/DELETE | `/api/tasks/{id}` | edit / remove a task (incl. check-off) |
| POST | `/api/weeks/{week_id}/tasks` | add a task |
| PATCH/DELETE | `/api/weeks/{id}` | edit / remove a week |
| POST | `/api/plans/{id}/weeks` | insert a week |
| GET | `/api/plans/{id}/chat` | chat history |
| POST | `/api/plans/{id}/chat` | talk to the coach (SSE stream, function calling) |
| GET | `/api/plans/{id}/export.docx` | download the plan as a Word file |

## Roadmap

- ~~Real user accounts~~ ✓ email + password (email verification still to come)
- Streak tracking and weekly review rituals
