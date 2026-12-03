FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY concert_app ./concert_app
COPY migrations ./migrations
COPY wsgi.py .

EXPOSE 5000

CMD ["sh", "-c", "flask db upgrade && gunicorn --bind 0.0.0.0:${PORT:-5000} wsgi:app"]

# CMD ["gunicorn", "--bind", "0.0.0.0:5000", "wsgi:app"]
