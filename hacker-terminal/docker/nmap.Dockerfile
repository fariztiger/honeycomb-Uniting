# Sandboxed Nmap runner. The API starts one short-lived container per job with:
#   --cap-drop ALL --cap-add NET_RAW, read-only root FS, no-new-privileges, memory/CPU/PID limits.
FROM debian:bookworm-slim

RUN apt-get update \
    && apt-get install -y --no-install-recommends nmap ca-certificates \
    && rm -rf /var/lib/apt/lists/*

# Arguments are supplied by the API as a list. The image never runs a shell.
ENTRYPOINT ["/usr/bin/nmap"]
