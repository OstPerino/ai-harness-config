# Runtime and report contract

Use Python 3.11+, Node.js and an already installed Playwright package/browser.
This skill does not install packages. It can use the project's `playwright`
package or an explicit package path through `PLAYWRIGHT_MODULE`. Chromium uses
the `chrome` channel by default; override `VISUAL_REVIEW_BROWSER_CHANNEL` only
for an installed channel. No application framework is assumed.

## Configure the scoped review

Copy [the project example](../examples/project.config.json) to the project and
replace its URL/routes/readiness selectors with those inspected in the app.
Add required states/actions and design guideline references. The default example
only captures a loaded screen; it does not constitute an interaction test plan.
For a small CSS correction, use [the focused example](../examples/small-css.config.json)
with [its concrete scope and acceptance](../examples/small-css.md). Keep that
short contract in the existing task/brief; no new design document is required.

[config.schema.json](../schemas/config.schema.json) defines accepted fields:

| Field | Meaning/default |
|---|---|
| `base_url` | Required HTTP(S) URL; no credentials, query or fragment; loopback by default |
| `scope` | `full` by default; `focused` checks the brief's affected region without a product scorecard |
| `routes` | Required IDs, paths and states; each state has a readiness selector and optional actions |
| `viewports` | Default mobile 375×812, tablet 768×1024, desktop 1440×900; additional widths allowed, these three retained |
| `design_guidelines` | Project design-document references; reviewer reads them, capture does not evaluate them |
| `screenshot_dir` | Relative directory inside the artifact root; default `screenshots` |
| `min_score`, `fail_on_high` | Overall threshold 7/10; HIGH blocks by default |
| `max_review_iterations` | Fixed at 1; larger values are rejected |
| `allow_remote` | False; enable only for an explicitly authorized test environment |
| `mask_selectors` | Additional sensitive regions to mask before screenshots |
| `start_command` | Optional argv array, executed only by the wrapper with explicit `--start` |
| `start_timeout_seconds` | Startup bound, default 30; accepted range 1–120 |

States are isolated browser contexts. For actions that navigate, set the state’s `final_route` to the destination route ID. Declare safe `click`, `hover`, `press`,
`expect_visible` or `expect_hidden` actions with a selector and `safe: true`;
`press` can specify `key`. That declaration is the task owner's assessment of
the action, not a browser sandbox or proof it is harmless. Do not use destructive
or production transactions. Use existing project scenarios for richer flows.

For authentication, point `VISUAL_REVIEW_STORAGE_STATE` at an approved local
test-auth file outside the artifact directory. Do not put credentials in JSON,
command arguments or reports. Password inputs are masked by capture, but this
does not hide arbitrary private text: use safe seeded data, additional masks,
or record BLOCKED when evidence cannot be safely retained.

## Capture and inspect

From the application directory, with `VISUAL_SKILL` set to the installed skill
directory and `VISUAL_ARTIFACTS` to a new review directory:

```sh
python3 "$VISUAL_SKILL/scripts/visual_review.py" validate-config --config visual-review.config.json
python3 "$VISUAL_SKILL/scripts/run_capture.py" --config visual-review.config.json --artifacts "$VISUAL_ARTIFACTS"
```

Use `--start` on `run_capture.py` only when the authorized workflow includes
starting the configured app. The wrapper runs argv without a shell, bounds
startup and terminates its own process group on completion/failure. Without
`--start`, it uses the existing server and does not stop it. The direct batch
command is also available:

```sh
node "$VISUAL_SKILL/scripts/capture.mjs" --config visual-review.config.json --artifacts "$VISUAL_ARTIFACTS"
```

Capture writes PNGs and `capture.json` containing bounded coverage/diagnostics.
It returns 0 for completed checks, 1 for a detected failure and 2 for blocked
capture. Capture exit 0 is not visual approval: `viewed` remains false and no
scores are assigned. Preserve the failed command's exit code; inspect its
evidence rather than dropping the failed states from the matrix.

Open the actual PNGs with the image viewer, inspect required details and then
write observations. Use targeted MCP interactions/DOM measurements where the
batch result needs explanation. Do not paste whole accessibility trees, raw
responses or repetitive screenshots into the conversation.

