# Public demo image: one process, mock reviewer by default. Build context = this repo (see .dockerignore).
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PORT=8000
WORKDIR /app

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY prreview ./prreview
COPY bench/__init__.py bench/mock.py bench/mockgw.py ./bench/
COPY bench/data ./bench/data
COPY docs/results/bench-mock.json docs/results/quality-mock.json ./docs/results/

# A fixed non-root user: the process can write nothing outside its own home.
RUN useradd --uid 10001 --no-create-home --shell /usr/sbin/nologin app
USER app

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD python -c "import os,urllib.request; urllib.request.urlopen('http://127.0.0.1:%s/health' % os.environ.get('PORT','8000'), timeout=4)"

# PORT comes from the environment (Render sets it); the app reads it in prreview/web/config.py.
CMD ["python", "-m", "prreview.web"]
