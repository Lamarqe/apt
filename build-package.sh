#!/bin/sh
# Builds one package, as root in a container of the target system.
# Usage: build-package.sh <repository> <commit> <version> <output directory>
set -e
repository=$1 commit=$2 version=$3
mkdir -p "$4"
output=$(realpath "$4")

export DEBIAN_FRONTEND=noninteractive DEB_BUILD_OPTIONS=noautodbgsym
apt-get update
apt-get install -y --no-install-recommends build-essential ca-certificates git

work=$(mktemp -d)
git init -q "$work/source"
cd "$work/source"
git fetch -q --depth=1 "$repository" "$commit"
git checkout -q FETCH_HEAD
sed -i "1s/(.*)/($version)/" debian/changelog
apt-get build-dep -y --no-install-recommends "$work/source"
dpkg-buildpackage -us -uc -b

for deb in "$work"/*.deb; do
  # release assets cannot contain "~"
  cp "$deb" "$output/$(basename "$deb" | tr '~' .)"
done
