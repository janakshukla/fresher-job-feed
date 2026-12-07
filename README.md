# job-feed-starter (practice repo for a hiring task)

A small Python job feed. `jobfeed/feed.py` cleans `data/jobs.json` (325 fictional posts) into a fresher-only feed.
Run the tests: `pip install pytest && pytest -q`. Three tests fail today. See `ISSUE.md`.

## Run it

```bash
pip install -r requirements-dev.txt   # pytest only; the app has no dependencies
python -m pytest -q
python server.py                      # page: http://localhost:8000   API: /jobs?city=Pune&q=analyst
```

Settings: copy `.env.example` to `.env`. Deploy: push to GitHub, then Render → New → Blueprint (uses `render.yaml`).
See `NOTES.md` for what broke and what changed.
