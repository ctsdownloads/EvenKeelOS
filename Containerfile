# Fedora's Silverblue; GitHub checks Fedora's signature on it first and passes the checked copy in by digest.
ARG BASE_IMAGE=quay.io/fedora-ostree-desktops/silverblue:45
# Allow build scripts to be referenced without being copied into the final image
FROM scratch AS ctx
COPY build_files /
COPY cosign.pub /evenkeel-os.pub
COPY system_files /system_files
COPY po /po

# Resources (the task manager), built from its locked source on the same image; only its installed files are kept.
FROM ${BASE_IMAGE} AS resources
RUN --mount=type=bind,from=ctx,source=/,target=/ctx \
    --mount=type=tmpfs,dst=/tmp \
    /ctx/build-resources.sh

# Ghostty (the terminal), built the same way from its makers' signed source.
FROM ${BASE_IMAGE} AS ghostty
RUN --mount=type=bind,from=ctx,source=/,target=/ctx \
    --mount=type=tmpfs,dst=/tmp \
    /ctx/build-ghostty.sh

FROM ${BASE_IMAGE}
COPY --from=resources /out/usr/ /usr/
COPY --from=ghostty /out/usr/ /usr/

RUN --mount=type=bind,from=ctx,source=/,target=/ctx \
    --mount=type=cache,dst=/var/cache \
    --mount=type=cache,dst=/var/log \
    --mount=type=tmpfs,dst=/tmp \
    /ctx/build.sh

LABEL org.opencontainers.image.source="https://github.com/ctsdownloads/EvenKeelOS"

RUN bootc container lint
