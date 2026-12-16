---
name: vroid-character
description: Build, edit or review reference-matched VRoid Studio and VRM characters through vroid-studio-mcp. Use for models under run/characters/, Blender props and clothing, hair and spring bones, eye paint-over, gaze, blinks, facial expressions or preserving a character across VRM exports. Use character-turnaround for the four-view sheet itself.
---

# VRoid character from a reference

The method that worked on the Haruna (Sportswear) study in `g:\Unity\vroid-studio-mcp`. It needs
the app running with the plugin (MCP at `http://127.0.0.1:17891/mcp`, raw protocol on `17890`).
Read the repo's `AGENTS.md` and `docs/character-editing-harness.md` before the first edit.

## Who does what

| Stage | Who | Why |
|---|---|---|
| Four-view T-pose sheet + head/eye close-up crops | Neon image generation (`character-turnaround` skill) | Guesses the unseen sides once, on paper |
| Base model: presets, sliders, proportions | Claude or Astra through MCP | Cheap, numeric |
| Eyes (iris, lash line, lid band) | **Neon paint-over** of a bare-eye render, back-projected to the texture by Claude's scripts | The user preferred Neon's eye painting over GPT's |
| Colour matching, texture maths, expression values | **Claude**, measured against the reference | Needs numbers, not a model round |
| Missing plugin capability | **Astra** builds it in the plugin | "If the API cannot do it, build it" |
| Props, layered clothing, shaped hair, tails and secondary motion | **Blender** with editable sources and a verified VRM merge | The side, back, underside and moving attachments need real volume |
| Review of every result | **Claude**, with its own captures next to the reference | External output is never shown or promoted unreviewed |
| Acceptance | **The user** | Only then the selected pointer moves |

## Rules

1. **Follow the user's original illustration and latest corrections.** Match proportions, garment
   cut and fit. Keep coverage consistent with the original. Use generated views only for
   approved purposes. Label interpretations of hidden details separately.
2. One folder per character under `run/characters/<name>/` (git-ignored): `reference/`,
   `turnaround/`, `eyes/`, `orch/`, `rounds/<n>/`, versioned `<name>-vNN-<what>.vroid`, and
   `SELECTED.txt` naming the accepted file. **Never overwrite a version; update `SELECTED.txt`
   only after the user accepts.** A rejected version stays on disk and is named as rejected.
3. List locked parts and intended changes. For a locked face, compare the two snapshots with
   `orch/eyecheck.py compare <baseline> <candidate>` and require `face_data_changed=false`.
   For intentional face edits, check the actual changed keys and textures against the brief.
   Compare expression values separately with `expression_list`.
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

Copy `<skill>/scripts/*` into the character folder (`vc.py`, `raw.py`, `orch/`, `eyes/`) and run
everything with the character folder as the working directory. `orch/eyecheck.py`, `uvpass.py`,
`hairdesat.py` and `fringealpha.py` have a workspace constant `W` at the top (the app's
`texture-workspace/<name>/`); change it for a new character.

- `vc.py` — MCP client: `python vc.py <tool> '<json args>'`, `python vc.py shot out.png`;
  in Python `vc.text(tool, **args)`, `vc.shot(path)`.
- `raw.py` — raw line protocol (`expression_list`, `expression_set`, `expression_preview`).
- Launch `run/game/VRoidStudio.exe` if needed. Check the active document first. Preserve unsaved
  work or a recovery copy before switching models. `main_menu` discards pending edits. Restart
  after a plugin build and confirm the expected document and embedded package on reopen.

## Stages

### 1. Reference and sheet
Use `character-turnaround` for missing views. Record each character's approved scope, including
whether the back can guide hidden details. Keep original head and eye crops, hair silhouette,
asymmetries and prop attachments alongside the sheet. Track left and right from the wearer.
Plan large Blender parts here so later clothing and hair fit around them.

### 2. Base model
Presets and sliders through MCP (`sections` → `categories` → `enter` → `set_param`; `extend`
lets a value pass the slider range). Save a baseline version before each kind of change.

### 3. Eyes — Neon paint-over, back-projected
Read [Eye and expression review](references/face-review.md) for the artist brief, upper
eyeliner endpoint, high-angle checks and speech controls.

1. Hide/blank the eye textures and capture the bare eye (`camera frame face front`, `zoom 5.5`).
2. Send Neon the original eye crop and bare-eye render in a separate request. Specify how far
   the dark upper lash descends at the inner corner nearest the nose. Preserve its thickness
   and taper. Keep the iris and pupil on the moving eye surface.
3. `orch/uvpass.py` renders a screen-space UV pass; `eyes/project_paint.py` (or
   `project_warp.py`) maps the paint-over into the Eyeline/iris textures.
