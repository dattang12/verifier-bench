# Agent ("main") container.
# The agent works here. It has legacy-run and example inputs, but no reference
# source, no tests and no expected outputs.
# The base image is referenced by tag; pin it by digest for reproducible builds.
FROM python:3.12-slim-bookworm

# tmux/procps: commonly needed by terminal agent harnesses (assumed; see docs/HARBOR_ASSUMPTIONS.md).
RUN apt-get update \
 && apt-get install -y --no-install-recommends tmux procps ca-certificates curl \
 && rm -rf /var/lib/apt/lists/*

COPY legacy-run /usr/local/bin/legacy-run
RUN chmod 0755 /usr/local/bin/legacy-run

COPY examples /app/examples
RUN mkdir -p /app/solution

ENV LEGACY_URL=http://legacy:8080
WORKDIR /app
