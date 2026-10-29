FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN apt-get update && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-eng ffmpeg espeak-ng fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/* \
    && pip install --no-cache-dir -r requirements.txt && useradd --create-home crm
COPY requirements-aws.txt .
RUN pip install --no-cache-dir -r requirements-aws.txt
COPY app ./app
COPY fixtures ./fixtures
RUN mkdir -p /data/objects /data/models && chown -R crm:crm /data /app
USER crm
ENV PYTHONUNBUFFERED=1 APP_ENV=local OBJECT_ROOT=/data/objects
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log", "--no-proxy-headers"]
