#!/bin/sh
set -u

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
WB="${WORKBENCH_SH:-$ROOT/claude/skills/workbench/workbench.sh}"
SH_BIN="${SH:-sh}"
pass=0
total=0

GIT_CONFIG_GLOBAL=/dev/null
GIT_CONFIG_NOSYSTEM=1
GIT_AUTHOR_NAME=t
GIT_AUTHOR_EMAIL=t@example.com
GIT_COMMITTER_NAME=t
GIT_COMMITTER_EMAIL=t@example.com
export GIT_CONFIG_GLOBAL GIT_CONFIG_NOSYSTEM GIT_AUTHOR_NAME GIT_AUTHOR_EMAIL GIT_COMMITTER_NAME GIT_COMMITTER_EMAIL

build() {
  git init -q --bare "$sb/origin.git" || return 1
  git init -q -b main "$sb/app" || return 1
  echo one >"$sb/app/a.txt"
  git -C "$sb/app" add a.txt && git -C "$sb/app" commit -q -m init || return 1
  git -C "$sb/app" remote add origin "$sb/origin.git" || return 1
  git -C "$sb/app" push -q -u origin main 2>/dev/null || return 1
  git -C "$sb/app" remote set-head origin main || return 1
}

wb() { (cd "$sb/app" && WORKBENCH_HOME="$sb/wb" "$SH_BIN" "$WB" "$@"); }
wb_in() {
  d=$1
  shift
  (cd "$d" && WORKBENCH_HOME="$sb/wb" "$SH_BIN" "$WB" "$@")
}

run_case() {
  name=$1
  shift
  total=$((total + 1))
  (
    sb=$(mktemp -d "${TMPDIR:-/tmp}/workbench-test.XXXXXX") || exit 1
    [ -n "$sb" ] && [ -d "$sb" ] || exit 1
    trap 'rm -rf "$sb"' EXIT
    build || exit 1
    "$@"
  )
  rc=$?
  if [ "$rc" -eq 0 ]; then
    pass=$((pass + 1))
    echo "ok $name"
  else
    echo "FAIL $name"
  fi
}

commit_in() {
  echo "$2" >"$1/b.txt"
  git -C "$1" add b.txt && git -C "$1" commit -q -m "wip $2"
}

on_origin() { git -C "$sb/origin.git" rev-parse -q --verify "refs/heads/$1" >/dev/null; }

refused_by_guard() {
  d=$1
  shift
  if git -C "$d" push -q "$@" 2>"$sb/err"; then return 1; fi
  grep -q 'workbench-guard:' "$sb/err"
}

c_start_creates_worktree_branch_notes() {
  out=$(wb start PROJ-1) || return 1
  printf '%s\n' "$out" | grep -qx "worktree=$sb/wb/app/PROJ-1" || return 1
  printf '%s\n' "$out" | grep -qx 'base=origin/main' || return 1
  printf '%s\n' "$out" | grep -qx 'guard=installed' || return 1
  [ -f "$sb/wb/app/PROJ-1/a.txt" ] || return 1
  [ "$(git -C "$sb/wb/app/PROJ-1" symbolic-ref --short HEAD)" = workbench/PROJ-1 ] || return 1
  [ -f "$sb/app/.git/workbench/PROJ-1/notes.md" ] || return 1
  [ -z "$(git -C "$sb/app" status --porcelain)" ]
}

c_start_does_not_track_base() {
  wb start PROJ-1 >/dev/null || return 1
  git -C "$sb/app" config branch.workbench/PROJ-1.merge >/dev/null && return 1
  return 0
}

c_push_remote_blocks_without_hook() {
  wb start PROJ-1 >/dev/null || return 1
  [ "$(git -C "$sb/app" config branch.workbench/PROJ-1.pushRemote)" = workbench-no-push ] || return 1
  git -C "$sb/app" config core.hooksPath "$sb/nohooks" || return 1
  commit_in "$sb/wb/app/PROJ-1" x || return 1
  git -C "$sb/wb/app/PROJ-1" -c push.default=current -c push.autoSetupRemote=true push -q 2>"$sb/err" && return 1
  grep -q workbench-no-push "$sb/err" || return 1
  ! on_origin workbench/PROJ-1
}

c_empty_workbench_push_refused() {
  wb start PROJ-1 >/dev/null || return 1
  refused_by_guard "$sb/wb/app/PROJ-1" origin workbench/PROJ-1 || return 1
  ! on_origin workbench/PROJ-1
}

