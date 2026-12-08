# Frontend evidence contract

## Scale the work

| Task | Executor receives | Executor produces | Independent review |
|---|---|---|---|
| New UI / major redesign | Product job, users, agreed direction or concrete open alternatives, key screens/actions, real content, tokens/components, states and acceptance | Rendered pilot on 1–2 characteristic screens before rollout; complete affected-route evidence afterward | One design review of the resulting affected experience; code review owns implementation |
| Small CSS correction | Existing direction, affected selector/component, expected visible change and neighboring layout constraints | `scope: focused`; screenshots/checks at mobile/tablet/desktop and relevant states; no new design spec or scorecard | One focused review of the region, with null scores/overall and no claim about whole-product quality |
| Browser unavailable | Same scoped contract, known access failure | Build/test evidence plus exact unverified routes/states; BLOCKED visual result | No visual PASS inferred from code or existing screenshots |
| Fixes after first review | Original immutable review and stable finding IDs | Fix diff, rerun affected checks, viewed current screenshots, acceptance outcome per ID | No second independent review; executor verification is separate |

The pilot validates the design direction before broad implementation. It is
performed by the executor and, when direction remains open, the owner. Do not
send it for an extra independent review. A previously accepted direction does
not need another owner permission cycle.

## Design brief for a substantial change

Keep this in the project's existing brief/design document; do not create a
parallel document system:

- Product job and audience: what the user must understand and do first.
- Visual concept: explain why the composition suits that job; a palette and
  spacing list alone are insufficient. Include key screen regions and the
  order of primary/secondary actions, using layouts or rendered examples.
- Representative content: realistic lengths, counts and densities, long
  localized headings, empty and populated cases. Identify genuine missing
  content instead of pretending fixtures are shipped product material.
- Shared decisions: semantic color/type/spacing tokens, reusable components
  and their loading/error/empty/disabled/focus states.
- Pilot: 1–2 representative screens and observable criteria for continuing
  rollout; reuse the agreed direction and project design system.
- Coverage: routes × viewports × applicable states, critical journey, keyboard
  path, test data, safe access and browser command. Explain excluded states.

`frontend-design` helps form a direction. `ui-ux-pro-max` supplies relevant
references, not authority to replace a project's design. For substantial work,
search product/layout, typography and interaction concerns relevant to the
brief; a query about form labels cannot establish screen composition. Explain
the chosen decisions through the resulting screens. Neither skill needs to be
loaded for a trivial correction already specified by the task.

## Handoff to reviewers

The frontend executor names the direction reference, current commit/diff,
routes, safe URL/start procedure, data assumptions, commands/results and image
paths it actually opened. Include the first journey with empty history/progress,
unavailable materials, loading and errors where applicable. Follow prominent
catalog links to actual content; working navigation alone is insufficient.

`frontend-reviewer` reads code and tests. `design-reviewer` opens the rendered
screens and inspects visual hierarchy, composition, typography, density,
navigation, responsive layout, feedback and agreement with the direction.
Findings that share one root problem have one ID and cross-references, not two
independent repair tasks. Neither role can substitute its evidence for the other.

## Completion evidence

- Applicable project gates passed with actual exit codes.
- Required route/viewport/state coverage and critical interactions are recorded.
- Screenshots exist, were opened, contain safe data and support the findings.
- The one independent report is schema-valid and its failures reach the lead.
- After corrections, original scores/report stay unchanged. The executor's
  verification maps IDs to current evidence and reports remaining issues.
- Missing evidence, unavailable browser or inaccessible required content is
  visible in status and limitations; no claim of full visual completion.

Do not silently treat missing product content as a redesign mandate. If the
agreed scope excludes it, report the misleading entry point or unavailable
journey and the owner's product decision needed to unblock it.
