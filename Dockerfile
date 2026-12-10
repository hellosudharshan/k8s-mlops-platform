# ---- stage 1: train the model (needs the training-only packages) ----
FROM python:3.12-slim AS train
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /build
COPY requirements-dev.txt .
COPY app/requirements.txt app/requirements.txt
RUN pip install --no-cache-dir -r requirements-dev.txt
COPY app app
RUN python -m app.train

# ---- stage 2: small runtime image, no training packages, non-root ----
FROM python:3.12-slim AS runtime
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY app/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app ./app
COPY --from=train /build/model ./model
RUN useradd --uid 10001 --create-home api
USER 10001
ENV PYTHONUNBUFFERED=1
EXPOSE 8000
LABEL org.opencontainers.image.source="https://github.com/hellosudharshan/k8s-mlops-platform"
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
