#!/bin/sh
set -eu

HERE=$(cd "$(dirname "$0")" && pwd)
ROOT=${WORKBENCH_HOME:-$HOME/.workbench}
NO_PUSH=workbench-no-push

die() {
  printf 'workbench: %s\n' "$1" >&2
  exit 1
}

usage() {
  die 'usage: workbench.sh start <KEY> [<base>] | status [<KEY>] | check <branch> | drop <KEY>'
}

check_key() {
  case $1 in
    '' | -* | .* | */* | *..*) die "bad key '$1'" ;;
  esac
  printf %s "$1" | grep -q '^[A-Za-z0-9._-]*$' || die "bad key '$1': use letters, digits, '.', '_', '-'"
  git check-ref-format --branch "workbench/$1" >/dev/null 2>&1 || die "bad key '$1': not a valid branch name"
}

repo_init() {
  common=$(git rev-parse --path-format=absolute --git-common-dir 2>/dev/null) || die 'not inside a git repository'
  case $common in
    */.git) main=${common%/.git} ;;
    *) main=$common ;;
  esac
  name=$(basename "$main")
}

repo_dir() {
  d=$ROOT/$name
  if [ -f "$d/.repo" ] && [ "$(cat "$d/.repo")" != "$common" ]; then
    d=$ROOT/$name-$(printf %s "$common" | cksum | cut -d' ' -f1)
  fi
  printf %s "$d"
}

default_base() {
  b=$(git symbolic-ref -q --short refs/remotes/origin/HEAD 2>/dev/null) && { printf %s "$b"; return; }
  for c in origin/main origin/master main master; do
    git rev-parse -q --verify "$c^{commit}" >/dev/null 2>&1 && { printf %s "$c"; return; }
  done
  b=$(git -C "$main" symbolic-ref -q --short HEAD 2>/dev/null) && { printf %s "$b"; return; }
  git rev-parse HEAD
}

branch_base() {
  b=$(git config "branch.workbench/$1.workbenchBase" 2>/dev/null) || b=$(default_base)
  printf %s "$b"
}

worktree_of() {
  git worktree list --porcelain | awk -v ref="refs/heads/workbench/$1" '
    /^worktree / { p = substr($0, 10) }
    $0 == "branch " ref { print p; exit }'
}

guard_state() {
  hp=$(git config core.hooksPath 2>/dev/null) && { printf 'off: core.hooksPath=%s' "$hp"; return; }
  hook=$common/hooks/pre-push
  if [ -L "$hook" ]; then printf 'off: foreign pre-push hook'
  elif [ ! -f "$hook" ]; then printf 'off: no pre-push hook'
  elif [ ! -x "$hook" ]; then printf 'off: pre-push not executable'
  elif cmp -s "$hook" "$HERE/pre-push"; then printf active
  elif [ "$(git hash-object "$hook")" = "$(git config --local --get workbench.guardHash || :)" ]; then printf outdated
  else printf 'off: foreign pre-push hook'
  fi
}

install_guard() {
  hook=$common/hooks/pre-push
  state=$(guard_state)
  case $state in
    active) printf present; return ;;
    outdated) result=updated ;;
    'off: no pre-push hook') result=installed ;;
    'off: core.hooksPath='*) printf 'skipped: %s' "${state#off: }"; return ;;
    *) printf 'skipped: pre-push exists'; return ;;
  esac
  mkdir -p "$common/hooks"
  pending=$(mktemp "$common/hooks/.workbench-XXXXXX")
  cp "$HERE/pre-push" "$pending" && chmod +x "$pending" || { rm -f "$pending"; return 1; }
  if [ "$result" = installed ]; then
    ln "$pending" "$hook" || { rm -f "$pending"; return 1; }
    rm -f "$pending"
  else
    mv -f "$pending" "$hook"
  fi
  git config --local workbench.guardHash "$(git hash-object "$HERE/pre-push")"
  printf %s "$result"
}

private_commits() {
  b=$(git config "branch.workbench/$1.workbenchBaseSha" 2>/dev/null) || b=
  if [ -n "$b" ]; then
    git rev-list "workbench/$1" --not --remotes "$b"
  else
    git rev-list "workbench/$1" --not --remotes
  fi
}

