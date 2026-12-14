FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app.py app_logging.py ./
COPY data/ ./data/
COPY services/ ./services/
ENV PYTHONDONTWRITEBYTECODE=1
CMD ["python", "-m", "uvicorn", "app:create_app", "--factory", "--host", "0.0.0.0", "--port", "8080", "--no-access-log", "--lifespan", "off", "--ws", "none", "--limit-concurrency", "24"]
