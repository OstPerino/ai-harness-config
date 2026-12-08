# Visual inspection rubric

Apply the existing design system and accepted brief first. Professional quality
means a coherent, usable product suited to its audience, not resemblance to
Linear, Raycast, Vercel or a particular fashion. A restrained interface may
deserve a high score without extra decoration.

## Pass A — observable defects

For every required screen/state and viewport, inspect:

- Horizontal overflow, clipping, overlaps, wrapping and alignment. Measure
  content/viewport dimensions where useful; do not conceal lost content with
  `overflow: hidden` and call the defect fixed.
- Navigation adaptation, component stacking, form/table usability and touch
  targets on narrow screens. Test long realistic localized headings.
- Keyboard reachability, visible focus, focus containment/return for dialogs,
  hover, disabled and validation states. Interactions need an observed result.
- Loading, empty, unavailable-content and error states, with the next action
  a user can actually complete. A first catalog entry must not promise content
  that does not exist without clearly communicating availability.
- Text and UI contrast when measurable, semantic state colors and readable
  surfaces in configured light/dark themes. Record the measurement method;
  visual suspicion is not a measured contrast ratio.

DOM/accessibility inspection supplements screenshots. A heading-level skip can
be objectively observed, while its effect on the visible hierarchy still needs
the rendered screen. No static checklist certifies every keyboard interaction.

## Pass B — explainable critique

| Dimension | Questions tied to user experience |
|---|---|
| Visual hierarchy | Is the next action clear? Do heading scale, weight and contrast distinguish primary from secondary information? |
| Layout/composition | Do grid, alignment, max width and whitespace group related content? Is the main task stranded in an empty region or buried in equal-weight cards? |
| Typography | Is the scale coherent? Are line length, height, weight and wrapping readable with actual text? Are heading, label and body roles distinguishable? |
| Color/surfaces | Do semantic colors and surface levels express the same meaning across screens/themes? Do borders/accents compete with the task? |
| Components | Do equivalent buttons, fields, cards, navigation and dialogs share conventions and states? Are affordances clear? |
| Information architecture | Are grouping and navigation understandable? Are the current step, next action and available content discoverable without scanning everything? |
| Responsive design | Does each required viewport retain the hierarchy and usable interactions, including forms and tables? |
| Interaction quality | Are loading/error/empty/disabled/validation states understandable? Does the keyboard path work, with feedback and a way out? |
| Product polish | Do spacing, icons, radii, density and component choices read as one product serving this purpose? |

Do not flag gradients, rounded cards, simple palettes or sparse layouts merely
because they appear in generated interfaces. Explain the specific conflict:
equal visual weight hides the next task; a large gap separates a heading from
its action; inconsistent icons suggest different meanings for equivalent actions.
Recommend a minimal correction consistent with the brief, not an arbitrary
replacement design system.

## Findings and severity

Each finding identifies route/screen, viewport, state, component/region,
observed problem, user impact, relative screenshot evidence, recommended change
and an acceptance criterion that an executor can verify. Keep stable IDs.

| Severity | User impact |
|---|---|
| BLOCKER | Interface or critical journey unusable or seriously broken |
| HIGH | Major visual/UX defect affecting the primary workflow |
| MEDIUM | Noticeable inconsistency or usability issue |
| LOW | Minor polish improvement |

Example: “At 375 px, the 640 px topic table extends past the right edge; the
chapter action is off-screen. Use the existing stacked row pattern. Acceptance:
the chapter action is visible and keyboard reachable at 375 px with the long
chapter title, with no page-level horizontal overflow.”

Avoid “looks ugly,” “needs a modern feel,” and requirements based only on taste.
If a concern lacks evidence, name the unverified check instead of recording a
confirmed defect. Do not manufacture a minimum number of findings.

## Scores and verdict

Scores are heuristic judgments from 0 to 10, each with a short reason tied to
the inspected screens. Follow the runtime's published dimensions and weights;
do not invent a second formula. Information architecture must be discussed and
its user impact reflected in hierarchy/layout/interaction findings and scores.

- 0–2: unusable or fundamentally incoherent for the task.
- 3–4: substantial defects obscure the primary workflow.
- 5–6: usable sections, but visible inconsistencies or weak hierarchy remain.
- 7–8: coherent, readable and usable across the required scope; limited issues.
- 9–10: exceptionally well resolved for the brief, with supporting evidence.

For `scope: full`, omit the scorecard when a dimension lacks sufficient evidence;
never award a high score to missing coverage. For `scope: focused`, omit the
scorecard entirely: completion depends on the affected region's coverage and
acceptance, with null scores/overall. It does not claim whole-product quality.
The overall number cannot override a BLOCKER, a failed
critical journey, a major responsive defect or a missing required page.

The runtime documents status precedence and thresholds. Preserve confirmed
defects even when incomplete coverage makes the final status BLOCKED. After
fixes, the executor records verification; it does not rescore the initial review.
