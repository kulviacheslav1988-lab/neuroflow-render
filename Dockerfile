FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends \
    chromium fonts-dejavu-core fonts-liberation fonts-noto-color-emoji \
    && rm -rf /var/lib/apt/lists/*
ENV CHROME_PATH=/usr/bin/chromium PYTHONUNBUFFERED=1
WORKDIR /app
COPY . /app
EXPOSE 8790
CMD ["sh","-c","python server.py --host 0.0.0.0 --port ${PORT:-8790}"]
