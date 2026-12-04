set dotenv-filename := "image-template.env"
set dotenv-load

export image_name := env_var("IMAGE_NAME")
export repo_organization := env_var("REPO_ORGANIZATION")
export repo_name := env_var("REPO_NAME")
export image_desc := env_var("IMAGE_DESC")
export default_tag := env_var("DEFAULT_TAG")

# The commit, when the working tree has no changes: it names the image's labels and tags.
git_sha := `if [ -z "$(git status -s 2>/dev/null)" ] && sha=$(git rev-parse --short HEAD 2>/dev/null); then echo "$sha"; fi`

[private]
default:
    @just --list

# Check the Justfile's syntax
check:
    just --unstable --fmt --check -f Justfile

# Save the latest code checks' report and log for this branch to ~/Downloads, if they failed
failed-log:
    #!/usr/bin/env bash
    set -euo pipefail

    branch=$(git branch --show-current)
    latest=$(gh run list --workflow rules.yml --branch "$branch" --limit 1 --json databaseId,conclusion \
        --jq '.[0] | "\(.databaseId) \(.conclusion)"')
    read -r run result <<<"$latest"
    if [ -z "$run" ] || [ "$run" = null ]; then
        echo "No code checks have run on $branch yet."
        exit 0
    fi
    if [ "$result" != failure ]; then
        echo "The latest code checks on $branch didn't fail (${result:-still running})."
        exit 0
    fi
    gh run view "$run" --log-failed > ~/Downloads/code-checks-log-"$run".txt
    echo "Saved ~/Downloads/code-checks-log-$run.txt"
    if gh run download "$run" --name code-checks-report --dir ~/Downloads/code-checks-report-"$run"; then
        echo "Saved ~/Downloads/code-checks-report-$run/"
    else
        echo "That run has no report file: it stopped before the code was checked, and the log says why."
    fi

# Build the image
build $target_image=image_name $tag=default_tag:
    #!/usr/bin/env bash

    set -euox pipefail

    LABELS=()
    GIT_SHA="{{ git_sha }}"
    if [[ -n "${GIT_SHA}" ]]; then
        LABELS+=("--label" "org.opencontainers.image.documentation=https://raw.githubusercontent.com/{{ repo_organization }}/{{ repo_name }}/${GIT_SHA}/README.md")
        LABELS+=("--label" "org.opencontainers.image.source=https://github.com/{{ repo_organization }}/{{ repo_name }}/blob/${GIT_SHA}/Containerfile")
        LABELS+=("--label" "org.opencontainers.image.url=https://github.com/{{ repo_organization }}/{{ repo_name }}/tree/${GIT_SHA}")
        LABELS+=("--label" "org.opencontainers.image.version={{ default_tag }}.$(date +%Y%m%d)-${GIT_SHA}")
    fi

    LABELS+=("--label" "org.opencontainers.image.created=$(date -u +%Y\-%m\-%d\T%H\:%M\:%S\Z)")
    LABELS+=("--label" "org.opencontainers.image.description={{ image_desc }}")
    LABELS+=("--label" "org.opencontainers.image.licenses=GPL-3.0-or-later")
    LABELS+=("--label" "org.opencontainers.image.title={{ image_name }}")
    LABELS+=("--label" "org.opencontainers.image.vendor={{ repo_organization }}")

    # GitHub packs it first with the real key; a local build packs the current code with a throwaway key every time
    [ "${GITHUB_ACTIONS:-}" = true ] || python3 build_files/pack-webcam-control.py build_files/webcam-control-packed
    BUILD_ARGS=()
    # On GitHub, the copy of Fedora whose signature was just checked, by its digest
    [ -z "${BASE_IMAGE:-}" ] || BUILD_ARGS+=("--build-arg" "BASE_IMAGE=${BASE_IMAGE}")
    podman build "${LABELS[@]}" "${BUILD_ARGS[@]}" --pull=newer --tag "${target_image}:${tag}" --file Containerfile .

# Split the image into layers for smaller updates
ostree-rechunk $target_image=image_name $tag=default_tag:
    build_files/rechunk.sh "${target_image}" "${tag}"

generate-build-tags $target_image=image_name $tag=default_tag:
    #!/usr/bin/env bash
    set -euox pipefail

    DATE=$(date +%Y%m%d)
    BUILD_TAGS=()
    GIT_SHA="{{ git_sha }}"
    if [[ -n "${GIT_SHA}" ]]; then
        BUILD_TAGS+=("${tag}-${GIT_SHA}")
        BUILD_TAGS+=("${tag}-${DATE}-${GIT_SHA}")
        BUILD_TAGS+=("${DATE}-${GIT_SHA}")
    fi

    BUILD_TAGS+=("${DATE}")
    BUILD_TAGS+=("${tag}")
    BUILD_TAGS+=("${tag}-${DATE}")

    echo "${BUILD_TAGS[@]}"

tag-images $target_image=image_name $tag=default_tag tags="":
    #!/usr/bin/env bash
    set -euox pipefail

    IMAGE=$(podman inspect ${target_image}:${tag} | jq -r .[].Id)
    podman untag ${IMAGE}

    for tag in {{ tags }}; do
        podman tag $IMAGE "${target_image}:${tag}"
    done

    podman images
