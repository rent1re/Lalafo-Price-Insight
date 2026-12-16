FROM python:3.12-slim AS api
WORKDIR /srv/backend
RUN apt-get update \
    && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/*
COPY backend/requirements.txt .
COPY ml/requirements.txt /srv/ml/requirements.txt
RUN pip install --no-cache-dir -r requirements.txt -r /srv/ml/requirements.txt
COPY backend/app app
COPY ml/train.py /srv/ml/train.py
# All versioned CSVs, so DATASET can switch between demo.csv and listings.csv.
COPY ml/data /srv/ml/data
ENV PORT=8000
EXPOSE 8000
# Container hosts (Render, Railway) pass the port in PORT.
CMD ["sh","-c","exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]

FROM api AS test
COPY backend/requirements-dev.txt .
RUN pip install --no-cache-dir -r requirements-dev.txt
COPY backend/tests tests
CMD ["python","-m","pytest","-q"]

# Hosts build the last stage by default, so the production image comes last.
FROM api AS prod
COPY backend/start.sh /srv/backend/start.sh
CMD ["sh","/srv/backend/start.sh"]
