---
name: vroid-character
description: Build, edit or review illustration-matched VRoid Studio and VRM characters through vroid-studio-mcp. Use for a new character workflow test, face and eye fitting, gaze, expressions, Blender clothing and props, hair, toon or hybrid shading and VRM handoff. Use character-turnaround for the four-view sheet itself.
---

# VRoid character from a reference

Work from the vroid-studio-mcp checkout. Read its `AGENTS.md` and
`docs/character-editing-harness.md` before editing. For a new identity, a workflow test,
multi-angle defects or renderer work, use [Transfer and review](references/transfer.md).
The Haruna, Ivory, Headset and Sirius studies demonstrate techniques. Each new face needs fresh
measurements, texture targets, surface bindings and camera framing.

**Required for reference-based face matching and revisions.** Before sculpting, register
both eyes, nose and mouth and overlay the visible face contours. Repeat on the reopened
candidate with the baseline transform fixed. Follow [Face alignment](references/face-alignment.md)
for front and both obliques, including how to handle missing or inferred views.
Keep the overlays and signed differences with the session. A change to the hair framing
the face also needs this check. Motion-only work can reuse an unchanged neutral review.

## Responsibilities

The active supervisor owns the brief, source comparison, technical checks and handoff.
Follow the user's current assignment of roles. Use a separate modeler or external art
reviewer only when requested and available. Neon is the preferred eye artist for the
Vertex studies. Keep its interpretation alongside the original crop for review.
Use the app for editable base features, Blender for attached forms, and the bridge or
runtime for features that require them. Document any missing plugin capability and verify
extensions through production handlers. The user decides visual acceptance.

## Rules

1. **Follow the user's original illustration and latest corrections.** Match proportions, garment
   cut and fit. Keep coverage consistent with the original. Use generated views only for
   approved purposes. Label interpretations of hidden details separately.
2. One folder per character under `run/characters/<name>/` (git-ignored): `reference/`,
   `turnaround/`, `eyes/`, `orch/`, `rounds/<n>/`, versioned `<name>-vNN-<what>.vroid`, and
   `SELECTED.txt` naming the accepted file. **Never overwrite a version; update `SELECTED.txt`
   only after the user accepts.** A rejected version stays on disk and is named as rejected.
3. List locked parts and intended changes. For a locked face, compare the two snapshots with
   `orch/eyecheck.py compare <baseline> <candidate>` for native app work and require
   `face_data_changed=false`. Compare expression values separately with `expression_list`.
   For a direct VRM revision, compare the actual face buffers, textures, morph targets,
   expression bindings and gaze settings. Check intentional changes against the brief.
4. Review with your own captures, not the agent's sheets. Report to the user what you verified
   yourself separately from what the agent only claimed.
5. Measure before asking a model. Hair that "looks lavender" was fixed in minutes by sampling
   reference and render per brightness band and halving chroma — no agent round needed.
6. Codex: never `--dangerously-bypass-approvals-and-sandbox`; `--approve-for-me` already implies
   workspace-write and cannot be combined with `--sandbox`. agy: never
   `--dangerously-skip-permissions`, grant per-run permissions, one job at a time, do not read
   `~/.gemini`. **Never buy credits** for either; when credits run out, save the in-app state to
   a new file, report, and ask when quota returns.
7. No commit or push unless the user asks. Agents' plugin changes stay uncommitted until reviewed.
8. Existing-IP characters are personal study; do not publish.

## Setup

For a fresh study run `python skills/vroid-character/scripts/start_character.py example-maid`
from the repo root with a new lowercase slug. This stages helpers in the character folder
and a session record in `rounds/01/` without contacting the app. Resume existing folders
in place. Check older script copies for fixed paths before using them.

Run the copied helpers from `run/characters/<slug>/`. They use NumPy, SciPy and Pillow.
The four texture helpers share `run/game/texture-workspace/<slug>/`. For a different app
workspace set `VROID_TEXTURE_ROOT` to its absolute root. Confirm the active model via
`python vc.py state` before any write. A separate folder does not switch the live document.
The default MCP and raw ports are 17891 and 17890.

- `vc.py` — MCP client: `python vc.py <tool> '<json args>'`, `python vc.py shot out.png`;
  in Python `vc.text(tool, **args)`, `vc.shot(path)`.
- `raw.py` — raw line protocol (`expression_list`, `expression_set`, `expression_preview`).
- Launch `run/game/VRoidStudio.exe` if needed. Check the active document first. Preserve unsaved
  work or a recovery copy before switching models. `main_menu` discards pending edits. Restart
  after a plugin build and confirm the expected document and embedded package on reopen.

## Stages

