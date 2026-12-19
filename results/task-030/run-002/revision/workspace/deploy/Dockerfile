FROM python:3.12-slim
WORKDIR /opt/ledger
RUN groupadd --gid 10001 ledger && useradd --uid 10001 --gid 10001 --no-create-home --shell /usr/sbin/nologin ledger
COPY app ./app
EXPOSE 8080 8081
HEALTHCHECK CMD python -m app.server --probe http://127.0.0.1:8081/readyz
USER ledger:10001
CMD ["python", "-m", "app.server"]
