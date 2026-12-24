# SwasthyaAI

**Your Personal Health Companion.**

Type what you ate in English, Hindi, or Hinglish, then review the estimated calories and macros.
Built for Indian food. Each person signs in with Google and sees only their own data.

```
"2 roti, 1 katori dal tadka and a glass of lassi"
        -> Sarvam 105B estimates -> you review and save -> daily totals
```

## Hackathon work

SwasthyaAI builds on a snapshot of my existing Macro Tracker at commit `5b0c07bcdef1aad73984fa4f592f82cf3972f0c3`. The original app already had meal logging, saved portions, daily targets, accounts, and progress tracking. The first hackathon milestone adds Sarvam 105B as the meal parser for the demo, with multilingual input, editable macro estimates, and provider error handling. See the [hackathon checklist](HACKATHON_CHECKLIST.md) for verification and progress.

## How it works

- **FastAPI + HTMX + Tailwind (CDN)**: server-rendered pages, almost no JavaScript.
- **Sarvam 105B** turns your description into validated items with portions and estimated macros (`app/llm.py`, `app/parser.py`). Gemini is available as an alternate provider.
- **You stay in control**: results are editable before saving. Tick "Remember my numbers"
  and that food uses your numbers (scaled by quantity) from then on.
- **Goals are plain maths**, not an LLM (`app/targets.py`, Mifflin-St Jeor).
- **Progress page** (`/progress`): a weight log with a trend chart, a 14-day calorie chart, and a plain-English
  "am I on track?" verdict. The verdict compares your last 7 *full* days of eating with your daily target (today is
  left out because it's unfinished) and needs at least 3 logged days. If your goal was calculated from body stats it
  also estimates your weekly weight change. The charts are inline SVG made on the server: no chart library.
- **Exercise log** (the Activity section on the home page): pick an activity and minutes, and the calories burned
  are estimated as `MET x your weight (kg) x hours` (typical intensity values in `app/activities.py`), or you can type
  the number from a watch. It's **information only**: the day shows what you burned, and nothing else changes. The
  calorie ring, daily targets and the progress verdict never use it (tests enforce this).
- **Meal reactions**: straight after "Add to log", a banner reacts to the meal in Hinglish. Protein-rich meals
  (at least 30% of calories from protein and 20 g or more) get praise, high-calorie protein-poor meals (500+ kcal,
  under 12% protein) get roasted, and so does the meal that turns the ring red. Hitting the day's protein target is
  celebrated. Roasts tease choices and discipline, never weight or bodies, and never suggest skipping meals (a test
  checks every line). Roast mode is on by default and can be switched off on the Account page. Thresholds and the
  message library live in `app/reactions.py`.
- **Carry-over**: if yesterday went over, today's calorie target is a little lighter to balance it out
  (`app/carryover.py`). Guard rails: it's capped at 15% of your goal, it's worked out from your *base* goal so it never
  snowballs from day to day, it never goes below the safe minimum (1,200 / 1,500 kcal when we know your sex), a day with
  nothing logged counts as nothing, and protein is never reduced. Only the home screen's ring (and the roast that says
  the ring turned red) use the lighter target. The progress verdict and bar colours still judge against your normal
  goal, and the calorie chart marks the lighter days with a small tick. On by default; switch it off on the Account page.
