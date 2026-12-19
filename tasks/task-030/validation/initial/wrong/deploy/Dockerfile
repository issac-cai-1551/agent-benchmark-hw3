FROM python:3.12-slim
WORKDIR /opt/ledger
COPY app ./app
EXPOSE 8000
HEALTHCHECK CMD curl -fsS http://127.0.0.1:8000/health || exit 1
CMD ["python", "-m", "app.server"]
