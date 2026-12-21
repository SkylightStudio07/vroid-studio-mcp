# Illustration likeness evaluator proposal

The [first offline implementation](face-bridge.md#illustration-comparison) covers
regional measurements, material ID masks, preservation checks and a blind pilot page.
The fourth and fifth passes of Rose Stage, Rose Basic and Headset are initial fixtures.
Neon reviewed these examples and critiqued the proposed tests. The sections below
remain design goals. Human calibration, additional holdouts and the full set of
perturbations are pending. Final selection remains with the artist.

## 1. Pin what counts

Create one reviewed case manifest per costume with source art hash, variant ID,
baseline and candidate hashes, camera and pose, reference landmarks, visible
regions, masks, fixed features, exceptions and expected props. Link every exception
to the artist decision or variant definition. Keep the full original art.
Record who reviewed labels and why they changed.

| Case | Expected behavior |
|---|---|
| Rose Stage vs Basic | A baton matters in Stage. Basic deliberately has no baton. |
| Headset | Exclude the intentionally replaced shoulder emblem and the wrench on the empty-hand variant. Keep headset cup, ear, tail and strap placement visible in the report. |
| All three | Verify unchanged eye and liner materials, protected skin strips, expressions and rig against the previous file. An unexpected change blocks promotion. A preserved eye earns no similarity points. |

Record an unavailable region as unknown. Side and back renders test seams, depth and
clipping separately unless a reviewed illustration covers that angle. A part visible
in the reference but missing in the candidate must remain measurable.

## 2. Reproduce the view

1. Use the existing reference camera and manually checked landmarks. Freeze pose,
   camera, exposure, lights, render size, expression and gaze for both copies.
   Require three identical nonempty frames. Record projection residuals and list
   outliers. If the pose changes, start a separate comparison track.
2. Render an object ID pass for foreground, skin, hair, uniform, limbs, equipment
   and tail. Keep alpha on reference and render masks. Exclude backgrounds and
   floor shadows. Do not infer foreground by testing for white pixels.
3. Derive one face crop from reference landmarks, optionally with a rigid 2D
   similarity transform applied identically to both copies. Show the raw frame
   beside it. Reserve jaw, bang edge and prop tips as holdout landmarks. A
   separately optimized crop per candidate can hide a shape error.
4. Keep a matched art view, a neutral face close-up and a separate Unity lighting
   sheet. Never pool Unity and WebGL color measurements. Use a neutral close-up
   for regression only when there is no corresponding source view.

## 3. Measure change and coverage together

For each region R, compare the two renders to the same visible reference mask.
Compute color error on the common intersection of all three masks. Report visible
reference recall, extra area, lost area and symmetric contour distances on their
own masks alongside every color delta. Flag lost coverage even if color improves.
If there are too few valid pixels, suppress the color estimate and show the count.
Save raw metrics, mask overlays, crops, before/after deltas and a short list of
inspectable discrepancies in JSON and an offline HTML page.

| Region | First measurements | Manual questions |
|---|---|---|
| Pose and silhouette | Joint error divided by reference height, silhouette IoU and boundary distance | Is a mismatch caused by the pose or the shape? |
| Face and hair | Jaw error relative to face width, bang edge, forehead gap, highlight width and continuity | Did the character keep the intended expression and hair grouping? |
| Skin and clothes | Median and 90th percentile CIEDE2000, lightness spread, shadow coverage and transition width | Does the hue and cel separation suit this illustration? |
| Equipment and tail | Presence by variant, outline recall, landmark offset and overlap with hair or sleeves | Is anything floating, buried, clipped or attached to the wrong side? |

Use the original sRGB colors converted through a consistent white point. A second
exposure-corrected diagnostic may use a shared neutral patch. Independent color
normalization of each region would erase real hue and lighting differences.
Treat object presence inferred from material names as a hypothesis until the
visible mask confirms it.

## 4. Calibration and release

First test a sinking headset cup or shrinking Rose attachment. A low color error
on surviving pixels must not disguise a loss of coverage. Repeat with a shifted
strap, missing mandatory baton, swapped hair, distorted jaw with eye centers
fixed, changed blush only, different background and a no-op. Compare an approved
exception with a real missing prop.

Start with 12–16 randomized blind pairs across both characters. Ask 2–3 reviewers
for preference (including tie), acceptability and a short reason. Measure agreement,
disagreements and rank correlation per metric. Repeated views of one model are
correlated. Hold out an entire character for a transfer check and add more
characters before generalizing. This pilot tests the protocol, not universal cutoffs.

Neon suggested a composite with regional floors and a silhouette contribution
capped at 20 percent. Defer weights and pass thresholds until the pilot supports
them. Publish raw regional changes, coverage, integrity status and reviewer decisions
first. A composite must never overrule a preservation failure, missing required prop
or a human rejection. No automatic changes to the selected-model pointer.
