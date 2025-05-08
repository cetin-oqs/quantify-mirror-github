ARG PYTHON_VERSION=3.12

FROM python:${PYTHON_VERSION}-slim

LABEL maintainer="Quantify Consortium"
ENV LANG=C.UTF-8 LC_ALL=C.UTF-8 PYTHONUNBUFFERED=1 \
     PATH="/home/quantify/.local/bin:${PATH}"

# Install runtime dependencies and test tools
RUN apt-get update \
     && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
     libgl1 libegl1 libglib2.0-0 xvfb git \
     && rm -rf /var/lib/apt/lists/* \
     && python -m pip install --upgrade pip \
     && python -m pip install pre-commit pytest pytest-cov

# Create non-root user and necessary directories
RUN useradd --create-home --home-dir /home/quantify quantify \
     && mkdir -p /home/quantify/.cache/pip \
               /home/quantify/app/test-results \
               /home/quantify/app/coverage-html \
     && chown -R quantify:quantify /home/quantify

USER quantify
WORKDIR /home/quantify/app

# Default command (runs after quantify is installed in test jobs)
CMD ["python", "-c", "import sys, quantify; print(f'Python {sys.version.split()[0]} ready for Quantify {quantify.__version__}')"]
