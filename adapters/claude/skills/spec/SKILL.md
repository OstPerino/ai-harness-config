---
name: spec
description: >
  Turns a feature request or a GitHub/Jira issue in an existing repository into
  an approved SDD spec: dialogue one question at a time, approaches, design in
  sections, then planner cuts it into partitions with owners. Trigger on
  "распиши план по #N", "сделай спеку для фичи", "давай сделаем фичу X",
  "разложи задачу перед кодом", "plan-feature 7", or any request to design a
  multi-partition change before coding. Use before sdd — sdd runs only from a
  spec this skill produced. Not for a brand-new project idea (project-architect)
  and not for one-partition fixes whose issue body is already the spec
  (issue-start).
---

# spec

Turn one feature into a spec that `sdd` can execute: what exists, the
boundary, the decisions, partitions with owners, acceptance. The spec is
written **with** the owner, not for them — every decision in it was either
said by the owner or approved by them.

<HARD-GATE>
Until the owner approves the written spec: no code, no briefs, no worktrees, no
issues in the tracker, no `sdd`. Reading code is allowed and expected. The gate
holds only for a feature: the solo and one-partition exits in §2 leave this
skill before it applies.
</HARD-GATE>

## 1. Load the project

- `{{INSTRUCTIONS}}` (and `{{LOCAL_INSTRUCTIONS}}`), especially the `## SDD` section: the
  layer table, tracker, `Issue на партию`.
- `.claude/context/STATUS.md` if present.
- The issue: `gh issue view <N>` for `Трекер: github`, the Jira MCP for
  `Трекер: jira <KEY>`. The issue body holds decisions already made — don't
  reopen them.
- No `## SDD` section yet: continue — `sdd` will set it up on its first run.
  For partition owners use the harness agents (`frontend-dev`, `mobile-dev`,
  `node-dev`, `devops-dev`, `test-dev`, `e2e-dev`) and say that the table is
  provisional.

## 2. Size it, out loud

Read enough code to answer two questions: is the "how" already decided, and
how much does it touch. Then pick one and say it in one line, so the owner can
override:

- **Solo** — every one holds:
  - the design is already fixed: a backend handoff, an issue or the existing
    patterns of the repo answer "how", down to endpoints and components;
  - one layer, roughly up to 10–15 files;
  - no independent chunks that would really gain from parallel executors;
  - no high-risk area: auth and access checks, money, data migrations.

  Say "делаю сам, без спеки: <почему одной фразой>" and leave this skill. Write
  the code yourself, run the project's gate, then one pass of the layer's
  reviewer from `## SDD` and one fix round. No spec, no planner, no briefs.
- **One partition** — a tracker issue already says what to change, one layer,
  and the owner wants it delivered by an executor. Say "это одна партия — иду
  через issue-start" and hand over to `issue-start`. Stop here.
- **Feature** — any of: a real choice between approaches, several layers or
  repositories, a large volume that splits into parallel chunks, a high-risk
  area. Say "это фича — пишу спеку". Continue.

Between solo and feature, the deciding question is whether the design still
has to be agreed with the owner. Already agreed elsewhere → solo.

## 3. Write back your understanding

A short note: the intended outcome, constraints, success criteria. Separate
**what the owner said** from **what you assume**. Ask the owner to correct it
before going further.

## 4. Questions — one per message

Only questions whose answer changes the design: purpose, boundary, behavior at
the edges, constraints. Prefer multiple choice with your recommendation first.
Don't ask what the code or `{{INSTRUCTIONS}}` already answers — read it.

## 5. Approaches — only for a real fork

If there are two or more viable designs with different costs, present 2–3 with
trade-offs and lead with your recommendation. No fork — skip this step and say
so.

## 6. Design in sections

Present the design section by section, scaled to complexity (a few sentences to
~300 words each): data and contracts, server, client, infra, migration,
testing — whichever apply. Ask after each section; revise until the owner says
it's right.

## 7. Partitions — dispatch planner

```
{{DELEGATE}} "planner", prompt: """
Mode: partitions
Project: <repo path>. Spec being written: <abs path of .sdd/specs/<feature>.md>.
Issue: <ref>. Stack: <summary>.
Agreed design:
<the approved sections, verbatim>
""")
```

Planner returns partitions (id, name, executor, reviewer, depends on), premises
with check commands, the security flag, open questions. Read it critically:
partitions that can't be green alone, owners not in the `## SDD` table, tests
pushed into a trailing partition — send those back or fix them yourself and say
so.

## 8. Assemble the spec — and re-check premises yourself

Fill `{{SKILLS_HOME}}/sdd/references/spec.md` and write it to
`.sdd/specs/<feature>.md` (or `docs/specs/<date>-<feature>.md` if the
repo already keeps specs there — `sdd` looks in both).

**Before writing, make sure git ignores `.sdd/`** — unless `## SDD` says
`Артефакты SDD: коммитить`. SDD files never go under `.claude/`: {{CLIENT}}
asks for permission on every write there. Work repo
(`## SDD` says `рабочий`, or the path is under `~/Job/`) → append to
`.git/info/exclude`, never to `.gitignore`. Pet repo → append to `.gitignore`.
Say what you added. A spec left untracked in a work repo ends up in someone's
`git add .`.

**Run every premise check yourself before writing "Что есть".** Planner's grep
was hours ago, the spec will be executed later still; a stale premise is the
main cause of empty partitions. Write today's date in the section header.

All partitions start as `todo`.

## 9. Owner approval

Give the path and ask the owner to read the spec. Revise on feedback. On
approval:

- `Issue на партию: да` → offer to create one issue per partition in the
  tracker, listing titles. Create them only after an explicit "да" — it is an
  outward action. Write the issue refs into the table.
- Say: «Спека утверждена: <path>. Запускаю `sdd`?»

## Rules

- One question per message.
- The spec is in Russian, like the rest of the SDD artifacts.
- Never dispatch a generic subagent for planning — partitions come from
  `planner`.
- Keep the spec thin: a map for executors, not a line-by-line script. If it is
  longer than the code it describes, cut it.
- The issue body stays the source of decisions; the spec adds the
  implementation layer and links to the issue instead of copying it.

## Visible frontend scope

For new UI or substantial redesign, use
`{{SKILLS_HOME}}/visual-review/references/workflow.md`: product purpose, composition
of key screens, action hierarchy, real content (including long localized headings),
semantic tokens/components and states. For broad redesigns specify a rendered
pilot on 1–2 characteristic screens before rollout. Offer concrete alternatives
only for an unresolved direction; preserve existing agreement. A small CSS fix
needs focused acceptance, not a new design spec. Include first-use empty/content
availability journeys without expanding product scope. Plan one rendered design
review and executor verification after fixes; never a second review round.
