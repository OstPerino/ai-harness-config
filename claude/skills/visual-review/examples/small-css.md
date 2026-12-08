# Focused CSS example

This is an example task contract, not a claimed test result. Replace the route,
selector and text with those in the application; keep the contract in the
existing issue/brief or copy it beside the example config.

**Scope:** the main screen heading and its immediate container. Correct wrapping
of the existing long Russian heading while retaining the agreed typography,
spacing and surrounding components. No visual redesign or new tokens.

**Representative text:** «Как выбрать следующий шаг обучения и продолжить практику
после длительного перерыва». Use actual product text of comparable length when
it exists; do not replace production content merely to run the check.

**Acceptance:** at 375, 768 and 1440 CSS pixels, the complete heading is visible
without clipping, ellipsis or overlap with adjacent content. The page has no
horizontal overflow caused by the heading. The adjacent primary action remains
visible, and its existing keyboard focus remains reachable and visible if the
changed container affects it. Typography and spacing retain the project's tokens.

**Evidence:** capture the affected screen at all three widths with representative
long content, inspect those images and confirm wrapping and neighboring layout.
Add the action/focus state to the config when that interaction is affected.
Use `scope: focused`, omit scores, and report the affected region and acceptance
in observation notes. The report's scores/overall stay null; PASSED applies only
to this correction. After the one review, the executor fixes and verifies any
findings using the same IDs, without another independent review.
