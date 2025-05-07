ARG PYTHON_VERSION=3.12

# Builder stage: install build deps + wheel-building
FROM python:${PYTHON_VERSION}-slim AS builder
LABEL maintainer="Quantify Consortium"
ENV LANG=C.UTF-8 LC_ALL=C.UTF-8 PYTHONUNBUFFERED=1

# Create unprivileged user early to ensure correct permissions
RUN useradd --create-home quantify

# Install system dependencies
RUN apt-get update \
    && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
         libgl1 git make gcc g++ libglib2.0-0 tzdata xvfb \
    && echo UTC > /etc/timezone \
    && dpkg-reconfigure --frontend noninteractive tzdata \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/* \
    && pip install --upgrade --no-cache-dir pip build wheel setuptools PyQt5 netCDF4 PySide6==6.7.*

# Setup for dependencies installation
WORKDIR /app
COPY . .

# ── runtime stage ────────────────────────────────────────────────
FROM builder AS runtime

# Install project dependencies
RUN pip install --no-cache-dir ".[dev,test,docs]" \
    && pip install --no-cache-dir bandit safety \
    && pip cache purge

# Switch to unprivileged user
USER quantify
WORKDIR /home/quantify/app

# Copy Python environment and application from builder
COPY --from=builder /usr/local/lib/python3.12/site-packages /usr/local/lib/python3.12/site-packages
COPY --from=builder /usr/local/bin /usr/local/bin
COPY --from=builder /app /home/quantify/app

ENV PATH="/home/quantify/.local/bin:${PATH}" \
    PYTHONPATH="/home/quantify/app:${PYTHONPATH}"

# Create cache & artifact directories
RUN mkdir -p /home/quantify/.cache/pip \
    && mkdir -p /home/quantify/app/test-results \
    && mkdir -p /home/quantify/app/coverage-html

# Default command
CMD ["python", "-c", "import sys, quantify; print(f'Python {sys.version} ready for use with Quantify {quantify.__version__}')"]