carriers_of() {
  git for-each-ref --format='%(refname:short)' refs/heads/ | while read -r b; do
    case $b in
      workbench/*) continue ;;
    esac
    for c in $(git rev-list "$b" --not --remotes); do
      case "
$1
" in
        *"
$c
"*)
          printf '%s ' "$b"
          break
          ;;
      esac
    done
  done
}

cmd_start() {
  [ $# -ge 1 ] && [ $# -le 2 ] || usage
  key=$1
  check_key "$key"
  repo_init
  branch=workbench/$key
  git rev-parse -q --verify "refs/heads/$branch" >/dev/null && die "branch $branch already exists"
  base=${2:-$(default_base)}
  base_sha=$(git rev-parse -q --verify "$base^{commit}") || die "base '$base' not found"
  rdir=$(repo_dir)
  dir=$rdir/$key
  [ ! -e "$dir" ] || die "$dir already exists"
  mkdir -p "$rdir"
  [ -f "$rdir/.repo" ] || printf '%s' "$common" >"$rdir/.repo"
  git worktree add -q --no-track -b "$branch" "$dir" "$base_sha" >/dev/null || die "git worktree add failed for $dir"
  git config "branch.$branch.pushRemote" "$NO_PUSH"
  git config "branch.$branch.workbenchBase" "$base"
  git config "branch.$branch.workbenchBaseSha" "$base_sha"
  guard=$(install_guard)
  notes=$common/workbench/$key/notes.md
  if [ ! -f "$notes" ]; then
    mkdir -p "${notes%/*}"
    printf '# %s\n\n## Задача\n\n## Гипотезы и подходы\n\n## Решения\n\n## Отброшено\n\n## Выкатки\n' "$key" >"$notes"
  fi
  printf 'worktree=%s\nbranch=%s\nbase=%s\nnotes=%s\nguard=%s\n' "$dir" "$branch" "$base" "$notes" "$guard"
}

cmd_status() {
  [ $# -le 1 ] || usage
  repo_init
  if [ $# -eq 1 ]; then
    check_key "$1"
    git rev-parse -q --verify "refs/heads/workbench/$1" >/dev/null || die "no branch workbench/$1"
    keys=$1
  else
    keys=$(git for-each-ref --format='%(refname)' refs/heads/workbench/ | sed 's|^refs/heads/workbench/||')
  fi
  [ -n "$keys" ] || { echo 'workbench: nothing in progress'; return; }
  printf 'guard=%s\n' "$(guard_state)"
  for k in $keys; do
    base=$(branch_base "$k")
    ahead=$(git rev-list --count "$base..workbench/$k" 2>/dev/null || echo '?')
    behind=$(git rev-list --count "workbench/$k..$base" 2>/dev/null || echo '?')
    stat=$(git diff --shortstat "$base...workbench/$k" 2>/dev/null | sed 's/^ *//')
    wt=$(worktree_of "$k")
    dirty=-
    [ -z "$wt" ] || [ ! -d "$wt" ] || dirty=$(git -C "$wt" status --porcelain | wc -l | tr -d ' ')
    notes=$common/workbench/$k/notes.md
    [ -f "$notes" ] || notes=-
    printf '%s\n  base=%s ahead=%s behind=%s\n  diff=%s\n  worktree=%s uncommitted=%s\n  notes=%s\n' \
      "$k" "$base" "$ahead" "$behind" "${stat:-none}" "${wt:--}" "$dirty" "$notes"
  done
}

cmd_check() {
  [ $# -eq 1 ] || usage
  repo_init
  sha=$(git rev-parse -q --verify "refs/heads/$1") || die "no local branch $1"
  printf 'refs/heads/%s %s refs/heads/%s 0000000000000000000000000000000000000000\n' "$1" "$sha" "$1" >"$common/workbench-check.$$"
  rc=0
  sh "$HERE/pre-push" origin origin <"$common/workbench-check.$$" || rc=$?
  rm -f "$common/workbench-check.$$"
  [ "$rc" -eq 0 ] || exit 1
  printf 'check=ok %s\n' "$1"
}

cmd_drop() {
  [ $# -eq 1 ] || usage
  key=$1
  check_key "$key"
  repo_init
  cd "$main"
  branch=workbench/$key
  git rev-parse -q --verify "refs/heads/$branch" >/dev/null || die "no branch $branch"
  p=$(private_commits "$key")
  if [ -n "$p" ]; then
    carriers=$(carriers_of "$p")
    [ -z "$carriers" ] || die "branches carry private commits of $branch: ${carriers% }; delete them or rebuild them as clean branches first"
  fi
  wt=$(worktree_of "$key")
  if [ -n "$wt" ]; then
    git worktree remove "$wt" || die "cannot remove worktree $wt (see git's message above); nothing was dropped"
  fi
  git branch -q -D "$branch"
  printf 'dropped=%s\nnotes_kept=%s\n' "$branch" "$common/workbench/$key/notes.md"
}

[ $# -ge 1 ] || usage
sub=$1
shift
case $sub in
  start) cmd_start "$@" ;;
  status) cmd_status "$@" ;;
  check) cmd_check "$@" ;;
  drop) cmd_drop "$@" ;;
  *) usage ;;
esac
