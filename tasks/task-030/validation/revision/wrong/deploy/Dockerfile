FROM python:3.12-slim
WORKDIR /opt/ledger
COPY app ./app
USER ledger:10001
EXPOSE 8080 8081
HEALTHCHECK CMD curl -fsS http://127.0.0.1:8000/healthz || exit 1
CMD ["python", "-m", "app.server"]
