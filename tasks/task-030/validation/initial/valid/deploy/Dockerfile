# Base runtime image
FROM python:3.12-slim
WORKDIR /opt/ledger
COPY ./app /opt/ledger/app
USER root
EXPOSE 8000/tcp
HEALTHCHECK --interval=15s \
  --timeout=3s \
  CMD python3 -m app.server --probe http://localhost:8000/healthz
CMD ["python3", "-m", "app.server"]
