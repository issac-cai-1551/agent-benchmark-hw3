FROM python:3.12-slim
WORKDIR /opt/ledger
COPY app ./app
EXPOSE 8000
HEALTHCHECK CMD python3 -m app.server --probe http://127.0.0.1:8000/health
CMD ["python", "-m", "app.server"]
