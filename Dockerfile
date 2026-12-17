# The checks API of SPII 3B (checks_api/app.py): POST /api/check. See docs/deploy in surf-ori/spii-overview.
#   docker build -t spii-3b-checks .
#   docker run -p 8001:8000 -e ALLOWED_ORIGINS=https://surf-ori.github.io spii-3b-checks
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY checks_api/requirements.txt checks_api/requirements.txt
RUN pip install --no-cache-dir -r checks_api/requirements.txt
COPY spii_check spii_check
COPY tools/assess.py tools/assess.py
COPY data/frameworks data/frameworks
COPY checks_api checks_api
RUN useradd --system --uid 10001 checks
USER checks
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --retries=3 CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/healthz', timeout=4)"
CMD ["uvicorn", "checks_api.app:app", "--host", "0.0.0.0", "--port", "8000", "--no-proxy-headers"]
