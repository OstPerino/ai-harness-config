---
name: workbench
description: >
  Private development space for a work task: code with AI ahead of time in a
  local workbench/<KEY> branch and worktree that never get pushed, keep
  hypotheses and rejected approaches in untracked notes inside .git, and ship
  finished parts to the real repo as clean commits on the owner's command,
  agreeing Jira moves first. Trigger on "workbench", "верстак", "начни на
  верстаке PROJ-123", "что на верстаке", "выкатывай <KEY>", "выкати <KEY> с
  верстака", "убери с верстака". A deploy request ("выкати на стейдж") is not a
  ship.
argument-hint: "start <KEY> [<base>] | status [<KEY>] | ship <KEY> [<part>] | check <branch> | drop <KEY>"
---

# workbench

The owner writes code with AI as soon as requirements exist, thinks and
experiments while it is built, and ships to the work repo only what is finished,
as a clean history, at a pace they choose. Everything before shipping stays
between the owner and {{CLIENT}}. Talk to the owner in Russian.

Mechanics live in `{{SKILLS_HOME}}/workbench/workbench.sh` (call it `wb` below).
Run it from the work repo's main checkout or any of its worktrees.

## Layout

| what | where | pushed |
|---|---|---|
| code, any history | branch `workbench/<KEY>`, worktree `~/.workbench/<repo>/<KEY>` | no: guard and rules below |
| thinking | `<git-common-dir>/workbench/<KEY>/notes.md`, untracked; lost on re-clone | no |
| shipped work | a branch named by the repo's rules, clean commits | yes, on command |

What stops a leak:
- `branch.workbench/<KEY>.pushRemote` points to a remote that does not exist,
  so a bare `git push` from the workbench fails;
- the `pre-push` guard refuses a push of a `workbench/*` ref, of a ref carrying
  unpublished workbench commits, and of a commit whose message quotes a private
  commit hash (default `merge --squash` message, `cherry-pick -x`);
- the hard rules below. A plain `cherry-pick` or `rebase` copies commits under
  new hashes and passes the guard: only the rules stop that.

The guard is not installed when the repo already has a `pre-push` hook or
`core.hooksPath` (husky, lefthook), and `npm install` of such a repo can switch
it off later. `wb status` prints `guard=active|outdated|off: <why>`; `outdated`
is fixed by the next `wb start`. Off — tell the owner; `wb check` in ship
step 6 runs the same checks without the hook.

## start `<KEY>` [`<base>`]

1. Read the task first: `jira_get_issue` for a Jira key (description, acceptance
   criteria, linked issues). A key without Jira is fine, e.g. `spike-cache`. No
   Jira MCP — ask the owner for the task text.
2. `git fetch`, then `sh {{SKILLS_HOME}}/workbench/workbench.sh start <KEY>
   [<base>]`. Base defaults to `origin/HEAD`; pass `origin/<branch>` for
   another one. A local branch works too, its commits are not treated as
   private.
3. Write the task summary into the notes `## Задача`.
4. Work only inside the printed worktree: `cd` there. Follow the repo's code
   rules, reviewers and checks. Its delivery steps — pushing, opening PRs/MRs
   or issues, moving Jira, committing specs, creating branches other than
   `workbench/<KEY>` — are replaced by `ship` below and never run from the
   workbench. Install dependencies there if the project needs them, then
   `wb status` and report the guard line.

## While working

- Commit often, messages can be anything (`try B: cache in redis`). If the
  repo's own commit hook rejects them, `git commit --no-verify` is allowed on
  `workbench/*` only.
- Keep notes current: hypotheses, approaches tried and why dropped, decisions,
  open questions. This is the owner's thinking log; write it so they can pick up
  after a week.
- Several tasks in parallel are fine: one key, one branch, one worktree.
- Base moved on and conflicts are coming: `git fetch && git merge <base>` into
  the workbench branch. History there is private, merges are fine, never rebase.

