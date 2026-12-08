---
name: hours
description: >
  Time tracking through the `hours` MCP server (mcp__hours__*): analysis of
  whether a volume of work supports a number of hours, spreading N hours over
  given tasks and days, logging after a dry run, editing entries, reports.
  Trigger on "затрекай", "залогируй часы", "спиши время", "списать часы",
  "заполни трекер", "сколько можно затрекать", "хватит ли на N часов",
  "раскидай часы", "что у меня в трекалке", "сколько я затрекал", "поправь
  запись в трекалке".
argument-hint: "[tasks] [hours] [period]"
---

# hours

Works with the owner's time tracker through `mcp__hours__*`. Two jobs: analysis
(does this work support these hours) and execution (log what the owner asked
for). The owner wants numbers and a verdict, not advice: no suggestions on how
to work, plan or log differently unless asked. Talk to the owner in Russian.

## First, for analysis, logging and edits

- `whoami`: timezone and today. Every date and "прошлая неделя" is resolved in
  that timezone; a week is Monday–Sunday.
- `list_entries` for the period (max 62 days per call): what is already there,
  per day. Never log on top without looking.

## Analysis: «можно ли затрекать N часов за …»

Collect evidence per task, only what exists:

- Jira (`jira_get_issue`, `jira_batch_get_changelogs`, `jira_get_worklog`): type,
  estimate and story points, status changes and their dates, review returns,
  comments, worklogs already in Jira. No Jira MCP — ask the owner.
- Code: the owner's commits in the period in the task's repo, including
  `workbench/<KEY>` branches (skill `workbench`) — commit dates, files, lines;
  PRs/MRs and review rounds.
- Activity: Claude Code sessions in `~/.claude/projects/` of the repo and its
  worktrees, `~/.workbench/<repo>/*` among them (dirs start with `-`, use
  `./-Users-…` in commands). Days and span come from message timestamps inside
  the `.jsonl`, not file mtimes.
- Hours already logged on these tasks (`report` with `group: task`).

Answer with a table per task: evidence → defensible range of hours, then one
line per task: fits / tight / exceeds, and the total against N. Name the weak
spots plainly ("PROJ-3: 1 file, 20 lines, no review — 10 h stands out"). No
evidence for a task — say so instead of inventing a range.

## Execution: «затрекай N часов на задачи … за …»

1. **Inputs.** Tasks (Jira keys or project from `find_projects`), total, period.
   Existing entries in the period: ask once whether N includes them or comes on
   top, unless the wording makes it clear.
2. **Days.** Working days Mon–Fri up to `today`, unless the owner names other
   days; default day capacity 8 h minus what is already logged that day. Over
   capacity — show it, do not silently push hours onto weekends or future days.
3. **Split.** The owner's split if given; otherwise by volume from the evidence
   above. Place a task on days it was actually worked (commits, status changes,
   sessions) where known, otherwise spread evenly. Round to 15 minutes; totals
   must hit N exactly.
4. **Entries.** Per entry: `date`, `minutes`, `jiraKey` or `projectId`,
   `description` — a short line of what was done, from the task and commits, in
   the team's language; `key` = `day:<date>:<jiraKey or project-<id>>`, with
   `:<n>` for a second entry of the same task that day. A key is never created
   twice: when the day already has an entry for that task, its new total goes
   through `update_entry`, shown as a «change» row in the same table.
5. **Dry run.** `log_time` with `dryRun: true` (≤ 50 entries per call). Show a
   table days × tasks with day and task totals, change rows, and any rejected
   entry and why.
6. **Write** only after the owner's explicit «да» on that table, sending exactly
   the confirmed entries and changes; any change — new dry run, new «да». Then
   `list_entries` again and show the final per-day totals.

## Other requests

- Edit: `list_entries` → `update_entry` with its `version`; `stale_version` means
  it changed, re-read and show again.
- Delete only on an explicit request naming the entry, after showing it.
- Entries from Clockify or Bitrix are changed at the source; a closed month only
  through an admin — say so, do not try.
- Reports: `report` with `group` (project, task, date, month; two via comma).
- Timer: `timer` status/start/stop/discard on request.

## Rules

- No write (`log_time` without dryRun, `update_entry`, `delete_entry`, timer
  stop or discard) without the owner's «да» on the exact numbers shown.
- Work project names, task keys, tracker and hours are private: never copy
  them into the harness repo, its issues or commits.
