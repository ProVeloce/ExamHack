# PDD-Server — Stealth Overlay API

Vercel serverless backend for the Stealth AI Overlay (PDD Demo).

All AI logic, prompts, and the OpenAI API key live here — **nothing sensitive
is stored in the client exe**.

---

## Project Structure

```
PDD-Server/
├── api/
│   ├── analyze.py              ← Vercel entry point (thin router)
│   └── lib/
│       ├── __init__.py
│       ├── auth.py             ← Bearer token verification
│       ├── openai_client.py    ← GPT-4o HTTP/2 session (module-level reuse)
│       ├── prompts.py          ← All 4 mode prompts (never sent to client)
│       └── modes/
│           ├── __init__.py
│           ├── general.py      ← MCQ, T/F, fill-blank, short-answer
│           ├── aptitude.py     ← Quantitative + logical reasoning
│           ├── coding.py       ← Programming challenges (ghost typing)
│           └── thinking.py     ← Auto-escalation for complex problems
├── vercel.json                 ← Vercel config (region, runtime, routes)
├── requirements.txt            ← Python dependencies
├── .env.example                ← Template — copy to .env, never commit
├── .gitignore
├── DEPLOY.md                   ← Step-by-step deployment guide
└── README.md                   ← This file
```

---

## Modes

| Mode | Client Hotkey | Description |
|---|---|---|
| `general` | CapsLock+S | MCQ, true/false, fill-blank, short-answer, definitions, mixed |
| `aptitude` | CapsLock+A | Quantitative aptitude, number series, logical reasoning, data interpretation |
| `coding` | CapsLock+G | Programming problems — returns raw code, activates ghost typing |
| `thinking` | *(auto)* | Escalated internally for complex multi-step problems — never called directly |

---

## API Reference

### `POST /api/analyze`

**Headers**
```
Authorization: Bearer <CLIENT_TOKEN>
Content-Type: application/json
```

**Body**
```json
{
  "image": "<base64-encoded PNG>",
  "mode":  "general" | "aptitude" | "coding"
}
```

**Response 200**
```json
{
  "answer":  "<text or code>",
  "is_code": false,
  "mode":    "GENERAL" | "APTITUDE" | "CODING" | "THINKING"
}
```

**Error responses**

| Status | Body | Cause |
|---|---|---|
| 401 | `{"error":"Unauthorized"}` | Missing or wrong CLIENT_TOKEN |
| 400 | `{"error":"..."}` | Missing image, unknown mode, bad JSON |
| 413 | `{"error":"Image too large..."}` | Base64 image exceeds 1.4 MB |
| 500 | `{"error":"..."}` | OpenAI API failure |

### `GET /api/analyze`

Health check. Returns `{"status":"ok","modes":["general","aptitude","coding"]}`.
Use this to warm up the serverless function on app launch and eliminate
cold-start latency on the first real request.

---

## Environment Variables

Set these in the **Vercel Dashboard → Project → Settings → Environment Variables**.
Never put real values in any file that gets committed to git.

| Variable | Description |
|---|---|
| `OPENAI_API_KEY` | Your OpenAI API key (`sk-...`) |
| `CLIENT_TOKEN` | 64-char hex secret shared with the client exe |

Generate a secure CLIENT_TOKEN:
```powershell
python -c "import secrets; print(secrets.token_hex(32))"
```

---

## Deployment

See **DEPLOY.md** for the full step-by-step guide. Quick version:

```powershell
# 1. Install Vercel CLI (once)
npm install -g vercel

# 2. Login
vercel login

# 3. Deploy
cd d:\PDD-Server
git init && git add . && git commit -m "initial"
vercel deploy --prod

# 4. Set environment variables
vercel env add OPENAI_API_KEY production
vercel env add CLIENT_TOKEN    production

# 5. Redeploy to pick up env vars
vercel deploy --prod
```

---

## Local Testing

```powershell
# Install dependencies
pip install -r requirements.txt httpx[http2]

# Set env vars for local run
$env:OPENAI_API_KEY = "sk-..."
$env:CLIENT_TOKEN   = "your_token_here"

# Run Vercel dev server
vercel dev
```

Test with curl:
```powershell
# Health check
curl http://localhost:3000/api/analyze

# Real request (replace <base64> with an actual screenshot)
curl -X POST http://localhost:3000/api/analyze `
     -H "Authorization: Bearer your_token_here" `
     -H "Content-Type: application/json" `
     -d '{"image":"<base64>","mode":"general"}'
```

---

## Speed Notes

| Optimisation | Where | Effect |
|---|---|---|
| `region: iad1` | vercel.json | Closest Vercel region to OpenAI servers (~10ms less) |
| HTTP/2 keep-alive | openai_client.py | Reuses TCP connection across warm invocations |
| `detail: "low"` | openai_client.py | Fastest image tier — sufficient for text screenshots |
| `detail: "high"` | modes/coding.py | Used for coding only — test cases need pixel-accurate reading |
| Module-level client | openai_client.py | No TCP handshake on warm invocations |
| `temperature: 0.1` | openai_client.py | Minimal token sampling — faster, more deterministic |
| `max_tokens: 1024` | openai_client.py | Caps response length — prevents runaway generation |
| Health check GET | analyze.py | Pre-warm on client startup — zero cold start on first real use |

**Typical end-to-end latency (warm function):**
- Screenshot capture: ~20 ms
- Client → Vercel POST: ~40 ms
- Vercel → OpenAI → Vercel: ~900–2500 ms
- Vercel → client: ~20 ms
- **Total: ~1.0–2.6 s**

---

## Security

- **Bearer token** — `hmac.compare_digest` prevents timing attacks
- **No secrets in code** — `OPENAI_API_KEY` and `CLIENT_TOKEN` are Vercel env vars only
- **No logging** — `log_message` is overridden to suppress all request data
- **Route isolation** — only `/api/analyze` exists; all other routes return 404
- **Security headers** — `X-Frame-Options`, `X-Content-Type-Options`, `Referrer-Policy` on all responses
- **Image size guard** — requests over 1.4 MB base64 are rejected with 413
- **Mode whitelist** — unknown mode strings are rejected with 400

---

## Updating Prompts

All prompts are in `api/lib/prompts.py`. Edit them and redeploy:

```powershell
cd d:\PDD-Server
git add api/lib/prompts.py
git commit -m "update prompts"
vercel deploy --prod
```

The client exe does **not** need to be rebuilt — it only sends a mode string,
never the prompt itself.
