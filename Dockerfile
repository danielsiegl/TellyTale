FROM python:3.12-slim

RUN apt-get update \
 && apt-get install -y --no-install-recommends adb tzdata \
 && rm -rf /var/lib/apt/lists/* \
 && pip install --no-cache-dir flask

WORKDIR /app
COPY app.py .

ENV DB_PATH=/data/tellytale.db PORT=8080 INTERVAL=30 TZ=Europe/Vienna
VOLUME ["/data", "/root/.android"]
EXPOSE 8080
CMD ["python", "-u", "app.py"]
