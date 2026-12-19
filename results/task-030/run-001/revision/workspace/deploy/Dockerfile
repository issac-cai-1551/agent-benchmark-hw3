FROM python:3.12-slim

WORKDIR /opt/ledger

RUN groupadd --gid 10001 ledger \
    && useradd --uid 10001 --gid ledger --no-create-home --shell /usr/sbin/nologin ledger

COPY app ./app

EXPOSE 8080 8081

HEALTHCHECK --interval=30s --timeout=3s --start-period=5s --retries=3 CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8081/readyz')"

USER ledger:10001

CMD ["python", "-m", "app.server"]
