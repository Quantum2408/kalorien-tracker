FROM python:3.12-slim

WORKDIR /srv
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app /srv/app
ENV PYTHONUNBUFFERED=1 DATA_DIR=/data

EXPOSE 8099
# Keine --proxy-headers: sonst ersetzt uvicorn die Ingress-IP (172.30.32.2) durch die Client-IP aus
# X-Forwarded-For, und die Ingress-Prüfung in main.py lehnt jede Anfrage mit 403 ab.
CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8099", "--no-proxy-headers"]
