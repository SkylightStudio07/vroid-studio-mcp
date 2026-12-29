# Experimental Blender face bridge

For reference matching and the geometry/appearance/persistence review gates, follow the
[character editing harness](character-editing-harness.md), including the collar projection failure.
Accurate package restoration does not establish that the imported geometry is visually correct.

This bridge returns the current diagnostic Blender face study to the prepared app. It is a
**plugin-dependent appearance extension**, not a native arbitrary `.blend`/VRM importer.
The app saves an embedded face package inside its normal `.vroid` file. This plugin restores
the custom renderers after opening and after supported rebuilds. No companion asset file is
needed to reopen the saved model. Without the plugin, the custom appearance is not activated.
The app's own VRM export does not contain the package geometry. `tools/engine-handoff` merges it
into VRM 1.0, or into VRM 0.x for accessory packages bound to the head, upper chest or hips.
See [engine handoff](engine-handoff.md).

## Design

Interop inspection found `MeshOverride` references to resource meshes but no validated native
history command that serializes an arbitrary replacement face asset. Instead, a reviewed package
is stored in the active FacePaint transferable's `Collection.Blob.Blobs`, under
`com.kokokoshka.face-bridge.v1`. `CloneSpecificDeep` and `ReplaceTransferableCommand` use the
existing engine history and serializer. The original source model is preserved by a save-as
checkpoint before import. No `.vroid` bytes are patched externally.

`FaceBridgeRuntime` clones the native Face mesh and applies the exported world-space correction
through the original weighted skin matrices. Existing bones, weights, UVs, submeshes and morph
names are retained. A reference-neutral offset reconciles the captured Neutral expression with
the app's normal zero-preview pose. This prevents the imported lashes from separating from the
lid immediately after opening. The neutral closure recipe interpolates the captured 26/60/100
samples; left/right closure morphs remove the corresponding open correction at full closure.

Added ink and crease meshes are combined into one head-bound skinned renderer. They retain
their captured open/half/closed shapes and follow native morph weights. Other expression motion
uses nearest-source-vertex displacement and has not been comprehensively validated. Material
color and alpha are baked in Blender and assembled through ComfyUI; textures are embedded as
RGBA PNGs. Cloned MToon materials use emission to reproduce the study's flat colors.

The same renderer can also contain an addition with explicit `bone_name`
`J_Bip_C_Head`, `J_Bip_C_UpperChest`, `J_Bip_C_Hips`, `J_Bip_C_Neck`, `J_Bip_L_LowerArm` or `J_Bip_R_LowerArm`
for fitted ribbons, collars, rolled cuffs and wrist bands. These parts use
their own single-bone weights and bind poses; their vertices do not receive face morphs or
blink corrections. Existing additions without this field retain the head-bound behavior.
The exporter reads the Blender object's `bridge_bone` property. Package validation checks
the binding name and skeleton presence before saving a checkpoint. This is a rigid accessory
extension, not native outfit import or cloth simulation.

The main-thread ticker restores the package once per completed model rebuild and copies the
native morph weights to the additional renderer. It does not rebuild meshes every frame.
Leaving the edit session disposes owned meshes, materials and textures. Removing the package
restores the native mesh/material references.

## Supported workflow

The exporter currently supports the repository's same-source diagnostic study: `neutral.json`,
`half.json`, `closed.json` and compact Blender objects created from their material submeshes.
It is not a general artist-scene importer.

1. Preserve the source `.vroid`. Capture the three source states with `face_mesh_export` as
   described in [the geometry study](lash-geometry-study.md).
2. In the matching unmodified source model, reset temporary expression preview and call `face_probe`.
   Its native probe must have zero blend-shape weights and matching source UVs.
3. Edit a copy of the generated Blender study. Preserve native vertex ordering and shape-key
   correspondence. Added objects need `Basis`, `half` and `closed` keys; hidden objects are skipped.
4. Export and pack under the configured texture workspace:

```powershell
& '<blender.exe>' --background --factory-startup --python tools/face-bridge/export_blender.py -- `
  --blend '<study.blend>' --source '<snapshot-folder>' --native-probe '<probe.json>' `
  --output '<workspace_root>/face-bridge/my-face'
python tools/face-bridge/pack.py '<workspace_root>/face-bridge/my-face/export.json'
```

5. Call `face_bridge_status`, then `face_import` with `face-package.json` and the returned
   revision. Review the result and save to a new `.vroid`. That file embeds all package assets.

