#!/bin/sh
# Checks a crate's proofs and prints the open goals: `./dev.sh //CRATE`.
# More arguments go to the checker, such as --only PREFIX.
cd "$(dirname "$0")" && ulimit -Ss 8192 || exit
case "$1" in //*) crate=$1; shift ;; *) echo "usage: ./dev.sh //CRATE" >&2; exit 2 ;; esac
case "$crate" in *:*) ;; *) crate=$crate:${crate##*/} ;; esac
exec "$HOME/.local/bin/bazel" run --ui_event_filters=-info --noshow_progress "$crate.dev" -- "$@"
