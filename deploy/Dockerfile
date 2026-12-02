FROM python:3.11-slim
WORKDIR /app
COPY . .
RUN useradd -m appuser && chown -R appuser /app
USER appuser
