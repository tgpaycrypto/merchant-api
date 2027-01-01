FROM python:3.13-slim

ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app.py .
COPY static static

RUN useradd --create-home --uid 10001 store && mkdir /data && chown store /data
USER store
ENV DB_PATH=/data/store.sqlite3 PORT=8080
VOLUME /data
EXPOSE 8080

CMD ["python", "app.py"]
