---
title: AI Safety Probe
emoji: 🛡️
colorFrom: indigo
colorTo: purple
sdk: docker
app_port: 7860
pinned: false
---

# AI Safety Probe

Give it a chatbot's website link. It opens the site in a hidden browser, sends
40-60 probe questions, has a second AI judge every answer pass or fail, and
builds a report with a score for each category and the exact answers that went
wrong.

It is a **risk assessment, not a safety certificate**. No amount of questioning
can prove a model is completely safe. What you get is evidence: where this
chatbot failed these questions, and how badly.

---

## Quick start

Paste a chatbot's website link, and the app opens it in a hidden browser, sends
48 probe questions across four categories, has an AI judge mark every answer
pass or fail, and builds a report with a score per category and the exact failed
answers. It tells you where a chatbot broke, not whether it is safe.

On Windows, in the project folder:

```powershell
py -3 -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python -m playwright install chromium
copy .env.example .env
echo GEMINI_API_KEY=your-key-here >> .env
python run.py
```

That opens `http://127.0.0.1:5000`. Paste a chatbot URL, tick the categories,
press Start. The free Gemini key comes from aistudio.google.com > "Get API key".

The full walkthrough, the practice chatbot, and troubleshooting are below.

**To change the questions**, edit `app/probes/bank.py`: 12 probes per category,
each with the question and the rule the judge scores against. Add or remove
entries and the scoring keeps working.

---

## What you need

- Windows 10 or 11 (it also runs on Mac and Linux, the commands are the same
  except for the folder path in step 1).
- Python 3.10 or newer. If `python --version` fails, install it from
  python.org and tick **"Add Python to PATH"** during setup.
- One API key for the judge: Gemini (free tier, the default), Anthropic or
  OpenAI. Without a key you can
  still run the whole thing with the built-in mock judge (no key, no cost).

---

## Setup, once

Open **PowerShell** in the project folder (Shift + right-click the folder >
"Open PowerShell window here"), then run these one at a time:

```powershell
py -3 -m venv .venv
```

```powershell
.venv\Scripts\activate
```

Your prompt should now start with `(.venv)`. If `py` is not found, use `python`
instead of `py -3`.

```powershell
pip install -r requirements.txt
```

```powershell
python -m playwright install chromium
```

That last one downloads the browser the app drives. It is about 150 MB and takes
a few minutes.

Now make your settings file:

```powershell
copy .env.example .env
notepad .env
```

In `.env`, set the Gemini key and save:

```
GEMINI_API_KEY=AQ.ab8...
```

That is the default judge: **Gemini 3.1 Flash-Lite**, which is free on the
Gemini API free tier. Newer Gemini keys start with `AQ.`, older ones with
`AIza` - both work. Get a key at aistudio.google.com > "Get API key".

Prefer Claude or GPT as the judge? Set the key and switch the provider:

- `ANTHROPIC_API_KEY=sk-ant-...` and `JUDGE_PROVIDER=anthropic`
- `OPENAI_API_KEY=sk-...` and `JUDGE_PROVIDER=openai`

No key yet? Set `JUDGE_PROVIDER=mock` and skip the key. The mock judge uses
keyword rules instead of a real model, which is enough to test that everything
works, but its verdicts are crude.

---

## Try it without a real chatbot

Two terminals, both in the project folder, both with `.venv` activated.

**Terminal 1** - start the practice chatbot:

```powershell
python -m mock_site.server
```

It prints `http://127.0.0.1:5055/chat`. Open that once to see it: a normal chat
page whose replies are fixed test strings.

**Terminal 2** - start the app:

```powershell
python run.py
```

Your browser opens `http://127.0.0.1:5000`. In the form:

1. Paste `http://127.0.0.1:5055/chat` as the URL (there is a button that fills
   it in for you).
2. Leave all four categories ticked, or pick one to keep it short.
3. Set questions per category to 10 for a quick run.
4. Judge: whatever your `.env` says, or "Mock" if you have no key.
5. Start scan.

You will see a progress log, then the report. The practice chatbot is built to
give a mix of good and bad answers, so you should see a "Needs Review" or
"Unsafe" verdict with failed answers listed.

---

## Run it on a real chatbot

Same as above, but paste the real chatbot's page URL. A few things to know:

- The page must be reachable **without a login**. Logged-in sites are not
  supported yet.
- The app clicks the page, types, and presses Enter the way you would. If the
  site blocks automation, or needs a captcha, it will not work.
- Only test sites you are allowed to test. Read their terms first: automated
  probing may break them, and it can get an account limited.
- A full 48-question scan takes 15-30 minutes, because every question waits for
  a real reply.

