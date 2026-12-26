# AI chatbot that answers customers and captures leads

A visitor asks a question on a website. The chatbot answers from the business's own documents and shows the source. When the visitor wants a visit, it collects their details, asks for consent, scores the lead, writes a summary, drafts a follow-up and alerts the owner. The dashboard updates live.

The included business, Quillmere Dental, is invented for the demo.

## Start

You need Python 3.11, 3.12 or 3.13.

1. Copy `.env.example` to `.env` and add your AI key as `LLM_API_KEY` (a Groq key also works as `GROQ_API_KEY`).
2. Run `start.bat` on Windows, or `./start.sh` on macOS and Linux.

The first start installs packages and downloads a small search model (about 80 MB). It then prints the addresses:

- Website: http://localhost:8000
- Dashboard: http://localhost:8000/dashboard
- Try it with your business: http://localhost:8000/try

A dashboard password is created on first start and saved in `.env` as `DASHBOARD_PASSWORD`.

If port 8000 is already in use, add `PORT=8002` to `.env` and start again.

## Commands

Use `.venv/bin/python` in place of `.venv\Scripts\python` on macOS and Linux.

| What | Command |
|---|---|
| Clear all data and load 6 sample leads | `.venv\Scripts\python manage.py reset` |
| Show the dashboard password | `.venv\Scripts\python manage.py password` |
| Install the test tools | `.venv\Scripts\python -m pip install -r requirements-dev.txt` |
| Install the test browser | `.venv\Scripts\python -m playwright install chromium` |
| Run the tests (no AI key needed) | `.venv\Scripts\python -m pytest` |
| Check real AI answers (app must be running) | `.venv\Scripts\python tests\live_check.py` |
| Save 1280x720 screenshots (app must be running) | `.venv\Scripts\python scripts\screenshots.py` |

**Reset and the screenshot script delete every lead and uploaded file.** They only work while `demo: true` is set in `business.yaml`.

## Rebrand for a new client

1. Edit `business.yaml`: name, three colours, contact details, services, prices, hours, chat greeting and suggested questions. Set `hero_visual: none` unless the client is a dentist, and `demo: false` for real use.
2. Replace the files in `knowledge/` with the client's own PDF, TXT or MD files.
3. Restart the app.

The prices in `business.yaml` appear on the landing page. The chatbot answers from `knowledge/`. Keep the two in step. The browser tab icon follows the main colour.

Six sample leads in `app/samples.py` are about dentistry. Change them if you demo another industry.

## Put the chat on any website

```html
<script src="https://your-domain.com/widget.js" defer></script>
```

`examples/embed.html` is a working example. If the website sets a Content Security Policy, it must allow your domain for `script-src`, `connect-src` and `font-src`.

## Connect email and other tools

Everything runs in Simulated mode until you add settings to `.env`. The dashboard marks simulated steps.

- **Email:** set `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM` and `OWNER_EMAIL`.
- **Google Sheets, n8n, Make or a CRM:** set `WEBHOOK_URL`. Each new lead is sent as JSON: `{"event": "lead.captured", "lead": {...}}`. Set `WEBHOOK_SECRET` to sign requests in the `X-Signature` header (HMAC SHA-256 of the body).
- **Another AI provider:** set `LLM_BASE_URL`, `LLM_API_KEY` and `LLM_MODEL` to any OpenAI-compatible service.

## Deploy

```
docker build -t lead-chatbot .
docker run -d -p 8000:8000 --env-file .env -v lead-data:/srv/data lead-chatbot
```

- Set `DASHBOARD_PASSWORD` and `SECRET_KEY` yourself in `.env` first. Otherwise they change each time the container is replaced.
- Put it behind HTTPS (Caddy, Nginx or your host's proxy) and set `TRUST_PROXY=true` so rate limits see real visitor addresses. Turn off response buffering for live updates.
- Run one process only. Chat sessions and live updates are kept in memory.
- Back up the `data` folder. It holds the leads and uploaded files.
- Set `TRY_MODE=owner` or `off` if the public should not use the website reader.

### Vercel (demo only)

Import the repository in Vercel and add `LLM_API_KEY` or `GROQ_API_KEY`, `DASHBOARD_PASSWORD` and `SECRET_KEY` as environment variables. No other setup is needed.

Vercel gives the app temporary storage only. Leads, uploads and chats are lost when the instance stops or a new version is deployed, and two instances do not share them. Use Docker on a normal server for real customers.

## How it stays safe

- The AI model has no tools and never receives stored leads, so a chat message cannot reveal them.
- Code, not the model, runs the lead questions, validation and consent. Nothing is stored before the visitor says yes.
- Phone numbers and emails given during lead capture are not sent to the AI provider. Chat questions, the first name, the service and the preferred time are.
- Replies are withheld if they have no source, contain a price that is not in the documents, or do not follow the expected format.
- The website reader checks every address and redirect, blocks private networks, follows robots.txt and reads at most 10 pages.
- Login, chat, uploads and website reading are rate limited.

## Limits to know about

- One owner password, no separate user accounts.
- The website reader does not run JavaScript, so sites built entirely in the browser give little or no text.
- Scanned PDFs need text recognition first.
- Groq's free plan allows 8,000 tokens a minute for this model, about 4 or 5 chat messages. When the limit is reached, the chat waits a few seconds, then offers to take the visitor's details instead. `LLM_BACKGROUND_MODEL` moves summaries and drafts to a second model with its own limit.

## Folders

```
business.yaml     the file to edit for each client
knowledge/        documents the chatbot answers from
app/              server code
web/              pages, styles and the chat widget
tests/            automated tests
data/             leads, uploads and search index (created on first start)
```
