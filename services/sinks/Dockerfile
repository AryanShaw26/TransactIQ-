FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONPATH=/app
WORKDIR /app
RUN useradd --create-home --uid 10001 app
COPY services/sinks/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt
COPY services/sinks/app ./app
USER app
CMD ["python", "-m", "app.pg_sink"]
