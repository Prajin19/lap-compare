# The public demo: one race weekend, never online. See README for running the full app in Docker.
FROM python:3.13-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
RUN useradd --no-create-home app && mkdir data && chown app data
USER app
EXPOSE 8021
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s CMD ["python", "-c", "import os, urllib.request as u; u.urlopen(f\"http://127.0.0.1:{os.environ.get('PORT') or 8021}/api/about\", timeout=4)"]
ENTRYPOINT ["python", "-m", "lapcompare", "--host", "0.0.0.0"]
CMD ["--demo"]
