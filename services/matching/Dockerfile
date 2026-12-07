FROM python:3.13-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONPATH=/app/scripts OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
COPY scripts/matching-requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt fastapi==0.141.1 uvicorn==0.54.0 httpx==0.28.1 joblib==1.6.0
COPY scripts ./scripts
COPY services/matching ./services/matching
USER 65534:65534
CMD ["uvicorn", "services.matching.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
