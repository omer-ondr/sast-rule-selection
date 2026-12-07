#!/bin/sh
# retry N CMD...  : run CMD up to N times, waiting longer after each failure.
# Used in the Dockerfile because the build network is unreliable.
n=$1; shift
i=1
while :; do
  "$@" && exit 0
  if [ "$i" -ge "$n" ]; then
    echo "retry: '$*' failed after $n attempts" >&2
    exit 1
  fi
  echo "retry: attempt $i/$n failed, retrying in $((i * 10))s: $*" >&2
  sleep $((i * 10))
  i=$((i + 1))
done
