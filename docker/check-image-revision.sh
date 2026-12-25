#!/bin/sh
set -eu
export LC_ALL=C
marker=/usr/local/share/camptower-revision

fail() {
    echo 'Image revision check failed.' >&2
    exit 1
}

[ "$#" -eq 0 ] || fail
[ -f "$marker" ] && [ ! -L "$marker" ] && [ ! -w "$marker" ] || fail
[ "$(/usr/bin/stat -c '%a:%s' "$marker")" = '444:41' ] || fail
IFS= read -r revision < "$marker" || fail
[ "${#revision}" -eq 40 ] || fail
case "$revision" in
    *[!0-9a-f]*|0000000000000000000000000000000000000000) fail ;;
esac
[ "${APP_REVISION:-}" = "$revision" ] || fail
