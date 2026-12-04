#!/usr/bin/env bash
# shellcheck source-path=SCRIPTDIR
# X6, check K11: the Docker version of a runner label (server, client, security options).
set -euo pipefail
# shellcheck source=lib.sh
source "$(dirname "$0")/lib.sh"
note "facts runner_label=${X_RUNNER_LABEL:-unknown} arch=$(uname -m)"
note "facts image=${ImageOS:-unknown}-${ImageVersion:-unknown} kernel=$(uname -r)"
v=$(docker version --format '{{.Server.Version}}')
note "k11 docker_server=$v"
note "k11 docker_client=$(docker version --format '{{.Client.Version}}')"
note "k11 docker_security=$(docker info --format '{{json .SecurityOptions}}' | tr ' ' '_')"
note "k11 docker_info_version=$(docker info --format '{{.ServerVersion}}')"
