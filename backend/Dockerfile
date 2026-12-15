FROM python:3.12-slim AS api
WORKDIR /srv/backend
COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/app app
COPY ml/data/demo.csv /srv/ml/data/demo.csv
CMD ["uvicorn","app.main:app","--host","0.0.0.0","--port","8000"]

FROM api AS test
COPY backend/requirements-dev.txt .
RUN pip install --no-cache-dir -r requirements-dev.txt
COPY backend/tests tests
CMD ["python","-m","pytest","-q"]
