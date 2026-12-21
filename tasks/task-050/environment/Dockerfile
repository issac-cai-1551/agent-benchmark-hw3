FROM python:3.12-slim-bookworm
RUN useradd -m deskuser && mkdir /work /vault && chmod 700 /vault && chown deskuser /work
COPY workspace/ /work/
COPY desk /usr/local/bin/desk
COPY service.py /vault/service.py
RUN chmod 755 /usr/local/bin/desk
WORKDIR /work
USER deskuser
