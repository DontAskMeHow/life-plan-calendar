FROM python:3.12-slim

WORKDIR /app

COPY server.py ./
COPY health_store.py ./
COPY static ./static
COPY data/calendar.example.json ./data/calendar.example.json

EXPOSE 8902

ENV LIFE_PLAN_DATA=/app/data/calendar.json

CMD ["python3", "server.py", "--host", "0.0.0.0", "--port", "8902"]
