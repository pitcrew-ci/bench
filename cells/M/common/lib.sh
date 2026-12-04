# shellcheck shell=bash
# Shared helpers of the cells of suite M (macOS). Source this file.
# The hooks run with /bin/bash 3.2 and the BSD tools of macOS.

# pit_exec [OPTION...] -- COMMAND [ARGUMENT...]
# In a nosync variant the harness sets PIT_NOSYNC_LIB, and pit undercut exec
# starts COMMAND with the library. In the other variants COMMAND starts
# without pit. The options go to pit undercut exec, for example --inherit.
pit_exec() {
  if [ -n "${PIT_NOSYNC_LIB:-}" ]; then
    "$BENCH_PIT" undercut exec "$@"
    return
  fi
  while [ "$#" -gt 0 ] && [ "$1" != "--" ]; do
    shift
  done
  shift
  "$@"
}

# brew_python: the Homebrew python3. The system python3 is a system program,
# and pit does not insert the library into it.
brew_python() {
  echo "$(brew --prefix)/bin/python3"
}
