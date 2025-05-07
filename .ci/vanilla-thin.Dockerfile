ARG PYTHON_VERSION=3.12

# -------
# Builder
# -------
FROM python:${PYTHON_VERSION}-slim AS builder
LABEL maintainer="Quantify Consortium"
ENV LANG=C.UTF-8 LC_ALL=C.UTF-8 PYTHONUNBUFFERED=1

# 1) OS deps + create user
RUN useradd --create-home quantify \
 && apt-get update \
 && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
      libgl1 libegl1 git make gcc g++ libglib2.0-0 tzdata xvfb \
 && echo UTC >/etc/timezone \
 && dpkg-reconfigure --frontend noninteractive tzdata \
 && apt-get clean \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# 2) Copy manifests → install big external wheels
COPY pyproject.toml setup.py ./
RUN python -m pip install --upgrade pip setuptools wheel \
 && pip install --no-cache-dir PyQt5 netCDF4 PySide6==6.7.* \
 && pip cache purge

# 3) Copy full source, then install package + dev/test extras & run pytest
COPY . .
RUN pip install --no-cache-dir ".[dev,test,docs]" \
 && pytest --maxfail=1 --disable-warnings -q \
 && pip cache purge

# -------
# Runtime
# -------
FROM python:${PYTHON_VERSION}-slim AS runtime
LABEL maintainer="Quantify Consortium"
ENV LANG=C.UTF-8 LC_ALL=C.UTF-8 PYTHONUNBUFFERED=1

# Recreate user
RUN useradd --create-home quantify

# Pull in just the installed packages & binaries
COPY --from=builder /usr/local/lib/python${PYTHON_VERSION}/site-packages/ \
                    /usr/local/lib/python${PYTHON_VERSION}/site-packages/
COPY --from=builder /usr/local/bin /usr/local/bin

# Switch to unprivileged user
USER quantify
WORKDIR /home/quantify/app

# Copy app code
COPY --from=builder /app /home/quantify/app

# Create user-writable dirs (cache, test artifacts)
RUN mkdir -p /home/quantify/.cache/pip \
 && mkdir -p /home/quantify/app/test-results \
 && mkdir -p /home/quantify/app/coverage-html

ENV PATH="/home/quantify/.local/bin:${PATH}" \
    PYTHONPATH="/home/quantify/app:${PYTHONPATH}"

CMD ["python", "-c", \
     "import sys, quantify; print(f'Python {sys.version.split()[0]} ready for Quantify {quantify.__version__}')"]
