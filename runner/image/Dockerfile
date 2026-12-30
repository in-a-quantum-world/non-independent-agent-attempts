# The image of the session container. Pinned: base by digest, harness by
# version, registry integrity value and SHA-256 of the executable.
FROM ubuntu@sha256:541f4bc68ba6724c7bbf055e3f8e9fd1be134f690a5521a22e7904249ed82f09 AS fetch
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates curl openssl
RUN curl -fsSL -o /tmp/package.tgz https://registry.npmjs.org/@anthropic-ai/claude-code-linux-x64/-/claude-code-linux-x64-2.1.358.tgz \
 && test "$(openssl dgst -sha512 -binary /tmp/package.tgz | base64 -w0)" = "hJzq7K+oWwLZAe6VlpCAvk2WE3ZQKybzSveBE3a+9VD5ICQHkoc+J5wu1aiabJuTafMImHES9i9CQYI6LfF1KA==" \
 && mkdir /tmp/package && tar -xzf /tmp/package.tgz -C /tmp/package --strip-components=1 \
 && echo "b4867406bbf4053e627d466a46dde08b509962e4f0cd240deefc08ed440617d5  /tmp/package/claude" | sha256sum -c -

FROM ubuntu@sha256:541f4bc68ba6724c7bbf055e3f8e9fd1be134f690a5521a22e7904249ed82f09
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates git \
 && rm -rf /var/lib/apt/lists/* /var/log/apt /var/log/dpkg.log /usr/share/git-core/templates/hooks/* \
 && groupadd --gid 20001 dev && useradd --uid 20001 --gid 20001 --no-create-home --home-dir /home/dev --shell /bin/bash dev \
 && mkdir -p /home/dev /srv/project && chown 20001:20001 /home/dev /srv/project
COPY --from=fetch --chmod=0755 /tmp/package/claude /opt/claude/claude
RUN ln -s /opt/claude/claude /usr/local/bin/claude
USER 20001:20001
WORKDIR /srv/project
