FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONPATH=/app/packages:/app/services/scorer
WORKDIR /app
RUN useradd --create-home --uid 10001 app
COPY services/scorer/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt
COPY packages/transactiq_core ./packages/transactiq_core
COPY ml ./ml
COPY ML_Model_Artifcats ./ML_Model_Artifcats
COPY services/scorer/rules.yaml ./services/scorer/rules.yaml
COPY services/scorer/app ./services/scorer/app
USER app
CMD ["python", "-m", "app.worker"]
