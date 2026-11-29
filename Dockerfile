# The original image was python:buster (Debian 10, end of life) and did not
# install boto3 at all, so the container could not start the producer.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

COPY requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt

COPY main.py /app/main.py

# Run as an unprivileged user.
RUN useradd --create-home --uid 10001 producer
USER producer

ENTRYPOINT ["python", "-u", "/app/main.py"]