- **Look and feel**: light, dark, or follow-the-device (Account page, plus a quick sun/moon button on the home page).
  The choice is kept in the browser (`app/static/theme.js`, loaded before the page paints so there's no flash). The whole
  site's accent colour is one block of CSS variables, `--brand-*` in `app/static/app.css`: change those and everything
  re-themes. Green is kept for things that mean "good", and amber/rose/blue for the macros and over/under, on purpose.
- **Accounts**: Google sign-in. Every meal, goal and saved food belongs to one user, and every
  query is filtered by the signed-in user (`app/users.py`, `app/deps.py`).
- **SQLite locally, Postgres (Neon) when deployed**: just change `DATABASE_URL`.

## Run it locally

This project's `uv` configuration uses public PyPI for dependencies.

```bash
uv sync
cp -n .env.example .env     # then set SESSION_SECRET and SARVAM_API_KEY
uv run uvicorn app.main:app_factory --factory --reload
# open http://127.0.0.1:8000
```

With no Google credentials set, the login page shows a **dev login**: type any email to sign in as
that person (try two browsers with two emails to see the separation). The dev login is switched off
automatically once Google is configured or `COOKIE_SECURE=true`; the route doesn't exist on the live site.

To bring your older local data into your dev account, set `ADMIN_EMAIL=you@example.com` in `.env`
and dev-login with that email: meals saved before accounts existed are handed to it.

The example selects `LLM_PROVIDER=sarvam` and `SARVAM_MODEL=sarvam-105b`. Add a [Sarvam API key](https://indus.sarvam.ai/key-management) to `SARVAM_API_KEY` in `.env`. Keep this file local.

To select Gemini, set `LLM_PROVIDER=gemini` and add a [Gemini API key](https://aistudio.google.com/apikey) to `GEMINI_API_KEY`. Deployments with no provider setting default to Gemini for compatibility. Use `LLM_PROVIDER=sarvam` and `SARVAM_API_KEY` in the host's environment for the hackathon demo.

## Who can join, and limits

| Setting | Effect |
|---|---|
| (default) | Anyone with a Google account can sign up |
| `ALLOWED_EMAILS=a@gmail.com,b@gmail.com` | Invite-only. Takes effect immediately, even for people already signed in |
| `MAX_USERS=20` | New sign-ups are refused once this many accounts exist |
| `AI_LOOKUPS_PER_HOUR=30` | Food lookups per person per hour (`0` = unlimited) |
| `ADMIN_EMAIL` | The account that inherits meals saved before accounts existed |

People can delete their account and all their data from the Account page.

## Set up Google sign-in (one time)

1. Go to https://console.cloud.google.com and create a project (any name).
2. **APIs & Services > OAuth consent screen**: choose **External**, fill in the app name and your email,
   and save. Under **Audience**, publish the app ("In production") so anyone can sign in
   (while it's in "Testing" only emails you add as test users can).
3. **APIs & Services > Credentials > Create credentials > OAuth client ID**:
   - Application type: **Web application**
   - **Authorised redirect URIs**, add both:
     - `https://YOUR-SITE.onrender.com/auth/google/callback`
     - `http://localhost:8000/auth/google/callback` (only if you want real Google login locally)
4. Copy the **Client ID** and **Client secret**. They go in Render's environment (below), never in git.

The redirect URI must match your site's address exactly. If you change the site's URL later, update it
here and in `PUBLIC_URL`.

## Install on your phone

Open the live site once, then:
- **iPhone (Safari):** Share button, then *Add to Home Screen*.
- **Android (Chrome):** menu (three dots), then *Install app* / *Add to Home screen*.

It opens full screen like an app. It's still the website underneath, so it needs internet. On iPhone the
installed app keeps its own login and saved draft, separate from Safari, so you sign in once inside it.

Icons are drawn by `scripts/make_icons.py` (`python scripts/make_icons.py` regenerates them).

## Tests

```bash
uv run pytest
```

The LLM and Google are faked in tests, so they're free and offline.

## Project layout

| File | Job |
|---|---|
| `app/targets.py` | Pure maths: body stats -> daily targets |
| `app/parser.py` | Prompt + validation of the LLM's answer |
| `app/llm.py` | The one function that talks to Gemini |
| `app/google_auth.py` | Talks to Google for sign-in |
| `app/users.py` | Guest list, user cap, adopting old data, deleting accounts |
| `app/progress.py` | The on-track verdict and weekly estimate (pure maths, no database) |
| `app/charts.py` | Chart geometry for the Progress page (pure maths) |
| `app/weights.py` | Weigh-ins: validation, saving, history |
| `app/activities.py` | Exercise log: intensity table, calorie estimate, saving |
| `app/reactions.py` | Meal reactions: scoring rules, Hinglish message library, roast-mode setting |
| `app/ratelimit.py` | Per-person AI lookup cap |
| `app/services.py` | Database queries and saved-food logic |
| `app/forms.py` | HTML form -> validated objects |
| `app/web.py`, `app/auth.py`, `app/account.py`, `app/progress_web.py`, `app/activity_web.py` | Routes |

## Deploying (Render + Neon, both free)

1. **Database**: create a free project at https://neon.tech and copy its **direct** connection string
   (turn connection pooling off; `postgresql://...?sslmode=require`).
2. **Code**: push this repo to GitHub.
3. **Google sign-in**: do the section above to get a Client ID and secret.
4. **Web service**: at https://render.com choose *New > Blueprint*, pick the repo. `render.yaml`
   sets everything up; Render asks for: `GEMINI_API_KEY`, `DATABASE_URL`, `GOOGLE_CLIENT_ID`,
   `GOOGLE_CLIENT_SECRET`, `PUBLIC_URL` (your `https://...onrender.com` address), `ADMIN_EMAIL`.
   `SESSION_SECRET` is generated for you.
5. Open the site and sign in with Google.

On an **existing** service, add the new variables under *Environment* before deploying this version
(Render only prompts for new `sync: false` variables when a service is first created).

With `COOKIE_SECURE=true` (set by the blueprint) the app **refuses to start** if the session secret, Google
credentials or `PUBLIC_URL` are missing or malformed, so a misconfigured deploy fails loudly instead of
running open. The log says exactly which setting is wrong, without printing its value.

**Free-tier notes**
- Render's free service sleeps after ~15 min without visitors; the next request then takes ~30-60s (or shows a 502
  while it wakes). The app keeps itself awake: with `KEEP_AWAKE_MINUTES=10` (set in `render.yaml`) it requests its own
  `PUBLIC_URL/healthz` every 10 minutes, which Render counts as traffic. Keep it under 15. Leave it unset (`0`) locally.
  `/healthz` deliberately does not touch the database, so Neon can still sleep.
  Cost: the service now runs all month, ~720 of the 750 free instance hours, which is fine for one service. It only
  works while the app is running; if a deploy or an outage stops it, the next visit wakes it and the pinger restarts.
  (An outside pinger such as UptimeRobot on `/healthz` also works, and can wake it after an outage.)
- New tables (like `users`) are created automatically on start. Changing the shape of an *existing*
  table would need a migration first.

**Dependencies**: deploys install from `requirements.txt` (pinned, public PyPI only).
`uv.lock` is git-ignored because it records whichever package mirror it was created on.
After changing `pyproject.toml`, regenerate with:

```bash
uv export --no-hashes --no-dev --no-emit-project --no-header -o requirements.txt
```
