# OCI package for the Linux CLI distribution of MForce.
# Nmap is installed at build time, so the image needs neither sudo nor package
# commands at runtime. Automatic dependency installation stays off.
FROM debian:bookworm-slim

RUN apt-get update \
    && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
       bash ca-certificates coreutils curl git iproute2 jq ncurses-bin \
       netcat-openbsd nmap python3 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /opt/mforce
COPY . /opt/mforce/
RUN chmod +x /opt/mforce/xrm742.sh \
    && mkdir -p /opt/mforce/.cache \
    && useradd --system --create-home --shell /bin/bash mforce \
    && chown -R mforce:mforce /opt/mforce
USER mforce

ENV TERM=xterm-256color \
    MF_AUTO_INSTALL_DEPENDENCIES=0
ENTRYPOINT ["/opt/mforce/xrm742.sh"]
