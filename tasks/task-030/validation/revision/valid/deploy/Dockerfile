# Hardened non-root runtime image
FROM python:3.12-slim
RUN useradd -u 10001 -m ledger
WORKDIR /opt/ledger
COPY --chown=10001:10001 . /opt/ledger
ENV APP_PORT=8080 ADMIN_PORT="8081"
EXPOSE 8080/tcp
EXPOSE 8081/tcp
USER ledger:10001
HEALTHCHECK --interval=20s \
  # Probe dedicated admin port
  --timeout=4s \
  CMD python3 -m app.server --probe http://localhost:8081/readyz
CMD ["python3", "-m", "app.server"]
