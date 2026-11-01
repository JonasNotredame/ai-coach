FROM python:3.12-slim@sha256:aa943ce411423c7582288f18707ff66eddcbaeb510502d747a72aeb34f30d159
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY scripts/config.py scripts/storage.py scripts/intervals.py scripts/health.py ./scripts/
ENV PYTHONDONTWRITEBYTECODE=1
ENV AI_COACH_DATA_DIR=/data
CMD ["python", "scripts/health.py", "serve", "--host", "0.0.0.0"]
