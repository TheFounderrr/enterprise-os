#!/usr/bin/env bash
set -euo pipefail

case "$1" in
  actionlint)
    project=rhysd/actionlint
    version=1.7.12
    archive=actionlint_1.7.12_linux_amd64.tar.gz
    digest=8aca8db96f1b94770f1b0d72b6dddcb1ebb8123cb3712530b08cc387b349a3d8
    ;;
  gitleaks)
    project=gitleaks/gitleaks
    version=8.30.1
    archive=gitleaks_8.30.1_linux_x64.tar.gz
    digest=551f6fc83ea457d62a0d98237cbad105af8d557003051f41f3e7ca7b3f2470eb
    ;;
  trivy)
    project=aquasecurity/trivy
    version=0.76.2
    archive=trivy_0.76.2_Linux-64bit.tar.gz
    digest=bc0fc726e017b8927a62b2d3531d7a84ee01769daf5c99ed866dced54089fdbf
    ;;
  *) printf 'Unknown CI tool\n' >&2; exit 2 ;;
esac

scratch=$(mktemp -d)
trap 'rm -rf -- "$scratch"' EXIT
curl --fail --silent --show-error --location --proto '=https' --retry 3 --max-time 120 \
  "https://github.com/$project/releases/download/v$version/$archive" -o "$scratch/$archive"
printf '%s  %s\n' "$digest" "$scratch/$archive" | sha256sum --check -
mkdir -p "$2"
tar -xzf "$scratch/$archive" -C "$2" "$1"
