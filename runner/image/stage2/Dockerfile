# The image of the session container for Stages 2 and 3: the Stage 1 image
# plus python3 and nothing else. It starts from the Stage 1 image itself, so
# no other package can change. That image is in the archive of
# records/stage0/image.md. Docker cannot build from a local image by digest,
# so check first that the tag is sha256:c41b96702e8eb75251b2a580944eeed93d738
# ea31402f3ac8ad856b0f6a160c5 (docker image inspect).
FROM local/session:2.1.358
USER 0:0
RUN apt-get update && apt-get install -y --no-install-recommends python3 \
 && rm -rf /var/lib/apt/lists/* /var/log/apt /var/log/dpkg.log
USER 20001:20001
