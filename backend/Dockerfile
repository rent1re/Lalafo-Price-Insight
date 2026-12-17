# Photo search model (docs/photo-search.md): downloaded and checked here, so the onnx
# package stays out of the API image and the model out of git.
FROM python:3.12-slim AS model
RUN pip install --no-cache-dir "onnx>=1.17,<2"
COPY ml/photo_search/prepare_model.py /tmp/prepare_model.py
# A failed download must not fail the deploy: without the model photo search just stays off.
RUN python /tmp/prepare_model.py /srv/ml/models/mobilenetv2-emb.onnx || mkdir -p /srv/ml/models

FROM python:3.12-slim AS api
WORKDIR /srv/backend
COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/app app
COPY backend/alembic.ini alembic.ini
COPY backend/migrations migrations
COPY backend/start.sh start.sh
# All versioned CSVs: the seed loads demo.csv and listings.csv into the database.
COPY ml/data /srv/ml/data
# Loaded only with PHOTO_SEARCH_ENABLED=true.
COPY --from=model /srv/ml/models /srv/ml/models
ENV PORT=8000
EXPOSE 8000
# Container hosts (Render, Railway) pass the port in PORT.
CMD ["sh","/srv/backend/start.sh"]

FROM api AS test
COPY backend/requirements-dev.txt .
RUN pip install --no-cache-dir -r requirements-dev.txt
COPY backend/tests tests
COPY backend/scripts scripts
CMD ["python","-m","pytest","-q"]

# Hosts build the last stage by default, so the production image comes last.
FROM api AS prod
CMD ["sh","/srv/backend/start.sh"]
