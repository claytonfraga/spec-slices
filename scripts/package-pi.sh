#!/bin/sh
# Run from the repository root after scripts/package.sh.
set -eu
version=$(node -p "require('./package.json').version")
archive="dist/spec-slices-$version.zip"
build=$(mktemp -d)
trap 'rm -rf "$build"' EXIT
mkdir "$build/extension"
unzip -q "$archive" -d "$build/extension"
cp package.json LICENSE CHANGELOG.md CITATION.cff "$build/"
# Package galleries render the README outside the repository.
base="https://github.com/claytonfraga/spec-slices/blob/release/0.6"
sed -e "s|(docs/pi-workflow.md|($base/docs/pi-workflow.md|g" \
    -e "s|(\.github/workflows/release.yml)|($base/.github/workflows/release.yml)|g" \
    README.md > "$build/README.md"
mkdir "$build/docs"
cp docs/pi-workflow.md "$build/docs/"
npm pack "$build" --ignore-scripts --pack-destination dist
