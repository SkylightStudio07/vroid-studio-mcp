# Eye and expression review

## Choose the eye drawing

Use the user's chosen portrait or isolated eye pair for the feature they approved. Keep
the original illustration beside it. A full-body turnaround often reduces lash weight and
rounds the opening. Save the unmodified source, crop coordinates and a separate alpha matte
in the character folder. Preserve both eyes together, including differences in the lashes,
highlight direction and gaze. If the drawing is available, isolate the background without
repainting the visible pixels. Inspect fine strokes and white highlights on light and dark
backgrounds. Record any reconstructed areas hidden by hair.

When an artist is requested, provide the source face and enlarged pair separately from
the body sheet. Use the bare render for placement. An example extraction brief follows.

> Isolate both eyes at source resolution. Preserve their spacing, asymmetry and colour.
> Keep the upper lash from the outer wing to the inner
> corner beside the nose. Preserve the dark band, its taper, the point where it turns
> down and how low its inner tip ends relative to the lower lid. Match the exposed iris,
> pupil, highlights and brow angle. Keep the existing face, framing and gaze.

Distinguish the medial canthus from the outer wing and the eyebrow. Mark the endpoint on
a copy of the crop if words leave it ambiguous. Compare each eye in the same head pose.
If a mask hides the lower face, keep the upper face fixed and record who designed the
concealed features. Test both versions against the same rig when they share a face.

## Fit the drawing to the face

1. Keep the working rig and editable source. On a versioned copy, align the pair in a
   matching camera with a common scale, rotation and translation. Use the pupils for
   eye placement only at matched gaze. Otherwise use stable lid landmarks. Check both
   corners, visible whites, crease and lower lashes. If a turned reference
   hides one side, record the inferred fit. Avoid stretching the eyes independently.
2. For a direct VRM study, sample depth from the fitted face under each eye. Bind curved
   patches to the head and keep a shared frontal UV scale. Inspect depth clearance from
   above and both sides. If replacing native eyes, prevent double drawing and check for
   open sockets on the copy. Keep the native rig available for rollback.
3. Compare the source crop, previous face and static fit at the same size. Inspect the
   whole portrait too. If the liner bends or the gaze crosses, check camera, depth, eye
   centres and projected UVs before touching the art. Reproject from the clean source
   after changing the aperture. Save the preferred neutral, cameras, texture and rest
   geometry as the baseline for motion.

## Add motion on a separate copy

- **Separate irises by default.** Keep the pair registered to the neutral drawing.
  Reuse independently moving native eye surfaces when available. For a custom rig,
  layer sclera, moving iris with pupil and catchlights, then occluding lids with liner
  and lashes. They can share a source atlas. A single deforming image flattened the
  pupils at half blink in the Sirius v19 study.
- Fill only areas that become visible during gaze changes. Continue each eye's sclera
  behind its iris and infer the hidden upper iris from nearby colours. Inspect downward
  gaze for stretched catchlights or a straight seam where the new region starts.
- In a VRM 1.0 expression rig, drive both iris surfaces along the face with the same
  four directional look inputs. Bind blink and wink motion to the lids. For vertical
  lid follow, try a small additional lid target on each vertical look expression.
  Check for a second lid correction in the viewer. Tune the input angle for full
  weight separately from physical travel. Check diagonal gaze during partial closure
  for clipping and folded triangles.
- Check smiles and other face shapes for skin covering the drawing. Correct only the
  interfering region and preserve brow and mouth motion. Check for double closure
  when an expression already closes the eyes.
- Reopen the exact export. With gaze reset and all added weights zero, compare the same
  front and oblique eye crops against the static fit. Use three identical nonempty frames
  per still under identical render settings. Record changed pixel counts before resizing.
  An exact match here establishes neutral preservation only. Record motion and likeness
  separately. Keep export-only changes and host requirements in the handoff.

## Look beyond the front view

- Test left, right, up, down, diagonal and return to centre in the target host. Confirm
  both pupil centres move together and the liner stays with the lid. Inspect eye rotations
  for a bone rig. For expression gaze, check the host applies `lookAt` before evaluating
  expression weights. A manual morph preview alone cannot verify tracking.