## Finalize the one review

The reviewer writes observations according to
[observations.schema.json](../schemas/observations.schema.json):

- `summary`, `information_architecture`, `limitations` explain the observed scope.
- `coverage` names route/state/viewport IDs, status, notes and relative screenshot;
  set `viewed: true` only after opening it. Preserve measured critical-flow or
  major-layout failure flags. Every requested matrix entry is required for PASS.
- `findings` records stable IDs, severity, route, viewport, region, description,
  impact, evidence paths, correction and acceptance. Initial findings are OPEN;
  include the state in the description/region when relevant.
- In `scope: full`, `scores` supplies the eight score/explanation pairs below
  only when evidence supports assessment. If evidence cannot support a dimension,
  leave the scorecard absent and report what is unverified. In `scope: focused`,
  omit `scores`: the report retains null scores/overall and explicitly names its
  scope; only the brief's region and acceptance are being verified.

```sh
python3 "$VISUAL_SKILL/scripts/visual_review.py" finalize --config visual-review.config.json --observations observations.json --artifacts "$VISUAL_ARTIFACTS"
```

Output: immutable `review.json` and `review.md`. JSON includes scope, review ID, UTC
timestamp, commit hash when available, URL, coverage, scorecard, weights,
findings, evidence paths and final status. Run from the app checkout so the
commit identifies the app. See [review.schema.json](../schemas/review.schema.json).

| Score key | Weight |
|---|---:|
| `visual_hierarchy` | 0.15 |
| `layout` | 0.15 |
| `typography` | 0.10 |
| `color_consistency` | 0.10 |
| `component_consistency` | 0.10 |
| `responsive_design` | 0.15 |
| `interaction_quality` | 0.15 |
| `product_polish` | 0.10 |

For `full`, overall = sum(score × weight), rounded to two decimals. These are
heuristic assessments. Status precedence: incomplete coverage or missing viewed
evidence → BLOCKED with null scores; otherwise BLOCKER, configured HIGH, failed
check, critical flow or major responsive defect → FAILED. Full reviews also
require scores and meet `min_score`; focused reviews retain null scores/overall
and can pass on complete evidence and passing scoped acceptance without that
threshold. Otherwise PASSED. Confirmed findings remain visible under BLOCKED.
Exit codes are 0 PASSED, 1 FAILED, 2 BLOCKED/invalid input. An invalid input may
produce no report; the caller must inspect both exit status and output files.

The validator reads the bundled schemas. It implements only their used subset:
`type`, `properties`, `required`, `additionalProperties`, `items`, `minItems`,
`minLength`, `minimum`, `maximum`, `enum`, `const`, `anyOf`, and `$schema` metadata.
It rejects unsupported keywords and unknown input fields; it is not a general
JSON Schema engine. Semantic checks additionally validate IDs, coverage, evidence
paths and score policy. Filesystem evidence checks cannot prove that a person or
agent inspected an image or that its visual judgment is correct.

## Executor verification after fixes

Keep the initial report and scores unchanged. Capture affected states into a new
directory, view them, then write
[verification input](../schemas/verification-input.schema.json) with every
original finding ID, current status, relative evidence, `viewed: true`, acceptance
notes and actual `checks_passed`. Include affected coverage rows; every initially
failed browser/critical-flow/major-layout check needs passing current evidence.
ACCEPTED requires an explicit owner's authorization reference; never fabricate it.

```sh
python3 "$VISUAL_SKILL/scripts/visual_review.py" verify-fixes --review "$VISUAL_ARTIFACTS/review.json" --observations verification-input.json --artifacts "$VISUAL_FIX_ARTIFACTS"
```

This creates `verification.json`/`verification.md`, retains review count 1 and
never launches a reviewer or creates another scorecard. OPEN/REGRESSED stay
visible. An initial BLOCKED review remains BLOCKED: executor checks cannot
retroactively establish the missing independent review. Return the unresolved
coverage and required human decision. Do not retry the reviewer automatically.

[blocked-observations.json](../examples/blocked-observations.json) demonstrates
how to report unavailable browser coverage without fictitious evidence or scores.
