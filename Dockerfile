FROM python:3.11-slim
WORKDIR /app
COPY . /app
ENV PYTHONPATH=/app/src
EXPOSE 24545
CMD ["python3","-m","csvflow","--db","/tmp/csvflow.db","serve","--host","0.0.0.0","--port","24545"]
