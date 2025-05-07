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
      libgl1 libegl1 git make gcc g++ libglib2.0-0 xvfb \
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

# 3) Copy full source, then install packages
COPY . .
RUN pip install --no-cache-dir ".[dev,test,docs]" \
 && pip cache purge

# -------
# Runtime
# -------
FROM python:${PYTHON_VERSION}-slim AS runtime
LABEL maintainer="Quantify Consortium"
ENV LANG=C.UTF-8 LC_ALL=C.UTF-8 PYTHONUNBUFFERED=1

# 1) Recreate the unprivileged user
RUN useradd --create-home quantify

# 2) Copy *all* of /usr/local/lib (where pip put both stdlib and site-packages)
#    and the executables from the builder
COPY --from=builder /usr/local/lib/ /usr/local/lib/
COPY --from=builder /usr/local/bin/ /usr/local/bin/

# 3) Switch to non-root and copy app code
USER quantify
WORKDIR /home/quantify/app
COPY --from=builder /app /home/quantify/app

# 4) Create writable dirs etc.
RUN mkdir -p /home/quantify/.cache/pip \
     && mkdir -p /home/quantify/app/test-results \
     && mkdir -p /home/quantify/app/coverage-html

ENV PATH="/home/quantify/.local/bin:${PATH}" \
     PYTHONPATH="/home/quantify/app:${PYTHONPATH}"

CMD ["python", "-c", \
     "import sys, quantify; print(f'Python {sys.version.split()[0]} ready for Quantify {quantify.__version__}')"]