c_explicit_push_refused_by_hook() {
  wb start PROJ-1 >/dev/null || return 1
  commit_in "$sb/wb/app/PROJ-1" x || return 1
  refused_by_guard "$sb/wb/app/PROJ-1" origin workbench/PROJ-1 || return 1
  refused_by_guard "$sb/wb/app/PROJ-1" origin HEAD:feature/PROJ-1 || return 1
  refused_by_guard "$sb/app" --all origin || return 1
  ! on_origin feature/PROJ-1 && ! on_origin workbench/PROJ-1
}

c_delete_of_leaked_branch_allowed() {
  git -C "$sb/origin.git" branch workbench/PROJ-1 main || return 1
  wb start PROJ-1 >/dev/null || return 1
  git -C "$sb/app" push -q origin --delete workbench/PROJ-1 2>/dev/null || return 1
  ! on_origin workbench/PROJ-1
}

c_other_branch_push_allowed() {
  wb start PROJ-1 >/dev/null || return 1
  commit_in "$sb/wb/app/PROJ-1" x || return 1
  git -C "$sb/app" switch -q -c feature/PROJ-1 || return 1
  commit_in "$sb/app" y || return 1
  git -C "$sb/app" push -q origin feature/PROJ-1 2>/dev/null || return 1
  on_origin feature/PROJ-1
}

c_squashed_ship_branch_allowed() {
  wb start PROJ-1 >/dev/null || return 1
  commit_in "$sb/wb/app/PROJ-1" x || return 1
  commit_in "$sb/wb/app/PROJ-1" y || return 1
  git -C "$sb/app" switch -q -c feature/PROJ-1 || return 1
  git -C "$sb/app" merge -q --squash workbench/PROJ-1 >/dev/null || return 1
  git -C "$sb/app" commit -q -m 'feat: clean' || return 1
  git -C "$sb/app" push -q origin feature/PROJ-1 2>/dev/null || return 1
  on_origin feature/PROJ-1
}

c_squash_default_message_refused() {
  wb start PROJ-1 >/dev/null || return 1
  commit_in "$sb/wb/app/PROJ-1" x || return 1
  git -C "$sb/app" switch -q -c feature/PROJ-1 || return 1
  git -C "$sb/app" merge -q --squash workbench/PROJ-1 >/dev/null || return 1
  GIT_EDITOR=true git -C "$sb/app" commit -q || return 1
  git -C "$sb/app" log -1 --format=%B | grep -q 'Squashed commit' || return 1
  refused_by_guard "$sb/app" origin feature/PROJ-1 || return 1
  ! on_origin feature/PROJ-1
}

c_cherry_pick_x_refused() {
  wb start PROJ-1 >/dev/null || return 1
  commit_in "$sb/wb/app/PROJ-1" x || return 1
  git -C "$sb/app" switch -q -c feature/PROJ-1 || return 1
  git -C "$sb/app" cherry-pick -x workbench/PROJ-1 >/dev/null || return 1
  refused_by_guard "$sb/app" origin feature/PROJ-1
}

c_branch_from_workbench_refused() {
  wb start PROJ-1 >/dev/null || return 1
  commit_in "$sb/wb/app/PROJ-1" x || return 1
  git -C "$sb/app" branch feature/PROJ-1 workbench/PROJ-1 || return 1
  refused_by_guard "$sb/app" origin feature/PROJ-1 || return 1
  ! on_origin feature/PROJ-1
}

c_local_base_branch_still_pushable() {
  git -C "$sb/app" switch -q -c release || return 1
  commit_in "$sb/app" r || return 1
  out=$(wb start PROJ-2 release) || return 1
  printf '%s\n' "$out" | grep -qx 'base=release' || return 1
  [ -f "$sb/wb/app/PROJ-2/b.txt" ] || return 1
  commit_in "$sb/wb/app/PROJ-2" x || return 1
  git -C "$sb/app" push -q origin release 2>/dev/null || return 1
  on_origin release
}

c_repo_without_origin() {
  git init -q -b trunk "$sb/solo" || return 1
  echo one >"$sb/solo/a.txt"
  git -C "$sb/solo" add a.txt && git -C "$sb/solo" commit -q -m init || return 1
  out=$(wb_in "$sb/solo" start K-1) || return 1
  printf '%s\n' "$out" | grep -qx 'base=trunk' || return 1
  commit_in "$sb/wb/solo/K-1" x || return 1
  wb_in "$sb/wb/solo/K-1" status K-1 | grep -q 'ahead=1 behind=0' || return 1
  git init -q --bare "$sb/solo.git" || return 1
  git -C "$sb/solo" remote add origin "$sb/solo.git" || return 1
  git -C "$sb/solo" push -q origin trunk 2>/dev/null || return 1
  git -C "$sb/solo.git" rev-parse -q --verify refs/heads/trunk >/dev/null
}

