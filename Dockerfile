FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements-attachments.txt .
RUN pip install --no-cache-dir --only-binary=:all: -r requirements-attachments.txt \
 && useradd --create-home --uid 10001 studio \
 && mkdir -p /app/data && chown studio:studio /app/data
COPY symbiosis/ ./symbiosis/
COPY examples/ ./examples/
USER studio
EXPOSE 8765
CMD ["python", "-m", "symbiosis", "--container"]
