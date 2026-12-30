#!/bin/sh
# Run from the repository root. Build dependencies never enter the source tree.
set -eu
version=$(awk '/^  version:/ {gsub(/"/,"",$2); print $2}' extension/extension.yml)
mkdir -p dist
build=$(mktemp -d)
trap 'rm -rf "$build"' EXIT
git archive "$(git write-tree):extension" | tar -x -C "$build"
cp LICENSE README.md CHANGELOG.md "$build/"
mkdir -p "$build/docs"
cp docs/pi-workflow.md docs/reference.md "$build/docs/"
python3 -m pip install --disable-pip-version-check --no-compile --only-binary=:all: \
    --target "$build/scripts/vendor" markdown-it-py==3.0.0 mdurl==0.1.2
rm -rf "$build/scripts/vendor/bin"
python3 -m zipfile -c "dist/spec-slices-$version.zip" "$build"/*
