# The image rederive_local.py runs every row in: the toolchains the nightly row jobs had, at the paths they had them, and
# this repository at the night's repository_commit with the HORIZON SHIELD files (fetch_hs.py) and the board's pinned
# requirements. No row's code is in it; gather adds each row in a container of its own.
#
# What the nightly row jobs had (2026-12-24, runner image ubuntu24/20261129.29, read from their own logs):
#   Python 3.11.18 (actions/setup-python), Node 24.22.3, .NET SDK 10.0.405 (runtime 10.0.16), Go 1.26.11,
#   requirements/board.txt with hashes (uv among them), git, and the build tools of the runner image.
# Pinned here: the base image by digest, the Ubuntu packages by the archive's snapshot of 2026-12-24, and each toolchain
# archive by its sha256 (sha512 for .NET, as Microsoft publishes it).
# The snapshot archive is served over https only, so ca-certificates comes first from the base image's own archive (the
# one package not taken from the snapshot).
# Not the same: setup-python's own setup.sh upgrades pip to whatever PyPI serves that day; here Python keeps the pip it
# ships with (ensurepip), so nothing unpinned is installed. A venv a row makes takes ensurepip's pip either way.
FROM ubuntu:24.04@sha256:2cdbdced2e493da98397988c0b9d4da21e8d4e4294a9bda51ee17d2df95e246a

ARG DEBIAN_FRONTEND=noninteractive
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates \
 && rm -f /etc/apt/sources.list.d/ubuntu.sources /etc/apt/sources.list \
 && printf 'Types: deb\nURIs: http://snapshot.ubuntu.com/ubuntu/20261224T000000Z\nSuites: noble noble-updates noble-security\nComponents: main universe\nSigned-By: /usr/share/keyrings/ubuntu-archive-keyring.gpg\n' \
      > /etc/apt/sources.list.d/snapshot.sources \
 && apt-get update \
 && apt-get install -y --no-install-recommends ca-certificates curl git xz-utils unzip zstd build-essential \
      libicu74 libssl3t64 zlib1g libffi8 libbz2-1.0 liblzma5 libsqlite3-0 libreadline8t64 libncursesw6 tzdata \
 && rm -rf /var/lib/apt/lists/* \
 && printf '[safe]\n\tdirectory = *\n' > /etc/gitconfig

ARG PY=3.11.18
ARG PY_URL=https://github.com/actions/python-versions/releases/download/3.11.18-40260280589/python-3.11.18-linux-24.04-x64.tar.gz
ARG PY_SHA256=099ef30fc27f0d7067a67be5a5fb7fd66154cfa1e4186c88f71c3a3070c81abc
ARG NODE=24.22.3
ARG NODE_SHA256=4f2b175a6d53a5c617a80dba2676238a0688cef28c6da4eba35c7d844e66fcfb
ARG DOTNET=10.0.405
ARG DOTNET_SHA512=04194d97c08e371b9a91fa0617ad23dc6b228d3f7c776201c01af1433d569f95f3f30c88c6617c3bbc70f54eb8b4c4333a8b02bdb3ec80fb684dce54e2a37da5
ARG GO=1.26.11
ARG GO_SHA256=9849f4e04ee35303714e34fbc3ac8ab44ea3e448a95aa182f91e3b9b79c710ec
RUN set -e; cd /tmp \
 && curl -fsSLo py.tgz "$PY_URL" && echo "$PY_SHA256  py.tgz" | sha256sum -c - \
 && d=/opt/hostedtoolcache/Python/$PY/x64 && mkdir -p "$d" && tar xzf py.tgz -C "$d" && rm -f "$d/setup.sh" py.tgz \
 && ln -s ./bin/python3.11 "$d/python" && ln -s python3.11 "$d/bin/python311" && { [ -e "$d/bin/python" ] || ln -s python3.11 "$d/bin/python"; } \
 && touch "/opt/hostedtoolcache/Python/$PY/x64.complete" \
 && { LD_LIBRARY_PATH="$d/lib" "$d/python" -c "import pip" 2>/dev/null || LD_LIBRARY_PATH="$d/lib" "$d/python" -m ensurepip; } \
 && curl -fsSLo node.txz "https://nodejs.org/dist/v$NODE/node-v$NODE-linux-x64.tar.xz" && echo "$NODE_SHA256  node.txz" | sha256sum -c - \
 && mkdir -p /opt/hostedtoolcache/node/$NODE/x64 && tar xJf node.txz -C /opt/hostedtoolcache/node/$NODE/x64 --strip-components=1 && rm node.txz \
 && curl -fsSLo dotnet.tgz "https://builds.dotnet.microsoft.com/dotnet/Sdk/$DOTNET/dotnet-sdk-$DOTNET-linux-x64.tar.gz" \
 && echo "$DOTNET_SHA512  dotnet.tgz" | sha512sum -c - && mkdir -p /usr/share/dotnet && tar xzf dotnet.tgz -C /usr/share/dotnet && rm dotnet.tgz \
 && curl -fsSLo go.tgz "https://go.dev/dl/go$GO.linux-amd64.tar.gz" && echo "$GO_SHA256  go.tgz" | sha256sum -c - \
 && mkdir -p /opt/hostedtoolcache/go/$GO/x64 && tar xzf go.tgz -C /opt/hostedtoolcache/go/$GO/x64 --strip-components=1 && rm go.tgz \
 && mkdir -p /work/ext \
 && chown -R 1000:1000 /opt/hostedtoolcache /usr/share/dotnet /work

# As the row jobs had them after their setup steps (setup-python, setup-node, setup-dotnet, setup-go); the user is the
# image's own unprivileged one (uid 1000), never root.
ENV CI=true \
    pythonLocation=/opt/hostedtoolcache/Python/3.11.18/x64 \
    Python_ROOT_DIR=/opt/hostedtoolcache/Python/3.11.18/x64 \
    Python2_ROOT_DIR=/opt/hostedtoolcache/Python/3.11.18/x64 \
    Python3_ROOT_DIR=/opt/hostedtoolcache/Python/3.11.18/x64 \
    PKG_CONFIG_PATH=/opt/hostedtoolcache/Python/3.11.18/x64/lib/pkgconfig \
    LD_LIBRARY_PATH=/opt/hostedtoolcache/Python/3.11.18/x64/lib \
    DOTNET_ROOT=/usr/share/dotnet \
    GOTOOLCHAIN=local \
    DOTNET_NOLOGO=1 \
    DOTNET_CLI_TELEMETRY_OPTOUT=1 \
    DOTNET_SKIP_FIRST_TIME_EXPERIENCE=1 \
    HOME=/home/ubuntu \
    PATH=/home/ubuntu/go/bin:/opt/hostedtoolcache/go/1.26.11/x64/bin:/usr/share/dotnet:/opt/hostedtoolcache/node/24.22.3/x64/bin:/opt/hostedtoolcache/Python/3.11.18/x64/bin:/opt/hostedtoolcache/Python/3.11.18/x64:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin

COPY --chown=1000:1000 made /opt/tsunagi/made
COPY --chown=1000:1000 rederive_local.py /opt/tsunagi/rederive_local.py
USER 1000:1000
WORKDIR /opt/tsunagi/made
RUN python3 -I tools/tsunagi/fetch_hs.py \
 && python -m pip install --disable-pip-version-check --require-hashes --no-deps -r tools/tsunagi/requirements/board.txt \
 && python3 --version && node --version && dotnet --version && go version
