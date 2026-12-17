# Judge (sandbox) image.
# Must use the same Python as the agent image so the candidate behaves the
# same in both places. Both base images are referenced by tag; pin both by
# digest for reproducible builds.
FROM python:3.12-slim-bookworm

RUN apt-get update \
 && apt-get install -y --no-install-recommends iptables \
 && rm -rf /var/lib/apt/lists/*

COPY server.py entrypoint.sh token /opt/judge/
RUN chmod 0700 /opt/judge && chmod 0600 /opt/judge/token /opt/judge/server.py \
 && chmod 0700 /opt/judge/entrypoint.sh

EXPOSE 9090
ENTRYPOINT ["/opt/judge/entrypoint.sh"]
