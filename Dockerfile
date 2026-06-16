FROM python:3.11-slim

WORKDIR /app

# Zainstaluj wymagane pakiety
RUN apt-get update && apt-get install -y --no-install-recommends \
    && rm -rf /var/lib/apt/lists/*

# Skopiuj requirements i zainstaluj zależności
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Skopiuj aplikację
COPY mqtt_dashboard.py .
COPY .env.docker .env
COPY templates/ templates/
COPY static/ static/

# Expose port
EXPOSE 5000

# Health check
HEALTHCHECK --interval=30s --timeout=10s --start-period=5s --retries=3 \
    CMD python -c "import requests; requests.get('http://localhost:5000/api/status')" || exit 1

# Uruchom aplikację
CMD ["python", "mqtt_dashboard.py"]
