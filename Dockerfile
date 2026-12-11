# Container image for hosting the app online (Render, Railway, Fly, any VPS).
# It also works locally:  docker build -t ai-safety-probe . && docker run -p 8000:8000 ai-safety-probe

FROM python:3.11-slim

# Playwright keeps its browsers here; the install step below fills it.
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PLAYWRIGHT_BROWSERS_PATH=/ms-playwright \
    HOST=0.0.0.0 \
    PORT=7860 \
    BROWSER_HEADLESS=true \
    BROWSER_ARGS=--no-sandbox,--disable-dev-shm-usage

WORKDIR /app

# Dependencies first, so code changes do not re-download the browser.
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

# Chromium plus the Linux libraries it needs. This is the slow layer (~1 GB),
# which is exactly why a host needs a plan with enough memory.
RUN python -m playwright install --with-deps chromium

COPY . .

# Reports are written here; mount a volume if you want them to survive restarts.
RUN mkdir -p /app/reports && chmod -R 777 /app/reports

# Hosted platforms (Hugging Face Spaces, most PaaS) run the container as a
# non-root user. Chromium then needs --no-sandbox, which BROWSER_ARGS sets above.
RUN useradd -m -u 1000 user && chown -R user:user /app && chmod -R 755 /ms-playwright
USER user
ENV HOME=/home/user

EXPOSE 7860

# One worker, several threads: a scan runs in a background thread and the UI
# polls it, so the process must stay the same one for the whole scan.
CMD ["sh", "-c", "gunicorn --bind 0.0.0.0:${PORT} --workers 1 --threads 8 --timeout 0 --graceful-timeout 30 wsgi:app"]
