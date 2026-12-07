#!/bin/sh
# fetch-commit REPO_URL COMMIT DIR : shallow checkout of one exact commit (with retries).
set -e
repo=$1; commit=$2; dir=$3
mkdir -p "$dir" && cd "$dir"
git init -q
git remote add origin "$repo"
retry 6 git fetch -q --depth 1 origin "$commit"
git checkout -q FETCH_HEAD
