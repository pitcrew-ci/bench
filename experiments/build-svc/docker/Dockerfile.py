# A Python service image: a virtual environment with the pinned Superset base requirements.
ARG PY
FROM ${PY} AS build
RUN echo "x3c build arch=$(uname -m)" && python -m venv /opt/venv
COPY requirements.txt /tmp/requirements.txt
RUN /opt/venv/bin/pip install --no-cache-dir --disable-pip-version-check -q -r /tmp/requirements.txt

FROM ${PY} AS runtime
ARG BASE_PATCH=0
RUN apt-get update -qq && apt-get install -y -qq --no-install-recommends libpq5 >/dev/null \
    && rm -rf /var/lib/apt/lists/* && echo "${BASE_PATCH}" >/etc/x3c-base-patch
COPY --from=build /opt/venv /opt/venv
COPY app/ /app/
ENV PATH=/opt/venv/bin:$PATH
CMD ["python", "/app/main.py"]
