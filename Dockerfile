FROM node:24-slim AS frontend
WORKDIR /frontend
COPY frontend/package*.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/index.html frontend/tsconfig.json ./
COPY frontend/src ./src
RUN npm run build

FROM python:3.12-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PROAPS_HOSTED=true PROAPS_DB_PATH=/state/proaps.db \
    PROAPS_PUBLIC_ORIGIN=https://proaps.luisfelipe.me
COPY backend/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt && mkdir /state && chown 10001:10001 /state
COPY --chown=10001:10001 backend ./backend
COPY --chown=10001:10001 data/ubs_jardim_do_pequi.json data/busca_ativa_pec_exemplo.csv data/extracao_sus_100_ubs_jardim_do_pequi_ensaio.csv ./data/
COPY --from=frontend --chown=10001:10001 /frontend/dist ./frontend/dist
USER 10001:10001
EXPOSE 8000
CMD ["python", "-m", "uvicorn", "backend.main:app", "--host", "0.0.0.0", "--port", "8000"]
