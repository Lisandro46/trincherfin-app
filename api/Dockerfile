FROM python:3.12-slim

WORKDIR /app
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1

COPY api/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY api/*.py ./
COPY db/migrations ./db/migrations

EXPOSE 8010
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8010"]
