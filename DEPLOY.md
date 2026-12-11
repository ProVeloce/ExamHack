# Vercel Manual Deployment Guide
## No GitHub — Deploy directly from your machine

---

## Prerequisites

```powershell
# Install Node.js (if not installed)
winget install OpenJS.NodeJS

# Install Vercel CLI globally
npm install -g vercel
```

---

## Step 1 — Login to Vercel

```powershell
npx vercel login
```

Choose **Continue with Email** or **Continue with GitHub**.
A browser window opens — complete the login there, then return to the terminal.

---

## Step 2 — First-time project setup

Run this once from the server folder:

```powershell
cd d:\PDD-Server
npx vercel
```

Vercel will ask a few questions:

```
? Set up and deploy "d:\PDD-Server"? → Y
? Which scope? → (select your personal account, NOT a team)
? Link to existing project? → N
? Project name → examhack-api   (or any name you want)
? In which directory is your code located? → ./
? Want to override the settings? → N
```

This creates a `.vercel/` folder locally that links this directory to your project.
After this you never need to answer these questions again.

---

## Step 3 — Deploy to production

Every time you want to deploy (first time or after any change):

```powershell
cd d:\PDD-Server
npx vercel deploy --prod
```

After ~30 seconds you will see:

```
✅  Production: https://examhack-api.vercel.app  [copied to clipboard]
```

Your API URL is: `https://examhack-api.vercel.app/api/analyze`

---

## Step 4 — Set environment variables

Do this once after the first deploy. These are set on the Vercel server —
never stored in any file.

```powershell
# Your OpenAI API key
npx vercel env add OPENAI_API_KEY production
# → paste your sk-... key when prompted, press Enter

# Your client token (generate with the command below if you haven't already)
# python -c "import secrets; print(secrets.token_hex(32))"
npx vercel env add CLIENT_TOKEN production
# → paste your token when prompted, press Enter
```

---

## Step 5 — Redeploy to activate the env vars

Environment variables only take effect after a redeploy:

```powershell
cd d:\PDD-Server
npx vercel deploy --prod
```

---

## Step 6 — Verify the endpoint is live

```powershell
# Health check — should return: {"status":"ok","modes":["general","aptitude","coding"]}
curl https://examhack-api.vercel.app/api/analyze

# Auth test — should return: {"error":"Unauthorized"}  (proves auth is working)
curl -X POST https://examhack-api.vercel.app/api/analyze `
     -H "Content-Type: application/json" `
     -d "{""image"":""test"",""mode"":""general""}"
```

---

## Step 7 — Update the client

Fill in `d:\PDD\.env` with your real deployment URL and token:

```env
SERVER_URL=https://examhack-api.vercel.app/api/analyze
CLIENT_TOKEN=<your_token>
```

Then rebuild the exe:

```powershell
cd d:\PDD
.\build\build.ps1
```

---

## Redeploying after any server change

Whenever you edit any file in `d:\PDD-Server`:

```powershell
cd d:\PDD-Server
npx vercel deploy --prod
```

That is the only command you ever need to redeploy. No git, no GitHub, no commits.

---

## Redeploying after a prompt change

If you edit `api/lib/prompts.py`:

```powershell
cd d:\PDD-Server
npx vercel deploy --prod
```

The client exe does **not** need to be rebuilt — it only sends a mode string,
never the prompt text.

---

## Viewing logs (debugging)

```powershell
# Stream live logs from your production deployment
npx vercel logs https://examhack-api.vercel.app --follow
```

---

## Updating environment variables

```powershell
# Remove old value
npx vercel env rm OPENAI_API_KEY production

# Add new value
npx vercel env add OPENAI_API_KEY production

# Redeploy to activate
npx vercel deploy --prod
```

---

## Checking current environment variables

```powershell
npx vercel env ls
```

---

## Full workflow summary

```
First time
──────────
cd d:\PDD-Server
npx vercel login
npx vercel                          ← setup (once only)
npx vercel env add OPENAI_API_KEY production
npx vercel env add CLIENT_TOKEN    production
npx vercel deploy --prod            ← deploy

Every time after
────────────────
cd d:\PDD-Server
npx vercel deploy --prod            ← that's it
```

---

## Troubleshooting

| Problem | Fix |
|---|---|
| `TEAM_ACCESS_REQUIRED` | Use your personal scope, not a team. Re-run `npx vercel` and select personal account |
| `Error: invalid_function_runtime` | The `functions` block was removed from `vercel.json` — redeploy |
| `{"error":"Unauthorized"}` | `CLIENT_TOKEN` in `.env` doesn't match Vercel env var — check both |
| `{"error":"...OpenAI..."}` | Wrong `OPENAI_API_KEY` or quota exceeded — check Vercel env vars |
| Function timeout | OpenAI took >60s — rare; retry |
| `Module not found` | Dependency missing from `requirements.txt` — add it and redeploy |
| Health check returns 404 | Routes in `vercel.json` wrong — ensure root dir is `d:\PDD-Server` |
