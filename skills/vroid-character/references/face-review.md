# Eye and expression review

## Brief the eye artist separately

Send the original face, a magnified eye crop and a matching bare-eye render to the selected
artist. With Neon or Nano Banana, request the original drawing style and specify the visible
landmarks. A full-body turnaround often reduces the lash weight and rounds the opening.

> Follow the supplied eye crop. Trace the upper lash from the outer wing to the inner
> corner beside the nose. Preserve the dark band, its taper, the point where it turns
> down and how low its inner tip ends relative to the lower lid. Match the exposed iris,
> pupil, highlights and brow angle. Keep the existing face, framing and gaze.

Distinguish the medial canthus from the outer wing and the eyebrow. Mark the endpoint on
a copy of the crop if words leave it ambiguous. Compare each eye in the same head pose.
If a mask hides the lower face, keep the upper face fixed and record who designed the
concealed features. Test both versions against the same rig when they share a face.

## Look beyond the front view

- Keep the pupil and highlights aligned with the iris texture on its moving surface.
  In the target host, move the gaze left, right, up and back to centre. Confirm both eye
  bones move and the liner stays with the lid.
- Look down from roughly 25–30 degrees and inspect a three-quarter view. Check the inner
  join, lid thickness, sclera coverage and the gap under the fringe. Repeat with a partial
  blink, near-closure, full closure and each wink. A sliver during the transition can be
  normal. Check for a persistent opening at full closure.
- If a pale seam follows a texture edge, inspect alpha padding and tint. If the camera sees
  into the eye socket, inspect the lid geometry and depth of the white and iris surfaces.
  Preserve the approved front view while fixing the cause.

## Keep acting and speech usable

Work on a copy. Record `expression_list`, the current revision and the original neutral,
blink and vowel poses. Apply intended absolute values with `expression_set`. On a stale
revision, read the current state before deciding whether another write is necessary.
Reset `expression_preview` before saving. The bundled sweep and tuning helpers change
in-memory parameters. Use a disposable copy for trials.

- Give each character a characteristic expression from the original. For a masked face,
  distinguish moods with brow height, slope, lid opening and asymmetry. Compare at portrait
  size and at normal viewing distance.
- For speech, let the mood use brows and cheeks while the jaw and eyelids remain available.
  Try the five vowels and a blink over the dialogue layer. For strong expressions, check
  mouth and blink overrides in the target runtime. VRM 0.x lacks the VRM 1.0 override controls.
- Check intermediate values and full strength. On a narrow mouth, **U** can pull the two
  corners past each other. Track the same left and right rim vertices from rest and check
  for reversed order. **I** can look closed at thumbnail size. Inspect the central opening,
  teeth and cavity at full resolution and in profile before adjusting the mix.

## Preserve edits across formats

Compare the same cameras after a save and reopen. Wait for model readiness and three
matching consecutive frames per still. If a comparison changes across app launches, keep
the original evidence and recapture the unchanged baseline in the same session. Check
parameter readback, the embedded package and visual changes independently.

Distinguish native expression settings from custom shapes appended to exported VRMs.
Keep a clean Blender editing file separate from keyed demonstrations. Reimport the exact
VRM, verify expression bindings and return to neutral, and guard against cached imports
by comparing the imported shape names and displacements with the file.

For a fresh export of the same face, see `docs/engine-handoff.md`. Use
`--expressions-from` with a matching VRM version after the bridge merge. The helper carries
compatible appended single-target Face expressions. It preserves the new export's base
shapes. A changed rest face, vertex order or topology requires a new fit.
