---
name: vroid-character
description: Build a 3D character in VRoid Studio from one reference illustration through the vroid-studio-mcp plugin, with Claude supervising, Neon (agy / Gemini) painting eyes and art-directing, and Astra (Codex / GPT) doing plugin engineering and Blender parts (braids, tails, accessories, draped clothes, spring bones). Use when the user wants a reference-matched VRoid / VRM character, asks to continue or review one under `run/characters/`, or asks for eye paint-over, blink/expression checks, hair recolour, Blender hair or accessory rounds on such a model. Not for the turnaround sheet itself (use character-turnaround first) and not for 2D art (nai-image, codex-art-request).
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
| Shapes the app cannot make (braid, tail, sunglasses, draped jacket), spring bones, VRM merge | **Astra in Blender**, generator scripts kept per round | Works; about 20 min to several hours per round |
| Review of every result | **Claude**, with its own captures next to the reference | External output is never shown or promoted unreviewed |
| Acceptance | **The user** | Only then the selected pointer moves |

## Rules

1. The user's reference image is the authority; generated sheets are estimates. **Follow the
   reference design as drawn** — body proportions, garment cut and how closely clothes fit are
   part of the design and are matched, not toned down. The line is: no more revealing or
   sexualised than the official reference, and nothing the reference does not show.
2. One folder per character under `run/characters/<name>/` (git-ignored): `reference/`,
   `turnaround/`, `eyes/`, `orch/`, `rounds/<n>/`, versioned `<name>-vNN-<what>.vroid`, and
   `SELECTED.txt` naming the accepted file. **Never overwrite a version; update `SELECTED.txt`
   only after the user accepts.** A rejected version stays on disk and is named as rejected.
3. Lock what is accepted. Each brief lists locked parts (face, hair materials, earlier Blender
   parts). After every round run `eyecheck.py compare <accepted snapshot> <new snapshot>`:
   `face_data_changed` must be `false`.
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
- App start: launch `run/game/VRoidStudio.exe`; it may auto-open a recovery copy with a hash
  name — `main_menu` (discard) then `open` the wanted file. Plugin builds need an app restart.

## Stages

### 1. Reference and sheet
Use `character-turnaround`: four-view sheet, user accepts it, then crop the head and eyes of the
*original* (`turnaround/ref-head.png`, `ref-eyes.png`) for magnified comparison.

### 2. Base model
Presets and sliders through MCP (`sections` → `categories` → `enter` → `set_param`; `extend`
lets a value pass the slider range). Save a baseline version before each kind of change.

### 3. Eyes — Neon paint-over, back-projected
1. Hide/blank the eye textures and capture the bare eye (`camera frame face front`, `zoom 5.5`).
2. Neon paints the eye over that render, matching the reference close-up.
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
7. Closed-eye shape: tune the expression mix with `orch/exprtune.py` (worked values: Close /
   CloseL / CloseR `Fcl_EYE_Close*` 90, Joy `Fcl_EYE_Joy` 92). `expression_set` applies the
   value but answers `STALE_EXPRESSION_REVISION`; verify by read-back. The values are baked into
   exported VRM morph targets (checked: 0.90× / 0.92× displacement).

### 4. Hair colour and fringe
Hair tools (`hair_appearance`, `hair_material_set`, `hair_material_copy`, `hair_group_material`,
`hair_texture_prepare`, hair targets in `texture_targets(section=Hairstyle)`) need the hair-tools
plugin build. Sample hair pixels of reference and render in brightness bands and compare
`B-G`/`B-R`; `orch/hairdesat.py <factor>` scales chroma of every material colour and main
texture; `orch/fringealpha.py <k> <shot>` scales the see-through fringe (min alpha about 190
keeps brows visible while the fringe still reads solid). The fringe draw order is restored by
the plugin, so such models need that plugin build.

### 5. Blender parts — Astra rounds
Write `rounds/<n>/modeler-brief.md` and run in the background:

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

Expect two passes per part: the first gives the shape, the fix pass (written from your own
close-up comparison, with numbered defects) gives the look. First-pass defects seen so far:
baked dark shading that makes the part look like grey clay, tangled roots, parts sticking out
rigidly, accent colours too large. Order of rounds: shape → look → swing bones and colliders →
next part. Rigid parts are bound to a bone; swing rigs live in the merged VRM only (the app
shows the rigid shape). Check spring stiffness/gravity in posed renders (a stiff braid floats
sideways on head roll).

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

### 7. Review and hand-over
For each result: `orch/capture.py` or your own fixed-camera sheet, a close-up next to the
reference crop, `eyecheck compare`, pixel diff against the previous accepted version where the
part should be unchanged, and a parse of exported VRMs when the round touched export. Tell the
user what improved, what is still wrong, and what is unverified; ask before promoting.