c_start_twice_fails() {
  wb start PROJ-1 >/dev/null || return 1
  wb start PROJ-1 >/dev/null 2>&1 && return 1
  return 0
}

c_bad_keys_fail() {
  for k in '../x' '-x' 'a/b' '.x' 'a b' 'a;b' '' 'a.lock' 'x.'; do
    wb start "$k" >/dev/null 2>&1 && return 1
  done
  return 0
}

c_hookspath_skips_guard() {
  git -C "$sb/app" config core.hooksPath .husky || return 1
  out=$(wb start PROJ-1) || return 1
  printf '%s\n' "$out" | grep -qx 'guard=skipped: core.hooksPath=.husky' || return 1
  [ ! -e "$sb/app/.git/hooks/pre-push" ]
}

c_existing_prepush_untouched() {
  printf '#!/bin/sh\nexit 0\n' >"$sb/app/.git/hooks/pre-push"
  out=$(wb start PROJ-1) || return 1
  printf '%s\n' "$out" | grep -qx 'guard=skipped: pre-push exists' || return 1
  [ "$(cat "$sb/app/.git/hooks/pre-push")" = "$(printf '#!/bin/sh\nexit 0')" ]
}

c_wrapper_and_symlink_untouched() {
  hook=$sb/app/.git/hooks/pre-push
  printf '#!/bin/sh\n# workbench-guard\nexit 0\n' >"$hook"
  chmod +x "$hook"
  cp "$hook" "$sb/foreign"
  wb start PROJ-1 | grep -qx 'guard=skipped: pre-push exists' || return 1
  cmp "$hook" "$sb/foreign" || return 1
  rm "$hook"
  ln -s "$sb/foreign" "$hook"
  wb start PROJ-2 | grep -qx 'guard=skipped: pre-push exists' || return 1
  [ -L "$hook" ] && grep -qx 'exit 0' "$sb/foreign"
}

c_second_start_guard_present() {
  wb start PROJ-1 >/dev/null || return 1
  wb start PROJ-2 | grep -qx 'guard=present'
}

c_outdated_guard_updated() {
  wb start PROJ-1 >/dev/null || return 1
  printf '#!/bin/sh\n# workbench-guard\nexit 0\n' >"$sb/app/.git/hooks/pre-push"
  git -C "$sb/app" config workbench.guardHash "$(git hash-object "$sb/app/.git/hooks/pre-push")"
  wb status | grep -qx 'guard=outdated' || return 1
  wb start PROJ-2 | grep -qx 'guard=updated' || return 1
  wb status | grep -qx 'guard=active'
}

c_status_shows_guard_off() {
  wb start PROJ-1 >/dev/null || return 1
  wb status | grep -qx 'guard=active' || return 1
  git -C "$sb/app" config core.hooksPath .husky/_ || return 1
  wb status | grep -qx 'guard=off: core.hooksPath=.husky/_'
}

c_status_reports_ahead_and_dirty() {
  wb start PROJ-1 >/dev/null || return 1
  commit_in "$sb/wb/app/PROJ-1" x || return 1
  commit_in "$sb/wb/app/PROJ-1" y || return 1
  echo dirty >"$sb/wb/app/PROJ-1/c.txt"
  out=$(wb status) || return 1
  printf '%s\n' "$out" | grep -qx 'PROJ-1' || return 1
  printf '%s\n' "$out" | grep -q 'ahead=2 behind=0' || return 1
  printf '%s\n' "$out" | grep -q 'diff=1 file changed' || return 1
  printf '%s\n' "$out" | grep -q 'uncommitted=1'
}

c_status_from_worktree() {
  wb start PROJ-1 >/dev/null || return 1
  wb_in "$sb/wb/app/PROJ-1" status PROJ-1 | grep -q 'notes=/.*/app/.git/workbench/PROJ-1/notes.md$'
}

c_status_empty() {
  wb status | grep -q 'nothing in progress'
}

c_same_repo_name_separate_dirs() {
  mkdir -p "$sb/other" || return 1
  git init -q -b main "$sb/other/app" || return 1
  echo x >"$sb/other/app/a.txt"
  git -C "$sb/other/app" add a.txt && git -C "$sb/other/app" commit -q -m init || return 1
  wb start PROJ-1 >/dev/null || return 1
  out=$(wb_in "$sb/other/app" start PROJ-1) || return 1
  w=$(printf '%s\n' "$out" | sed -n 's/^worktree=//p')
  [ -n "$w" ] && [ "$w" != "$sb/wb/app/PROJ-1" ] && [ -d "$w" ]
}

