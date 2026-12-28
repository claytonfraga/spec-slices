#!/bin/sh
# Run from the repository root after scripts/package.sh.
set -eu
version=$(node -p "require('./package.json').version")
archive="dist/spec-slices-$version.zip"
build=$(mktemp -d)
trap 'rm -rf "$build"' EXIT
mkdir "$build/extension"
unzip -q "$archive" -d "$build/extension"
cp package.json LICENSE README.md CHANGELOG.md CITATION.cff "$build/"
mkdir "$build/docs"
cp docs/pi-workflow.md "$build/docs/"
npm pack "$build" --ignore-scripts --pack-destination dist
