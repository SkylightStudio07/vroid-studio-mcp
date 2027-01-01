# Face alignment and contour review

## When to use it

Run this check before a reference-driven face fit or revision and again after reopening
the candidate. Include changes to locks that frame the cheeks. A neutral review remains
valid for motion-only edits if the neutral image and camera are unchanged.

1. Preserve the original full frames and their hashes. Capture a stable neutral front,
   both 45° views and adjacent angles (for example 30°, 60° and profiles). Preserve lens,
   elevation, facial pose, gaze, lighting and crop between baseline and candidate. Inspect
   the actual camera angles even if the closest illustration uses a different pose.
2. Record the authority of each view. The approved portrait anchors identity. Generated
   obliques can suggest curvature within their approved scope. Mark missing, occluded
   or pose-incompatible views unverified and compare their model renders side by side.
   Never substitute a mirrored drawing as independent evidence. Continue with observable
   views. If no view has enough anchors, document the missing evidence before editing.
3. In each comparable pair, mark the same two eye centers, nose tip and mouth center.
   Use screen left/right and consistent definitions. With moving pupils, use stable lid
   centers. Keep the jaw out of the fit. Trace only visible boundaries. Separate far cheek,
   near jaw, neck and the edge against a lock. Inspect hair-hidden diagnostic renders or
   material masks to identify which surface owns each edge. A painted nose or an iris
   tracking the camera can give an unreliable anchor. Record this and check residuals.
4. Run the baseline overlay and inspect it at native resolution. Compare anchor residuals
   with the proposed change. Opposing nose and mouth errors can indicate an angle or
   expression mismatch. Recheck the camera before sculpting. Record which arcs need
   changes at which heights and what must remain stable. Inspect the unmarked art too.
5. Change one cause at a time on copies. Run the same overlay with the reopened result.
   Preserve the baseline annotations, sample rows and camera. Verify the signed gaps
   on the same visible rows, the whole face, both neighboring angles, expression,
   blink and gaze. Keep improvements and regressions separate by feature and view.
   Record the comparison and uncertainties in the session. A small error on an inferred
   guide cannot establish identity or replace user acceptance.

## Separate hair from the face

For a missing jaw edge or a far eye that disappears, keep the approved front and
gaze fixed. Start at the reported angle and include its opposite and neighbours.

1. Compare the complete model, added locks hidden, native hair hidden and both hidden.
   Include their outlines. Record which layer obscures each eye, cheek, jaw and neck.
   In the Sirius study both the original hair and the fitted locks covered the same
   cheek. Removing just the added layer left a misleading contour.
2. If the underlying contour is right, retain the face and try moving the inner locks
   first. Inspect the space between chin and hair, return of the tips toward the cheek,
   crown silhouette, ear and nape. Check for exposed scalp or a second outline.
   For brows drawn over bangs, check the brow's profile depth and expression movement
   against the fringe. Visible iris area alone cannot confirm that lashes are clear.
3. If the bare cheek still differs, trace the far cheek, lower cheek and rear jaw
   separately. Pin the approved chin tip and eye region for a local cheek edit.
   Check shared face and neck vertices at rest and under expression deltas. For a
   change to orbital depth, move the socket, lids, liner and eye layers coherently.
4. If the silhouette agrees but the face still reads differently, compare the nose
   profile, lip projection and under-chin shading independently. Vary the key light
   to distinguish painted colour from cast shadow. A pigment centroid can shift
   while the geometry stays fixed. Repeat the registered check with hair restored.

## Local helper

Use Python with NumPy and Pillow. New studies receive the helper in `orch/` from
`start_character.py`. For existing studies use the current script from the checkout.
It reads local files and writes a new directory for each pass.

```sh
python skills/vroid-character/scripts/orch/face_overlay.py baseline.json review/before
python skills/vroid-character/scripts/orch/face_overlay.py candidate.json review/after --baseline review/before
```

Example input for one visible arc in 640 × 640 crops follows. Supply your own image
coordinates. Add an entry per comparable view. Use only reference and baseline on the
first pass. For the second pass start from the saved `annotations.json`, add a
`candidate` record alongside each `baseline` with independently checked anchors and
arcs, and keep paths relative to the new manifest. The saved hashes guard against
silently changing annotated images.

```json
{
  "views": {
    "+45": {
      "authority": "inferred",
      "camera": {"yaw": 45, "pitch": 0, "projection": "orthographic", "crop": [80, 90, 640, 640]},
      "notes": "Far cheek visible below fringe. Lower rows disappear behind the lock.",
      "reference": {
        "image": "art.png",
        "anchors": {"eye_left": [170,230], "eye_right": [360,228], "nose": [210,315], "mouth": [244,390]},
        "arcs": {"far cheek": [[[146,302],[151,338],[159,380],[178,411]]]}
      },
      "baseline": {
        "image": "base.png",
        "anchors": {"eye_left": [165,222], "eye_right": [350,221], "nose": [206,305], "mouth": [237,379]},
        "arcs": {"far cheek": [[[150,294],[164,333],[177,372],[194,401]]]}
      },
      "samples": {"far cheek": {"edge": "left", "rows": [325,355,390]}}
    }
  }
}
```

- Use PNG or JPEG. Paths resolve from the manifest. Coordinates start at top left.
  `authority` is `primary`, `secondary` or `inferred`. Supply camera information and notes.
- Each arc contains a list of separate visible segments ordered from top to bottom.
  A segment contains at least two [x,y] pairs. Break at hidden regions. Use an empty
  list for an unavailable arc. Avoid flat chin tips or contours that reverse vertically.
  `edge` gives the screen direction of outward movement. Rows use reference pixels.
- Open `overlay.html` offline. Switch images and toggle traces. One least-squares
  similarity transform from the baseline applies to both renders. Candidate anchor
  motion stays visible. There is no separate face stretch or fit to the jaw.
- The table reports distance along the local reference normal, positive outward.
  A dash means no comparable hit. `measurements.json` also records signed horizontal
  gaps and their percentage of the reference eye span. On sloping jaws a horizontal
  gap can look much larger than the perpendicular error. Check the plotted boundaries
  for jumps to a hair island, tiny disconnected skin fragment or neck. Fix any wrong
  annotations and repeat both passes before drawing conclusions.
