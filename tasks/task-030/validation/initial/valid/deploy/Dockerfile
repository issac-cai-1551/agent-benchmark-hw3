# Base runtime image
FROM python:3.12-slim
WORKDIR /opt/ledger
COPY ./app /opt/ledger/app
USER root
EXPOSE 8000/tcp
HEALTHCHECK --interval=15s \
  --timeout=3s \
  CMD curl -fsS http://localhost:8000/healthz || exit 1
CMD ["python3", "-m", "app.server"]
