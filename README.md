# Direct Link (web GUI)

A small Flask web app that wraps the `epdexx_direct` package: paste a shortsync or
index link and get a table of direct stream/download URLs, with copy buttons and a
JSON download. The Python package is included verbatim, so this folder is
self-contained and ready to deploy.

## Run locally

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python app.py
```

Open <http://localhost:5000>. The app reads `PORT` from the environment, so
`$env:PORT = 8080; python app.py` also works.

Use `python app.py` on Windows — gunicorn (used in production) requires Unix and
will not import on Windows. Render runs Linux, so the `startCommand` below works
there.

## Configuration

All settings are optional; `.env.example` lists them with their defaults. Set
them as environment variables in Render's **Environment** section, or in a
local `.env` file if you install `python-dotenv` yourself. `PORT` is injected by
Render and only needs setting for local runs.

## Routes

| Route | Method | Description |
| --- | --- | --- |
| `/` | GET | Web GUI |
| `/api/resolve` | POST | JSON API used by the GUI |
| `/health` | GET | Health check for Render |

Example API request:

```json
{
  "url": "https://shortsync.epdexx.com/go/...",
  "max_depth": 0,
  "referer": "https://shortsync.epdexx.com/",
  "timeout": 20,
  "retries": 2
}
```

The response contains `ok`, `entries` (the same objects as the CLI's `--json`
output), `count`, and `truncated`. Errors are returned as HTTP 400 with an
`error` message.

Options are capped: folder depth `0–3`, timeout `5–30s`, retries `0–3`, and at
most 2000 returned entries. Literal private/loopback/link-local IP targets are
rejected; public hostnames on any domain are allowed.

## Deploy on Render

1. Push this folder to a GitHub/GitLab repository (the root of the repo must
   contain `app.py`, `requirements.txt`, and `render.yaml`).
2. In Render, choose **New → Blueprint** and select the repository. Render will
   read `render.yaml` and create the web service.
3. Alternatively, choose **New → Web Service**, set Runtime to **Python 3**, and
   use:
   - Build command: `pip install -r requirements.txt`
   - Start command: `gunicorn --bind 0.0.0.0:$PORT --workers 2 --threads 4 --timeout 90 app:app`
   - Health check path: `/health`
4. Wait for the deploy to finish and open the Render-provided URL.

Note: Render's free plan puts idle services to sleep. The first request after a
period of inactivity can take up to a minute. Upgrade the plan if you need the
service always warm.

## Tests

```powershell
python -m unittest discover -s tests -v
```

The tests mock the resolver, so they never make network requests.
