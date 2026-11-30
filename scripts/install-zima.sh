#!/bin/sh
# One-command fresh install from the public AutoApply repository.
set -eu

fail() { printf '%s\n' "$*" >&2; exit 1; }
stack() { docker compose -p autoapply-ssh --env-file .env -f compose.yaml -f compose.ollama.yaml "$@"; }

install_autoapply() {
    address=${1:-}
    release=${2:-main}
    port=${AUTOAPPLY_PORT:-8787}
    dir=${AUTOAPPLY_INSTALL_DIR:-/DATA/AppData/autoapply-ssh}
    [ "$(uname -m)" = x86_64 ] || fail "This build requires a Linux AMD64 server."
    printf '%s\n' "$address" | awk -F. '
        NF != 4 || $1 != "100" || $2 < 64 || $2 > 127 {exit 1}
        {for (i=1; i<=4; i++) if ($i !~ /^(0|[1-9][0-9]?[0-9]?)$/ || $i+0 > 255) exit 1}
    ' || fail "Pass the Tailscale IPv4 address assigned to this server."
    case "$port" in ''|*[!0-9]*) fail "Invalid dashboard port.";; esac
    [ "$port" -ge 1 ] && [ "$port" -le 65535 ] || fail "Invalid dashboard port."
    case "$release" in main) :;; *[!a-f0-9]*|'') fail "Use main or a full Git commit SHA.";;
        *) [ "${#release}" -eq 40 ] || fail "Use a full Git commit SHA.";; esac
    case "$dir" in /*) :;; *) fail "The installation directory must be absolute.";; esac
    for utility in docker curl tar mktemp; do
        command -v "$utility" >/dev/null || fail "Missing required command: $utility"
    done
    docker compose version >/dev/null || fail "Docker Compose is unavailable."
    docker info >/dev/null || fail "This SSH user needs access to the local Docker engine."

    parent=$(dirname "$dir")
    [ -d "$parent" ] && [ -w "$parent" ] || fail "The installation parent must exist and be writable: $parent"
    if [ ! -d "$dir" ]; then
        stage=$(mktemp -d "$parent/.autoapply-install.XXXXXX")
        trap 'rm -rf -- "$stage"' EXIT
        trap 'exit 1' HUP INT TERM
        echo "Downloading AutoApply from GitHub..."
        curl -fLSs --retry 3 "https://codeload.github.com/AmandaOlachea/Auto-Apply/tar.gz/$release" -o "$stage/release.tgz"
        mkdir "$stage/source"
        tar -xzf "$stage/release.tgz" --strip-components=1 -C "$stage/source"
        [ -f "$stage/source/compose.ollama.yaml" ] && [ -f "$stage/source/scripts/bootstrap.py" ] || fail "The download is missing application files."
        printf '%s\n' "$release" > "$stage/source/.autoapply-ssh"
        mv -T "$stage/source" "$dir"
        rm -f "$stage/release.tgz"
        rmdir "$stage"
        trap - EXIT HUP INT TERM
    fi
    [ -f "$dir/.autoapply-ssh" ] || fail "The directory already exists and belongs to a different installation: $dir"
    cd "$dir"
    [ "$(cat .autoapply-ssh)" = "$release" ] || fail "An installation from a different revision exists here. Use its documented upgrade procedure."
    owners=$(docker ps -aq --filter label=com.docker.compose.project=autoapply-ssh)
    for container in $owners; do
        project_dir=$(docker inspect -f '{{ index .Config.Labels "com.docker.compose.project.working_dir" }}' "$container")
        [ . -ef "$project_dir" ] || fail "Another directory owns the autoapply-ssh Compose project. Existing containers were left alone."
    done
    if [ ! -f .env ]; then
        (umask 077; awk -v addr="$address" -v port="$port" '
            /^AUTOAPPLY_BIND=/ {$0="AUTOAPPLY_BIND="addr}
            /^AUTOAPPLY_PORT=/ {$0="AUTOAPPLY_PORT="port}
            /^COMPOSE_PROJECT_NAME=/ {$0="COMPOSE_PROJECT_NAME=autoapply-ssh"}
            {print}
        ' .env.example > .env.new && mv .env.new .env)
    fi
    grep -Fqx "AUTOAPPLY_BIND=$address" .env && grep -Fqx "AUTOAPPLY_PORT=$port" .env ||
        fail "The existing installation uses a different address or port. Check its .env."
    export AUTOAPPLY_BIND="$address" AUTOAPPLY_PORT="$port"
    mkdir -p .runtime/docker-config
    export DOCKER_CONFIG="${DOCKER_CONFIG:-$PWD/.runtime/docker-config}"
    stack config --quiet

    if command -v python3 >/dev/null; then
        (umask 022; python3 scripts/bootstrap.py)
    else
        echo "Preparing database secrets using the application's Python image..."
        docker build --platform linux/amd64 --target core -t autoapply-ssh-bootstrap:local .
        (umask 077; mkdir -p .runtime/secrets)
        docker run --rm --read-only --network none --cap-drop ALL --security-opt no-new-privileges:true \
            --user "$(id -u):$(id -g)" --mount "type=bind,source=$PWD/.runtime/secrets,target=/secrets" \
            autoapply-ssh-bootstrap:local python -c 'from pathlib import Path; from scripts.bootstrap import create_db_secrets; create_db_secrets(Path("/secrets"))'
    fi
    echo "Building AutoApply and starting its private services..."
    stack up -d --build
    echo "Waiting for the local Qwen model download..."
    init_id=$(stack ps -a -q model-init)
    [ -n "$init_id" ] || fail "Model initialization container missing. Check Docker Compose logs."
    result=$(docker wait "$init_id")
    if [ "$result" != 0 ]; then
        stack logs --tail 20 model-init >&2
        fail "Model download failed. Run the same installer to retry."
    fi
    stack exec -T ollama ollama show qwen2.5:0.5b >/dev/null || fail "The local model is unavailable."
    url="http://$address:$port"
    tries=0
    until curl --noproxy '*' -fsS --max-time 5 "$url/api/v1/health" >/dev/null 2>&1; do
        tries=$((tries + 1))
        [ "$tries" -lt 45 ] || { stack ps -a >&2; fail "Dashboard health check failed at $url."; }
        sleep 2
    done
    printf '\nAutoApply is ready: %s\nOpen it on your tailnet and create your personal account.\n' "$url"
}

install_autoapply "$@"
