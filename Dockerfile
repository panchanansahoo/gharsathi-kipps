FROM node:24-bookworm-slim AS ui
WORKDIR /frontend
COPY web/package*.json ./
RUN npm ci --no-fund --no-audit
COPY web/ ./
RUN npm run build

FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/ ./backend/
COPY --from=ui /frontend/dist ./web/dist
USER 10001:10001
EXPOSE 8791
CMD ["python","-m","uvicorn","backend.main:app","--host","0.0.0.0","--port","8791"]
