# Task III07: image Flink 1.20 co PyFlink (Python 3.11) va Kafka connector de doc topic Redpanda.
# Build: docker compose -f part3/flink/docker-compose.yml build
FROM flink:1.20.1-scala_2.12-java17

# Python 3.11 theo quy uoc nhom (docs/DECISIONS.md muc 5); PyFlink 1.20 ho tro 3.8-3.11.
# Ubuntu 22.04 chi co 3.11.0rc1 nen lay ban 3.11 chinh thuc qua uv, cai vao /opt de user flink doc duoc.
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv
ENV UV_PYTHON_INSTALL_DIR=/opt/python
# apache-beam (PyFlink dung ben trong) can pkg_resources, ma uv venv khong co san setuptools
RUN uv venv /opt/venv --python 3.11 --python-preference only-managed \
    && uv pip install --python /opt/venv/bin/python --no-cache apache-flink==1.20.1 "setuptools<80"
ENV PATH=/opt/venv/bin:$PATH

# Connector Kafka (dung chung cho Redpanda) dat vao lib/ de moi job deu thay, khoi phai --jarfile
ADD --chown=flink:flink \
    https://repo.maven.apache.org/maven2/org/apache/flink/flink-sql-connector-kafka/3.4.0-1.20/flink-sql-connector-kafka-3.4.0-1.20.jar \
    /opt/flink/lib/
