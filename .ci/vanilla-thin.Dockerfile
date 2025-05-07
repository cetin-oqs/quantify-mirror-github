ARG PYTHON_VERSION=3.12


# Builder Stage: Install build tools + wheel build deps
FROM python:${PYTHON_VERSION}-slim AS builder
LABEL maintainer="Quantify Consortium"
ENV LANG=C.UTF-8 \
    LC_ALL=C.UTF-8 \
    PYTHONUNBUFFERED=1


# Create unprivileged user early to ensure correct permissions
RUN useradd --create-home quantify


# Install OS packages
RUN apt-get update \
 && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
      libgl1 git make gcc g++ libglib2.0-0 tzdata xvfb \
 && echo UTC > /etc/timezone \
 && dpkg-reconfigure --frontend noninteractive tzdata \
 && apt-get clean \
 && rm -rf /var/lib/apt/lists/*


# Upgrade and pin pip, then install core build dependencies
RUN python -m pip install --no-cache-dir --upgrade pip==23.3.1 \
 && python -m pip install --no-cache-dir build wheel setuptools \
 && python -m pip cache purge


# Install any large prebuilt wheels (PyQt5, PySide6, netCDF4)
RUN python -m pip install --no-cache-dir \
      PyQt5 \
      netCDF4 \
      PySide6==6.7.* \
 && python -m pip cache purge


# Copy only dependency manifests first for better caching
WORKDIR /app
COPY pyproject.toml /app/


# Install project’s dependencies (dev, test, docs)
RUN python -m pip install --no-cache-dir ".[dev,test,docs]" \
 && python -m pip cache purge


# Copy the rest of the application
COPY . /app


#Runtime Stage: small final image
FROM python:${PYTHON_VERSION}-slim AS runtime
LABEL maintainer="Quantify Consortium"
ENV LANG=C.UTF-8 \
    LC_ALL=C.UTF-8 \
    PYTHONUNBUFFERED=1


# Recreate same user
RUN useradd --create-home quantify


# Copy installed libs & binaries from builder
COPY --from=builder /usr/local/lib/python${PYTHON_VERSION}/site-packages \
                  /usr/local/lib/python${PYTHON_VERSION}/site-packages
COPY --from=builder /usr/local/bin /usr/local/bin


# Switch to unprivileged user
USER quantify
WORKDIR /home/quantify/app


# Copy app code
COPY --from=builder /app /home/quantify/app


# Create user-writable cache & artifact dirs
RUN mkdir -p /home/quantify/.cache/pip \
 && mkdir -p /home/quantify/app/test-results \
 && mkdir -p /home/quantify/app/coverage-html


ENV PATH="/home/quantify/.local/bin:${PATH}" \
    PYTHONPATH="/home/quantify/app:${PYTHONPATH}"


# Default health-check / entrypoint
CMD ["python", "-c", \
     "import sys, quantify; print(f'Python {sys.version.split()[0]} ready for Quantify {quantify.__version__}')"]
