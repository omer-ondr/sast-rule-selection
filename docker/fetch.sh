#!/bin/sh
# fetch URL FILE : resumable download into the build cache (/dl), then copy to FILE.
# A download cut off by the network is continued on the next attempt or build.
set -e
url=$1; out=$2
mkdir -p /dl
name=$(printf '%s' "$url" | sha1sum | cut -c1-16)
if [ ! -f "/dl/$name.ok" ]; then
  retry 8 curl -fL --retry 5 --retry-all-errors --connect-timeout 30 -C - -o "/dl/$name.part" "$url"
  mv "/dl/$name.part" "/dl/$name" && touch "/dl/$name.ok"
fi
cp "/dl/$name" "$out"
