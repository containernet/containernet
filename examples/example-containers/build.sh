#!/bin/bash
set -e

docker build -t containernet_example:debian13 -f Dockerfile.debian13 .
docker build -t containernet_example:ubuntu2404 -f Dockerfile.ubuntu2404 .
docker build -t containernet_example:alpine3 -f Dockerfile.alpine3 .
