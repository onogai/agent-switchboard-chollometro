FROM python:3.12-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 HOME=/tmp
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && pip check
COPY chollometro chollometro
COPY LICENSE .
# A restrictive checkout umask must not prevent the runtime UID from reading code.
RUN chmod -R a+rX /app/chollometro && chmod a+r /app/LICENSE
USER 65534:65534
EXPOSE 8777
CMD ["python", "-m", "chollometro.server"]