- Check neutral, half blink, near closure, full closure and both winks. When possible,
  render each pose twice with only the iris surfaces toggled. Compare each eye region
  separately. The visible iris should shrink by occlusion while the pupil retains its
  proportions. A fully closed eye should show zero difference. A wink should leave the
  open eye unchanged at fixed gaze. Repeat from an oblique view and with a smiling face.
  Use the new face's baseline for coverage rather than a fixed pixel count.
- Look down from roughly 25–30 degrees and inspect a three-quarter view. Check the inner
  join, lid thickness, sclera coverage and the gap under the fringe. Repeat with a partial
  blink, near-closure, full closure and each wink. A sliver during the transition can be
  normal. Check for a persistent opening at full closure.
- If a pale seam follows a texture edge, inspect alpha padding and tint. If the camera sees
  into the eye socket, inspect the lid geometry and depth of the white and iris surfaces.
  Preserve the approved front view while fixing the cause.

## Isolate a stray line or iris leak

Keep the camera and gaze independent. With tracking off, orbit the neutral head first.
Then hold the camera still and sweep gaze, including intermediate upward diagonals.
Repeat on both obliques, half blink and full closure. Confirm reset returns to neutral.

| Observation | Next check |
|---|---|
| A forked inner tip or a second lower line stays with the lid | Hide the lash layer alone. Inspect the sclera UV border for a second copy of the stroke. Inset the sampling edge locally or isolate the liner material. Keep the lower lashes rooted on the closing lid and inspect draw order at half blink. |
| A mark above the upper lash appears only on diagonal gaze | Hide the iris and its hidden continuation together. A transparent liner can occupy the material ID pass even where iris colour shows through. If the mark disappears, inspect the depth of the upper extension at the failing weights. |
| A line moves across the iris | Compare UVs, texture sampling, vertex tint and positions where the extension joins the visible iris. Check the join at rest and in all four look targets. For a depth leak, taper a correction to zero at the join and preserve the approved gaze travel. |
| The pupil looks too thin after a colour edit | Measure its width on several registered rows. Compare rim contrast, core, lower glow and glints separately at portrait and crop scale. Preserve the source's unequal catchlights. Landmark residuals only measure placement. |

For a layer visibility test, save two stable opaque PNGs with the same pose, lighting,
background and resolution. In the second capture hide **all** moving iris surfaces,
including any upper extension. Retain sclera, lids, hair and their depth behaviour.
First check that both open eyes visibly change. A blank difference can also mean
the wrong material was hidden.

```sh
python orch/iris_visibility.py shown.png hidden.png
python orch/iris_visibility.py shown.png hidden.png --box 260 460 480 660 --box 540 460 760 660
```

Run from the staged study folder. Replace the example boxes with this frame's eye
regions, including space above the liner. Coordinates are full-frame pixels from the
top left, excluding the right and bottom edges. Inspect the full frame first.
The JSON reports raw changed pixels, peak channel difference and eight-connected
regions with their areas and full-frame boxes. `--noise N` groups only changes above
N channel levels. Default to zero and justify any tolerance with repeat captures.
Use raw differences for full closure. Compare open eyes against the same pose on
the parent. Hair or highlights can split a visible region. Inspect each unexpected
island at full size before attributing it to a leak.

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
- When moving the mouth, carry the interior and relevant expression shapes with the
  lips. Inspect neutral cavity visibility and corner triangle orientation at several
  weights. A closed centre can hide a reversed corner or a gap in an oblique view.

## Preserve edits across formats

Compare the same cameras after a save and reopen. Wait for model readiness and three
matching consecutive frames per still. If a comparison changes across app launches, keep
the original evidence and recapture the unchanged baseline in the same session. Check
parameter readback, the embedded package and visual changes independently.

Distinguish native expression settings from custom shapes appended to exported VRMs.
Keep a clean Blender editing file separate from keyed demonstrations. Reimport the exact
VRM, verify expression bindings and return to neutral, and guard against cached imports
by comparing the imported shape names and displacements with the file.

For a fresh export of the same face, see `docs/engine-handoff.md`. Rebuild any separate
eye surfaces and their bindings on the new export. For compatible Face targets use
`--expressions-from` with a matching VRM version after the bridge merge. The helper carries
compatible appended single-target Face expressions. It preserves the new export's base
shapes. A changed rest face, vertex order or topology requires a new fit.
