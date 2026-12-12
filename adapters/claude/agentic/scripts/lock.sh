#!/usr/bin/env bash
# Serializes a command across parallel sessions (for example the end-to-end tests of the
# ticket sessions of one story, /implement-story): their worktrees may share ports and a
# test database, so two runs at once would collide. The lock is an OS lock (flock) on <lock_file>, taken through perl
# (shipped with macOS and Ubuntu, unlike the flock command): later runs wait for it, and
# the kernel releases it when the command and the processes that inherited it exit,
# including a killed session. No PID file, no stale lock to reclaim.
#
# Usage: lock.sh <lock_file> <command> [args...]
#   e.g. lock.sh /tmp/story/e2e.lock npm run test:e2e
# Exit code: the command's own.
set -euo pipefail

lock="${1:?lock file required}"; shift
(( $# > 0 )) || { echo "usage: $0 <lock_file> <command> [args...]" >&2; exit 2; }

# $^F raised so that the lock descriptor is not closed on exec: the command holds it.
exec perl -MFcntl=:flock -e '
  $^F = 255;
  my $path = shift @ARGV;
  open(my $fh, ">>", $path) or die "lock: cannot open $path: $!\n";
  flock($fh, LOCK_EX) or die "lock: cannot lock $path: $!\n";
  exec { $ARGV[0] } @ARGV or die "lock: cannot run $ARGV[0]: $!\n";
' "$lock" "$@"
