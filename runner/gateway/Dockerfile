# The image of the gateway container. It holds no key: the key file is
# mounted when the container starts.
FROM ubuntu@sha256:541f4bc68ba6724c7bbf055e3f8e9fd1be134f690a5521a22e7904249ed82f09
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates python3 \
 && rm -rf /var/lib/apt/lists/*
COPY gateway.py /opt/gateway.py
ENTRYPOINT ["/usr/bin/python3", "-B", "-I", "/opt/gateway.py"]
