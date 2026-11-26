FROM node:22-bookworm-slim AS frontend
WORKDIR /web
COPY apps/web/package*.json ./
RUN npm ci
COPY apps/web/ ./
RUN npm run build

FROM python:3.12-slim AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt \
    && useradd --uid 10001 --no-create-home sentinel \
    && mkdir /data && chown sentinel /data
COPY apps/__init__.py apps/mcp_server.py apps/
COPY apps/api apps/api
COPY services services
COPY packages packages
COPY --from=frontend /web/dist apps/web/dist
USER sentinel
CMD ["python", "-m", "uvicorn", "apps.api.main:app", "--host", "0.0.0.0", "--port", "8100"]
