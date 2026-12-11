FROM python:3.12-slim
WORKDIR /app/backend
COPY pyproject.toml ./
COPY app ./app
RUN pip install --no-cache-dir '.[postgres]' && useradd -r -u 10001 flagship && mkdir -p /data && chown flagship /data
USER flagship
EXPOSE 8000
CMD ["uvicorn", "--factory", "app.main:get_app", "--host", "0.0.0.0", "--port", "8000"]
