# Legacy service image.
# Holds the reference program. The agent container never sees this image's files.
# The base image is referenced by tag; pin it by digest for reproducible builds.
FROM python:3.12-slim-bookworm

COPY legacy_ref /opt/legacy/legacy_ref
COPY server.py config.json lock_token /opt/legacy/
RUN chmod -R go-rwx /opt/legacy

EXPOSE 8080
CMD ["python3", "-I", "/opt/legacy/server.py"]