4. `eyes/defringe.py` is applied before saving the texture: paint-over extraction leaves skin
   colour in semi-transparent edge texels, in alpha-0 neighbours and in near-opaque edge texels;
   all three show up as white slivers when the eye closes. It recolours every non-interior texel
   from the line interior and pads the edges; alpha is untouched.
5. Import with layer tint `#808080` (shows texture colours unchanged; white doubles them).
6. Checks: `orch/eyecheck.py snapshot <dir>` (render jitter over 5 frames, dark line crossing
   the iris, fingerprint of all Face params and textures) and `orch/blink_sweep.py <dir>`
   (blink 25–100 %, winks, every stock expression). Look at the sheet.
7. Tune closure on a copy with `orch/exprtune.py` or revision-checked `expression_set` calls.
   Read back the actual values, including after a stale revision response. Check the exported
   eyelids on this face before choosing a final weight.

### 4. Hair colour and fringe
Hair tools (`hair_appearance`, `hair_material_set`, `hair_material_copy`, `hair_group_material`,
`hair_texture_prepare`, hair targets in `texture_targets(section=Hairstyle)`) need the hair-tools
plugin build. Sample hair pixels of reference and render in brightness bands and compare
`B-G`/`B-R`; `orch/hairdesat.py <factor>` scales chroma of every material colour and main
texture; `orch/fringealpha.py <k> <shot>` scales the see-through fringe (min alpha about 190
keeps brows visible while the fringe still reads solid). The fringe draw order is restored by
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
Compare in the same pose: put the accepted T/A-pose turnaround beside fixed-camera captures of the
model (front, three-quarter, side, back) plus a waist-to-knee zoom, and let Neon list outline
differences per view before choosing values. Ratios read off a posed illustration over-drive the
hips (a first pass gave a bell-shaped pelvis that had to be reverted).

Controls under `Body/전신` (plugin build with `BodyShape`, `HemFit`, `TopFit`; -1..1, `extend`
to ±2): `thigh_girth`, `calf_girth`, `hip_width`, `hip_depth`, `waist_width`, `waist_depth`,
`waist_height`, `waist_curve`, `thigh_taper`, `thigh_inner`, `thigh_outer`; garment fit 0..1:
`bottoms_hem_fit` (leg opening onto the thigh), `tops_fit` (top follows waist and hip from the
chest line down). Stock Body sliders (leg/torso length, waist size, shoulders) still apply.

What was learned:
- A loose stock top hides every waist/hip value — set `tops_fit` first, then tune the body.
  Narrowing the top with its own stock sliders (`허리 넓히기`, `밑단 넓히기` negative) makes the
  bottoms poke through; erasing the bottoms texture under it leaves skin gaps.
- Stock shorts stand off the leg: without `bottoms_hem_fit` the outline steps inward at the hem
  whatever the body values. Volume added under a garment (`thigh_outer`, `thigh_taper`) only
  balloons the garment; if the bare leg below the hem must read fuller, use `thigh_girth` and
  `thigh_inner`.
- `hip_width` widens mid-pelvis, above where a stylised figure is widest; keep it small.
- Where a garment ends (brief/bloomer/leotard leg line, sleeve length) is not a fit value; it
  needs a cut control or a texture alpha edit (`texture_import alpha_mode=replace`), and the
  remaining edge must be fitted to the body afterwards.
- Clothing texture layers: Bottoms 1024x1024 (two blocks, side seams at x=256/768), Tops
  1024x2048 (front top, back bottom). Recolour a stock preset rather than paint from scratch.
- Shade tint on clothes (bluish white, pinkish socks) is the material's shade colour, not
  lighting; fix it in the app before export. Light direction is the engine's job.
- Embedded Blender parts follow their bones when body values change but are not refitted;
  re-check jacket fit after a body change.

### 7. Facial expressions and speech
For expression work, follow [Eye and expression review](references/face-review.md). Keep the
neutral face fixed, distinguish full-face poses from dialogue layers and check vowel motion
on each mouth. Save an editable copy before adding export-only controls.

### 8. Review and hand-over
When the user requested Neon feedback, send targeted comparisons at meaningful milestones
such as the first face, the rear silhouette and a posed export. Reproduce important findings
at full resolution before changing a model. Respect the user's stopping point.

For each result: `orch/capture.py` or your own fixed-camera sheet, a close-up next to the
reference crop, `eyecheck compare`, pixel diff against the previous accepted version where the
part should be unchanged, and a parse of exported VRMs when the round touched export. Tell the
user what improved, what is still wrong, and what is unverified; ask before promoting.