The [external API](external-api.md#blender-face-bridge) defines arguments and limits.

### Opaque rigid additions

For a model with an unmodified native face and no existing bridge edits to retain, capture
`hair_body_probe` at rest with preview weights reset. In Blender use metres, with editor
(x, y, z) mapped to Blender (x, -z, y). Apply modifiers and use outward winding. Give each
visible mesh a `bridge_bone` string, a `BridgeUV` layer, and one material with a single packed
8-bit RGBA PNG containing the final color. UV seams split vertices on export. Optional
`outline_width_m` and `outline_rgb` custom properties control MToon outlines.

```powershell
& '<blender.exe>' --background --factory-startup --python-exit-code 1 --python tools/face-bridge/export_accessories.py -- `
  --blend '<study.blend>' --probe '<body-probe.json>' --output '<workspace_root>/face-bridge/rigid.json'
```

This writes the complete package directly. Use the same status, import, save and reopen
sequence as above. `RigidAccessories` binds the meshes with unit weights, depth writes and
baked color, without adding face morphs. Check the rig and import guards with
`python tools/api-tests/accessory_binding_tests.py --package <package.json> --out <report-dir>`.

Stock Body sliders can move the native rest face outside the source-pose tolerance.
On import or first matching open of an older `accessories_only` package, the bridge records
the original bone matrices in `com.kokokoshka.accessory-bind.v1` alongside the unchanged
package. This blob contains the package SHA-256 followed by one Unity local-to-world matrix
per distinct binding bone in first-use order. Each rebuild maps the original points through
`currentBone × inverse(originalBone)` before binding them to the live skeleton. The parts
follow bone motion and scale. Review the fit after changing proportions, since this does
not reshape garments or resolve clipping. Save the model to keep the bindings across opens.
For VRM merge, use a fresh `face_probe` from the edited model. Its `accessory_binding`
maps both mesh and spring points to the new pose and supplies the current native rest face.

### Static face contours with accessories

For a fitted cheek or jaw line, keep a head-bound addition and include
`contour_delta_world` in the accessory package. Use the same vertex order as
`reference_rest_world` and the same coordinate system as the original head addition.
Each XYZ component is in metres, limited to ±0.015. Use zeros at the neck seam, mouth
opening and eye sockets. The bridge transforms vectors through the head binding without
translation and adjusts a fresh mesh copy on rebuild. It preserves the authored normals,
materials and expression deltas. Review both profiles, a low angle and full eyelid closure.
Older builds ignore this field. Keep it when repacking accessories. The native VRM export
omits the adjustment. Run the updated `merge_face.py` with a matching live probe to bake it.
Run `python tools/api-tests/body_accessory_tests.py <new-output-dir>` from the main menu
to compare stock and accessorized renders, check bindings, save/reopen and merge both VRMs.

To extend a rigid package after a body change, retain its existing parts and spring points.
Copy the active probe's `accessory_binding.rest_world` into `reference_rest_world` and
`accessory_binding.source_to_current` into the optional package field `source_to_bind`.
Convert new points on shared anchors through the corresponding inverse matrix before appending.
New anchors default to the current editor space. The runtime composes each map with subsequent
bone movement. Merge using the new package's own probe, which already includes that composition.
Hip-mounted chains use `J_Bip_C_Hips` as both `bridge_bone` and spring `parent`.

In the app, head turns move the rigid parts together. The bridge has no in-app spring solver.
For hair physics on export, keep the head binding and add a single linear Armature modifier
with a connected chain in rest pose. Enable vertex groups and weight each vertex to one bone
or two neighbours. Use a separate armature per chain, with unique
bone names. The exporter appends an endpoint at the last bone's tail. UV splits inherit the
same weights. Unmodified rigid parts can share the package.

For draped garments, set both the mesh's `bridge_bone` and the armature recipe's `parent` to
`J_Bip_C_UpperChest`. Set `blend_parent` to true to include the parent as the first weight
slot before the connected chain. This lets a shoulder stay anchored while the hem swings.
Optional additional `J_Bip_*` vertex groups can share weight with the chain, for example at
the neck and spine. Each vertex must retain a positive chain or parent contribution and
have at most four influences totalling one. The native groups are resolved at VRM merge time.

Give the armature object a `bridge_spring` string containing JSON such as

```json
{
  "stiffness": 1.4, "gravity": 0.15, "drag": 0.47, "radius": 0.022,
  "reuse": ["J_Bip_C_Neck", "J_Bip_C_UpperChest"],
  "spheres": [{"bone": "J_Bip_L_Shoulder", "offset": [-0.108, -0.030, -0.010], "radius": 0.063}]
}
```

Lengths are metres. Fit the sphere offsets and radii to the specific model. Offsets are
displacements from body bone origins along Unity world axes in the exported T-pose. The
exporter stores this recipe, the chain points and weights in `export_springs`. The app
preserves those bytes through the normal import/save/reopen workflow. Only the
[engine handoff merge](engine-handoff.md#accessory-springs) consumes them.

### Scaling captured eyes and brows

`tools/face-bridge/scale_features.py` scales the supported diagnostic package's eye
apertures, irises, highlights, native lashes/eyelines and added ink/creases around
each eye's own center. Eyes and brows have independent vertical offsets; brows
also have independent horizontal/vertical scales. Nearby skin receives a smooth falloff. All three captured blink
poses use the same transforms. Source topology and neutral geometry are checked
before writing; textures, UVs, bindings, source guards and the scalp inset are retained.

```powershell
python tools/face-bridge/scale_features.py --package '<existing-package.json>' `
  --source '<matching-snapshot-folder>' --output '<workspace>/face-bridge/scaled/face-package.json' `
  --eye-x 1.18 --eye-y 1.30 --brow-x 1.16 --brow-y 1.50 --brow-lift 0.0045 --eye-lift 0
```

Import the result through `face_import`, inspect front and angled views, and verify
neutral/half/closed geometry and saved/reopened appearance. The scaling manifest
records the parameters and package hashes. This operates on the captured custom
geometry; native face/body parameter changes still require a matching package.

## Reference face fitting

This offline experiment starts with an exported VRM 1.0 that already contains the intended
costume, hair, eyes and expressions. It produces a new VRM. It does not change the active
editor, the Blender scene, the embedded bridge package or any selection pointer.

The included profile is calibrated for the Headset expression release and its leveled
660 × 648 illustration crop. Use Python with NumPy, Pillow and SciPy, Node.js 22+ and
locally installed Chrome. From the repository root, run the following with a new directory.

```sh
npm ci --prefix tools/face-bridge/render --ignore-scripts
python tools/face-bridge/search_fit.py input.vrm leveled.png tools/face-bridge/render/headset.json study
```

For the fitted Headset only, an optional second pass takes the same aligned crop.

```sh
python tools/face-bridge/ink.py study/candidate.vrm leveled.png study/ink.vrm
node tools/face-bridge/render/render.mjs study/review.json study/ink.vrm
python tools/face-bridge/check_ink.py study/candidate.vrm study/ink.vrm --occlusion study/review.json
```

Use `--profile` with a copy of `render/headset-ink.json` to change the five sample
centres (pixel X/Y) and style controls. Each swatch uses the median of a 3 × 3 region.
The two bright samples include a 0.94 gain for the review lighting. Pupil radii are
relative to iris width and atlas V respectively. Pupil Y uses top-down UV coordinates.
The iris silhouette, lid strokes and reflectance pattern are art-directed GLSL functions.
Chrome bakes them into two embedded PNGs. Playback uses standard MToon, with no custom
runtime shader. The pupil moves with the existing iris mesh and has no separate bone.

The lid warp evaluates the base and each expression endpoint, leaving iris geometry,
weights and expression mappings intact. The pass adjusts face tint and face and hair
outline settings. `angularMm` brings the outer diagonal inward. `foldLiftMm` extends the
lash ribbon for a higher crease that moves less than the lid when blinking. The close
fold and orbital crease should sit behind the fringe. Check the upper break, downward
medial tip, outside diagonal and flat lower rim separately against the illustration.
The Headset shader adds one short lash on the viewer's right in the frontal render
(the character's left). The lower ribbon is wider on that side to carry the stroke.
Keep the attachment fixed when adjusting the hem. Inspect the warm lower line and
the dark iris border together at close range, as their combined width changes with
gaze. The pupil highlight is offset toward the same screen side in both eyes.

The regression check reopens the pair, checks geometry and bindings, and measures
amber coverage per eye for blink, wink and horizontal gaze on the standard Headset
review renders. The optional `--occlusion` check renders a temporary copy without the
iris primitive. Both closed views must match that control pixel for pixel. Use the
same renderer and review settings for both. Scale, UV bounds and triangle orientation checks catch common errors,
but cannot prove compatibility with other models. Start from a fresh fitted candidate
each time. Review both gaze extremes, blink, upper angles and the outer corners at
high magnification. Check the result again under the destination lighting.

For another study, copy the profile first. Specify canvas `size` in pixels, world `focus`
in metres and orthographic camera values in this order — yaw and pitch in degrees,
expression name, weight, pixels per metre, projected focus X and Y, gaze yaw and camera
roll in degrees. Use the same view for baseline and candidates. For an initial calibration,
pass a JSON containing `size`, `focus` and `views` (a mapping of names to camera arrays)
to `node tools/face-bridge/render/render.mjs views.json input.vrm`. It writes a PNG per
view beside the input. Screenshots require three identical frames.

Set `reference` and `render` separately. Rectangles use left, top, exclusive right and
exclusive bottom from the top left. Specify the two eye boxes in image order, the lip
box and a clean skin patch. Mark the chin tip and two jaw points at corresponding heights.
Jaw width and chin height are manual anchors used only to initialize the deformation.
Avoid overlapping bangs, brows and highlights when marking the eyes. The color thresholds
assume dark ink, amber irises and a warm lip line. The native lash UV convention and
material names are specific to the tested VRoid export. A different atlas, face shape
or palette needs recalibration. `temple_clearance` moves three named Headset hair meshes
near the eyes. Disable it to leave hair untouched.

The fitter samples the lash curves, iris, mouth and skin, then deforms the merged face
and re-evaluates each morph endpoint. It keeps source normals, skin weights, expression
bindings and eye bones. The search rejects face triangle reversals relative to the same
source poses, skipping near-degenerate source triangles. It evaluates up to three initial
variants and two refinements. The report lists rejected trials and input hashes.

`scores.json` reports mean absolute pixel error over the lash arch, band thickness,
medial drop, visible opening, iris bottom and amber width on each side, plus lip width
and height on the canvas. The score excludes the skin color, silhouette, pose accuracy,
expressions and overall style. It only compares candidates from one calibration. If a
candidate improves the baseline, the search reopens it and checks an identical render.
Inspect the review views before adoption, including blink, gaze, speech and high angles.
Do not interpret a lower score as approval or as a general likeness metric.

## Portrait fitting

After the [reusable face style](#reusable-face-styles) pass, run the following on a copy
with the same dependencies, plus Chrome and the adjacent `tools/texture-studio/portrait.js`.

```sh
python tools/face-bridge/portrait_fit.py Style.vrm leveled.png artist.json tools/face-bridge/render/headset-portrait.json portrait-output review.json
```

The included configuration is calibrated to the 660×648 Headset portrait and matching
angled camera. Use the original style recipe for the iris and liner. The fitter rebakes
those textures, including a deeper upper iris shadow. Do not use on unrelated eye artwork.
Supply an unused output directory. Required views in the reviewed camera JSON are
`front`, `angled`, `left`, `right`, `closed`, `half`, `gazeclose` and `wink`.
The wink check expects the subject's left eye to close. Include `up` for visual review.

* `art` and `base` are matched eye rectangles on the illustration and angled baseline.
  Choose a visible eye running from nose at image left to temple at image right with
  identical vertical alignment and scale in both crops. Each rectangle uses left, top,
  exclusive right and bottom. The path detector looks for dark ink independent of iris
  color. It does not find the face automatically. Inspect the 17 knots in `checks.json`.
* `fit` scales the bounded height residual, applied symmetrically to the skin and liner.
  The inner endpoint and wing are anchored. The solver backs off if any tested morph
  endpoint flips a face triangle. Blink and wink deltas compensate for the new rest
  position on the closed side. `tips` controls synthetic outer accents. Both take 0–1.
* `hair` specifies a reference rectangle. List the exact Face Bridge hair material
  names under `materials`. Recolor strength takes 0–1 with optional per-material
  `overrides`. `warmth` (±35) shifts red against blue, `exposure` (±40) offsets the
  sampled palette, and `shine` (±80) adjusts bright strands in 8-bit color units.
  The tested assets use the same texture for base and shade. A separate shade map on
  those parts would be replaced.

Check the process exit status and `checks.json` before using `Portrait.vrm`. A failing
run can leave files for diagnosis. The report compares mean absolute upper-edge and
thickness errors in crop pixels at the 17 sample positions. Neither is an overall
likeness score. Visibility checks use a hidden-iris control. Inspect the actual front,
oblique, blink and upper views for contrast and clipping before selecting a candidate.

### Optional Headset sculpt study

Run `python tools/face-bridge/sculpt.py Portrait.vrm leveled.png artist.json checks.json review.json sculpt-output`
using the exact files from portrait fitting. This separate study adjusts the resting opening,
closed liner, warm socket wash and corner pigments. It needs the Headset UVs, materials,
expressions and aligned camera. It keeps a baseline and reports an upper-edge comparison in
12 bins of the near eye, distinct from the earlier 17-knot measure. Inspect the shape and
closed-line thickness before adopting any candidate. The metric cannot decide likeness.

Offline by default. With explicit permission, `--neon 1` through `--neon 3` allow that many
review calls via a signed-in `agy` CLI using Gemini Neon. Each sends the art, baseline oblique
view and three candidate views to the service. Only bounded numeric steps on known controls
are accepted. Every trial starts from the same checkpoint. Read `summary.json` for results.

## Headset cheek

In stage 25, narrowing the front of the jaw exposed a second curve of
skin just behind each cheek. Check slight turns in both directions.
Separating the face and neck by material showed the protrusion belonged
to the rear of the face mesh. Keeping the whole back edge fixed would
leave a step where that surface joins the body.

Stage 25b applies one lateral deformation to the side of the head,
the adjoining upper neck and the underlying scalp. It reuses all 79
target streams and the painted normals. The builder checks matching
seam pairs in bind pose, triangle orientation, unchanged clothing and
the Blender face round trip. The editable Blender file contains just
the face. Use the complete VRM to inspect its fit to the neck.

Use the corresponding stage 25 parent for each variant and new output
paths. Repeat the build with the Unity source for Unity.

```sh
python tools/face-bridge/headset_fit.py Portable/Before.vrm tools/face-bridge/render/headset-cheek-25b.json Portable/Model --blender blender
node tools/face-bridge/render/view-demo.mjs Portable/Model/Portrait.vrm Live.html --motion Portable/Before.vrm
node tools/face-bridge/render/check-jaw.mjs Live.html .
```

The switch restores both face and body geometry. Inspect Cheek.png for
the front view, ±10° and the tilted smile. Check the full views and
low angles for side effects. The measurements cover rest geometry and
individual poses. They do not establish clearance for every head turn.

## Headset curve

Stage 25c takes a verified 25b portrait. In the front view, the lower cheek
ran at nearly constant slope towards the chin. A broad downward arc under
each cheek and a small central lift round this transition. The default raises
the chin by 2.4 mm. The profile accepts roundness from 0.9 to 1.35.
The same field moves both sides of the neck seam. It fades before the
mouth corners to avoid folding triangles during a wide vowel from below.

Use a fresh destination for each 25b variant.

```sh
python tools/face-bridge/headset_fit.py Portable/Before.vrm tools/face-bridge/render/headset-curve-25c.json Portable/Model --blender blender
node tools/face-bridge/render/view-demo.mjs Portable/Model/Portrait.vrm Live.html --motion Portable/Before.vrm
node tools/face-bridge/render/check-jaw.mjs Live.html .
```

Inspect Cheek.png at rest, then Below.png and Motion.png. The viewer
toggles both meshes together. The builder also checks each non-view pose
with VertexViewLow at four weights. A rounder front view may place the chin
higher than the drawing at the fixed 16° reference camera. Keep the source
available for comparison.

## Headset edge

Stage 25d takes a verified 25c portrait. It lowers the tip, trims the
underside and carries the upper cheek adjustment across the rear seam.
The same field applies to both meshes. The profile accepts edgeStrength
from 0.65 to 1. The default of 1 gives the full adjustment.

```sh
python tools/face-bridge/headset_fit.py Portable/Before.vrm tools/face-bridge/render/headset-edge-25d.json Portable/Model --blender blender
node tools/face-bridge/render/view-demo.mjs Portable/Model/Portrait.vrm Live.html --motion Portable/Before.vrm
node tools/face-bridge/render/check-jaw.mjs Live.html .
node tools/face-bridge/render/render.mjs tools/face-bridge/render/headset-reference-20c.json Portable/Model/Portrait.vrm
```

Use a new output folder per variant. Compare the skin boundary in the
16° label pass with the original using review_headset.reference_offsets.
Check Cheek.png independently at 0° and ±10°. A good fit to the tilted
drawing can still leave a second contour behind the cheek at small yaw.
Look for an abrupt change in slope near the mouth and check Below.png
for the continuity of the chin and neck. Preserve the prior selection
until the front view and the original angle have both been reviewed.

## Headset Neon

Stage 25e is a separate interpretation of the Headset lower face designed
by Gemini Neon. It uses the verified 25d VRMs as parents. The function
in headset_surface.py is local and deterministic. Reproduction requires
no model service or credentials. Use separate output folders for each
variant and compare against its matching parent.

```sh
python tools/face-bridge/headset_fit.py Portable/Before.vrm tools/face-bridge/render/headset-neon-25e.json Portable/Model --blender blender
node tools/face-bridge/render/view-demo.mjs Portable/Model/Portrait.vrm Live.html --motion Portable/Before.vrm
node tools/face-bridge/render/check-jaw.mjs Live.html .
```

The viewer interpolates the face and adjoining body positions together.
Zero shows 25d and 100 shows the exported candidate. The checkbox
temporarily restores the parent and keeps the slider setting. The slider
only changes the preview. The builder accepts neonStrength from 0.65 to
1.0. Review the original oblique view and the frontal silhouette separately.
Check the underside in motion and inspect the cheek seam at small yaw.

## Headset ear sculpt

Stage 48 replaces the ear shells, dark bowls and inner tufts on the two
verified Headset 46C/47 exports. It adds three tapered locks above each
earcup with the original hair material. The closed surfaces use the head
joint. They have no independent dynamics. The source app document remains
unchanged. Run once per profile, using a fresh output path each time.

```sh
python tools/face-bridge/headset_auricle.py Portable/Portrait.vrm Ear48.vrm
node tools/face-bridge/render/view-demo.mjs Ear48.vrm Live.html --hybrid
node tools/face-bridge/render/check-headset-toon.mjs Live.html NEW_EMPTY_DIRECTORY --ears
```

The viewer keeps the four parent primitive descriptors in mesh extras
for a same-camera comparison. The first shot frames the ear on screen left.
Check both sides, headband clearance from behind and highlight continuity
at the temples. The ear roots intentionally intersect the scalp. Inspect
the Blender `headset_guard.contacts` report for contact with the headset
and keep the earlier inner locks enabled for a full comparison.
Only the current geometry renders in ordinary VRM viewers.

## Headset hybrid lighting

Use the Headset 46C exports with the 105% eye setting. Stage 47 adds
specular lighting over the existing toon base without modifying the VRM.
The face and eye materials are excluded. The glove shares a body atlas
with bare skin, so the leather pass also tests UV location and pigment.
This mask and the profile rules are specific to the Headset costume.

```sh
node tools/face-bridge/render/view-demo.mjs Portable/Portrait.vrm Live.html --hybrid
node tools/face-bridge/render/check-headset-toon.mjs Live.html NEW_EMPTY_DIRECTORY
```

In Unity 6 Built-in Forward, add `VertexHybrid` after `VertexToon` on the
imported avatar root. Assign the same view camera. An optional directional
key overrides the azimuth control. Re-enable the component after changing
renderers or their material slots. The overlay draws at matching opaque
depth. Disable it to restore the original camera. Run
`HeadsetCinemaCheck.RunHybrid` in the batch project with one Unity-profile
VRM under Assets/GearQA. The check compares each profile, light direction,
environment, surface detail, zero weights and disable/rebind behavior.

Both renderers read `VertexHybridProfiles.json` and `VertexHybridMaps.bytes`.
The six 128 × 128 linear RGBA8 tiles store tangent normal XY, roughness
and metallic in profile order. A 256 × 128 lat-long studio follows with
nine GGX-prefiltered levels and RGB radiance divided by four. Rebuild
with `python tools/face-bridge/hybrid_maps.py` using NumPy and SciPy.
The studio is fixed in world space. It does not capture scene objects.
Hair highlights use the UV V direction. The key is independent of the
toon lighting. The diffuse base, softened specular response and shoulder
compression are artistic choices. Unity gamma buffers approximate the
linear increment using the base texture, so compare each renderer with
its own control. No app bundle update is required.

## Headset temples and eye scale

Use each verified 44/45 profile separately. Stage 46A appends three closed,
head-bound locks per temple to the existing curl material. The root and
underlayer overlap the side of the head to cover the gap in oblique views.
These locks do not have independent spring motion. The app project stays
unchanged. Stages 46B and 46C scale the eye openings, iris, whites, liner and nearby
skin in the frontal plane about fixed iris pivots. The deformation fades at
the nose, temples and cheeks. It also adjusts morph position deltas without
moving eye joints. The existing painted normal deltas stay in place.

```sh
python tools/face-bridge/headset_temple.py Headset45.vrm Temple.vrm
python tools/face-bridge/headset_scale.py Temple.vrm Eyes.vrm --ratio 1.05
node tools/face-bridge/render/view-demo.mjs Eyes.vrm Live.html --toon
node tools/face-bridge/render/check-headset-toon.mjs Live.html NEW_EMPTY_DIRECTORY
```

The default 46C scale is 105%. To reproduce 46B, use `--ratio 1.1` with
the same 46A input. Both viewers compare against 46A at fixed 44 aperture settings.
The temple switch also works independently. Disable both to inspect 45.
Check the lash tips at both obliques as a lock can occlude the outer wing.
Use `headset_guard.contacts(Glb(path), blender_executable)` to compare
triangle contacts during the three sampled blink states. Skin overlap is
expected. Check that the new locks clear both lids and irises.

## Headset toon lighting

Stage 45 keeps both verified Headset 44 VRMs unchanged. The viewer and
Unity component apply the same view-space lighting function with separate
skin, hair and fabric weights. The iris, liner and tools keep their own
lighting. The viewer starts in the main shot. Turn off the toon layer to
compare with 44 while retaining camera, expression and color grading.

```sh
node tools/face-bridge/render/view-demo.mjs Portable/Portrait.vrm Live.html --toon
node tools/face-bridge/render/check-headset-toon.mjs Live.html NEW_EMPTY_DIRECTORY
```

In the built-in Unity forward pipeline, add `VertexToon` to the loaded
avatar root, assign the view camera and optionally a directional key.
The command buffer draws only at matching opaque depth, before transparent
features. Disable and re-enable after replacing renderers. Disabling
removes the buffer and releases the private materials. Use
`HeadsetCinemaCheck.RunToon` with a single Unity build under Assets/GearQA
to check group visibility and restoration. The web and Unity renderers
use different base materials, lights and color processing. Compare each
with its own control render. For the editor bundle and native material
limitations see [shader preview](external-api.md#shader-preview).

## Headset aperture and iris values

Stage 44 starts from a verified [43](#headset-burgundy-liner) Portable or
Unity build. Use separate fresh output paths for each variant. Run the last
two commands on the Portable output for the web review.

```sh
node tools/face-bridge/render/bake-headset-gold.mjs Before.vrm Iris.png --honey
python tools/face-bridge/headset_honey.py Before.vrm Iris.png Portrait.vrm Build.json
node tools/face-bridge/render/view-demo.mjs Portrait.vrm Live.html --cinema
node tools/face-bridge/render/check-headset-ruby.mjs Live.html . --honey
```

The default strength of 0.55 increases the central gap by about 1.10 mm.
The displacement tapers at the corners. The upper ribbon rails move together
to preserve line width. The builder locks the closed side of eleven expressions,
checks triangle orientations at sampled weights and retains the previous
face streams for comparison. The iris bake and dynamic lighting share the
same pigment function. Keep axis alignment enabled for the 43 and 44 comparison.
The older alignment mode also selects its matching pigment and texture.

Review the two independent switches at the same angle and expression.
Compare Before.png to the 43 Ruby.png, then inspect Shade.png, Opening.png
and Honey.png. Inspect both oblique views and look for exposed gaps at high
and low pitch. This edit only applies to the exported VRMs.

## Headset burgundy liner

Stage 43 is an optional post-export revision of the Headset 41/42 VRMs.
Build each variant separately from its verified parent. Use fresh output
paths. The viewer and capture examples use the Portable build.

```sh
node tools/face-bridge/render/draw-headset-ink.mjs Atlas.png --ruby
python tools/face-bridge/headset_ruby.py Before.vrm Atlas.png Portrait.vrm Build.json
node tools/face-bridge/render/view-demo.mjs Portrait.vrm Live.html --cinema
node tools/face-bridge/render/check-headset-ruby.mjs Live.html .
```

The lash ribbon samples a separate strip below the lower liner in the atlas.
Its upper edge rises while the aperture stays fixed. Each side projects
expression displacement onto the original blink and removes the lift as
that eye closes. The viewer uses the preserved parent streams and texture
for the comparison switch. Check Original42.png against the exact 42
Studio.png from the same renderer. Review the corners and crease under
both oblique views and full closure. The editable app model is unchanged.

## Headset cinema

Stage 42 uses the [41](#headset-coverage-checks) VRMs unchanged. Build a
self-contained viewer with the renderer dependencies and run the camera
checks in a fresh directory. The optional final argument to the check script
is an existing empty directory for 106 silent frames of the first reaction.

```sh
node tools/face-bridge/render/view-demo.mjs Portable/Portrait.vrm Live.html --cinema
node tools/face-bridge/render/check-headset-cinema.mjs Live.html . Frames
ffmpeg -framerate 24 -i Frames/%03d.png -c:v libx264 -pix_fmt yuv420p -crf 15 -movflags +faststart -an -n Engineer.mp4
```

The web pass renders a transparent avatar into a multisampled target, samples
the silhouette for rim lighting and combines it with a procedural workshop.
A camera track orbits and pushes in from the current camera according to
the expression timeline. Dragging the view releases tracking. Disable the
effect for a direct render with the same pose. Disable the set lighting to
review grading on a plain background. Studio, Dusk and Night share the
display-space `VertexCinema.cginc` function with the Unity and editor passes.
The renderer, input lighting, background and color space can differ.

In Unity's built-in render pipeline, install the runtime package and add
`VertexCinema` to the portrait camera. It uses OnRenderImage. For verification
use the same setup as [Headset 40](#headset-adjustable-wrench) with the 41
Unity avatar and run `-executeMethod HeadsetCinemaCheck.Run`. Check
`CINEMA_SUCCESS` and `CinemaResults`. The app uses a separate camera command
buffer. See [shader preview](external-api.md#shader-preview) for installation
and testing. The original native avatar predates the post-export additions.

## Headset coverage checks

Stage 41 adds three temple and four nape locks on each side of the verified
[40b model](#headset-gaze-alignment). Their closed surfaces use existing hair
materials and follow the head rigidly. The toggle limits the draw range of
the two extended groups to their original triangles. The inputs remain intact.

Use the face bridge Python environment with NumPy, SciPy and Pillow, Blender
with NumPy, and the renderer dependencies including Chrome. In a fresh directory
`QA`, create `Portable`, `Unity` and `Orbit`. Put the corresponding verified
40b VRMs at `QA/{Portable,Unity}/Before.vrm`. Run from the repository root.

```sh
python tools/face-bridge/headset_inner.py QA/Portable/Before.vrm QA/Portable/Portrait.vrm
python tools/face-bridge/headset_inner.py QA/Unity/Before.vrm QA/Unity/Portrait.vrm
node tools/face-bridge/render/view-demo.mjs QA/Portable/Before.vrm QA/Parent.html --gear
node tools/face-bridge/render/view-demo.mjs QA/Portable/Portrait.vrm QA/Live.html --gear
node tools/face-bridge/render/check-headset-axis.mjs QA/Live.html QA
node tools/face-bridge/render/check-headset-gear.mjs QA/Live.html QA
node tools/face-bridge/render/check-headset-orbit.mjs QA/Parent.html QA/Live.html QA/Orbit
python tools/face-bridge/headset_guard.py QA --blender blender
node tools/face-bridge/render/report-headset-guard.mjs QA
```

Repeat the [Unity wrench check](#headset-adjustable-wrench) on the new Unity
build and copy its GearResults to QA/Unity for the Unity link in Review.html.
The orbit runner waits for three matching frames per state. Its comparison
includes ten zoomed views and additional headset close-ups at ±90° and ±125°.
The guard checks the original draw streams, unchanged rig and equipment, new
head weights, manifold edges and the loss of foreground against the background.
Restoring the old draw range allows at most 16 pixels of one-level channel
rounding per frame.

Blender counts triangle-pair intersections against the face, body, headset,
cable, clasp, jacket, zip, collar and harness at rest. New lock intersections
fail. Existing contacts are recorded separately, including iris contacts at
0, 50 and 100 percent paired Signature closure. Hidden overlaps can be
intentional. This test excludes arbitrary animation, hair-on-hair contact
and full-body dynamic collision. Eye measurements use fixed rows in the
Headset comparison sheets. A missing rim or displaced pupil fails. Low
nasal clearance at ±6° is a warning when the rim survives. Calibrate the
camera, regions, material names, bone mapping and tolerances before adapting
this profile to another character. Inspect Review.html before acceptance.

## Headset gaze alignment

For 40b, start with a verified [Headset 40](#headset-adjustable-wrench) build
as `Before.vrm` in a fresh directory per profile. Use the same dependencies
as stage 40. Run the two browser checks on the Portable output.

```sh
node tools/face-bridge/render/bake-headset-gold.mjs Before.vrm Gold.png --center
python tools/face-bridge/headset_axis.py Before.vrm Gold.png Portrait.vrm
node tools/face-bridge/render/view-demo.mjs Portrait.vrm Live.html --gear
node tools/face-bridge/render/check-headset-axis.mjs Live.html .
node tools/face-bridge/render/check-headset-gear.mjs Live.html .
```

Both iris surfaces move 2.15 mm medially and 0.72 mm forward in model space.
These offsets apply to this character only. Sliding the UVs instead clipped
the nasal edge against the mesh boundary. The geometry retains the original
UVs, bone weights, eye rotations and expression deltas. Both the neutral
atlas and the real-time gold shader remove the horizontal pupil inset.
Install the matching Unity runtime for the new shader. Older materials keep
their original inset.

The viewer switches back to the original position stream, texture and
shader inset together. Inspect Axis, Oblique, Gaze and Closure for nasal
rim breaks, pupil drift and clipping. Check both sides of the iris relative
to the eyelid opening. A symmetric bone pose alone cannot verify perceived
gaze. Repeat the stage 40 Unity import check with the revised Unity output.

## Headset adjustable wrench

Stage 40 adds one rigid mesh skinned to the left wrist of a verified
[Headset 39](#headset-gold-iris) Portable or Unity build. The frame, grip,
moving jaw and worm use four material slots. The existing thigh tool stays in
place. The hand pose lives in `Runtime/Resources/HeadsetGrip.json` in the
Unity runtime package. Generic viewers can show an open hand in the rest pose.

Use a fresh working directory per profile. Run from the repository root with
the face bridge Python and renderer dependencies. Copy the corresponding
39 build to `Before.vrm` and the stage 40 kit to `Wrench.npz`. The kit can
also be recovered once from the original Headset archive with
`python tools/face-bridge/headset_gear.py path/to/rounds Wrench.npz`.
Extraction uses the 45-spanner VRM and hand fitting data, adjusts the
handle section and shifts the tool 1 mm to clear curled fingers.

```sh
python tools/face-bridge/headset_gear.py Before.vrm Wrench.npz --output Portrait.vrm --hand Hand.npz
blender -b --factory-startup --python-exit-code 1 -P tools/face-bridge/headset_wrench_blender.py -- Wrench.npz build Hand.npz
blender -b Wrench.blend --python-exit-code 1 -P tools/face-bridge/headset_wrench_blender.py -- Wrench.npz verify Hand.npz
node tools/face-bridge/render/view-demo.mjs Portrait.vrm Live.html --gear
node tools/face-bridge/render/check-headset-gear.mjs Live.html .
```

The builder records input, kit and output hashes in `Portrait.json`.
Use the Portable build for the web steps. In Blender set the Wrench object's
`Travel_mm` property from 0 to 7. The GLB is a static snapshot. Reopen
verification checks evaluated vertices, thumb contact with the fingers
and tool intersections against a posed hand sample at 0, 1.25, 3.5, 7 and
0 mm. This covers one grip and discrete settings only.

In a Unity project with UniVRM 1.0 support and the [runtime package](engine-handoff.md),
add `VertexWrench` to the imported Unity avatar root. Set `travelMm` to drive
the jaw and worm. The four morph channels encode translation and a rotation
using the radial and tangential components of each vertex and normal.
Disable `raiseArm` for finger control alone. Set `grip` to false to release
the pose or disable the component to restore the original weights as well.
Use `EquipmentRig` layer `Wrench` for visibility. For batch verification
place just this avatar under `Assets/GearQA`, install the Unity checks and
run `-executeMethod HeadsetWrenchCheck.Run`. Inspect `GearResults` and
`HEADSETGEAR_SUCCESS`. HipSocket demonstrates reattachment only.

## Headset gold iris

Use a verified [Headset 38](#procedural-headset-lashes) Portable or Unity copy
as `Before.vrm`. Run from the repository root with the renderer dependencies,
Chrome with WebGL 2 and the face bridge Python environment including Pillow.
Use fresh paths for all outputs.

```sh
node tools/face-bridge/render/bake-headset-gold.mjs Before.vrm Gold.png
python tools/face-bridge/headset_gold.py Before.vrm Gold.png Portrait.vrm Build.json
node tools/face-bridge/render/view-demo.mjs Portrait.vrm Live.html --gold Before.vrm
node tools/face-bridge/render/check-headset-anchor.mjs Live.html . --gold
```

Stage 39 uses `headsetGold` in `VertexHeadsetIris.cginc` for the neutral bake,
the web viewer and Unity. Adjust the pupil bevel, upper shadow, muted gold
gradient and reflection in that function, then regenerate the bake. The builder
checks both eyes, preserves every alpha byte, and assigns the new atlas to the
lit and shade slots of the iris material. The meshes, skinning, eye bones and
expression targets stay unchanged. The pupil moves with the iris. The glint
also responds to the view and light and fades during a blink.

The comparison checkbox switches the static texture and live shader together.
Turn off iris lighting to inspect the neutral texture alone. The updated Unity
runtime selects the new shader branch by the `_HeadsetGold39` material suffix.
Keep the suffix during import. Older Headset models use the prior lighting.
Generic viewers show the baked reflection. Their shading can differ from the
live shader.

For Unity, copy the Unity pair to `Assets/GoldQA/`, install the matching
runtime and run `HeadsetIrisCheck.RunGold` with a fresh `GoldResults`
directory. Look for `HEADSETGOLD_COMPARE_PASS` and review the 22 pairs.
The web check also verifies the neutral texture, the four lighting controls,
the reference pose and the return to the baseline. Closed views should match.

## Procedural Headset lashes

Use a verified [Headset 37](#headset-orbit-stabilization) Portable or Unity
VRM as `Before.vrm`. Run from the repository root with the face bridge Python
dependencies, Chrome and the renderer dependencies installed. Use fresh outputs.

```sh
python tools/face-bridge/headset_lashes.py Before.vrm Portrait.vrm Build.json
node tools/face-bridge/render/view-demo.mjs Portrait.vrm Live.html --lashes Before.vrm
node tools/face-bridge/render/check-headset-anchor.mjs Live.html . --lashes
```

Stage 38 replaces the triangles that define the upper ink and outer bend.
The crease, lower rim and iris retain their original surfaces. The new skinned
ribbon samples the existing 36 atlas for pigment. Edit `BAND` from nose to
temple in millimetres, `CLEARANCE` for the raised edge, `BLADES` for the two
tapered lashes per eye and `CLOSED` for the blink profile. Root indices and
UVs depend on this specific face topology. The generator extends all shared
face streams and only changes the draw indices on the lash primitive. The web
toggle switches between these index buffers at the current pose.

Each eye follows its own root deltas. The projection of each expression onto
the corresponding blink controls the transition between open and closed shapes.
Camera targets inherit root motion only. The report records the minimum signed
area ratio projected onto each new triangle's rest normal over the full weight
interval of each individual morph. This check cannot rule out occlusion by the
skin or intersections in arbitrary expression combinations.

Inspect both turns and partial closure. The outer bend can look angular at
full blink. Compare the inner point against the skin paint at steep angles.
For Unity, copy the Unity pair into `Assets/LashesQA/`, use a fresh
`LashesResults` directory and run `HeadsetIrisCheck.RunLashes`. Check for
`HEADSETLASHES_COMPARE_PASS` and review the rendered pairs separately.

## Headset orbit stabilization

Stage 37 takes a verified Portable or Unity [Headset 36](#headset-eyeliner-and-lashes)
copy as `Before.vrm`. Use the face bridge Python environment, renderer dependencies
and Chrome. Use fresh paths for all outputs, including the comparison sheets.

```sh
python tools/face-bridge/headset_anchor.py Before.vrm Portrait.vrm Build.json
node tools/face-bridge/render/view-demo.mjs Portrait.vrm Live.html --anchor Before.vrm
node tools/face-bridge/render/check-headset-anchor.mjs Live.html .
```

The builder redirects the two horizontal orbit targets (69 and 70) to existing
position and normal streams in the VRM. It checks lateral and depth deltas,
preserves the binary chunk and leaves the neutral face, ink, pitch, gaze and
expression targets intact. Hosts must drive the orbit weights, as the web viewer
and Unity VertexViewFit do, to see the change.

`Build.json` reports the vertical displacement of the inner and outer corners
and lash tips at full weight for each direction. The largest absolute change
in outer minus inner corner height across both eyes fell from 3.776 mm to
0.0351 mm. These measurements describe local mesh deformation. Perspective
can still change the apparent angle. Compare both turns at 32 and 50 degrees,
then inspect the reference pose separately. At 16 degrees the eyes look
flatter than in the drawing. A small inner gap at full blink remains from 36.

For the Unity check, place the Unity profile pair in `Assets/AnchorQA/` in
the check project. Run `HeadsetIrisCheck.RunAnchor` with a fresh `AnchorResults`
directory and check for `HEADSETANCHOR_COMPARE_PASS`. Review the 22 pairs in
each renderer separately. Passing the checks does not select a new model.

## Headset eyeliner and lashes

Stage 36 accepts either verified [Headset 35](#headset-eye-opening) profile as
`Before.vrm`. Use fresh output paths, the face bridge Python environment with
Pillow, and the renderer dependencies with Chrome installed.

```sh
node tools/face-bridge/render/draw-headset-ink.mjs Ink.png
python tools/face-bridge/headset_ink.py Before.vrm Ink.png Portrait.vrm Build.json
node tools/face-bridge/render/view-demo.mjs Portrait.vrm Live.html --ink Before.vrm
node tools/face-bridge/render/check-headset-iris.mjs Live.html . --ink
```

Edit `tools/face-bridge/render/headset-ink.svg` to tune the hand-drawn strokes.
It uses a 2048 × 512 top-left coordinate system. The mirrored group contains
the crease, core, accent, wing, return and lower rim. The last path is the
single lower lash on screen right. Keep the wing connected across the bend
around u=1780. A break can appear at partial blink even if the front looks
continuous. Check the two upper roots and both turns after rasterization.

The builder appends one atlas, binds both MToon channels and marks the lash
material with `_HeadsetInk36`. Meshes, UVs, morphs and existing textures stay
intact. The viewer switches the texture and shader together. In Unity update
the runtime package and enable `VertexCelLighting.headsetLids` with the Headset
SDF setup. The material suffix selects the new pigment and inner taper. An
ordinary VRM host displays the baked lash strokes with the original skin tip.

Place the Unity pair in `Assets/InkQA`, using the filenames above. Run
`HeadsetIrisCheck.RunInk` in the portrait project with a fresh `InkResults`
folder and require `HEADSETINK_COMPARE_PASS`. Both web and Unity expect
different strokes even at full closure. These checks verify switching and
visibility. Inspect the crease, inner tip and lower lash through the blink
separately. The original illustration provides no closed-eye reference.

## Headset eye opening

Stage 35 runs on either verified [Headset 34](#headset-ponytail-shape-and-light)
profile. Work in a fresh directory with the original as `Before.vrm`. Use the
face bridge environment with SciPy and the stage 34 renderer dependencies.

```sh
python tools/face-bridge/headset_aperture.py Before.vrm Portrait.vrm Build.json
node tools/face-bridge/render/view-demo.mjs Portrait.vrm Live.html --aperture Before.vrm
node tools/face-bridge/render/check-headset-iris.mjs Live.html . --aperture
```

The fitted curves are specific to Headset. Use `--strength 0.7` on the Python
command for a softer variant (range above zero through one). The same field
moves skin, lash ribbons and sclera. The outer seam advances in depth to keep
the rotating iris behind it. Six closure targets compensate the open pose.
Two orbit targets carry the additional tilt. They fade during a blink in the
viewer and Unity with VertexViewFit. Other hosts see the neutral sculpt unless
they drive the orbit morphs. The iris mesh, UVs, textures, rig, jaw and hair
are unchanged.

The report includes hand-picked near-eye guides projected into the illustration.
These are estimates for a single camera using approximate pupil centres. The
projection omits skinning, expression and prior view corrections. Check the
rendered silhouettes before judging likeness. Compare the front, both turns,
up and down, intermediate closure and lateral gaze. Watch for a triangular
iris tip crossing the outer lower lid. The web check requires three stable
captures and permits at most 32 pixels differing by one channel level when
restoring the original or comparing closed poses.

For Unity use the portrait test project and place both Unity files under
`Assets/ApertureQA` with the names above. Copy the updated editor checks,
run `HeadsetIrisCheck.RunAperture` and require `HEADSETAPERTURE_COMPARE_PASS`.
Use a fresh results directory. The paired 1100 × 820 renders allow up to
128 pixels of one-level rounding at full closure. Inspect `ApertureResults`
separately for likeness. No VRoid project or selected model is updated.

## Headset ponytail shape and light

Stage 34 takes either verified [Headset 33](#headset-hairdeck-ponytail) VRM.
Use the face bridge environment with SciPy, Blender and the renderer packages
from stage 33. No new inference is required. Keep the baseline as `Before.vrm`
and use fresh output paths in an existing directory.

```sh
python tools/face-bridge/headset_flow.py Before.vrm Portrait.vrm Hair.blend Build.json
node tools/face-bridge/render/view-demo.mjs Portrait.vrm Live.html --flow Before.vrm
node tools/face-bridge/render/check-headset-deck.mjs Live.html . --flow
python tools/face-bridge/headset_clearance.py Before.vrm Contact33.json
python tools/face-bridge/headset_clearance.py Portrait.vrm Contact34.json
```

Both Python tools accept `--blender <executable>`. The fit uses a hand-tuned
envelope in the Headset bind pose. The six ponytail primitives retain their
indices, skinning, original UVs and textures. The additional UV channel stores
an estimate of inter-lock occlusion in X and the longitudinal coordinate in Y.
Occlusion uses nearby samples on other connected strands in the bind pose.
It does not track moving contact. The variant also changes stiffness, drag
and hit radius on the three ponytail springs. The terminal nodes, collider
groups, other springs and all face data stay intact.

The viewer switches geometry and spring settings together. Switching during
a sway stops the motion. A separate light toggle isolates the shared
WebGL and [Unity](engine-handoff.md#headset-ponytail-shape-and-light) shader
on the new geometry. Third-party VRM viewers will use their own lighting.

The clearance tool replays the viewer arm pose and a four-second head motion
with three-vrm at 60 Hz. Blender tests the skinned ponytail triangles against
headset hardware, tail, sleeves, jacket, belt and tools. Each group count is
the number of sampled poses with at least one intersection, including the
initial pose. Detail keys identify accessory primitive indices. Test both
variants with the same motion. This check excludes hair self-contact, the
clasp, the bare body, intermediate times and other animation clips.

## Headset HairDeck ponytail

Stage 33 is an optional offline fit for the verified Headset 32 Portable or Unity
VRM. Keep the chosen model unchanged. Generate the hair in the separate
[HairDeck environment](https://github.com/hyz317/HairDeck/tree/2f954d5cc13185709af45dfa0940d4b9310b838c).
The batch below produced the reference candidate with seed 40. Retain the
paired JSON files for repeatable fitting. Inspect the crop and segmentation
before choosing a seed, especially when the illustration has a tail or transparent
background. The upstream weights and inference code are separate dependencies.

```sh
python scripts/image_to_hair.py Original.png --out Auto --n 4 --seed 37
```

From this repository, use the face bridge Python environment with NumPy and
SciPy, Blender on PATH or `--blender <executable>` (tested with 5.3 beta), and
the installed renderer dependencies. Use fresh output paths in an existing
directory. Repeat with the Unity baseline for the engine copy.

```sh
python tools/face-bridge/headset_deck.py Before.vrm Auto/Original/cards_seed40.json Auto/Original/chains_seed40.json Portrait.vrm Hair.blend Build.json
node tools/face-bridge/render/view-demo.mjs Portrait.vrm Live.html --deck Before.vrm
node tools/face-bridge/render/check-headset-deck.mjs Live.html .
```

The adapter ranks long, descending rear locks by their generated paths and
nearest chain. It maps their relative bends, width profiles and twist onto
the three existing bind curves, adds staggered tip curls and keeps the hand-built
flyaways. The clasp, tips and spread are specific to this character. Short
locks, bangs and the generated skeleton are excluded. Blender checks closed
edges, orients faces, computes smooth normals and saves six editable meshes
with named weight groups, hidden guide curves and the packed original atlas.
The HairDeck color attribute records the generated ramp on new vertices.
The VRM uses the original atlas, hair shader inputs, spring joints and colliders.
The Blender file is a hair workpiece. Use the VRM for the rigged character.

Only six accessory primitives reference new streams. The original binary
prefix remains available to switch versions offline. The viewer verifies
the baseline hash and compares the rest of the document before embedding.
Review front spread, rear gaps, profile clearance and the hand and tail during
head motion. The motion control steps the VRM springs at 60 Hz. Stopping
restores the paused expression. This test does not certify every animation
or prevent intersection in other poses. See [Unity verification](engine-handoff.md#headset-hairdeck-ponytail).

## Headset eyelid shading

Stage 32 builds on [Headset 31](#headset-iris-lighting). Use the same verified
stage 30 VRM and a new output directory. The viewer embeds the shader source
and uses the existing skin, sclera and eyeliner UVs.

```sh
node tools/face-bridge/render/view-demo.mjs Portable/Portrait.vrm review/Live.html --lids
node tools/face-bridge/render/check-headset-iris.mjs review/Live.html review --lids
```

The stage 32 switch compares against 31 with the same pose, light and gaze.
The iris switch is independent. Tune the upper shadow, sclera tint, lash ink,
fold and inner corner separately. The descending tip lives on the skin atlas.
Its adjustment fades early in the blink to avoid smearing the tip. The crease
and asymmetric lower lash follow the deforming eyeliner ribbon. The cast
shadow is an approximation in sclera UV space driven by head-local key
direction. It follows the moving surface without ray casting. Full closure
restores the original colors. The aperture, iris shader, bone rotations and
VRM files remain unchanged. A geometric gap or extreme gaze clipping still
requires a separate mesh and pose review.

The web check also captures both obliques and four blink weights. Inspect
the tiny lash on screen right and the transition from the outer wing into
the lower lid. See [Unity setup](engine-handoff.md#headset-eyelid-shading).

## Headset iris lighting

Stage 31 adds a runtime iris shader to [Headset 30](#headset-vertical-view-correction).
Use either verified stage 30 VRM, the [stage 28 web setup](#headset-hair-shader)
and a fresh review directory. The builder checks the file hash. It embeds the
model and shader in the HTML. The VRM itself stays unchanged.

```sh
node tools/face-bridge/render/view-demo.mjs Portable/Portrait.vrm review/Live.html --iris
node tools/face-bridge/render/check-headset-iris.mjs review/Live.html review
```

Toggle the iris effect at a fixed pose to compare the original pigment with
the new angular rim, high pupil and warm lower crescent. The pupil follows
the eye bone. Only the small reflection drifts with the camera and key light.
The shader keeps the original iris coverage and blends back to the source
as each eyelid closes. The controls adjust rim width, lower light, reflection
strength and travel. Manual gaze adds up to ±6° horizontally and ±4° vertically.
Combining offsets with extreme clip poses can still clip the rim at the lid.

The Chrome check requires three matching frames per capture. It compares the
illustration angle, four views, four key directions and four gaze offsets,
then checks reset and full closure in stills and all three reaction clips.
Use the [Unity setup](engine-handoff.md#headset-iris-lighting) for engine imports.

## Headset vertical view correction

Stage 30 changes the position and normal deltas of `VertexViewHigh` and
`VertexViewLow` on a separate copy of [Headset 29](#headset-multiview-fit).
Start with either stage 29 output and an empty review directory.

```sh
python tools/face-bridge/headset_tilt.py Portable/Before.vrm review/Portrait.vrm review/Tilt.json
node tools/face-bridge/render/view-demo.mjs review/Portrait.vrm review/Live.html --tilt Portable/Before.vrm
node tools/face-bridge/render/check-tilt.mjs review/Live.html review
```

The high view lifts the tip locally and eases its transitions to either side.
The low view fills two depressions in the projected jaw by moving the strip
next to the fixed neck boundary. Both operations use the posed mesh. The
builder rotates the corresponding shading normals and checks the reloaded
streams, 80 isolated poses and 150 additional view and expression combinations.
`tipAbove6mm` measures how far the tip projects beyond a point 6 mm to each
side. `reboundMm` measures the largest secondary bump along the projected
edge within 32 mm of the center. These are orthographic mesh measurements.

The web page opens at −30°. Toggle the chin correction to switch between
the two sets of morphs. Keep view correction enabled. At level pitch both
weights are zero. The original illustration camera is just above the 4°
activation threshold, so small differences are possible. Very low angles
can still reveal a flatter section of the jaw.

For Unity, build the second pair from the Unity 29 source and use the
[stage 28 components](#headset-hair-shader), including `VertexViewFit`.
Other viewers need a driver for the camera-dependent weights. In a dedicated
QA project, put the two Unity files in `Assets/TiltQA` as `Before.vrm` and
`Portrait.vrm`. Add `TiltCheck.cs` alongside `PortraitCheck.cs`. Run
`-batchmode -force-d3d11 -quit -executeMethod TiltCheck.Run` and inspect
`TILT_SUCCESS` and the eight pairs in `TiltResults`.

## Headset multiview fit

Stage 29 fits the visible cheek and lower jaw of Headset 25e. Use either
verified 25e VRM, the original 1024 × 1536 Headset illustration and a new
review directory. Both inputs are pinned by SHA-256. Install NumPy, SciPy
and Pillow and use the [web setup for stage 28](#headset-hair-shader).

```sh
python tools/face-bridge/headset_multiview.py Portable/Before.vrm Original.png review/Portrait.vrm review/Fit.json
node tools/face-bridge/render/view-demo.mjs Portable/Before.vrm review/Live.html --hair review/Fit.json
node tools/face-bridge/render/check-multiview.mjs review/Live.html review
node tools/face-bridge/render/jaw-form.mjs Portable/Before.vrm review/Fit.json review/Form
```

Repeat the Python step with the Unity 25e source and separate output paths.
Use that new VRM for the Unity editor checks. The web comparison takes the
unchanged input VRM and its matching JSON. It opens on 29 at full strength.
Switch to 25e or the stage 28 preview without changing the lighting, pose
or camera. The slider blends the selected variant with 25e. Chrome checks
three consecutive identical frames per capture and verifies restoration.

The fit uses 21 horizontal and 70 vertical scanlines on **one** illustration.
The 13°, 16° and 20° registrations are alternative camera estimates for that
image. The 23° estimate is excluded from optimization. The eight additional
views in `GUARDS` penalize drift from the smoothed baseline using the existing
view morphs. Unseen angles remain estimates. No generated images supply targets.

Six symmetric regions provide 18 displacement controls. The regularized solve
uses the derivative of each projected edge intersection. It pins the skin
boundary, including the neck seam. The output appends only rest positions
and rotated shading normals. The builder checks triangle orientation in
neutral, each morph and the eight view combinations, then reopens the file
and verifies the original buffer and unchanged morph references.

`sourcePixels` averages absolute scanline offsets projected onto approximate
reference normals in source pixels. It excludes shader strokes and assumes
the registered camera. `neutralTurnRmsDeg` measures local changes in direction
as defined [below](#optional-jaw-comparison). Each yaw groups left and right
values by version. Review the chin from above and the underside at −30°.
Lower errors alone cannot establish likeness or authorize replacing 25e.

## Headset hair shader

Stage 28 adds hair controls to the [stage 27 setup](#headset-face-sdf). The shared
`VertexHeadsetHair.cginc` computes a highlight arc relative to the eyes and head.
Projection onto the view's horizontal axis shapes the arc across locks. The
source UV strips break up the reflection within each lock. The effect fades
toward the headphones. The ponytail uses a separate reflection along its UVs.
Only the eleven matching fringe, crown and ponytail submeshes participate.
Keep the 25e VRMs and the selected model unchanged.

Use the [stage 26 dependencies](#headset-face-outline), Node 22 and a fresh
review directory. Use the same model for every command.

```sh
python tools/face-bridge/headset_jaw_preview.py Portable/Portrait.vrm review/Jaw.json
node tools/face-bridge/render/view-demo.mjs Portable/Portrait.vrm review/Live.html --hair review/Jaw.json
node tools/face-bridge/render/check-hair.mjs review/Live.html review
node tools/face-bridge/render/jaw-form.mjs Portable/Portrait.vrm review/Jaw.json review/Form
```

For hair alone, omit the first and last commands and the JSON argument to
`--hair`. The Chrome check compares three identical frames per state, verifies
the controls and restoration, and captures the full hairstyle and original crop.
The wider reference window covers a 270 px square starting at (370, 40) in
the original illustration. Zoom out to inspect the full length of the tail.

For the Unity 25e model, add `VertexHeadsetHair` with the same single built-in
Forward camera and directional light as the face components. Its defaults are
0.95 strength, 4.9 mm half-width and 0.94 shine. The depth-equal pass uses
the original opaque submeshes. A zero weight detaches its command buffer.
Use the stage 26 QA project, copy `HairCheck.cs` alongside `PortraitCheck.cs`
and run `-batchmode -force-d3d11 -quit -executeMethod HairCheck.Run`. Inspect
`HAIR_SUCCESS` and 18 pairs in `HairResults`. This checks the editor path.
URP, HDRP and XR are outside the supported setup.

### Optional jaw comparison

The web comparison starts with the original positions. The Python builder
fits local quadratic patches on the skin in two passes, with a 1.2 mm total
displacement cap. It checks triangle orientation in neutral and each individual
morph. The preview only changes base positions in browser memory. It preserves
the authored shading normals and morph deltas. The adjustment is absent from
the Unity component and both VRMs. Check combinations of expressions and
view corrections separately before considering a permanent sculpt.

`neutralTurnRmsDeg` samples the projected neutral skin edge at 1 mm intervals
and measures the RMS change of direction of 3 mm chords, omitting the ends.
Each yaw lists the original pair of left and right values followed by the
adjusted pair. This quantifies local turns, including intentional curvature.
It does not measure likeness.

`jaw-form.mjs` renders the neutral face skin in isolation from −90° to 90°
in 7.5° steps. Each sheet shows the original above the candidate. The columns
show gray diffuse lighting, camera depth (brighter is nearer, fixed −55 to
110 mm range) and recomputed camera-space vertex normals encoded as RGB.
The renders omit hair, face textures, view corrections and outline strokes.
Use them to distinguish shape from ink and lighting, then inspect the same
area with the production materials. Generated views of unseen surfaces are
design hypotheses and should be kept separate from mesh measurements.

## Headset face SDF

Stage 27 uses the same two Headset 25e files and [stage 26 silhouette](#headset-face-outline).
The shader in `VertexFaceSdf.cginc` measures signed distance to a moving disk in
scaled cheek UV coordinates. The light direction relative to the head moves the
disk and changes its radius. Near vertical light the horizontal sweep fades out.
Backlight blends into an even shade with a narrow rim. The color adjustments
use sRGB and retain the existing painted features and view-dependent nose.
This field is tuned by hand for the Headset face atlas. It does not infer the
artist's lighting from one illustration. Neither VRM nor the selected model changes.

Use the stage 26 dependencies and a fresh review directory. Run from the repository root.

```sh
node tools/face-bridge/render/view-demo.mjs Portable/Portrait.vrm review/Live.html --sdf
node tools/face-bridge/render/check-sdf.mjs review/Live.html review
```

The web preview blends from MToon to the shaded skin texture before the
silhouette stroke. The initial key matches the previous viewer (about 24°).
Toggle the effect at fixed lighting to compare. The Chrome check captures the
reference view, two expression poses and a light sweep. It verifies three
stable frames, opposite cheek response, penumbra adjustment, reset and zero strength.

In Unity, use the [stage 26 setup](#unity-preview) with `VertexCelLighting`,
the same camera and directional light. Set `noseStrength` and `sdfStrength` to 1.
The latter defaults to 0 for existing scenes. Set `sdfSoftness` between 0.005
and 0.08 (default 0.021 in UV units). The runtime checks for the Headset
expression layout before applying the effect. It shades the skin composite,
reduces fringe casting and neutralizes the MToon color factors as strength
increases. Scene lighting remains active in Unity. The renderers share the
field but their final colors can differ.

Add `ShadeCheck.cs` beside `PortraitCheck.cs` in the dedicated QA project.
Run Unity with `-batchmode -force-d3d11 -quit -executeMethod ShadeCheck.Run`.
Inspect `ShadeResults` and check for `SHADE_SUCCESS`. The test compares four
camera angles under four lights and checks material restoration. This covers
the built-in Forward editor path only. Review likeness independently.

## Headset face outline

Stage 26 uses the user's chosen Headset 25e VRM. The web builder accepts the
two known 25e hashes. Keep the VRM unchanged. Other viewers still see MToon.

Install the render dependencies with `npm ci --prefix tools/face-bridge/render`.
Use an empty review directory, put the 1024 × 1536 Headset artwork there as
`Original.png` and run these commands from the repository root.

```sh
node tools/face-bridge/render/view-demo.mjs Portable/Portrait.vrm review/Live.html --outline
node tools/face-bridge/render/check-outline.mjs review/Live.html review
python tools/face-bridge/review_outline.py review
```

The comparison switches the face between MToon, no hull and a stroke drawn
inside the projected skin boundary. The shader samples eight directions in a
face-only coverage mask. Excluding accessories from the mask prevents a new
line along every strand of hair crossing the face. The skin pass respects
depth occlusion. The shader uses Headset UVs to protect the eye openings and
separate cheek, chin, nose and lip widths and colors. Nose and lip widths
default to zero. They affect exposed edges in profile or around an open mouth.
The original painted marks remain. Jaw pressure controls the weight along
the lower jaw with a taper at the tip. The controls only affect the preview.

The browser test requires Chrome. It compares three stable frames per
state, tests independent controls and restoration, checks for split contours
at ±14° and renders the original 16° camera. The Python report estimates
apparent stroke width at 18 columns on the right jaw in source pixels. It
counts samples darker than both neighboring skin regions by 30 red levels
and corrects for the local slope and 5× render scale. The numbers depend on
lighting, color and antialiasing. Judge likeness and motion separately.

### Unity preview

Use the [runtime package](engine-handoff.md) with the Unity 25e model and
`VertexViewFit`. On `VertexContourLighting`, assign the view camera and
directional key light. Select `FaceMode.Silhouette` to enable the new pass.
`MToon` remains the component default. `Bare` disables the face stroke.
Both experimental modes also suppress the bright MToon grazing rim on the
face. The four width fields use the same 800-pixel portrait scale as the web
viewer. Set `jawPressure` from 0 to 1. The shared math lives in
`VertexFaceEdge.cginc`. Lighting and antialiasing differ between renderers.

The silhouette pass targets one full-frame, non-XR, built-in Forward camera
and uses a temporary multisampled coverage target. URP and HDRP are unsupported.
Use a dedicated QA project with a single Unity 25e `Assets/MotionQA/Portrait.vrm`.
Copy `PortraitCheck.cs` and `OutlineCheck.cs` from `tools/engine-handoff/unity-check`
to `Assets/Editor`. Run Unity with `-batchmode -force-d3d11 -quit -executeMethod OutlineCheck.Run`.
Check for `OUTLINE_SUCCESS` and inspect `EdgeResults`. This validates the imported
model and the runtime component in the editor. Player builds require separate review.

## Headset upper cheek

Stage 25f takes the matching 25e VRM as its source. The upper cheek
adjustment is independent of the earlier chin sculpt. The builder
compares the lower face at and below 1440 mm against the source and
rejects changes to non-skin face primitives, expression deltas or clothing.
Use separate output paths for the two variants.

```sh
python tools/face-bridge/headset_fit.py Portable/Before.vrm tools/face-bridge/render/headset-upper-25f.json Portable/Model --blender blender
node tools/face-bridge/render/view-demo.mjs Portable/Model/Portrait.vrm Live.html --motion Portable/Before.vrm
node tools/face-bridge/render/check-jaw.mjs Live.html .
node tools/face-bridge/render/render.mjs tools/face-bridge/render/headset-upper-views.json Portable/Before.vrm Portable/Model/Portrait.vrm
```

The last command writes a .cheek.png sheet alongside each model. Read
the columns as 0, 10, 22, 32 and 45 degrees of yaw. The upper row uses
the original materials. The lower row isolates the skinned face with a
flat material. The dark eye openings are intentional. Both passes keep
the same camera and view correctives. A bend visible in both rows is
a geometric issue. Check the full render separately for hair overlap
or an extra line from the outline material.

The slider blends both head and body positions from 25e to 25f.
The saved VRM uses the full adjustment. The preview slider does not
write back to disk.

## Headset jaw

Stage 25 takes either verified stage 23 portrait used in stage 24. The
original artwork controls identity. The generated eight-view sheet is
secondary guidance for the lower contour, especially at negative pitch.
The neutral sculpt narrows the lower cheeks and rounds the tip. The
existing VertexViewLow target counter-rotates the chin around the neck
as the camera drops. Keep the view driver enabled for this second change.
All other target streams, textures and the face boundary are preserved.

Run from the repository root with fresh output paths. Repeat the first
command on the Unity portrait for the Unity project.

```sh
python tools/face-bridge/headset_fit.py Portable/Before.vrm tools/face-bridge/render/headset-jaw-25.json Portable/Model --blender blender
node tools/face-bridge/render/view-demo.mjs Portable/Model/Portrait.vrm Live.html --motion Portable/Before.vrm
node tools/face-bridge/render/check-jaw.mjs Live.html .
```

The viewer starts paused at the front. Toggle the jaw while keeping
the same pose. The render test captures eight angles and four motion
samples, requires three matching frames per state, and checks restoration.
The Blender round trip retains 79 keys. The builder checks face orientation
for each target and sweeps the low correction at four strengths with
each non-view target. These checks do not certify arbitrary combinations.
Large negative pitches can still show a broad underside and a thin rim
at the neck. Stronger rotations and a painted shadow produced extra edges.

## Headset reactions

Stage 24 plays three short reactions on the unchanged [stage 23
portrait](#headset-smile-motion). Use the Portable variant for the
offline viewer. The Unity driver and browser both sample the tracks in
`tools/engine-handoff/unity-runtime/Runtime/Resources/HeadsetReactions.json`.
Each track alternates seconds and values. Gaze is local eye yaw in
degrees. Yaw, pitch and roll drive the head in YXZ order. Strength,
blink and speech are fractions. The speech track drives the A vowel
as a fraction of expression strength. It is a silent timing example.

Within each segment a quintic easing curve starts and ends at rest.
The eyes lead the turn. An asymmetric blink closes quickly and opens
more slowly. The player crossfades the open and closed expression while
keeping their sum constant, then adds a neutral blink for the remaining
weight. All tracks return to neutral before the loop repeats. Motion
is provided by the player or Unity component. The VRM alone stores the
rig and expression targets.

With the render dependencies installed, use a fresh HTML destination
and a new frame folder. The viewer embeds its assets, starts paused for
reduced motion, and pauses on seek or tab hiding. The optional movie
export uses Chrome and FFmpeg. It renders each clip from its own angle.

```sh
node tools/face-bridge/render/view-demo.mjs Portable/Model/Portrait.vrm Live.html --motion
node tools/face-bridge/render/test-reaction.mjs
node tools/face-bridge/render/reaction-frames.mjs Live.html frames
ffmpeg -n -framerate 30 -i frames/%04d.png -c:v libx264 -crf 15 -pix_fmt yuv420p -movflags +faststart Headset24.mp4
```

For the [Unity comparison](engine-handoff.md#headset-reactions), keep
the camera at 10° yaw and 3° pitch in the browser. Compare equivalent
poses and timing. Lighting and framing vary by renderer.

## Headset smile motion

Stage 23 accepts the two verified [stage 22](#headset-smile) portraits.
Copy them to the matching `Before.vrm` paths in a fresh bundle with the
stage 23 camera files. Install the usual Blender and render dependencies.
Run from the bundle root. The label file for the blink sequence needs
its own name because the renderer creates labels once per run.

```sh
python tools/face-bridge/headset_lift.py Portable/Before.vrm Portable/Model --blender blender
python tools/face-bridge/headset_lift.py Unity/Before.vrm Unity/Model --blender blender
node tools/face-bridge/render/view-demo.mjs Portable/Model/Portrait.vrm Live.html Portable/Before.vrm
node tools/face-bridge/render/render.mjs blink.json Portable/Model/Portrait.vrm
python -c "from pathlib import Path; Path('Portable/Model/Portrait.vrm.labels.json').rename('blink.labels.json')"
node tools/face-bridge/render/render.mjs camera.json Portable/Before.vrm Portable/Model/Portrait.vrm
```

Add the [Unity captures](engine-handoff.md#headset-smile-motion) and run
`python tools/face-bridge/review_lift.py .`. The report rebuilds the
expected geometry, checks unchanged mouth masks and tests eye closure
at full and half expression intensity. The last two capture fields
after the light direction set blink and speech weights. Inspect the
mid-blink lashes and cheek shading visually at several angles.

The neutral face, mouth deltas, textures and first 76 shape indices stay
in place. Signature, Smirk, TalkWarm, Laugh, Fcl_ALL_Fun and Fcl_ALL_Joy
use the local lift. The cheek follows measured movement at each mouth
corner. The lower lid stays steady in TalkWarm, on the narrower side of
Smirk and in the already closed Laugh. The new full poses SignatureClosed,
SmirkClosed and TalkWarmClosed occupy indices 76–78. Their mouth motion
matches the corresponding open expression. The comparison viewer can
mix them using the eye closure slider on stage 23. See
`render/lift-pose.mjs` for VRM expression override handling. Existing
expression clips still work. An application needs to drive the mix for
a timed blink during a smile.

## Headset smile

Stage 22 takes each verified [stage 21](#headset-midface) portrait as
`Before.vrm` in a fresh workspace with the same original drawing and
camera files. Install the renderer dependencies before building. Use
the [face sculpt](#headset-face-sculpt) build commands with
`tools/face-bridge/render/headset-smile-22.json` as the profile.
The full VRM and editable Blender face share the revised skin.
The portable viewer takes the stage 21 parent as its third argument.
It can toggle both the mesh and the skin while keeping the dynamic nose
setting fixed. The strength slider controls the selected expression.

The drawing is tilted. Compare the stroke after matching the eye line.
The center rises slightly and the stroke fades left of center on screen.
The mouth wall and lips receive the same local deformation in the rest
pose. Position deltas stay unchanged for all 76 targets. Normals follow
the deformation. The skin pass touches only the painted lip region and
preserves alpha. Keep the shading of the mouth interior separate.

Use the stage 20 camera and the four [reference views](#headset-cheek-and-chin-20c)
with the stage 21 and 22 pair. Add the [Unity captures](engine-handoff.md#headset-smile)
and run `python tools/face-bridge/review_headset.py .`. The report checks
triangle orientation at 25, 50, 75 and 100 percent for five expressions
and five vowel shapes, including the TalkWarm mix. It does not cover
arbitrary combinations. Inspect the fully raised corner in Smirk.

The mouth report measures vertical stroke centers in three 3 px strips
starting at x = 496, 503 and 509 in the original drawing. It uses the
positive part of 211 minus the green channel as a weight. The horizontal
center uses the entire mouth crop. These measurements include the effects
of line color, pose and sampling. They are not anatomical landmarks.

## Headset midface

Stage 21 uses the [20c](#headset-cheek-and-chin-20c) portraits. In a
fresh workspace copy each portrait to its corresponding `Before.vrm`
and retain the original artwork and camera settings. With the stage 20
renderer dependencies installed, run the following from the bundle root.

```sh
python tools/face-bridge/midface.py Portable/Before.vrm Portable/Model
python tools/face-bridge/midface.py Unity/Before.vrm Unity/Model
node tools/face-bridge/render/view-demo.mjs Portable/Model/Portrait.vrm Live.html Portable/Before.vrm
node tools/face-bridge/render/render.mjs camera.json Portable/Before.vrm Portable/Model/Portrait.vrm
node tools/face-bridge/render/render.mjs light.json Portable/Before.vrm Portable/Model/Portrait.vrm
```

The builder accepts only the two known 20c inputs. It appends a skin
texture and rebinds the base and shade slots. The result keeps the
existing geometry, normals, morphs and alpha. The report in
`Model/midface.json` records both file hashes, the bake shader hash
and changed pixel counts. The nose and cheek masks use the original
1024 px UV layout. Keep the existing Blender source for geometry.

The live comparison switches between the embedded parent and revised skin.
The optional dynamic mark shares its color function with the
[Unity pass](engine-handoff.md#headset-midface). The two renderers use
different lighting and texture sampling. Other viewers see the static
mark. Entry 13 of a capture view can specify a nonzero three-component
key direction. The light sweep in the review bundle covers three views
and four directions.

Repeat the four [reference captures](#headset-cheek-and-chin-20c) with
the new pair and add the Unity captures before running
`python tools/face-bridge/review_headset.py .`. The report verifies skin
changes, unchanged material masks, profile fade and lighting pairs.
Judge the position of the mark visually against the drawing.

## Headset face sculpt

Stage 20 reshapes the existing Headset face in Blender. The inputs are the
two hash-checked stage 19 `View.vrm` builds, each copied to `Before.vrm`
under its own folder. Run from the bundle root in a fresh workspace with
the face-bridge Python dependencies and Blender (tested with 5.3 beta).
Use empty output paths. Keep the selected model and source project intact.

```sh
python tools/face-bridge/headset_fit.py Portable/Before.vrm tools/face-bridge/render/headset-surface.json Portable/Model --blender blender
python tools/face-bridge/headset_fit.py Unity/Before.vrm tools/face-bridge/render/headset-surface.json Unity/Model --blender blender
```

Each output contains a full `Portrait.vrm`, a textured face-only
`Portrait.blend` and `sculpt.json` with input and output digests.
The reference shows one angle. The profile and underside are estimates.
The profile JSON controls the cheek taper, orbital inset, upper lid,
chin lift and nose recession in millimeters, plus a fractional mouth
contraction. These values scale local falloffs within a fixed Headset
sculpt. Setting the controls to zero still leaves the supporting curves.

The same spatial deformation maps the neutral face and 76 absolute poses.
The builder transports authored normals with the inverse transpose of the
local Jacobian, reopens the Blender file for positions, rebuilds relative
deltas and verifies the saved VRM. UVs, skin weights, triangle indices,
expression bindings and the original binary prefix stay intact. The
orientation check covers each individual full-weight key against its source
pose, excluding triangles with doubled area at or below 0.001 mm².
It cannot establish likeness, rule out intersections or certify every mix.
The seven camera keys still use the [view driver](#headset-view-fit).
The new neutral sculpt is visible without a driver.

With the render dependencies installed, use the stage 20 bundle camera
for both models. Add the [Unity captures](engine-handoff.md#headset-face-sculpt)
before running the report. Use new destinations for captures, HTML and JSON.

```sh
node tools/face-bridge/render/view-demo.mjs Portable/Model/Portrait.vrm Live.html Portable/Before.vrm
node tools/face-bridge/render/render.mjs camera.json Portable/Before.vrm
node tools/face-bridge/render/render.mjs camera.json Portable/Model/Portrait.vrm
python tools/face-bridge/review_headset.py .
```

The optional parent argument enables a second toggle in the offline demo.
It switches geometry and morph streams while preserving the camera, gaze,
expression and correction setting. The HTML embeds the model. Treat it as
a copy of the asset. Inspect the paired captures alongside the report,
especially the jaw, blink closure, mouth opening and hair occlusion.

### Lower jaw revision (20b)

The stage 20 face narrowed too quickly below the cheeks. Measure the
neutral skin mesh on both sides of the centerline. At 20 mm above the
tip, the frontal widths are 76.95 mm for Ivory 17 Open, 65.56 mm for
Headset 19 and 64.29 mm for Headset 20. Use Ivory only as a guide to
the taper. The revised Headset measures 77.06 mm at that height.
These figures describe the mesh in bind space, independent of lighting.

In a separate workspace, copy each stage 20 `Portrait.vrm` to the matching
`Before.vrm`. Repeat the commands above with `headset-jaw-20b.json` in place of
`headset-surface.json`. The two profiles require different parent hashes.
The jaw pass applies a fixed offset across all shape keys. It checks the
Blender round trip and preserves the original relative position streams.
The report records widths at 5 mm intervals above the tip. Inspect the
transition in front, oblique, low and speaking views. Width measurements
alone cannot verify the curve.

### Headset cheek and chin (20c)

Start with each verified 20b portrait as the corresponding `Before.vrm`
in a new workspace. Repeat the [sculpt build](#headset-face-sculpt) with
`headset-contour-20c.json`. The symmetric cheek pass tapers toward the ear
to prevent a second outline in oblique views. A separate falloff lowers
the tip and supports the width 20 mm above it. The front of the cheek
retains the painted normal field while the rim follows the new surface.
The builder preserves the 76 position deltas. Inspect both cheeks with
the actual Unity lighting as well as the portable renderer.

Use the same stage 20 camera for the standard captures. For this revision
the report also expects a `Reference` folder. Copy the portable parent
and revised model there as `Before.vrm` and `Engineer.vrm` and copy
`tools/face-bridge/render/headset-reference-20c.json` to
`Reference/camera.json`. Render into a fresh directory before running
the report. The additional model copies are only needed for rendering.

```sh
node tools/face-bridge/render/render.mjs Reference/camera.json Reference/Before.vrm Reference/Engineer.vrm
python tools/face-bridge/review_headset.py .
```

The reference cameras were fitted once to 20b using the eye corners, nose
mark and lips. The cheek and chin are held out. Compare both versions in
the same four cameras. The measurements use the original drawing's pixel
scale. Positive cheek values indicate excess width on screen left. Positive
chin values mean the tip sits above the drawing. The right jaw metric is
the mean absolute vertical difference. The four yaw estimates explore
pose uncertainty in a single drawing. Small offsets can reflect ink
thickness or occlusion. Check visual continuity before accepting a change.

## Headset view fit

Use either [Headset contour build](#headset-contours) as `Before.vrm` in
its own directory. The source hash selects the supported stage 18 layout.
Use the face tools environment and Blender (tested with 5.3 beta).

```sh
python tools/face-bridge/view_fit.py Portable/Before.vrm Portable/Model --blender blender
python tools/face-bridge/view_fit.py Unity/Before.vrm Unity/Model --blender blender
```

The builder creates a face-only editing file, reopens it in Blender and
extracts seven position deltas in source vertex order. Each eye patch
includes the aperture, globe and liner. The two turn shapes add far cheek
volume, move the mouth corner and soften the chin. The remaining keys
control profile depth and high and low views. These are artistic estimates
from one illustration. No hair geometry is moved. A side lock still
obscures the eye in profile. The script bounds each key and paired turn
at 2 mm and checks neutral triangles for flips. After reopening the VRM,
it verifies the new buffers and compares the original document and binary
prefix. The existing 69 targets, normals and expression indices stay intact.

The VRM stores dormant keys. Use the [Unity driver](engine-handoff.md#headset-view-fit)
or import `bindViewFit` from `tools/face-bridge/render/view-fit.mjs` in a
three-vrm application. Bind once with the VRM instance. Call the returned
object's `update(camera)` after expressions, gaze and world matrices update.
Call `release()` to restore the seven initial weights. Use one active camera.

To inspect the effect without a server, build an offline WebGL demo with
`node tools/face-bridge/render/view-demo.mjs Portable/Model/View.vrm Live.html`.
Open the generated file in a WebGL 2 browser. It embeds a full VRM copy,
the viewer code and dependency notices. Distribute it only with permission
to share the embedded model. Drag to rotate, zoom with the wheel or pinch
and toggle correction while holding the camera still.

For the review bundle, run these commands from the repository with paths
adjusted to the extracted files. Only the candidate camera enables view fit.
Render into fresh directories or move existing captures aside first.

```sh
node tools/face-bridge/render/test-view-fit.mjs
node tools/face-bridge/render/render.mjs baseline.json Portable/Before.vrm
node tools/face-bridge/render/render.mjs camera.json Portable/Model/View.vrm
python tools/face-bridge/review_view_fit.py .
```

The report also needs the Unity captures. It measures the smaller visible
iris-plus-sclera region's horizontal span on the material ID images. This
checks visibility, not artistic acceptance. Review blink, gaze, speech and
both oblique angles before choosing a version.

## Headset contours

Use the two Headset line builds from stage 08. Keep the portable copy with
baked shading separate from the Unity copy intended for projected shadows.
Use the same offline rendering dependencies as the line pass.

```sh
python tools/face-bridge/contour_fit.py Headset/Lines.vrm tools/face-bridge/render/headset-contour.json out/Portable
python tools/face-bridge/contour_fit.py Headset/Unity/Lines.vrm tools/face-bridge/render/headset-contour.json out/Unity
```

The profile pins both source hashes. The face pass reduces the green channel
of the MToon width map around the jaw, nose and lips. Five hair maps follow
the UV ranges of the fringe, details, side locks and ponytail. The ear shells,
collar and headphone housings receive stronger outlines. Thin brackets and
the coiled cable use less extrusion. The builder checks the original binary
prefix and compares the document after reversing allowed material edits.
It leaves eye textures, mesh data and expression bindings alone.

For paired review, copy each source to its output directory as `Before.vrm`.
Use the review bundle's `camera.json` with `render/render.mjs` on both
portable files. Repeat in `out/Guard` with `guard.json` and the same two
VRMs to omit hair groups 01–04. Keep both sets of material ID captures.
After the [Unity check](engine-handoff.md#headset-contour-lighting), run
`python tools/face-bridge/review_contour.py out`. The report separates
hair overlap from changes to the exposed eye regions. Inspect thin metal
parts at several distances and the jaw under side and rear lighting.

## Ivory skin and silk

Use a reviewed [fringe build](#ivory-lash-and-fringe-fit) with the same
offline dependencies and a fresh output directory for each variant.

```sh
python tools/face-bridge/silk_fit.py fringe/Fringe.vrm tools/face-bridge/render/ivory-silk.json silk
python -c "import shutil; shutil.copyfile('fringe/Fringe.vrm', 'silk/Before.vrm')"
node tools/face-bridge/render/render.mjs tools/face-bridge/render/ivory-lid-camera.json silk/Before.vrm silk/Silk.vrm
```

The profile pins the Open, Ivory and Stage source hashes. Its unit-range
`rose`, `lip` and `sheen` controls tune the skin tint, mouth and light hair.
The WebGL pass locates cheek, ear and nose regions on the face surface and
anchors the lip to UV0. It breaks up the crown band and adds finer highlights
to the lengths and braid. The graphite streak and eye materials stay intact.
The builder checks the new texture references and original binary data after
reopening. Keep the original files and the generated `silk.json` together.

After collecting the [Unity captures](engine-handoff.md#ivory-skin-and-strand-lighting),
run `python tools/face-bridge/review_silk.py silk`. The report checks paired
eye masks across 20 views, five closures and separate pixel responses for
the skin and hair. The rear view may show no skin. Review the color frames
for lip drift, visible strand seams and excess blush before selecting a model.

## Ivory lash and fringe fit

Use one of the three hash-pinned [Ivory portraits](#ivory-lid-fit) and the same
offline dependencies. Keep the prior build for the paired review.

```sh
python tools/face-bridge/fringe_fit.py portrait/Portrait.vrm tools/face-bridge/render/ivory-fringe.json fringe
python -c "import shutil; shutil.copyfile('portrait/Portrait.vrm', 'fringe/Before.vrm')"
node tools/face-bridge/render/render.mjs tools/face-bridge/render/ivory-lid-camera.json fringe/Before.vrm fringe/Fringe.vrm
python tools/face-bridge/review_lids.py fringe --fringe
```

The builder appends 212 vertices and 200 triangles to the existing face and
eyeliner data, using the same material and rigid head weights. It evaluates
the tapered inner corner, outer wing and fold on the neutral lash and all 71
morph targets. The surface pass removes the old painted corner and crease,
preserves the lower lash region and mixes the embedded clean forehead with
19 percent of the baked shade. Both eye anchors and the atlas layout depend
on these exact builds. Retarget them before adapting the tool to a new face.

The saved copy is reopened and checked against the in-memory document and
original buffer. Inspect the material-ID report and the color frames. The
additional checks require identical iris masks on all 20 views, unchanged
neutral sclera area and at most one percent sclera mask difference elsewhere.
Inspect the inner join during blink and the far eye at an oblique angle.
The added strips can hide a small amount of white when seen from the side.
See [Unity portrait lighting](engine-handoff.md#ivory-portrait-lighting)
for the moving fringe shadow. The VRM alone retains the faint painted shade.

## Ivory lid fit

Start with one of the three output files from [Ivory eye finish](#ivory-eye-finish)
and the same dependencies. The profile pins each source by SHA-256. Keep the
originals and use a new destination per variant.

```sh
python tools/face-bridge/lid_fit.py eyes/Eyes.vrm tools/face-bridge/render/ivory-lids.json portrait
python -c "import shutil; shutil.copyfile('eyes/Eyes.vrm', 'portrait/Before.vrm')"
node tools/face-bridge/render/render.mjs tools/face-bridge/render/ivory-lid-camera.json portrait/Before.vrm portrait/Portrait.vrm
python tools/face-bridge/review_lids.py portrait
```

The builder appends new face position and normal accessors, adjusted closure
positions, two lid morphs and two UV0 maps. It uses Ivory's shared face layout,
existing blink and surprise deltas, and local measurements in millimetres. It
preserves the iris map, eye bones, expression names, skin weights and source buffer.
The texture pass warms the canthus, deepens the lash root and adds narrow lower
lid highlights. The reopened model is compared with a replay of the geometry
changes and checked for texture coverage and unrelated document changes.

The camera array optionally accepts vertical gaze in degrees at index 11, after
the anchors object. Positive values look up. The review adapter also drives the
custom `lidUp` and `lidDown` expressions, attenuated during closure. A generic
VRM player must drive these separately. For automatic following and iris shadows,
see [Unity portrait lighting](engine-handoff.md#ivory-portrait-lighting).

The report compares neutral iris and white pixel counts, checks the direction of
lash movement, requires one open eye during a wink and rejects even one visible
iris or sclera pixel on the five closure views. Those checks cover the supplied
cameras. Inspect corner continuity, side views and expression blends visually.

## Ivory eye finish

Use the three approved input hashes from the [hair pass](#reference-guided-hair-flow).
The offline tool uses Python with NumPy, SciPy and Pillow, Node.js, Chrome and the
render package dependencies. Keep the runtime source tree alongside the tools.
The WebGL bake and Unity lighting shader share `Runtime/Resources/VertexIris.cginc`.
Use a fresh folder for each version.

```sh
npm ci --prefix tools/face-bridge/render --ignore-scripts
python tools/face-bridge/eye_finish.py Ivory/Hair.vrm tools/face-bridge/render/ivory-eyes.json eyes
python -c "import shutil; shutil.copyfile('Ivory/Hair.vrm', 'eyes/Before.vrm')"
node tools/face-bridge/render/render.mjs tools/face-bridge/render/ivory-eye-camera.json eyes/Before.vrm eyes/Eyes.vrm
python tools/face-bridge/review_eyes.py eyes
```

The profile names three UV0 materials in iris, sclera and liner order. The iris uses
the specific paired oval layout of this avatar. Its violet shadow, pupil and catchlights
are procedural. The two other layers use the existing color transitions and coverage.
The input artwork hash documents the design source. No artwork is read at bake time.
The writer checks source binary preservation, alpha and unrelated VRM data on reload.
The review compares every pixel of the three material masks across fourteen views.
Other material differences are reported separately. The two gaze views use the same
scale. Iris mask centroid travel measures the visible response to bone rotation.

The portable model carries a fixed highlight that follows the eye. Use the optional
[Unity component](engine-handoff.md#ivory-iris-lighting) for a moving reflection.
The eye pass preserves any existing gaps around the closed lids. At 1100 × 680 the
reviewed blink and smile masks retain 2 and 69 sclera pixels respectively.

## Reference-guided hair flow

Start with the three reviewed Ivory outputs of the [shared illustration pass](#shared-illustration-profile).
Use the same Python, Node, Chrome and Blender prerequisites. Run the commands below once
per edition in a fresh directory. The output stays separate from the selected model.

```sh
python tools/face-bridge/hair_flow.py Ivory/Styled.vrm Ivory.png tools/face-bridge/render/ivory-flow.json flow --blender blender
python -c "import shutil; shutil.copyfile('Ivory/Styled.vrm', 'flow/Before.vrm')"
node tools/face-bridge/render/render.mjs tools/face-bridge/render/ivory-flow-camera.json flow/Before.vrm flow/Hair.vrm
python tools/face-bridge/review_hair.py flow
```

The adapter pins reference and input hashes. Its seed and eye alignment are marked by
hand. The tracker follows contiguous dark runs near the previous center, smoothing the
centers and widths. The shoulder band supplies a coarse lateral target from the 1st and
99th percentiles of pale foreground columns, assuming one millimetre per reference
pixel. This scale is an artistic calibration for this pose. Other clumps use authored
offsets and taper profiles. A different hairstyle needs its own topology, landmarks,
segmentation and camera calibration.

Each source lock is a connected tube with two end caps ordered last. Graph distance
from its root cap identifies rings. Blender samples Bézier guides and rotates the
original cross-sections onto the new tangents. The new layers inherit UVs and skin
weights from their matching tubes. The VRM writer appends geometry, recalculates
normals and rebinds just the listed primitives. Textures, palettes and the baked
forehead shadow stay as in the input. Face geometry, expression data, equipment and
unrelated spring chains are checked on reload.

`Hair.blend` contains the generated locks and a hidden guide collection for inspection.
The meshes are baked snapshots. Editing a curve in the file does not update the VRM.
Change the profile or shape rules and rerun the build to reproduce a variation.
`guides.json` records the source indices, paths and cross-sections.

The review command checks six material masks for newly covered iris pixels and
requires a clean full blink. It measures the central graphite strip in the fixed
trace view and main cascade span in the front view. The latter excludes stray tips.
Use fresh, matching renders because masks are camera dependent. The metrics describe
the fitted projections only. Inspect side, crown and rear views separately.

The optional `exerciseHair` render setting runs a deterministic 210-step head turn
and recovery at 60 Hz using three-vrm after static capture. The three existing rear
chains use graded stiffness, damping and collision radii. The braid follows the head
and chest. The fringe stays head-bound. The motion report measures joint tails against
assigned spheres with a 0.25 mm tolerance. This does not check triangle contacts,
self-intersection or other runtimes.

## Shared illustration profile

This offline experiment reads two annotated originals and tests their common rendering
traits on a third character. The original images and VRMs stay outside the repository.
Use Python 3.10+ with NumPy, SciPy and Pillow, Blender with Python and NumPy, Node.js,
Chrome and the dependencies in `tools/face-bridge/render`. Run from the repository root
with fresh output paths. Set `--blender` to the executable if needed.

```sh
npm ci --prefix tools/face-bridge/render --ignore-scripts
python tools/face-bridge/shared_style.py tools/face-bridge/render/shared-ink.json style.json Rose.png Headset.png
python tools/face-bridge/apply_shared.py Ivory/Before.vrm style.json tools/face-bridge/render/ivory-ink.json candidate
python -c "import shutil; shutil.copyfile('Ivory/Before.vrm', 'candidate/Before.vrm')"
node tools/face-bridge/render/render.mjs tools/face-bridge/render/ivory-camera.json candidate/Before.vrm candidate/Styled.vrm
python tools/face-bridge/review_shared.py candidate Ivory.png
```

Use the matching Open or Stage input to check those editions. No model pointer is changed.

* The source manifest pins file hashes and manually marked regions in top-left image
  coordinates. Rectangles use exclusive right and bottom edges. Mark the upper lid from
  left to right, both eye centers in image order, a lower lid point and the iris center
  with visible width and height. Use similar resolution to the examples. Sampling uses
  a seven-pixel search on either side of the upper lid. Inner-corner drop is measured
  perpendicular to the eye-center axis. The lid turn compares the end segments.
* The profile stores individual measurements and medians. Agreement is
  `1 / (1 + (range / max(abs(median), 0.01))²)`. Each active feature is divided by
  its calibrated ceiling, clamped to the unit interval and scaled by agreement.
  Shape measurements and nose and mouth contrast are diagnostic. Neither source
  determines the hidden lower face. The target artwork is excluded from the profile.
* The adapter pins three VRM hashes, named MToon surfaces, atlas sizes and shadow
  casters. The shader assumes Ivory's exact UV layout and neutral pose. Blender traces
  the fringe shadow, which stays fixed in the exported texture. Iris highlights move
  with the iris. Keep palette rows independent. Adding another target requires an
  audited adapter, shader coordinates, eye exclusions and review camera.
* Reload checks cover the original binary prefix, material bindings, alpha,
  protected face texels and unrelated model data including geometry and expressions.
  The renderer records five material masks alongside eleven stable views.
  `comparison.json` reports visible iris, sclera and liner counts, iris mask changes
  and brightness distributions. Frontal open, half and shut iris masks must match.
  Full closure also requires zero visible iris and sclera pixels.
* Near-white means luma of at least 250 on an 8-bit scale. The reference samples are
  small interior rectangles. Render statistics use entire visible fringe and vest
  materials. Different coverage, lighting and framing limit direct comparison.
  Inspect the images for identity, seams and shadow placement before accepting a copy.

## Portrait line pass

Run this optional offline WebGL bake on a fresh [jaw-fit](#jaw-fitting) VRM 1.0
copy. Use Python with NumPy, SciPy and Pillow, a local Chrome installation and
the Node dependencies in the renderer directory. The Rose profile covers Stage
and Basic. Each profile checks the merged face positions, UVs and original
MToon outline texture. Start from the corresponding static or Unity lighting
base each time. The original artwork is used for visual review only.

```sh
npm ci --prefix tools/face-bridge/render --ignore-scripts
python tools/face-bridge/lines.py Rose/Jaw.vrm tools/face-bridge/render/rose-lines.json rose-ink
python tools/face-bridge/lines.py Headset/Jaw.vrm tools/face-bridge/render/headset-lines.json headset-ink
python tools/face-bridge/lines.py Headset/Unity/Jaw.vrm tools/face-bridge/render/headset-lines.json headset-unity-ink
```

Use a new output folder. It receives `Lines.vrm` and `lines.json` with input,
profile and output hashes, material slots, old and new texture indices and
changed pixel counts. Only the supplied atlas layout is supported. The renderer
loads the appropriate illustration profile for strand groups and highlight bands.

- `jaw`, `ear` and `tip` multiply the original outline width map with a tapered
  transition. Actual line weight depends on the host's MToon implementation.
- `nose` and `lip` blend compact marks on the existing face atlas. `cheeks`
  controls softening of the original blush. The Headset profile also adds a
  higher cheek tint. `neckShade` blends a fixed cel shadow in bind space.
  This shadow stays attached to the neck through rotations and lighting changes.
- `hair` controls the strength of tapered strand accents. Selected hair groups
  also receive local contrast smoothing, an outline multiplier (`hairWidth`)
  and a linear RGB ink color (`hairInk`). Tiny lines may alias at a distance.

The tool reopens the result, checks the protected face and width-map bands
and alpha, verifies the original binary prefix, and reverses the permitted
material changes in memory to compare the document. Meshes, expressions,
gaze bindings, eye materials and existing textures are preserved. Hair overlapping
the eyes can still change the composite. Compare both eyes open, half closed
and closed, the mouth open and smiling, and the silhouette from several angles.
Recheck the Unity variant in the target renderer before selection.

## Jaw fitting

Use the offline jaw pass on a separate copy after cel shading. It accepts either
the static or Unity lighting base with the reviewed geometry. The stock profiles
require the original PNG and matching merged VRM 1.0 face. Rose Stage and Rose
Basic share a face. The app project and selected model remain untouched.

```sh
python -m pip install numpy scipy pillow
python tools/face-bridge/jaw.py Cel.vrm Rose.png tools/face-bridge/render/rose-jaw.json rose-fit
python tools/face-bridge/jaw.py Cel.vrm Headset.png tools/face-bridge/render/headset-jaw.json headset-fit
```

Each new output directory contains `Jaw.vrm` and `jaw.json`. The tool checks
the art and original POSITION bytes by SHA-256. To adapt a profile, review
the axes, dimensions, topology, skin and material assignments first. Mark
the chin tip and visible left and right jaw edges in top-left PNG coordinates.
Skip overlapping collars and hair. Each sample searches one pixel above and
below its seed for the largest luminance drop. The average inclination of the
two fitted lines approximates a symmetric target. Perspective and yaw can bias
the estimate. The rounding radius, lift, taper and strength are artistic controls.

The solver samples a frontal lower envelope in millimetres and smooths lateral
and vertical offsets over the skin. It pins open edges including the neck join
and rotates the affected normals. The reported mean error compares one side
of the bind-pose silhouette with a rounded target from 4 to 32 mm off center.
Treat this as a fit diagnostic. The source has no physical scale.

Validation checks the neutral pose and each individual position morph for local
triangle collapse or reversal. Reopening and reversing the position and normal
edits in memory must restore the entire original document and binary buffer.
Morph deltas are preserved. Combinations, collisions and lighting still need
visual review. Inspect both obliques, both profiles, a low angle, blink, smile
and an open mouth with the same camera settings before selection. The
illustration comparison's surface-only integrity gate intentionally flags
geometry edits. Use the jaw report to audit this step.

## Illustration comparison

Use this offline check on two surface passes of the same VRM 1.0 avatar. The supplied
profiles target the Vertex Rose Stage (`Rose.json`), Rose Basic and Headset fixtures.
The original transparent art, VRMs and fitted cameras are private inputs. No app
restart or server is required. Use Python 3.11+ and the renderer's Node and Chrome
setup. With existing captures only the Python packages are needed.

```sh
python -m pip install numpy scipy pillow "scikit-image>=0.24,<0.27"
npm ci --prefix tools/face-bridge/render --ignore-scripts
python tools/face-bridge/likeness_capture.py Before.vrm review.json Rose4
python tools/face-bridge/likeness_capture.py Cel.vrm review.json Rose5
python tools/face-bridge/likeness.py tools/face-bridge/likeness/Rose.json Rose.png Rose4 Rose5 book/Rose5
python tools/face-bridge/likeness_book.py book/index.json
```

Use new output paths. Before publishing, create a UTF-8 manifest in `book/index.json`.

```json
[{"path":"Rose5","title":"Rose Stage","before":"4","after":"5","note":"Baton and cuffs required."}]
```

Open `book/Review.html` locally with the case folders beside it. The Korean page
includes raw and cropped views, toggleable mask overlays and links to `metrics.json`.
Optional `unity-before.png` and `unity-after.png` files in each case are separate
visual checks. Keep these paired under identical settings. The numerical comparison
uses only the matched WebGL view. Keep the browser build and GPU environment fixed
for both captures. Recorded renderer hashes cover the scene, runner and lockfile.

### Inputs and interpretation

- Use the cel review camera with a fitted humanoid pose in `views.match` and a
  `views.hair` close-up. Capture copies the VRM, writes the reduced camera, freezes
  the pose and waits for three identical frames. A final unfiltered pass assigns
  IDs 1–254 to named materials including their outlines. Alpha cutouts and depth
  remain active. Blended translucent layers can occlude pixels in this pass.
  Shared material names cannot identify separate objects.
- Profiles bind exact art bytes by SHA-256. Manually trace visible areas in original
  pixel coordinates with the origin at top left. Supply flat x,y pairs per polygon.
  `scope` is a half-open rectangle. Global `ignore` and local `exclude` polygons
  apply to all three masks. `include` applies only to the reference with alpha at
  least 128. Model pixels come from visible material IDs. Mark required equipment
  explicitly. Basic omits the baton by design. Headset excludes the wrench and
  replaced emblem. These first-pass annotations are approximate. Inspect their
  overlays, particularly hair over the earcup and the open cuffs, before drawing
  conclusions. Unseen surfaces remain unmeasured.
- Compare visible recall, intersection over union, extra area, lost pixels and
  symmetric mean boundary distance in pixels. Required items with no visible
  pixels in scope are flagged missing. Disjoint items are flagged displaced.
  Losing at least 12 pixels and 3% of baseline coverage raises a separate warning.
  Median and P90 CIEDE2000 use sRGB converted to Lab on the same three-way
  intersection. Fewer than 128 pixels or 5% of the reference suppresses color.
  Shadow share uses the reference lower quartile of lightness. Light spread
  is P90 minus P10. Gradient P90 samples the eroded interior.
- Projected mark errors include camera fit residuals. Jaw and fringe probes use
  the lowest visible pixel per shared column in fixed windows. Highlight widths
  count pixels above local median L* + 7. Occlusion and alignment affect all of
  these proxies. A smaller color error alone cannot establish better likeness.
- Capture hash or camera mismatches reject comparison. The CLI writes the report
  and exits 2 on preservation issues including rig, geometry, expression,
  original buffer prefix, resource table, eye material, protected face-atlas
  strip or projected mark drift over 0.5 px. This conservative check assumes
  the reviewed VRoid atlas and append-only surface pass. Inspect region warnings
  separately even on exit 0. No model selection or file promotion is automatic.

### Diagnostics and blind review

Repeat `--omit-for-test MATERIAL` on the candidate capture to hide exact named
materials in memory. Omit the Stage nightstick and dots together or the Headset
acoustic cups. Keep diagnostic cases separate. Compare the same capture to itself
as a zero-change control. Run `python -m unittest discover -s tools/face-bridge`
with the dependencies above for synthetic coverage, color and integrity tests.

For the Vertex fixture set, copy `tools/face-bridge/likeness/pilot.html` to
`book/Pilot.html`. It expects Rose5, Basic5 and Headset5 with both Unity PNGs,
RoseNoBaton and HeadsetNoCup with the corresponding fifth-pass omission as
candidate, and Rose4 as the self-comparison. The 12 pairs randomize order and
sides, including three lighting pairs. Open it before reading the labeled report.
Download the response JSON after completion. Each row maps A and B to relative
render names alongside preference, acceptance and reason. Reloading clears
in-memory responses. No data leaves the browser. Multiple views share models.
See the [calibration plan](likeness-evaluation-plan.md) before interpreting votes.

## Cel shading and projected bangs

Start with the matching fourth-pass Rose (Stage or Basic) or Headset copy. Use the
same dependencies as the illustration pass, including Blender for the shadow rays.
Supply a new output folder and an optional matched camera with a `hair` view.

```sh
python tools/face-bridge/cel.py Illustrated.vrm tools/face-bridge/render/rose-cel.json rose-cel --camera review.json
python tools/face-bridge/cel.py Illustrated.vrm tools/face-bridge/render/headset-cel.json headset-cel --blender /path/to/blender
```

Each profile blends MToon shading thresholds and shadow colors by `cel`, applies
`blush` to cheeks, nose and exposed skin near selected joints, and projects
the bangs along `light` (rest coordinates, positive Z towards the face camera).
The three strengths `cel`, `blush` and `shadow` range from zero to one. Shade triplets
are linear MToon factors. The supplied settings are individually tuned starting
points. The pass expects a 1024-square native face, a 2048-square body, the named
fringe groups and Vertex rest dimensions. UVs reused by gloves and tights make
skin detection approximate. The shader restricts the body tint to warm bright
texels. It skips the eye strips on this face layout.

Blender traces nine directions per face sample through four hair groups.
WebGL applies the result to the face atlas. Both VRM files have the same cel
materials and skin tint. `Cel.vrm` includes a fixed shadow and works in MToon
viewers. `UnityBase.vrm` omits that layer for [Unity lighting](engine-handoff.md#vertex-cel-lighting).
Use only one shadow source. No part of this pass updates VRoid or changes the mesh,
UVs, rig, expressions or separate eye materials. The tool reopens both files and
checks the original binary prefix, other material bindings, alpha, dark and cool
body texels and protected eye rectangles. Check `checks.json` and compare the
renders, especially hair tips, nose, elbow, glove and leg coverage. Texture pixel
counts include hidden surfaces. They do not measure perceived change.

## Illustrated hair and contact shadows

Run on a clean VRM 1.0 copy. This is an offline Face Bridge tool. It uses the same
Python and Chrome/WebGL 2 dependencies as the surface pass. Ambient occlusion also
requires a Blender executable with bundled NumPy and mathutils (tested on 5.3 beta).
Pass a path with `--blender` if Blender is outside PATH.

```sh
python tools/face-bridge/illustration.py Styled.vrm tools/face-bridge/render/rose-illustration.json rose-output --camera review.json
python tools/face-bridge/illustration.py Finish.vrm tools/face-bridge/render/headset-illustration.json headset-output --blender /path/to/blender
```

The Rose profile targets the matching Stage and Basic surface copies. The Headset
profile targets the earlier hair and fabric finish. Use a new output directory each
time. Profiles are specific to material names, rest coordinates and atlas layouts.
Copy one and tune the following values for a compatible character.

| Field | Meaning |
|---|---|
| `highlight`, `contact`, `ink` | Independent strengths from 0 to 1. Setting contact to zero skips Blender and all UV changes. |
| `hair`, `atlas`, `band` | Five-strip hair materials, expected pixel dimensions and normalized V hint for the highlight. A local luminance search refines the center. |
| `glint`, `width`, `breaks`, `sweep` | sRGB 0–255 target, normalized half-width, broken edge amount and signed strip slope. |
| `ponytail`, `tailAtlas` | Optional single-strip locks for soft highlights and shaded ends. Use an empty list to omit them. |
| `palette`, `cloth`, `casters` | Opaque palette parts cast and receive, garment UVs receive, additional opaque pieces cast only. |
| `radiusMm`, `rays` | Short-range ray distance (5–90 mm) and hemisphere samples per point (8–128). |
| `outlines` | Named groups with a target sRGB triplet. Only existing MToon outlines change color. |

Blender runs in background factory mode on numeric arrays. It traces deterministic
cosine-weighted rays against the selected rest triangles. A second, upward-biased
sample set gives extra weight to overhead equipment at waist height (0.73–1.28 m
on these models). The WebGL pass shades existing garment UVs using temporary
subdivisions. The palette method requires 256-pixel-wide opaque maps with constant
16-pixel rows of color, linear filtering and one row center per triangle. It encodes
occlusion within that row by shifting V up to five texels and leaves U unchanged.
The pass requires indexed, unmorphed, identity-space parts with a shared UV0 base
and shade map. Reused garment UV islands, unusual bind transforms, extra UV maps
and arbitrary packed palettes require separate authoring. Exclude intersecting
sleeves or very close overlapping shells if they leave hard shadows.

The shadows and glints remain painted when clothing moves. The renderer retains
existing view-dependent matcaps. A detached prop may still appear to float and a
baked shadow can remain when equipment moves. Neither supplied profile shades
the face, eyes or skin. No part of this pass changes the editor or selection.

Inspect `Illustrated.vrm` and `checks.json`. The optional camera takes the
`size`, `focus` and `views` schema from the camera tool and renders a copied baseline
and the result with the same settings. The file check preserves original binary
data, mesh positions, topology, rig, expressions, alpha and unrelated material
bindings. It checks changed palette coordinates against the original row centers.
Use `python -m unittest discover -s tools/face-bridge` for the offline checks.

## Surface style and review camera

These offline tools work on exported VRM 1.0 copies with the portrait dependencies above.
Start with an unmodified copy and unused output paths. Keep the source and target artwork separate.
For example, use Headset for contrast and line weight and Rose for local colors and composition.

```sh
python tools/face-bridge/transfer.py extract Headset.png Headset-samples.json Headset-style.json
python tools/face-bridge/transfer.py extract Rose.png Rose-samples.json Rose-style.json
python tools/face-bridge/transfer.py audit Stage.vrm inventory.json
python tools/face-bridge/reference_camera.py Stage.vrm Rose-marks.json before
python tools/face-bridge/transfer.py apply Stage.vrm Headset-style.json Rose-style.json Rose-marks.json result
```

A samples file maps classes to hand-selected pixel rectangles such as
`{"hair":[[536,47,586,130],[597,103,614,191]]}`. Use left, top, right and bottom with an
exclusive lower-right corner. Include both light and shadow. Each class needs at least 48
opaque pixels. The profile records five luminance-ranked RGB samples, relative contrast,
an estimate of dark stroke width and the source hash. The palette comes from the target.
Contrast uses 65% target and 35% donor. Stroke width scales existing MToon outlines.
A missing donor class falls back to the target. Check for noisy samples and mixed surfaces.

The audit uses English name tokens for hair, fabric, denim, armor, leather, metal and rubber.
Review it before applying. Both commands accept `--overrides file.json` with exact material
names, e.g. `{"Gear_01":"leather","Hair_02":"skip"}`. Protected names, including face,
skin and eye labels, take precedence. Unknown labels default to skip. The bake requires
indexed triangles with untransformed UV0 and shared base and MToon shade texture indices.
It skips missing palettes and low-contrast surfaces. Denim can inherit fabric and rubber can
inherit leather. The pass pools sampled ranges within each shared map and class, keeps
existing matcaps and adds class-specific reflections where supported. Use `--strength 0.5`
for a lighter pass (range above 0 through 1). This pass preserves existing seams and UVs.
Use a garment-specific finish for new drawn seams.

A marks file contains the target image size and at least six distributed points, in pixels
from top left. Supply the approximate pose for large departures from the rest pose.

```json
{
  "size": [1024, 1536],
  "marks": {
    "head": [526, 199], "hips": [548, 646],
    "rightUpperArm": [405, 295], "leftUpperArm": [628, 295],
    "rightFoot": [300, 1350], "leftFoot": [590, 1340],
    "crown": [520, 8]
  },
  "anchors": {"crown": ["head", [0, 0.22, 0]]},
  "pose": {"hips": [0, 0, 0, 1]},
  "lock": ["neck", "spine"],
  "margin": 0.01
}
```

Use anatomical left and right, normalized humanoid local XYZW rotations and optional
bone-local offsets in metres. The solver fits an orthographic view, framing and small
pose adjustments (up to 12 degrees per rotation-vector component on selected joints).
Set `"adjust": false` for camera only. Margin adds padding on each side after fitting.
The preview pose is never written into the avatar. Depth, hand contact and hidden details
remain ambiguous. Mean error measures the marked points only, including optional prop
anchors. Always compare the actual images.

Inspect `Styled.vrm`, the matched, front and rear three-quarter PNGs, `materials.json`,
`aligned.json` and `checks.json`. The tool reopens the file, checks original binary data,
geometry, rig, expressions, material edits and alpha, then verifies the rendered projections
within 0.5 px of the solver. Wait for a successful exit and the checks file before using the
output. The standalone camera writes a baseline copy and `alignment.json`. The renderer
initializes MToon cutouts even with animation paused. Earlier stills may show black areas
where the underlying surface should be visible.

Run `python -m unittest discover -s tools/face-bridge -p test_transfer.py` for local unit tests.

## Hair and fabric finish

With the same Python, Node, Chrome and render dependencies as portrait fitting, run

```sh
python tools/face-bridge/finish.py Before.vrm surface-output
```

Start from a fresh pre-finish VRM 1.0 copy. The output directory must be unused. This pass
runs offline and does not require the sculpt study. The default profile
`tools/face-bridge/render/headset-finish.json` targets the Headset character in its rest pose.
Pass a copy using `--profile`. Remove unneeded material groups, or tune each value from 0 to 1.

| Control | Effect |
|---|---|
| `fringe` | Replace the wide band in the five-strip fringe atlas with shorter cream glints |
| `streaks` | Vary highlight width and tone along the crown and ponytail |
| `matcap` | Add view-dependent MToon sheen to the selected hair materials |
| `folds` | Shade tapered tension folds at sleeves, rolled cuffs, torso and hips |
| `stitches` | Adjust grooves, thread contrast, zipper stitching and existing bright trim |

The WebGL bake uses rest-space millimetres and UVs. Folds and thread marks follow skinning
as painted detail. They do not simulate cloth or deform the silhouette. The moving highlight
needs a viewer with MToon matcap support. The remaining highlights are part of the base map.
This profile assumes the named materials, shared main and shade maps, untransformed UV0,
the original Headset dimensions and texture layouts. A different garment needs its own
coordinates and material selection. A pre-existing hair matcap is rejected.

The Face Bridge sleeve and cuff use a 256×128 palette. Their cloth occupies one row with
zero UV area. The tool checks the indexed wrap pattern of the 36-column grid (46 sleeve or
17 cuff rows), opens two UV seams and reserves a palette strip for lining and hardware.
It verifies positions, normals, joints and weights in triangle order after reload.
Original buffers are retained, so file size grows. Other primitives retain their UVs.

Review `Finish.vrm`, `checks.json` and the nine stable renders. The optional tenth field
`"relaxed"` in the review camera lowers the arms and bends the elbows in the renderer only.
Check the exposed cuff perimeter, backlighting and fringe at full size. Run
`python tools/face-bridge/check_finish.py Before.vrm surface-output` for an independent
reopen and matcap-off comparison of the bundled full profile.

## Reusable face styles

Use the dependencies from [reference face fitting](#reference-face-fitting), Python 3.10+
and fresh output names. These tools work on exported VRM 1.0 copies. The app project,
selection and bridge package stay untouched. The sample profile assumes the same leveled
Headset portrait. Start from the fitted candidate before the ink pass or another compatible
VRoid expression export. Repeated passes on the same file accumulate offsets and textures.

```sh
python tools/face-bridge/style.py extract leveled.png artist.json
python tools/face-bridge/style.py apply input.vrm artist.json styled.vrm --keep-color
node tools/face-bridge/render/render.mjs review.json styled.vrm
python tools/face-bridge/check_style.py input.vrm styled.vrm review.json
node tools/face-bridge/render/editor.mjs editor.html styled.vrm
```

- `extract` uses the eye and skin regions in `--marks` (default `render/headset.json`),
  iris samples and artistic defaults in `--recipe` (`render/headset-ink.json`), and
  cheek, crease and shadow coordinates in `--samples` (`render/style-samples.json`).
  Update all three files for a new source. The source detector expects dark upper lashes
  and amber irises. Measured lash thickness, medial drop and slope drive the initial
  settings. The pupil shape, ring thickness and corner shape still use editable defaults.
- `apply` normalizes the eye location and scale, checks the lash and iris UV landmarks,
  then tests the deformation on the rest pose and each morph endpoint. It tries strengths
  from 1 to 0.25 until face triangles retain orientation. The printed strength applies
  to geometry only. Explicit brush displacements stay at full strength. Use `--keep-color`
  to sample a base hue from the target iris atlas instead of transferring the source gold.
  The original highlights and gradient are replaced. Omit that flag for Headset.
- The WebGL2 skin shader projects triangles with “fringe” in the material name onto the
  face, bakes soft shadows, a nose accent and blush into the albedo in face UV space,
  and retains MToon lighting at playback. Projection assumes a common bind space and
  solid strands. A missing fringe produces zero projected triangles. Hair motion and
  scene lights do not move the baked shadow. Check shadow alignment and lip shading.
- Use a review JSON from the fit step, framing the new eyes near the camera focus.
  Keep the standard view keys, camera orientation and WinkLeft pose. The regression
  test compares the rendered model to a temporary copy with the iris alpha at zero.
  It checks motion, coverage and structural preservation independently of eye color.
  Check the result in the target engine before promoting a candidate.

### Eye editing

Open the generated HTML locally. The final model argument is optional. Omit it to
build a blank editor. An embedded model is part of the HTML, so treat it like a VRM
asset. Load a self-contained VRM, choose an eye area and character side, then adjust
outward, upward and forward displacement and radius in millimetres. The viewer can
preview camera angles, horizontal gaze, blink and the original pose. Save a new VRM
or download the JSON for replay. Saving checks the affected triangles at rest and
at every morph endpoint and refuses changes to the GLB layout or face bounds.

```sh
python tools/face-bridge/style.py sculpt styled.vrm eye-edits.json adjusted.vrm
```

The same edits may appear in a style's `edits` array. Replay on the same input to
reproduce the editor preview. Use `side` values `left`, `right` or `both` in character
space. The UV handle is given on the positive X ribbon and mirrored on the other side.
For a native index, replace `uv` with `vertex` and choose a single side. Radius zero
moves only the selected vertex. The `liner` surface limits edits to the stroke, while
`lid` also moves adjacent skin. Combined displacement is limited to 4 mm. Static
offsets preserve relative expression deltas. Check corner contact again after editing.

```json
{"edits":[{"uv":[0.55,0.385],"side":"both","surface":"lid","radiusMm":9,"deltaMm":[0,-0.85,0]}]}
```

## Compatibility and recovery

- Every import requires matching topology and source rest-world geometry within 0.1 mm.
  Restoration still checks topology and required bones. Packages with face corrections
  also require the original source pose on every rebuild. If an older accessory file was
  saved after the pose had already diverged and lacks bind matrices, restore the original
  parameters once or supply a matching package to resolve `FACE_SOURCE_POSE_MISMATCH`.
- Native Neutral closure at the three sampled poses is validated. Other expressions, gaze
  extremes, topology-changing presets and animation combinations remain outside the verified
  scope. Source captures do not supply a complete independently exportable VRM rig.
- The current fitting assumes source Neutral closure 26 and additional captures at 60/100.
  Other sample schedules are not supported by this exporter/runtime.
- The package used to disappear in two ways; both are now handled by the plugin.
  - **Engine sweep.** `VRoidCore.Common.SpecificTypes.GarbageCollector` mark-and-sweeps each
    collection and removes blobs no native image or texture references. Setting the global hair
    `Main`/`Emission` color runs it. A prefix on `Run`/`SweepBlobs` marks the package key live.
    `sweeps_survived` in `face_bridge_status` counts interceptions.
  - **Carrier replacement.** Selecting or clearing a FacePaint preset replaces the transferable
    that held the blob. After the rebuild the plugin moves the package to the replacement in
    place (FacePaint when one is active, otherwise FaceSkin) without a history entry; `carried`
    counts these moves. `face_import` uses the same fallback, so a model without face paint is a
    valid target.
- A carrier that is still active but no longer holds the package means `face_restore` or undo;
  the package is then not reattached. Undo/redo across a carried preset change has not been
  exercised (no undo command is exposed); check `face_bridge_status` after using it.
- The carry happens on the first ready frame after the rebuild. A save issued before that frame
  would omit the package; MCP mutations return only after the rebuild, so this concerns manual
  saves made during a rebuild.
- Other engine operations may run the same sweep; the hook covers them regardless of trigger.
  `tools/api-tests/face_bridge_persistence_tests.py` covers both paths, save/reopen and removal.
  Keep the saved imported `.vroid` and the input package as recovery artifacts all the same.
- `face_restore` removes the embedded extension through native history and restores the native
  renderers. Save afterwards to persist removal. An import error reports its checkpoint when
  available; reopen that checkpoint for whole-model recovery. Automatic rollback after every
  possible runtime failure is not claimed.
- Do not distribute the result as a plugin-free native face mesh modification or claim native
  VRM export support from the editor preview alone; review the merged file in the target engine.

## Verification

### Experimental scalp inset

The school-hair curvature study also reuses the package's head-bound additions for a small inner
hair surface behind native side locks. The generator appends a cap and six cubic ridge ribbons
to the accepted eye package; all original face deltas, textures, bindings and added eye meshes
remain structurally identical. Front design curves are raycast onto the same-source native Face
and Head triangles and lifted slightly above that surface. Triangles without a surface hit and
unused vertices are removed so no fallback geometry can protrude behind the head or alter bounds.
The old native inner strands are hidden through the production visibility handler; their data is
retained in the model and checkpoint. The meshes and packed materials are also saved in a Blender
study. Native global hair colors do not recolor these custom materials.

This is a source-specific head-bound inset, not a native editable hair strand. It inherits the
existing face-bridge plugin requirement and source-geometry guards. Its selected model needs
front/angled occlusion review, accepted eye geometry and blink checks, and exact save/reopen data
and preview checks. Do not infer VRM export support from this editor preview; the
[engine handoff](engine-handoff.md) merge needs its own review in the target engine.

A subsequent inset study replaces the seven procedural additions with one alpha-textured scalp
surface, using GPT-generated strand artwork. It retains the same source projection, head binding,
face/eye package preservation and occlusion checks. Opaque magenta generation was keyed and
despilled through ComfyUI after the generator rejected transparent output; the resulting RGBA is
embedded in the package. ComfyUI tone matching also introduces at most one 8-bit alpha level of
rounding. This remains a painted scalp inset rather than native strand construction. The accepted
face/eye additions and all native hair paths remain unchanged.

Release build completed with zero warnings/errors. The live harness
`tools/api-tests/face_bridge_tests.py` uses production MCP handlers and checks malformed topology
and triangles, path/revision guards, no checkpoint side effects on invalid input, embedding,
native/additional world vertices at neutral/half/closed, stable save/reopen, exact native-render
restoration and reimport. The fixture passed 23 checks; the existing protocol suite passed 26.

The prepared app was also fully restarted while the input package file was unavailable.
The embedded hash and active renderers were restored, and the default preview was byte-identical
to its pre-restart capture. Both angled views were reviewed. Local evidence and the saved model
are under `run/characters/asuna-import-v24/`; the original installed app processes were untouched.
