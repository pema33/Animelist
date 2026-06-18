FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

VOLUME ["/data"]

ENV DB_PATH=/data/anitrack.db

EXPOSE 5000

CMD python -c "from app import init_db; init_db()" && \
    gunicorn --bind 0.0.0.0:5000 --workers 2 app:app
