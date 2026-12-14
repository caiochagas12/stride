FROM node:24.22.1-slim AS frontend
WORKDIR /build
RUN npm install --global pnpm@11.25.0
COPY frontend/package.json frontend/pnpm-lock.yaml ./
RUN pnpm install --frozen-lockfile
COPY frontend/ ./
RUN pnpm build

FROM python:3.15-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 FITNESS_DB_PATH=/data/fitness.db
WORKDIR /app
COPY requirements-lock.txt ./
RUN pip install --no-cache-dir -r requirements-lock.txt \
    && groupadd --gid 10001 stride \
    && useradd --uid 10001 --gid stride --no-create-home stride \
    && mkdir /data && chown stride:stride /data
COPY fitness_agent/ ./fitness_agent/
COPY --from=frontend /build/dist ./frontend/dist
USER stride
EXPOSE 8766
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 CMD ["python", "-c", "import os,urllib.request; req=urllib.request.Request('http://127.0.0.1:8766/api/health',headers={'Host':'127.0.0.1:'+os.environ.get('FITNESS_PUBLIC_PORT','8767')}); urllib.request.urlopen(req,timeout=3).close()"]
CMD ["python", "-m", "uvicorn", "fitness_agent.container:create_container_app", "--factory", "--host", "0.0.0.0", "--port", "8766", "--workers", "1", "--no-proxy-headers", "--no-access-log"]
