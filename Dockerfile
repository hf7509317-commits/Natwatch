FROM python:3.12-alpine
WORKDIR /app
COPY natwatch.py .
ENV NATWATCH_CONFIG=/app/config.json
CMD ["python", "natwatch.py"]
