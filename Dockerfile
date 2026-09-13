FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    IMMUTABLE_MEMORY_PATH=/data \
    HOST=0.0.0.0 \
    PORT=8000

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY memory_matrix.py main.py Caleon_Immutable_Matrix.py Caleon_Prime_X1.py iss_integration_wrapper.py ./
RUN useradd --create-home --uid 10001 memory \
    && mkdir -p /data \
    && chown -R memory:memory /app /data
USER memory
VOLUME ["/data"]
EXPOSE 8000
CMD ["python", "main.py"]