### 1. Reference and sheet
Use `character-turnaround` for a missing four-view sheet. Record each character's approved scope, including
whether the back can guide hidden details. Keep original head and eye crops, hair silhouette,
asymmetries and prop attachments alongside the sheet. Track left and right from the wearer.
For an approved portrait and extra angles, keep the original front. Record which images
informed each generated view. A view based on the current model can repeat its defects.
Plan large Blender parts here so later clothing and hair fit around them.

### 2. Base model
Presets and sliders through MCP (`sections` → `categories` → `enter` → `set_param`; `extend`
lets a value pass the slider range). Save a baseline version before each kind of change.

### 3. Eyes — preserve the drawing and separate the irises
For illustration matching, follow [Eye and expression review](references/face-review.md).
Start with the original or user-selected eye pair. Isolate it once, fit a neutral portrait
on a copy, then preserve that appearance while adding gaze and closure. Keep an accepted
neutral intact for motion-only fixes. Reuse the drawing when available. Request new art
only for missing or explicitly revised details.

**Default for rigged eyes, even from a single drawing.** Give each iris an independent
moving surface behind the lids. Move the pupil and highlights with it. Keep the sclera
behind it and the liner on the lids. Blinking covers the iris without scaling it.
Use a single flat overlay only for a static fit or an explicitly requested fallback.

