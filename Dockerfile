FROM python:3.12.15-slim@sha256:a0f57064cbdcd6285fa45f51237ab0b35ea8ebaed06a1f5973e89e19dfb86704
ENV PYTHONHASHSEED=0 PYTHONDONTWRITEBYTECODE=1 MPLBACKEND=Agg OPENBLAS_NUM_THREADS=1
# Optional pip mirror or local wheel folder, for networks that block PyPI.
ARG PIP_INDEX_URL
ARG PIP_FIND_LINKS
ARG PIP_NO_INDEX
# Every package, direct or indirect, is pinned in the lock file. --no-deps
# makes pip install exactly that list and nothing else. No system packages
# are added: the figures use a font that ships inside the Matplotlib wheel.
COPY requirements-lock.txt /tmp/requirements-lock.txt
RUN pip install --no-cache-dir --no-deps -r /tmp/requirements-lock.txt && pip check
WORKDIR /repo