c_drop_removes_branch_keeps_notes() {
  wb start PROJ-1 >/dev/null || return 1
  commit_in "$sb/wb/app/PROJ-1" x || return 1
  wb drop PROJ-1 >/dev/null || return 1
  [ ! -e "$sb/wb/app/PROJ-1" ] || return 1
  git -C "$sb/app" rev-parse -q --verify refs/heads/workbench/PROJ-1 >/dev/null && return 1
  [ -f "$sb/app/.git/workbench/PROJ-1/notes.md" ]
}

c_drop_from_own_worktree() {
  wb start PROJ-1 >/dev/null || return 1
  wb_in "$sb/wb/app/PROJ-1" drop PROJ-1 >/dev/null 2>&1 || return 1
  ! git -C "$sb/app" rev-parse -q --verify refs/heads/workbench/PROJ-1 >/dev/null
}

c_drop_dirty_refused() {
  wb start PROJ-1 >/dev/null || return 1
  echo dirty >"$sb/wb/app/PROJ-1/c.txt"
  wb drop PROJ-1 >/dev/null 2>&1 && return 1
  [ -f "$sb/wb/app/PROJ-1/c.txt" ] || return 1
  git -C "$sb/app" rev-parse -q --verify refs/heads/workbench/PROJ-1 >/dev/null
}

c_drop_refused_while_branch_carries_private_commits() {
  wb start PROJ-1 >/dev/null || return 1
  commit_in "$sb/wb/app/PROJ-1" x || return 1
  git -C "$sb/app" branch feature/PROJ-1 workbench/PROJ-1 || return 1
  wb drop PROJ-1 2>"$sb/err" >/dev/null && return 1
  grep -q 'feature/PROJ-1' "$sb/err" || return 1
  git -C "$sb/app" rev-parse -q --verify refs/heads/workbench/PROJ-1 >/dev/null || return 1
  git -C "$sb/app" branch -q -D feature/PROJ-1 || return 1
  wb drop PROJ-1 >/dev/null
}

c_check_passes_clean_branch_without_hook() {
  wb start PROJ-1 >/dev/null || return 1
  git -C "$sb/app" config core.hooksPath "$sb/nohooks" || return 1
  commit_in "$sb/wb/app/PROJ-1" x || return 1
  git -C "$sb/app" switch -q -c feature/PROJ-1 || return 1
  git -C "$sb/app" merge -q --squash workbench/PROJ-1 >/dev/null || return 1
  git -C "$sb/app" commit -q -m 'feat: clean' || return 1
  wb check feature/PROJ-1 | grep -qx 'check=ok feature/PROJ-1'
}

c_check_refuses_carrier_without_hook() {
  wb start PROJ-1 >/dev/null || return 1
  git -C "$sb/app" config core.hooksPath "$sb/nohooks" || return 1
  commit_in "$sb/wb/app/PROJ-1" x || return 1
  git -C "$sb/app" branch feature/PROJ-1 workbench/PROJ-1 || return 1
  wb check feature/PROJ-1 >/dev/null 2>"$sb/err" && return 1
  grep -q 'workbench-guard:' "$sb/err" || return 1
  [ -z "$(find "$sb/app/.git" -maxdepth 1 -name 'workbench-check.*')" ]
}

c_outside_repo_fails() {
  mkdir "$sb/plain"
  (cd "$sb/plain" && GIT_CEILING_DIRECTORIES="$sb" WORKBENCH_HOME="$sb/wb" "$SH_BIN" "$WB" status) >/dev/null 2>&1 && return 1
  return 0
}

for c in start_creates_worktree_branch_notes start_does_not_track_base push_remote_blocks_without_hook \
  empty_workbench_push_refused explicit_push_refused_by_hook delete_of_leaked_branch_allowed \
  other_branch_push_allowed squashed_ship_branch_allowed squash_default_message_refused \
  cherry_pick_x_refused branch_from_workbench_refused local_base_branch_still_pushable \
  repo_without_origin start_twice_fails bad_keys_fail hookspath_skips_guard existing_prepush_untouched \
  wrapper_and_symlink_untouched second_start_guard_present outdated_guard_updated status_shows_guard_off status_reports_ahead_and_dirty \
  status_from_worktree status_empty same_repo_name_separate_dirs drop_removes_branch_keeps_notes \
  drop_from_own_worktree drop_dirty_refused drop_refused_while_branch_carries_private_commits \
  check_passes_clean_branch_without_hook check_refuses_carrier_without_hook outside_repo_fails; do
  run_case "$c" "c_$c"
done

echo "$pass/$total passed"
[ "$pass" -eq "$total" ]
