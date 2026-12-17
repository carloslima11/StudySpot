FROM python:3.12-slim

WORKDIR /app

RUN addgroup --system app && adduser --system --ingroup app app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

USER app

EXPOSE 5000

CMD ["gunicorn", "--workers", "1", "--threads", "4", "--access-logfile", "-", "--bind", "0.0.0.0:5000", "app:create_app()"]