For a direct VRM study, use the [curved eye surfaces and motion checks](references/face-review.md#fit-the-drawing-to-the-face)
and keep the editable source. For stray ink, iris seams or leaks at diagonal gaze, use
[paired captures](references/face-review.md#isolate-a-stray-line-or-iris-leak) and
`orch/iris_visibility.py`. For native VRoid layers, use the following projection steps.

1. On a disposable copy, capture the bare eye after hiding the eye textures
   (`camera frame face front`, `zoom 5.5`). Record the camera and unmodified layers.
2. Register the chosen pair against the bare render. Check the upper lash descent at the
   inner corner nearest the nose, band thickness, taper and iris exposure before projection.
3. Run `python orch/uvpass.py <GroupSuffix> <out.npz> [cell] [layer_id]` on a disposable
   copy. Specify the exact layer when several exist. Keep the camera fixed and the app
   queue exclusive. The script saves a unique recovery image, checks revisions and verifies
   restoration. If interrupted, compare the current layer to the backup before continuing.
   For Eyeline projection with OpenCV, save the bare frame to `review/bare.png` and
   the map to `eyes/uv-eyeline.npz`. Pass the actual full-frame crop coordinates to
   `eyes/project_paint.py`. Its default rectangle is from a prior study. Inspect
   registration before import. Fit the iris to its own layer separately.
4. If a projected liner has pale edges, test `eyes/defringe.py` on a derived layer.
   It recolours edge texels and pads transparent neighbours while keeping alpha intact.
   Keep the original artwork untouched.
5. Import with layer tint `#808080` (shows texture colours unchanged; white doubles them).
6. Checks: `orch/eyecheck.py snapshot <dir>` (render jitter over 5 frames, dark line crossing
   the iris, fingerprint of all Face params and textures) and `orch/blink_sweep.py <dir>`
   (blink 25–100 %, winks, every stock expression). Look at the sheet. The checker uses
   a warm iris threshold and fixed pixel cutoffs. Verify both detected boxes on this face.
   Missing or misplaced boxes leave eye quality unverified even with a matching fingerprint.
7. Tune closure on a copy with `orch/exprtune.py` or revision-checked `expression_set` calls.
   Read back the actual values, including after a stale revision response. Check the exported
   eyelids on this face before choosing a final weight.

### 4. Hair colour and fringe
If an eye or jaw disappears at an angle, [isolate the hair layers](references/face-alignment.md#separate-hair-from-the-face)
before reshaping the face. Check original hair underneath any added locks.

Hair tools (`hair_appearance`, `hair_material_set`, `hair_material_copy`, `hair_group_material`,
`hair_texture_prepare`, hair targets in `texture_targets(section=Hairstyle)`) need the hair-tools
plugin build. Sample hair pixels of reference and render in brightness bands and compare
`B-G`/`B-R`; `orch/hairdesat.py <factor>` scales chroma of every material colour and main
texture; `orch/fringealpha.py <k> <shot>` scales the see-through fringe (min alpha about 190
keeps brows visible while the fringe still reads solid on the original study). This helper
expects the `a` tag from `hairdesat.py`. Verify the material IDs, layer and source files
before using it. Do not transfer an alpha threshold across hairstyles. The fringe draw order is restored by
the plugin, so such models need that plugin build.

### 5. Blender props and layered clothing
**Model substantial props in Blender by default.** A buckle, headset, mask, case or pouch
needs its own shape as soon as the camera moves. Use garment textures for surface detail
such as stitches, prints and small markings. Read [Blender props and rear views](references/blender-props.md)
before blocking out the parts. Review the back with hair clear of the garment.

Keep the plan in `rounds/<n>/modeler-brief.md`. Work directly in Blender or, when the user
has requested a separate modeler, pass the same brief to the bundled runner.

```
python orch/modeler.py --brief rounds/<n>/modeler-brief.md --out rounds/<n> \
  --model gpt-6.3-astra --timeout 14000 --image <reference> --image <ref crop> --image <current views>
```

A brief that works states: the file open in the app and the new file name to save as; the goal
per part in priority order, described from the reference (side, length, colours as measured
RGB); what is locked; "build missing capability in the plugin, do not stop at not exposed";
the Blender path; the bridge route (`docs/face-bridge.md`, `tools/face-bridge/`,
`tools/engine-handoff/`); build/deploy/restart steps; the evidence to produce (fixed-camera
captures next to the reference, save → `main_menu` → `open` → compare, eyecheck, merged VRM
0.x and 1.0); and an honest report format. `vrm_export format=vrm1` needs `title` and `author`.

Review volume and attachment before material polish. Inspect posed renders for tangled roots,
rigid braids and clipping. The app previews the rigid attachment. Test added spring chains and
colliders in the merged VRM, including a head roll and return to rest.

### 6. Body shape and fitted clothes
Compare the approved T/A-pose guide with matched front, three-quarter, side and back captures.
Use a close-up of the affected region. Check the silhouette in each view before choosing
values. A ratio measured in a foreshortened pose can exaggerate the neutral shape.
For a distorted neckline, underbust, placket or attached trim, follow
[Fitted garments](references/garment-fit.md) before changing the body.

Controls under `Body/전신` (plugin build with `BodyShape`, `HemFit`, `TopFit`; -1..1, `extend`
to ±2): `thigh_girth`, `calf_girth`, `hip_width`, `hip_depth`, `waist_width`, `waist_depth`,
`waist_height`, `waist_curve`, `thigh_taper`, `thigh_inner`, `thigh_outer`; garment fit 0..1:
`bottoms_hem_fit` (leg opening onto the thigh), `tops_fit` (top follows waist and hip from the
chest line down), `tops_center_fit` (centre front) and `tops_underbust_fit` (below the bust).
Stock Body sliders (leg/torso length, waist size, shoulders) still apply.

On the tested stock presets, the following checks helped.

- A loose stock top can hide waist and hip edits. For a fitted cut, test `tops_fit` first.
  Narrowing the top with its own stock sliders (`허리 넓히기`, `밑단 넓히기` negative) can
  expose the bottoms. Erasing their texture under the top can leave skin gaps.
- Stock shorts stand off the leg: without `bottoms_hem_fit` the outline steps inward at the hem
  whatever the body values. Volume added under a garment (`thigh_outer`, `thigh_taper`) only
  balloons the garment; if the bare leg below the hem must read fuller, use `thigh_girth` and
  `thigh_inner`.
- `hip_width` widens mid-pelvis, above where a stylised figure is widest; keep it small.
- Use a cut control or a texture alpha edit (`texture_import alpha_mode=replace`) to move
  a hem or sleeve end. Check the skin mask underneath and refit the new edge.
- Inspect the actual layer dimensions and UV islands. A stock shirt layer can be
  1024×2048 while an exported dress atlas can be square. Recheck the seams before
  transferring any painted detail.
- For tinted whites, compare the material's shade colour under different light directions.
  Fix unwanted material tint before export.
- Embedded Blender parts follow their bones when body values change but are not refitted;
  re-check jacket fit after a body change.

### 7. Facial expressions and speech
For expression work, follow [Eye and expression review](references/face-review.md). Keep the
neutral face fixed, distinguish full-face poses from dialogue layers and check vowel motion
on each mouth. Save an editable copy before adding export-only controls.

### 8. Render and verify the handoff
For face contours, hair lighting, cloth, metal, portable VRM and Unity comparisons,
follow [Transfer and review](references/transfer.md). Keep renderer-specific passes
independently switchable. Check that turning them off restores the baseline.

When the user requested Neon feedback, send targeted comparisons at meaningful milestones
such as the first face, the rear silhouette and a posed export. Reproduce important findings
at full resolution before changing a model. Respect the user's stopping point.

For each result, use `orch/capture.py` or your own fixed-camera sheet. Compare a close-up
with the reference crop and check changes outside the intended region against the accepted
baseline. Reopen the actual deliverable and repeat the relevant checks. Tell the user
what improved, what remains wrong and which hosts or poses remain unverified.
Respect the existing selection until the user accepts a replacement.
