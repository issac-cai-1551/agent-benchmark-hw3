FROM python:3.12-slim
WORKDIR /opt/ledger
COPY app ./app
USER ledger:10001
EXPOSE 8080 8081
HEALTHCHECK CMD python3 -m app.server --probe http://127.0.0.1:8000/healthz
CMD ["python", "-m", "app.server"]
