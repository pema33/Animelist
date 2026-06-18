#!/usr/bin/env bash
set -e

IMAGE="animelist"
TAG="${1:-latest}"

echo "Building $IMAGE:$TAG..."
docker build -t "$IMAGE:$TAG" .

echo ""
echo "Done. Run with:"
echo "  docker run -d -p 5002:5002 -v animelist-data:/data --name animelist --restart unless-stopped $IMAGE:$TAG"
