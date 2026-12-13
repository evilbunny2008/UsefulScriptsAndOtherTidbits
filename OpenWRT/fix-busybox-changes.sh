#!/bin/bash

for f in /lib/apk/packages/*.alternatives; do
  pkg=$(basename "$f" .alternatives)
  [ "$pkg" = busybox ] && continue
  for entry in $(cat "$f"); do
    IFS=: read prio link target <<EOF
$entry
EOF
    cur=$(readlink "$link")
    [ "$cur" != "$target" ] && echo "$pkg: $link -> ${cur:-<missing>} (should be $target, prio $prio)" && apk add --force-reinstall "$pkg"
  done
done
