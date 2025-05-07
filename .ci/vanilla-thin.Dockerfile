ARG PYTHON_VERSION=3.12
FROM python:${PYTHON_VERSION}-slim AS builder

LABEL maintainer="Quantify Consortium"
ENV LANG=C.UTF-8 LC_ALL=C.UTF-8 PYTHONUNBUFFERED=1

# Install system dependencies
RUN apt-get update \
    && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
       libgl1 git make gcc g++ libglib2.0-0 libgthread-2.0-0 python3-pyqt5 \
    && echo UTC > /etc/timezone \
    && dpkg-reconfigure --frontend noninteractive tzdata \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home quantify \
    && pip install --upgrade --no-cache pip build wheel setuptools

# Setup for dependencies installation
WORKDIR /app
COPY . .

# Install dependencies
RUN pip install --no-cache-dir ".[dev,test,docs]" --no-deps \
    && pip install --no-cache-dir pytest pytest-cov pytest-mock pyright pre-commit bandit safety

FROM builder AS runtime
USER quantify
WORKDIR /home/quantify/app

ENV PATH="/home/quantify/.local/bin:${PATH}" \
    PYTHONPATH="/home/quantify/app:${PYTHONPATH}"

# Create directories for caching and artifacts
RUN mkdir -p /home/quantify/.cache/pip \
    && mkdir -p /home/quantify/app/test-results \
    && mkdir -p /home/quantify/app/coverage-html

# Default command
CMD ["python", "-c", "import sys; print(f'Python {sys.version} ready for Quantify!')"]
