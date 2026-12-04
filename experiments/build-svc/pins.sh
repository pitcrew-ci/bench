# shellcheck shell=bash
# shellcheck disable=SC2034
# Pinned workloads and images of the X3c experiments. Source this file.
# Each source is a public project at a fixed commit. Each image has a fixed index digest.

# A Go service: the GitHub CLI (cmd/gh), v2.106.1.
PIN_GH_REPO=https://github.com/cli/cli.git
PIN_GH_SHA=9171e63e7e6028db976bd064d9f65ce62c93d2ff
# A smaller Go service: prometheus/node_exporter v1.13.1.
PIN_NE_REPO=https://github.com/prometheus/node_exporter.git
PIN_NE_SHA=0192dd896337e6eeb5935024cd5d8aec431caf3a
# A Python service: the pinned base requirements of apache/superset 6.1.0 (about 150 packages).
PIN_SUPERSET_REQ=https://raw.githubusercontent.com/apache/superset/c83fb2bb1dcfac41ac51bcebd82471f4a7180d18/requirements/base.txt
# A Node install step: nestjs/nest, the pin of the bench cell r-nest-install.
PIN_NEST_REPO=https://github.com/nestjs/nest.git
PIN_NEST_SHA=1d4240ead2bfd5535ed7b16c62303db80cc0eeaa

IMG_GOLANG=golang:1.27.4-trixie@sha256:0265811751813d84b20ece57dc7af6c2f9832595c5e8dc3d138f05aca9f9bf28
GO_VERSION=1.27.4
IMG_PY=python:3.11.18-slim-trixie@sha256:7032841967d07aa3353905945dc186901c89b6b319c61425f4439f677a4a8a34
IMG_DEBIAN=debian:trixie-slim@sha256:8aa5a7bf5a1955bddbe7d74fcdd0b91ab30e74362a8b73af672b0481b35b44a0
IMG_BUSYBOX=busybox:1.37@sha256:a7dbc319b1438115a207e11930dc4bb3e643dcb3ec0bdd694bb36cd8fad289ec
IMG_REGISTRY=registry:3.1.3@sha256:29172d09b5bc18e830ee72cb587f969766f6305b479daacab52575e1bbc27469
IMG_BINFMT=tonistiigi/binfmt:qemu-v10.2.3@sha256:400a4873b838d1b89194d982c45e5fb3cda4593fbfd7e08a02e76b03b21166f0
# The services images come from images.lock.json of this repository.
