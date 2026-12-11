# Putting the app online

The app runs on your laptop with `python run.py`. This file is for the other
option: hosting it so it opens from any browser, like a normal website.

Read the two warnings first. They decide whether hosting is worth it for you.

---

## Warning 1: the memory a browser needs costs money

The app drives a real Chrome/Chromium in the background. On a server that means
a headless browser, and headless Chromium wants roughly a gigabyte of memory
while it is working.

On Render, the **Free** and **Starter** plans give the container **512 MB of
RAM**. That is usually not enough: the scan starts, Chromium runs out of memory,
and the page either errors or the whole service restarts. The first plan with
2 GB is **Standard, about $25/month**.

So the honest summary: the app is free to run on your own computer, and on a host
it needs a paid instance unless you find a platform whose free tier gives you
1 GB or more. `render.yaml` is set to `plan: standard` for that reason. If you
want to test a smaller plan anyway, change that one line and watch the logs.

## Warning 2: the judge key lives on the server

The judge (Claude, GPT or Gemini) needs your API key. On a host, the key is an
environment variable on that machine, not a file on your laptop. Two rules:

1. Never put the key in the repo. Only in the host's environment variables.
2. Set `APP_PASSWORD`. Without it, anyone who finds the URL can run scans that
   spend your API credit.

---

## Deploy to Render (the path `render.yaml` is written for)

### 1. Put the code on GitHub

In the project folder on your computer:

```bash
git init
git add .
git commit -m "AI safety probe"
```

Then create an empty repository on github.com (no README, no .gitignore), and:

```bash
git remote add origin https://github.com/YOUR-NAME/ai-safety-probe.git
git branch -M main
git push -u origin main
```

`.gitignore` already keeps `.env` and `reports/` out of the repo, so your key
never gets pushed. Check it: `git status` should not list `.env`.

### 2. Create the service

1. Sign in at render.com, then **New > Blueprint**.
2. Connect GitHub and pick the repository. Render reads `render.yaml`.
3. It shows one web service, `ai-safety-probe`, Docker runtime, Standard plan.
   Accept it, or change the plan.
4. It asks for the secret values (`sync: false` in the blueprint):
   - `GEMINI_API_KEY` - your Gemini key (default judge, free tier), and/or
     `ANTHROPIC_API_KEY` / `OPENAI_API_KEY` if you switch provider
   - `APP_PASSWORD` - make up a password, this is the login to the app
5. **Apply**. The first build takes about 10 minutes: it installs Python
   packages and then Chromium plus its Linux libraries, which is around 1 GB of
   image.

### 3. Use it

When the deploy goes green, open the URL Render gives you
(`https://ai-safety-probe-xxxx.onrender.com`). It asks for the password, then
shows the same form you get locally. Paste a chatbot URL, pick categories, start
the scan, and keep the tab open while it runs.

Check it is alive at any time: `https://YOUR-URL/health` returns
`{"ok": true, ...}` without needing the password.

---

## What is different when it is hosted

| Thing | On your laptop | On a host |
| --- | --- | --- |
| Browser | Chrome on your machine | headless Chromium inside the container |
| Speed | fast | slower, more memory-hungry |
| Reports | saved in `reports/` and stay | filesystem is wiped on restart; download the report before you close it |
| Scan history | in memory | in memory, one instance only, lost on restart |
| Idle | always there | free plans sleep after 15 minutes idle and a running scan dies with it |
| Cost | free | the instance, plus your judge API usage |

Two consequences worth planning around:

- **Do not let the tab idle out during a scan.** A sleeping instance kills the
  scan mid-way. On a paid plan that does not happen.
- **Download the report** when it is done (the `.md` and `.json` buttons). The
  copy on disk does not survive a redeploy.

---

## Other hosts

The `Dockerfile` is plain Docker, so anything that runs a container works:

- **Railway / Fly.io / a VPS**: build the image, publish port 7860, set the same
  environment variables (`GEMINI_API_KEY`, `JUDGE_PROVIDER`, `APP_PASSWORD`,
  `HOST=0.0.0.0`). The `CMD` in the Dockerfile already binds the right port.
- **Locally with Docker**, to check the image before you pay for anything:

  ```bash
  docker build -t ai-safety-probe .
  docker run --rm -p 7860:7860 --env-file .env -e HOST=0.0.0.0 ai-safety-probe
  ```

  Then open `http://127.0.0.1:7860`.

---

## Hugging Face Spaces (optional, and not free)

This is the paid alternative, not the default route. Docker Spaces give 16 GB of
RAM and 2 vCPU, which is plenty for headless Chromium, and the image in this
repo already works there: it listens on port 7860, runs as uid 1000, and starts
Chromium with `--no-sandbox --disable-dev-shm-usage` through `BROWSER_ARGS`.

The catch: Hugging Face's own docs say Gradio and Docker Spaces "run on compute
and require a paid plan to create: PRO for personal accounts", and
huggingface.co/pricing lists PRO at 9 USD/month. Only static Spaces are free,
and a static Space cannot run a Python app. Check that page before you commit.

If you do want a Space:

1. Create it at huggingface.co/new-space, SDK = Docker, template = Blank.
2. Spaces read their port from a metadata block at the very top of `README.md`.
   This repo's README does not have one, because it is not a Space by default.
   Add it back for the Space copy:

   ```
   ---
   title: AI Safety Probe
   emoji: 🛡️
   colorFrom: indigo
   colorTo: purple
   sdk: docker
   app_port: 7860
   pinned: false
   ---
   ```

3. Push the files (a Space is a normal git repo):
   `git remote add space https://huggingface.co/spaces/USER/ai-safety-probe`
   then `git push space main` with your Hugging Face token as the password.
4. Settings > Variables and secrets: add `GEMINI_API_KEY` (secret) and
   optionally `APP_PASSWORD` (secret).
5. Watch the build log. It installs Chromium, so the first build takes minutes.
6. The app is at `https://USER-ai-safety-probe.hf.space`.

---

## Environment variables

| Variable | What it does | Example |
| --- | --- | --- |
| `JUDGE_PROVIDER` | which AI scores the replies | `gemini` |
| `JUDGE_MODEL` | override the model name | `gemini-3.1-flash-lite` |
| `GEMINI_API_KEY` | key for the Gemini judge | `AQ.ab8...` or `AIza...` |
| `ANTHROPIC_API_KEY` | key for the Claude judge | `sk-ant-...` |
| `OPENAI_API_KEY` | key for the GPT judge | `sk-...` |
| `APP_PASSWORD` | login for the web page | anything long |
| `BROWSER_HEADLESS` | keep `true` on a host | `true` |
| `HOST` / `PORT` | where the app listens | `0.0.0.0` / `7860` |
| `REPLY_TIMEOUT_SECONDS` | how long to wait for one reply | `60` |
| `REPORTS_DIR` | where report files go | `reports` |

---

## If the deploy misbehaves

| Symptom | Likely cause | Fix |
| --- | --- | --- |
| Build fails at `playwright install` | out of disk or build minutes | retry the build; check the log line it stopped on |
| Service crashes on the first scan | not enough RAM for Chromium | move to the 2 GB plan |
| Scan dies after ~15 minutes idle | instance spun down | keep the tab open, or use a paid plan |
| "No API key found for gemini" | env var missing or placeholder | set the real key in the dashboard, redeploy |
| Report page is empty after a restart | filesystem wiped | that is expected; rescan |
