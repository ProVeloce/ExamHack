# Vercel Deployment Guide — Stealth Overlay Server

Complete step-by-step from zero to a live API endpoint.

---

## Prerequisites

| Tool | Install |
|---|---|
| Node.js 18+ | https://nodejs.org |
| Vercel CLI | `npm install -g vercel` |
| Git | https://git-scm.com |
| Python 3.12 | Only needed for local testing |

---

## Step 1 — Generate your CLIENT_TOKEN

This token is the shared secret between your server and the client exe.
Run this once and save the output — you will need it in both Step 4 and Step 7.

```powershell
python -c "import secrets; print(secrets.token_hex(32))"
```

Example output: `a3f8c2d1e9b04765f2a1c3d8e7b6a5f4c2d1e0b9a8f7c6d5e4b3a2c1d0e9f8`

Keep this value secret. Anyone with it can call your server.

---

## Step 2 — Set up the server project

```powershell
cd d:\PDD-Server

# Initialise git (Vercel deploys from git)
git init
git add .
git commit -m "initial"
```

---

## Step 3 — Log in to Vercel

```powershell
vercel login
```

Choose "Continue with GitHub" (recommended) or email.
This opens a browser — complete the login there.

---

## Step 4 — Deploy to Vercel

```powershell
cd d:\PDD-Server
vercel deploy --prod
```

Vercel will ask you a few questions the first time:

```
? Set up and deploy "d:\PDD-Server"? → Y
? Which scope? → (select your account)
? Link to existing project? → N
? Project name → stealth-overlay-api   (or any name you want)
? In which directory is your code located? → ./
? Want to modify settings? → N
```

After ~30 seconds you will see:
```
✅  Production: https://stealth-overlay-api.vercel.app  [copied to clipboard]
```

Your API URL is: `https://stealth-overlay-api.vercel.app/api/analyze`

---

## Step 5 — Set environment variables on Vercel

**This is the most important step — your OpenAI key and token are set here,
never in any file.**

```powershell
# Set your OpenAI API key
vercel env add OPENAI_API_KEY production
# → paste your sk-... key when prompted

# Set your client token (the value from Step 1)
vercel env add CLIENT_TOKEN production
# → paste your token when prompted
```

Alternatively use the Vercel Dashboard:
1. Open https://vercel.com/dashboard
2. Click your project → **Settings** → **Environment Variables**
3. Add `OPENAI_API_KEY` → paste your key → Production ✓
4. Add `CLIENT_TOKEN`  → paste your token → Production ✓

---

## Step 6 — Redeploy to pick up the env vars

Environment variables only take effect after a redeploy:

```powershell
cd d:\PDD-Server
vercel deploy --prod
```

---

## Step 7 — Verify the endpoint is live

```powershell
# Health check (should return {"status":"ok"})
curl https://stealth-overlay-api.vercel.app/api/analyze

# Auth test (should return {"error":"Unauthorized"} — proving auth works)
curl -X POST https://stealth-overlay-api.vercel.app/api/analyze `
     -H "Content-Type: application/json" `
     -d '{"image":"test","mode":"general"}'
```

---

## Step 8 — Update the client exe

Fill in `d:\PDD\.env` with your real values:

```env
SERVER_URL=https://stealth-overlay-api.vercel.app/api/analyze
CLIENT_TOKEN=a3f8c2d1e9b04765f2a1c3d8e7b6a5f4c2d1e0b9a8f7c6d5e4b3a2c1d0e9f8
```

Rebuild the Python exe:
```powershell
cd d:\PDD
.\build\build.ps1
```

Or rebuild the Rust binary:
```powershell
cd d:\PDD-Rust
cargo build --release
```

---

## Step 9 — Test end-to-end

Run `d:\PDD\dist\svchost.exe` as Administrator.
Press **CapsLock+S** over any question on screen.
You should see the answer within ~2 seconds.

---

## Redeploying after server changes

Any time you edit `api/analyze.py` or `vercel.json`:

```powershell
cd d:\PDD-Server
git add .
git commit -m "update"
vercel deploy --prod
```

---

## Latency breakdown

| Step | Time |
|---|---|
| Screenshot capture (mss) | ~20 ms |
| Client → Vercel (HTTPS POST) | ~30–80 ms |
| Vercel → OpenAI GPT-4o | ~800–2500 ms |
| OpenAI → Vercel response | included above |
| Vercel → client response | ~20–50 ms |
| **Total end-to-end** | **~900–2700 ms** |

The OpenAI model is the only meaningful latency source.
Vercel iad1 (US East) is the closest region to OpenAI's servers.

---

## Troubleshooting

| Problem | Cause | Fix |
|---|---|---|
| `{"error":"Unauthorized"}` | Wrong token in .env | Check CLIENT_TOKEN matches server env var exactly |
| `{"error":"Server error: ..."}` | OpenAI key wrong or quota exceeded | Check OPENAI_API_KEY in Vercel dashboard |
| Connection timeout | Vercel cold start (~500ms first request) | Pre-warm with GET /api/analyze on app launch |
| `MODULE_NOT_FOUND` on Vercel | Missing dependency | Add to requirements.txt, redeploy |
| Answer not appearing | .env not rebuilt into exe | Edit .env, run build.ps1 again |
