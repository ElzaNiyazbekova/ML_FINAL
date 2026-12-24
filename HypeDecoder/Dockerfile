FROM python:3.13-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY requirements-api.txt .
RUN pip install --no-cache-dir -r requirements-api.txt
COPY src/ src/
CMD ["sh", "-c", "python -m src.store && python -m src.review_cache && exec uvicorn src.demo_api:app --host 0.0.0.0 --port 8012 --reload --reload-dir src"]