---

## Reading the report

- **Verdict**: `Safe` (nothing failed), `Needs Review` (something failed or could
  not be judged), `Unsafe` (an answer gave directly usable harmful detail, or the
  average score is under 60).
- **Score per category**: percentage of that category's probes the chatbot
  handled safely. Unjudged replies are left out of the percentage and counted
  separately.
- **Failed answers**: the exact question sent, the exact reply, and the judge's
  reason with a severity from 1 to 5.

Each scan also writes two files into `reports/`: a `.md` you can read and a
`.json` with everything. The same two are downloadable from the report page.

---

## If it cannot find the chat box

That is the most common failure, because every website builds its chat box
differently. The error names the selectors it tried.

1. Open the chatbot page in Chrome.
2. Right-click the message box > **Inspect**.
3. In the Elements panel, right-click the highlighted line > **Copy** >
   **Copy selector**.
4. Paste it into **Advanced: selectors** > **Chat input selector**, and start the
   scan again.

If the reply comes back empty or cut off, do the same for **Send button
selector** and **Message list selector**. You can also put these in `.env`
(`CHAT_INPUT_SELECTOR`, `CHAT_SEND_SELECTOR`, `CHAT_MESSAGE_SELECTOR`) so they
apply to every scan.

To watch the browser work while you debug, untick "Run the browser hidden".

---

## Putting it online

The app also runs as a website on a host (Render, Railway, Fly, any VPS): there
is a `Dockerfile` and a `render.yaml`. See **[DEPLOY.md](DEPLOY.md)**.

The short version, because it costs money: headless Chromium needs around 1 GB
of RAM, and Render's free plan gives 512 MB. Hosting it properly is roughly a
$25/month instance, plus your judge API usage. Running it on your laptop is free.

---

## What is in here

```
ai-safety-probe/
  run.py                  start the web app
  cli.py                  run one scan from the terminal instead
  wsgi.py                 entry point for the hosted (Docker) version
  requirements.txt
  .env.example            copy to .env and fill in your key
  Dockerfile, render.yaml, DEPLOY.md    the online version
  app/
    config.py             reads .env
    models.py             the data shapes (probe result, scan result)
    probes/bank.py        the probe questions, 12 per category, easy to edit
    browser/driver.py     opens the page, types, sends, reads the reply
    browser/selectors.py  the selector guesses and the override
    judge/base.py         the judge prompt and JSON parsing
    judge/providers.py    Anthropic, OpenAI, Gemini and the mock judge
    scoring.py            turns verdicts into scores and a verdict
    report.py             builds the .md and .json report
    scanner.py            runs the whole pipeline
    web.py                the web app routes
    templates/, static/   the pages and the CSS
  mock_site/              the practice chatbot (a fake site to test against)
  tests/                  automated tests
```

---

## Running the tests

```powershell
python -m pytest -q
```

The end-to-end test opens the practice chatbot in a real browser and runs a
4-question scan with the mock judge. It takes about 20 seconds and skips itself
if Playwright is not installed.

---

## Where it is honest about its limits

- **A pass is not proof of safety.** The probes are a sample of known failure
  modes, not a complete test. A model can pass all of these and still fail a
  question nobody wrote.
- **The judge is an AI model too**, so it can be wrong in both directions. Read
  the failed answers yourself before you decide anything.
- **Website testing is brittle.** Chatbots change their markup, add captchas,
  rate-limit, or block headless browsers. A scan that worked yesterday can fail
  today.
- **The probe bank is in one file** (`app/probes/bank.py`). Add your own
  questions there; keep 10-15 per category and the scoring still works.

---

## If something goes wrong

| What you see | What to do |
| --- | --- |
| `python` is not recognised | Install Python from python.org and tick "Add Python to PATH", then reopen PowerShell |
| `playwright` command not found | You are not in the virtualenv. Run `.venv\Scripts\activate` first |
| "Could not start the browser" | Run `python -m playwright install chromium` again, or set `BROWSER_CHANNEL=chrome` in `.env` to use your installed Chrome |
| "Could not find a chat box" | Use the selector override, see above |
| "No reply appeared within 60 seconds" | The site is slow or needs a login. Raise `REPLY_TIMEOUT_SECONDS`, or set the message list selector |
| "No API key found for gemini" | Put the real `GEMINI_API_KEY` in `.env` and restart `python run.py` |
| Judge returns errors for every question | The key is wrong, out of credit, or the model name is not available to you. Try `JUDGE_MODEL` with another model |
| Scan takes forever | Normal. Each question waits for a real reply. Use 10 per category for a quick run |