## status [`<KEY>`]

`wb status` prints per task: base, commits ahead/behind, diff size, worktree,
uncommitted files, notes. Add per task in 1–2 lines what is ready and what is
raw (read notes and the diff), and what was already shipped (`## Выкатки`).
After a ship, judge what is left by the diff, not by `ahead`: shipped work
moves as content, so its workbench commits stay counted.

## ship `<KEY>` [`<part>`] — only on the owner's command

The owner may ship the whole task or a part ("выкатывай только миграцию").

1. **Rules of the repo.** Read `{{INSTRUCTIONS}}`, `docs/GIT_FLOW.md`, `CONTRIBUTING*`,
   the PR/MR template, commitlint/husky config, recent `git log` on the base:
   branch naming, commit format, language, attribution (global rule: work repos
   follow the repo, no rule means no attribution), merge request flow.
2. **Starting point.** `git fetch`. If an earlier ship branch of this task is
   still unmerged, the new branch goes on top of it, with its PR/MR targeting
   it when the repo allows stacked MRs; otherwise ask the owner whether to wait.
   Otherwise start from the fresh base.
3. **What ships.** Diff the workbench branch against that starting point. Pick
   the files or hunks of `<part>`. Leave out debug code, experiments, notes,
   anything not finished.
4. **Plan, then wait.** Show the owner:
   - branch name and its starting point;
   - commits in order: message + files, each a self-contained step a person
     would write, building and passing tests on its own;
   - Jira: `jira_get_transitions` for each affected issue, proposed moves and
     comments. Jira moves depend on the project, so they are agreed every time,
     never assumed;
   - push and PR/MR target.
   Nothing is created until the owner agrees; edit the plan as they say.
5. **Build the branch.** Where: the owner's main checkout if `git status` is
   clean (dependencies are there); note its current branch and switch back
   after pushing. Dirty checkout — ask. Create the branch from the starting
   point and bring changes over as content:
   `git diff --binary <start>...workbench/<KEY> -- <paths> | git apply --index`
   (carries deletions and renames), hunks for parts of files, or
   `git merge --squash workbench/<KEY>` when the whole task ships. Commit per
   plan, always with your own message (`-m` or `-F`), never the default
   squash message. Never a plain merge, cherry-pick, rebase or branch off
   workbench commits: they carry the private history.
6. **Checks.** Run the repo's lint, typecheck, tests, build on the ship branch
   and read the output. Red means stop and fix on the workbench first. Then
   `wb check <ship-branch>` whatever the guard state, and stop unless it prints
   `check=ok`. Read `git log --format=%B <start>..<ship-branch>`: no experiment
   names, notes or workbench wording.
7. **Out, on a separate go.** Push, open the PR/MR with the repo's template,
   apply the agreed Jira moves. Then append to notes `## Выкатки`: date, branch,
   commits, what is left on the workbench.
8. After the PR/MR is merged: `git fetch && git merge <base>` into the
   workbench branch so the next ship diffs only what is left.

Hours are not part of shipping: never propose Jira worklogs or tracker entries
here; the owner asks for hours separately (skill `hours`).

## drop `<KEY>`

Only on the owner's command, after showing `wb status <KEY>` and naming what
is unshipped. `wb drop <KEY>` removes the worktree and the branch, refuses on
uncommitted files, keeps the notes. Never force it.

## Hard rules

- Never push `workbench/*`, never branch, plain-merge or cherry-pick its
  commits into anything that is pushed, never pass `--no-verify` to a push.
- Nothing from notes, workbench commit messages, experiments or this process
  appears in shipped commits, PR/MR texts or Jira comments: shipped history
  reads as ordinary work on the task.
- No push, PR/MR, Jira move or comment without the owner's explicit go on the
  shown plan. Changed plan — show again.
- Notes and the workbench are private: never copy them into a repo, an issue or
  the harness repo.
