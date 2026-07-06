FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# System deps kept minimal; PyMuPDF ships prebuilt wheels.
COPY requirements.txt ./
RUN pip install -r requirements.txt

COPY . .
RUN pip install -e .

CMD ["python", "-m", "ledgerflow_worker.main"]
