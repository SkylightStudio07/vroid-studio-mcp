# External API

This document defines how VRoid Studio is exposed to clients. It is the client-facing contract: the
model of the editor (sections → categories → presets/parameters), the semantics of each operation,
and the transport details a client must respect.

## Transports

Editor control is offered over MCP (Streamable HTTP), with a raw line protocol as a
debugging/scripting companion. Both dispatch to the same `CommandDispatcher` on the Unity main
thread; command and tool names are identical.

| Transport | Address | Purpose |
|---|---|---|
| MCP (Streamable HTTP) | `http://<host>:17891/mcp` | primary client interface (`initialize` / `tools/list` / `tools/call`) |
| Raw line protocol | `tcp://<host>:17890` | debugging/scripting; text line or JSON-RPC 2.0 |

Configuration is stored in `<BepInEx>/config/com.kokokoshka.vroidstudiomcp.servers.json`; the address and
the `dev_tools` flag are also editable from the in-app Settings dialog, section **Programmatic
Control (MCP)**.

## Design principles

- The interface mirrors the editor's UI structure rather than exposing a flat list of every editable
  parameter: a client navigates section → category → (presets / parameters).
- Only stable `id`/`label`/`value` leave the plugin; Il2Cpp handles, RVAs, marshaling and
  event-based synchronization stay internal.
- Every mutating call is **blocking for the client**: the request enters the main-thread queue, the
  client waits, and the operation resolves on an engine event (`UpdateSelectedPresets` /
  `IsUpdatingModel true→false`), with a timeout as fallback. Screenshots are captured only after
  resolution (capturing during a rebuild throttles it).
- `initialize.instructions` returns the workflow, semantics and formats, and section labels are
  listed in the tool descriptions, so `sections` is not required as the first call.

## Threat model

The service targets a **local, honest but careless client** on loopback; it does not defend against
attackers.

- For any invalid, missing or wrong-typed argument the client receives a clear error; the server does
  not return HTTP 500 and does not leave the session ambiguous — `ping` (MCP, bypassing the queue)
  and `state` must keep responding. This is covered by the `misuse` test suite.
- Deliberately **outside the threat model**: huge requests (batches of tens of thousands of
  operations, megabyte strings/labels). This is a DoS, not carelessness; the effect is a temporary
  main-thread stall, cured by a restart.
- Guards against honest mistakes: `open` rejects non-files and non-regular files (directories,
  special files); the camera rejects non-finite and absurd magnitudes (`|v| > 1e6`); numbers, colors,
  indexes and preview ranges are range-checked.
- MCP enforces a loopback check on `RemoteEndPoint`; the TCP front does not. Non-loopback addresses
  are therefore not supported (file commands operate on paths of the machine running the app).

## Session state

`state` → `{ready, updating, selectors, in_edit, section}`.

- `in_edit` — a model is being edited (true after `open` or activation of the edit root; false on the
  model-select screen and before the first open). Tracked by the `EditRootScreen.OnScreenActivate` /
  `BackToModelSelect` hooks with a plugin-owned `_inEdit` flag, because `IsEditModelActive` is not
  reset when returning to the menu.
- `ready = modelReady && in_edit`; `updating` — a rebuild is in progress (`IsUpdatingModel
  true→false`); `section` — the current section, or `null` outside the editor.
- `open` returns once `in_edit` and `ready` are true (model built, camera reset).

## Sections

- Exposed sections: `Face`, `Hairstyle`, `Body`, `Outfit` (UI labels; the enum mapping stays internal,
  `*Editor` is neither returned nor accepted).
- **Case-sensitive** (`Ordinal`): section and category must match the labels returned by
  `sections`/`categories` (`face`, `irises` → `unknown section`, `no tab`). The errors are
  actionable: `unknown section` lists the valid labels, `no tab` lists the tabs of the section.
  Parameter `label`/`key`/`path` matching is case-insensitive.
- `Accessories` is not exposed yet (no preset selector; not critical).
- `Look` (light/shadow) is not exposed (subjective, few parameters).
- `sections` → `[{id, title}]`; available offline.

## Categories

`categories(section)` → `{section, categories:[…]}`. The call switches the editor to `section` and
returns it; each entry carries a kind and counters:

- `kind` — `parametric` if the category has its own adjustable parameters (numeric/colors), otherwise
  `preset-only`. Rules: Face/Body — by the presence of parameters; Hair — all tabs are `preset-only`
  except `Base Hair` (which has its own color); Outfit — `preset-only` at the tab level, because the
  sliders belong to the applied item (`enter` after selecting an item reports `parametric`).
- `params` / `colors` — the number of numeric / color parameters.
- `presets` — the number of presets; `has_clear_preset` — whether the tab has an empty (Clear) slot
  that removes the item entirely.

`has_clear_preset` semantics:

- `true` — the tab has a Clear slot selecting "nothing". While the tab is empty, `enter` returns an
  empty list and `needs_preset:true`; after any real preset is selected the parameter set is the
  same. This flag is not equivalent to `needs_preset` (a tab with a Clear slot may already be filled).
- `false` — no Clear slot; a preset is always applied and **replaces** all parameter values.

Kind and counters are read from the eager VM collection and are correct immediately, without warming
up by entering. Outfit is the exception: its sliders belong to the applied item, so its tabs always
report `preset-only`/`0` and the authoritative source is `enter` after selecting an item.

**`Expression Editor` is masked.** The node exists in the engine tree but is not exposed: it is not
listed by `categories`, and `enter`/`presets` respond `no tab`. Its data lives in
`FaceEditor.ViewModel`, not in the category tree (see `internal-api.md` §7).

**Preset names.** VRoid provides no human-readable names. `presets` returns a single `name` field per
preset: a human-readable label when known, otherwise the internal identifier; the empty/Clear preset
is named `"(clear)"`. The label source and maintenance are internal (see `internal-api.md`).

### Layers and overlap

- **Face: one key — one parameter.** `enter` returns a stable `key` (transferable key) for numeric
  parameters. The same `key` in different tabs is the same parameter: `Face Sets` aggregates
  eye-shape/contour/ears and shares keys with `Eyeliner`/`Eyebrows`/`Eyelids`/`Skin`. Selecting a
  preset in any such tab overwrites all keys it owns, including those visible in other tabs. There is
  no per-tab isolation; use the specific tab when editing a specific element, and expect a preset to
  overwrite shared keys.
- **Whole Sets (Outfit)** is `preset-only` with no own parameters: selecting a set applies items into
  other slots (`Tops`/`Bottoms`/`Dresses`/…). Fit is adjusted with sliders in those slot tabs
  afterwards.
- Clothing: `Tops` and `Bottoms` coexist; `Dresses` (Onepiece) is mutually exclusive with them —
  selecting a dress clears the top/bottom, and selecting a top or bottom removes the dress. Each slot
  remembers its item; no hidden/overlapped element is left behind.
- Parameters/colors of an overlapped or invisible element still apply, but are not visible until the
  element is uncovered (the upper layer removed). Likewise for an iris hidden by hair: the effect
  cannot be judged from the frame while the eye is not visible. This is correct engine behavior, not a
  plugin bug.

## Category and parameters

`enter(section, category)` → `{kind, parameters[], globals?, item?, needs_preset?}`.

- `parameters` is a **single list** of the category's own parameters, numeric and color alike. Each
  entry is `{index, path, kind: "float"|"combined"|"color", label, value, min?, max?, key?, global?}`.
- `path` is stable across repeated `enter` calls (`Section/Category/Name`; for global colors
  `Section/Name`); `index` is short-lived and valid only until the next `enter` or model change.
- `label` and the category/path strings are **language-bound** (they mirror the editor UI, so the
  agent's terminology matches the user's); `key` (and the color `id`) are language-independent.
  Prefer `key` for language-independent addressing.
- `key` is the stable system id (transferable key) when available. Numeric parameters are
  `SingleParameterViewModel` / combined variants (`Value` / `CombinedValue`).
- Color is a parameter too (`kind="color"`, value `#RRGGBB`).
- When two parameters collide on a label within a tab, `path` is disambiguated with ` #1`, ` #2`, …
  (the full `path` is unambiguous).
- `globals` holds the section's **shared** colors (hair Main/Emission, skin base). These are single
  values addressed from several tabs via a section-level path (`Skin/Color`, `Hairstyle/Main`) and
  are therefore not duplicated into `parameters`. Their entries still carry `global:true`.

Setting: `set_param(section, category, <path|label|key|index>, value)`, dispatched by `kind`
(number or `#RRGGBB` / `r,g,b`). `path` is preferred; `label`/`name`, `key` and `index` are also
accepted. `r,g,b` must be in 0..1; `NaN`/`Infinity` are rejected (they send the engine into an
infinite rebuild). Numeric read-back is rounded to 3 digits as in the UI; writes are clamped to the
union of `[min,max]` and the current value; the color echo is normalized to `#RRGGBB`. The optional
fifth argument `extend=true` widens native slider limits by one slider span on each side.
The plugin Body controls have their own limits below. The result carries `extended:true`
when the applied value exceeds the normal range.

### Body proportions

Use the tab name returned by `categories("Body")` in the app's current language. Its
`enter` response includes nineteen additional `float` parameters. The eleven signed body proportions
accept **−1 to +1** by default and **−2 to +2** with `extend=true`.
`bottoms_hem_fit`, `bottoms_leg_cut`, `tops_fit`, `tops_center_fit`, `tops_underbust_fit`,
`bust_width` and `bust_projection` always accept **0 to 1**.
`bottoms_leg_cut_shape` always accepts **−1 to +1**. The result includes `extended:true` for
values outside the normal range and `clamped:true` when the request was adjusted.
As with other sliders, an existing extended value can be written back unchanged.
All zeros leave native meshes in use. For width, depth and girth, positive values
increase the dimension and negative values reduce it.

| Stable key and label | Effect |
| --- | --- |
| `hip_width` | Side-to-side width across the pelvis |
| `hip_depth` | Front-to-back depth at the pelvis |
| `thigh_girth` | Both upper thighs, fading to zero at the knees |
| `thigh_taper` | Add (+) or remove (−) girth near the hip, fading to zero before the knee. Adds to `thigh_girth` |
| `thigh_inner` | Narrow (+) or widen (−) the inner gap symmetrically, fading by mid-thigh. Keeps outer width fixed |
| `thigh_outer` | Widen (+) or narrow (−) the upper outer contour, blending into the pelvis and leaving the inner gap alone |
| `bottoms_hem_fit` | Pull supported shorts openings toward the thigh, from original fit (0) to close fit (1) |
| `bottoms_leg_cut` | Raise both shorts openings along a curve from the existing hem (0) to a fitted sports brief (1) |
| `bottoms_leg_cut_shape` | Bias a nonzero cut from a flatter boy-short edge (−1) through the default curve (0) to a higher outer hip (+1) |
| `tops_fit` | Draw the torso of a stock shirt toward the waist and hips over the waistband, from original fit (0) to close fit (1) |
| `tops_center_fit` | Pull the front panel inward between the bust peaks where the garment bridges the body |
| `tops_underbust_fit` | Take up slack below the bust, fading toward the waist and sides |
| `bust_width` | Widen the front of the upper torso and clothing together, fading out at the center closure |
| `bust_projection` | Add forward depth to the same region independently of width |
| `calf_girth` | Both upper calves, fading out before the ankles |
| `waist_width` | Waist width independent of depth |
| `waist_depth` | Waist depth independent of width |
| `waist_height` | Raise (+) or lower (−) the waistline between the pelvis and lower ribs |
| `waist_curve` | Pinch the sides inward (+) or straighten the taper (−), keeping rib and hip widths fixed |

The two bust controls share a smooth bind-space deformation across skin and clothing.
At full strength, lateral displacement peaks at 25% of the local distance from the midline
and forward displacement at 14% of the distance between chest joints. These are local
limits. Measure the posed silhouette and check garment clearance on each model.

For example, on an installation whose Body tab is named `전신`, the MCP arguments for
`set_param` can be `{"section":"Body","category":"전신","index":"thigh_girth","value":"1.5","extend":true}`.
At zero, omitting `extend` in this example applies 1 and returns `clamped:true`.
With `extend`, a request for 3 applies 2 and returns both flags.
The returned path or numeric index also works. Use `camera` with `action="frame"`,
`region="legs"` and front and side angles to check fit. Use `region="upper"` for the
waistline. Height moves the waist band vertically, including its clothing and any
curve adjustment. It also tapers the moving ring by up to 8% to show the waistline on
straight garments. On stock F00, −1 lowers the band by about 52 mm and +1 raises it by
about 26 mm. Curve alone changes each side by about 13.5 mm at ±1. These are peak
vertex displacements. The narrowest point depends on stock proportions and garment cut.

For a fuller upper leg with close cuffs, try setting `thigh_taper`, `thigh_inner` and
`bottoms_hem_fit` to 1 on Black Cuffed Shorts. The first two also affect garments.
Inner compression preserves the centre plane and does not move either leg joint.
Hem fit changes only the cloth around the opening. It preserves bind-space height and
texture coverage, leaving space for the fabric between vertices. The setting follows
the model across outfit changes. It uses texture alpha and geometry to recognize short
legs on single-material `_Bottoms_` meshes. Skirts, full trousers and shorts built on
other templates such as `_Onepiece_` can leave it inactive. Unusual cutouts and layers
may give a poor fit. Check from several angles after changing outfits.

On Maroon Striped Track Shorts, try `bottoms_hem_fit=1` and `bottoms_leg_cut=0.5`,
then raise the cut to 1. The plugin trims the mesh and fits the new edge to the
thigh even at zero hem fit. The centre seam stays covered and the rear rises
more gradually than the front. At full cut the default outer target is about
9% of the hip-to-knee length below the upper leg joint. At shape +1 the target
is about 7% above the joint. The actual height depends on the panel width, pose
and body settings. The higher curve can reveal the separate stock innerwear.
Reset the cut to 0 to restore the original geometry with the other controls
still applied. Shape alone has no effect.

The cut uses the same short-leg detection as hem fit and needs a centre seam
near the pelvis. Existing fabric texture, skin visibility masks, innerwear and
legwear are preserved. The tested stock shorts retain opaque skin under the
openings. Custom masks that hide skin in this region can leave holes. Check
the front, side and rear after changing presets. Printed cuffs and other texture
details below the new edge are trimmed away.

For a loose T-shirt over shorts, try `waist_width=-1`, `hip_width=1` and
`tops_fit=0.5`, then raise `tops_fit` to 1. The fit fades in below the chest and
preserves the shirt's bind-space height. It uses the outer contour of the shaped body
and worn `_Bottoms_` mesh, including any hem adjustment. The shirt stays untucked.
The setting follows single-material `_Tops_` meshes across preset changes. It
also applies to dresses built from the same mesh type. An empty slot is unaffected.
At 0 the shirt retains its original shape.
Signed body edits can still ease tight spots on the covered waistband inward where
there is room above the skin. Leave the native shirt sliders at their defaults for
this example. Negative native sliders, closed hems, layered outfits, transparent
panels and poses can still produce intersections.

To shape a bodice, start with both chest controls at 0. Try `tops_center_fit=0.5`
and then `tops_underbust_fit=0.35`. They work independently of `tops_fit` and affect
only the fabric of single-material `_Tops_` meshes, including the stock Black Maid
Dress with Apron. Both controls preserve the skin, neckline cut, masks, UVs and
weights. They do not expose covered skin. The amount of movement depends on available
space and mesh density. Check the front, profile and oblique views for stretched
trim, seams and clipping. Use these controls before making fingerprinted garment
edits, since changing the base shape can invalidate those edits.

The controls are plugin additions. Values travel in the model's `.vroid` file and survive
stock preset changes. The plugin is required to see them in the editor and to bake them
through `vrm_export` in either format. The exported VRM needs no plugin. The settings
act on the stock body and clothing together, preserve the existing masks and leave joint
transforms and spring colliders unchanged. Check layered garments and animated clearance
separately. Existing garment intersections can remain visible. Overdrive and combined
extremes can stretch textures or cause clipping.

### Colors as parameters

- **Outfit** exposes worn materials through `enter` and `set_param` at `Outfit/<category>/<material>/Main Color` and `.../Shade Color` where local overrides exist. Stock socks share skin and expose `Overlay/Shade Color` after `texture_prepare` creates a single visible full-opacity sock layer. Its initial `null` inherits body shading. The masked shade requires the plugin for preview and export.

- **Eyes (Iris)** — three separate color parameters (`Both`, `R Eye`, `L Eye`). `Both` changes both;
  `R`/`L` change one side (enables heterochromia). Verified by `eyetest`.
- **Hair** — two global colors, `Main` and `Highlight` (Emission), on Hairstyle tabs except
  `Base Hair`. The value is shared, so the path is tab-agnostic: `Hairstyle/Main`,
  `Hairstyle/Emission` (returned in `globals`), settable from any non-Base tab. The color panel
  requires the Level-0 preset `Hairstyle Sets`; while it is active the globals are available on any
  non-Base tab. The section has no numeric parameters. `Base Hair` has its own single color,
  `Hairstyle/Base Hair/Main Color`; the globals do not apply to it.
- **Skin** — the base color (Color/Dark/Light) is one value shared across `FaceSkin`/`BodySkin`/
  `NoseLighting`/`Eyelid`; it is returned once in `globals` as `Skin/Color`, `Skin/Dark Color`,
  `Skin/Light Color`, addressable from any of those tabs, with no per-group duplicates.

Stock selection uses `Presets` (`SelectedItemGroup=Preset`). `custom_item_list(section, category)`
provides read-only installed-item discovery and reports item/group identity, revision, name and
selection state. It switches section but does not select an item. Custom-item import/apply remain
unsupported; each response explicitly reports this limit.

## Hair mesh bridge

Install the [single-file Blender add-on](../tools/garment-bridge/vroid_garment.py) version
1.3 or later alongside the matching app plugin. Both processes must have access to the same
workspace and the local MCP endpoint on port 17891. Start with a model wearing Base Hair.
In Blender Object Mode open **N → VRoid → Hair Mesh**.

1. **Pull editable hair** adds a new collection with native hair meshes, a wire face and any
   saved generated locks in head-local space. Native objects use their original vertex IDs
   and UVs. Keep topology and UVs intact. Use only vertex moves or object transforms, up to
   250 mm cumulative displacement per vertex. The app retains the original materials,
   skinning and hair rig. The editor's native brush guides remain unchanged.
2. **Generate locks** creates a new editable Blender mesh. Choose temple locks, back fan,
   fringe or ponytail, then adjust count, drop, width, curl, sweep, seed and color. The panel
   estimates triangles from length segments and cross-section sides. Keep the `.blend`
   for separate bundles. All selected generated bundles share one opaque texture and replace
   the complete generated layer. Select them together. Sending only native strands preserves
   the generated layer. Unselected native patches stay intact.
3. **Live sync selected hair** sends changed geometry after about 350 ms of idle time in
   Object or Edit Mode. **Preview selected hair** sends once. **Follow VRoid in new mirror**
   checks session, revision and preview changes at roughly 650 ms intervals, rebuilding a
   separate non-selectable geometry preview. Choose one direction at a time. Follow tracks
   mesh state, not per-frame hair physics or material changes. Editable copies are never
   automatically replaced. Stop and reconnect after a model switch. Pull again if the
   underlying strands changed. Calls are synchronous and large meshes can pause Blender.
4. Stop live sync, preview the final selection, then **Commit hair preview** or **Discard
   hair preview**. A native rebuild discards a draft. **Remove saved hair edits** removes
   the whole hair mesh package. Commit and remove create a checkpoint and change the
   current save path. **Save As** a new file immediately. Reopening requires the plugin.
   The package shares the BodySkin carrier with custom clothing under a separate key.
   Back up before switching presets. A changed scalp or strand can invalidate the package.
   Restore the matching preset or remove stale edits.

Generated locks follow the head in the editor. After the app finishes writing a VRM 0.x or
1.0 file, MCP `vrm_export` can add spring bones to committed locks, including those in
existing plugin saves. The stock export dialog and the Blender mirror do not run this step.
Native hair physics and fitted clothing keep their original bindings.

The exporter identifies separate tubes by connectivity and UV rings. Preserve the generator's
UV seam and root-to-tip mapping. The first 53% of the UV span follows the head. A lock needs
at least 9 rings and 9 cm from the anchor to the tip. Short or unrecognized components stay
rigid. Nearby paths share up to 12 chains with four weighted joints and one endpoint each.
Each chain uses available head and neck collider groups and six shared spheres attached to
the upper arms, upper chest and chest. The spheres approximate the body. Test turns and
stops in the target runtime, especially with thick collars or equipment.

For a regression check, export the same long-haired avatar twice with identical metadata
and settings except for `hair_physics`. Run
`python tools/engine-handoff/check_hair_springs.py off.vrm auto.vrm` with NumPy installed.
The check covers rest transforms, skin weights, collider references, preservation of native
springs and unchanged binary data outside eligible hair rows.

### Hair mesh tools

- `hair_mesh_status()` returns `session`, `revision`, nullable `preview` and `saved` digests,
  `active`, `error`, `edited_layers` and `generated_vertices`.
- `hair_mesh_reference()` adds `path` and `omitted` (ambiguous identical geometry).
  The workspace JSON contains a `scalp` fingerprint, head-local `face`, original `layers`
  with stable geometry IDs and the `current` package. Native edits use the unpatched
  layer as their origin. Positions use app XYZ in metres. Blender swaps Y/Z and reverses
  winding. The face is a reference from the current pose.
- `hair_mesh_preview(session,expected_revision,preview,input_path)` takes regular workspace
  JSON up to 24 MiB. Include `scalp` and `edits`, an array of objects with `source` (layer ID),
  `indices` and corresponding head-space XYZ `offsets`. Optional generated geometry uses
  `vertices`, `uv`, flat triangle indices in `triangles` and an 8-bit RGBA base64 `png`.
  Limits are 60,000 split vertices, 120,000 triangles, 2 m from the head pivot and 65,535
  vertices including the scalp. Supply the latest preview digest or the literal `none`.
- `hair_mesh_cancel`, `hair_mesh_commit` and `hair_mesh_remove` require the same three tokens
  without a path. Commit and remove return `checkpoint_path` and `stable_preview_hash`.
  Resolve all drafts before VRM export.

Run with a dedicated app at its menu and a new directory. An optional second argument
points to a saved brush-hair fixture with Base Hair and no previous hair mesh package.

```sh
blender --background --factory-startup --python-exit-code 1 --python tools/garment-bridge/test_hair_blender.py -- run/qa/hair-live
```

## Hair geometry

Experimental brush-strand point editing, verified on a stock front-hair preset in 2.14.0.
This is separate from the hairstyle preset/color interface. MCP point tools do not generate a
hairstyle from an image, add strands, edit guides, or change procedural-hair parameters. Additional
raw commands below expose bounded brush-group width and per-strand width profiles.

| Tool | Arguments (also raw-protocol order) | Result |
|---|---|---|
| `hair_list` | none | `groups` with engine group/transferable IDs, group type, brush/procedural kind, visibility and `strands`; current `revision`, `workspace_root`, `max_delta` |
| `hair_get` | `strand_id` | indexed `points` with position/normal/UV, revision, `geometry_sha256`, guide-origin matrix, move capability |
| `hair_move_point` | `strand_id,point_index,dx,dy,dz,expected_revision` | verified revision/hash, point index, backup ID/path, stable preview hash |
| `hair_restore` | `backup_id,expected_revision` | same mutation result; also backs up the current point edit |

Additional character controls are experimental **raw TCP commands only**, absent from MCP
`tools/list`. Use them on a saved copy. Their positional arguments are:

| Command | Arguments | Behavior |
|---|---|---|
| `hair_visibility` | `strand_id true\|false expected_revision` | Stock strand visibility command; native read-back, rebuild and stable-frame verification. Geometry is retained. |
| `hair_mirror_front` | `expected_revision` | Mirrors each current front brush group through the stock flip command. |
| `hair_offset_front` | `dx expected_revision` | Offsets each front brush group along native guide X; finite nonzero `abs(dx)<=0.15`, resulting offset bounded to `abs(x)<=0.3`. |
| `hair_offset_group` | `engine_group_id dx expected_revision` | Same offset for one current front brush group. |
| `hair_scale_back` | `factor expected_revision` | Multiplies guide height for back brush groups whose **current** height is at least 0.6. Factor 0.5..2.5; resulting height 0.02..4 native units. Short crown guides are excluded. |
| `hair_group_width` | `engine_group_id width expected_revision` | Sets one current front or back brush group's native width scale to 0.05..4 through its parameter history command. Strand overrides remain intact. |
| `hair_profile` | `strand_id x:y,x:y,... expected_revision` | Sets one brush strand's native width curve using `SetHairStrandCurveCommand`. Accepts 2..16 pairs, strictly increasing X in 0..1, Y in 0..1.5, and endpoints `0:0` and `1:0`. |
| `hair_smooth` | `strand_id expected_revision` | Runs `SmoothBrushHairStrandsCommand` on one brush strand. Saves a whole-model checkpoint first, waits for model readiness and stable frames, and returns old/new geometry hashes and point counts. Native smoothing may resample points and change their normals/UVs; re-read points before further edits. |
| `expression_list` | none | Native expression category keys, ordered parts, physical parameter keys, values/ranges and current revision. |
| `expression_set` | `category_key part_index physical_key value expected_revision` | Sets a saved expression parameter through its native view model. Finite value, native range, exact revision, completed rebuild and value read-back are required. |
| `expression_preview` | `category_key` or `reset` | Shows the selected expression in the face editor, or resets temporary mesh weights. Does not rewrite saved expression values. Requires three identical nonempty frames. |

Expression part indices come from the current `expression_list`; do not assume a physical key
occurs in only one part. The native Fem/Masc parts can have different shapes. Changing saved
settings and displaying their expression are separate operations: select a preview explicitly,
including after reopening. `reset` resets the temporary preview, not the saved Neutral mapping.
`expression_set` does not create an automatic checkpoint or promise rollback on a rebuild failure;
save a `.vroid` before a sequence of expression edits.

Group mirror/offset/scale operations save a unique full-model checkpoint before editing. The
checkpoint changes the active save path. Results include `groups_modified`, `checkpoint_path`,
`revision` and a stable preview hash. Group operations are sequential and **not atomic**; on
failure inspect the reported count and reopen the checkpoint to recover. They invalidate hair
handles and point backups; enumerate again. Scale selection depends on current guide height,
so a reciprocal scale is not guaranteed to target the same groups after crossing the 0.6 threshold.
Scaling all crown guides can create spikes. These controls do not solve collisions, guide fitting,
accessory construction or reference reconstruction. Native offset/guide callbacks stay rooted for
history/undo and are capped at 256/128 callbacks per app process; restart after saving if reached.
Native group operations can reproject control points and normals. Applying an opposite offset
or reciprocal scale is not an exact restore contract; recover through the full-model checkpoint.

Width and profile edits save a unique whole-model checkpoint before mutation and require a
completed model rebuild, native read-back and three identical nonempty preview frames. Recover
from their returned checkpoint if verification fails; these operations do not provide an atomic
rollback. Width setters invalidate hair handles; enumerate again. Width-profile editing retains
control points and their normals/UVs. `hair_get.native_parameters` exposes the native strand
width override, width-curve ID and `width_curve_points`; a null override is distinct from zero.
`hair_list` also reports group `thickness_scale`, `division_count` and `cross_section` for inspection.
The curve controls ribbon width along its length, not its 3D trajectory. Width/profile controls
were live-tested for unchanged other strands, input guards, render change, exact width restoration
and save/reopen persistence; see `tools/api-tests/hair_width_tests.py`. Group-width parameter
callbacks are retained for native history and capped at 128 per app process.

Native smoothing is a separate operation from position-only point edits. Its numerical result is
owned by the app; it does not preserve the old point count or indices and does not promise a
particular artist-facing curve. Successful execution requires a completed rebuild, unchanged
revision during verification and three identical nonempty frames. Recover through the returned
checkpoint on an error; it does not perform a blind history undo. Review the strand's new shape
and depth in several views before saving. The studied three 8-point inner-hair strands were each
resampled to 6 points; other strands, group settings and visibility remained unchanged.

Native hair appearance is also available through MCP and the raw command channel:

| Command/tool | Arguments | Behavior |
|---|---|---|
| `hair_appearance` | none | Global hair `outline_width`, current shared material IDs, native parameters, `blend`, texture slots (`key`, `image_id`, `editable`) and revision. |
| `hair_material_set` | `material_id key value expected_revision` | Set `Color`, `ShadeColor`, `OutlineColor` (RGB as below) or `NormalMapWeight` (finite 0..1). Pass `value` as a string. |
| `hair_texture_prepare` | `material_id expected_revision` | Prepare the shared hair material's images for native raster editing. Returns `editable_keys` on conversion. Already prepared materials return `changed:false`. |
| `hair_material_copy` | `material_id mode expected_revision` | Duplicate one shared material. Use `keep` to retain settings, `blend` for depth-writing transparency, or `outline` to add an editable width map. Returns the new `material_id`. Assign it to a group before saving. |
| `hair_group_material` | `group_id material_id expected_revision` | Assign an existing material to a single current brush group from `hair_list`. Requires at most 64 nonempty brush groups. Leaves individual strand overrides intact. |
| `hair_outline` | `width expected_revision` | Sets only global hair outline width through `ModifyGlobalParametersCommand`; the API conservatively accepts 0..1. |
| `hair_outline_color` | `material_id color expected_revision` | Sets the current shared hair material's `OutlineColor` through `SetMaterialColorCommand`. Color uses `#RRGGBB` or three 0..1 components. |
| `hair_body_probe` | none | Read-only world-space triangle export of active renderers under the current avatar root, with the head transform, model path and revision. Writes a unique JSON under `workspace_root/hair-probes`. |

The appearance setters, preparation and copy require an exact current revision, save a whole-model checkpoint, wait for the
model rebuild and verify native readback plus three identical nonempty frames. Equal values are
no-ops. Width and color are separate operations; a sequence is not atomic. Checkpoint creation
changes the active save path. Reopen the reported checkpoint after verification failure. Width
callbacks remain rooted for native history and are capped at 128 per app process. Start with a
small width and inspect multiple views: every native hair ribbon can receive a contour, including
overlapping or hidden layers. These controls preserve native hair geometry and other material
parameters, and persist when saving/reopening the model. Group assignments have a separate limit
of 128 callbacks per process. Inspect `hair_list` → `native_parameters.material_id` and `hair_get` →
`native_parameters.material_id_override` on brush hair to check which material controls a lock.
Outline color is per material. Global width sets the scale across native hair. Custom face-bridge additions have their
own materials and do not inherit native hair outlines. The dedicated fixture harness is
`tools/api-tests/hair_appearance_tests.py`.

For a fringe, prepare the original, copy with `blend`, assign only the intended groups and
list targets again. Import an RGBA main map with `alpha_mode=replace` on **the copy**. The
alpha channel sets opacity along each ribbon, including areas away from the eyes. Existing
face materials are untouched. The plugin marks the new material's BlendMode value and restores
queue 4001 when the app builds its material graph. Keep the plugin installed for that draw
order on reopen and during export. VRM 0.x contains the resulting MToon settings and pixels.
VRM 1.0 retained the maps and transparent ZWrite but reported a queue offset of zero on the
tested model. Other viewers may remap queues or handle overlapping transparent surfaces differently.

For variable line weight, use `mode=outline` on a prepared source with an editable emission
image and no width map. This preserves blending on a blended source. The new material's
`OutlineWidthTexture` starts as an independent copy of the emission raster without its
modifiers. Replace the pixels via `texture_import` before assigning the material. Use an
opaque grayscale map, white for full width and darker values to thin the line along a lock.
Very small widths can produce discontinuous subpixel lines. The original remains available.
Run `tools/api-tests/hair_material_tests.py` on an open, prepared brush fixture with an
assigned blended width-map material to check discovery, guards and idempotence.

`hair_body_probe` bakes temporary copies of active skinned meshes and reads active static mesh
filters without replacing source meshes or materials. It fails above 350000 vertices or 1500000
triangle indices. Each renderer includes one `uv` pair per vertex for source-specific texture
fitting. Positions describe the current editor pose; body collision and coverage analysis
must distinguish hair, skin and clothing through the returned names/materials and use triangles,
not renderer bounds. Native guide-origin matrices alone are not world-space transforms. The probe
also returns the head local-to-world matrix and `rig_bones` (`J_Bip_*` names and local-to-world
matrices) for source-specific coordinate calibration and accessory fitting. Back-group
width isolation, exact restoration and the probe's read-only contract are exercised by
`tools/api-tests/hair_back_tests.py`.

Enumerate IDs first. They last through repeated lists and point moves but expire on model/context
or preset/group replacement. Check `move_supported`; procedural strands are read-only. IDs identify
engine elements, not semantic parts such as bangs. Listing is limited to 1024 groups/4096 strands;
reading is limited to 2048 control points per strand. Excessive models error without truncation.

Movement is a **relative offset in native control-point coordinates**, not screen pixels or a
world-space guarantee. Vector magnitude must be between 0.000001 and 0.05 inclusive, with finite
values and a resulting native position magnitude <= 10. Index zero is locked to preserve the root.
Offsets below point precision are rejected. Normals, UVs and all other control points are preserved.
The guide-origin matrix is diagnostic; do not assume it alone defines a world-space conversion.
Bounds are conservative API limits, not engine slider ranges. These guards do not detect scalp
penetration, self-intersection or aesthetically poor bends; inspect multiple views.

Both mutations require the exact current revision from `hair_get`. A stock history command and
pending-history flush perform the edit, followed by a completed model rebuild, exact full-strand
read-back, three identical nonempty preview frames, and a final revision/read-back check.
No manual GUI dragging or direct model writes are used. Success does not guarantee a visible
change if the chosen point is occluded; external acceptance tests separately verify changed renders.

Before mutation a unique diagnostic JSON is written under `texture_workspace/hair-backups/`.
It records original and intended full point arrays/hashes plus engine identities. Live restore
uses the in-memory snapshot and requires that the entire strand still matches its recorded result;
restore newer edits first. It never performs a blind global undo. Backup IDs expire with the session;
JSON files remain for inspection, but there is no JSON import/recovery tool. At most 128 snapshots
are retained per session. Save a separate `.vroid` checkpoint before a series of edits.

Preflight errors include `STALE_HAIR_TARGET`, `STALE_HAIR_REVISION`, `INVALID_HAIR_POINT`,
`INVALID_HAIR_DELTA`, `HAIR_NOT_SUPPORTED`, and `HAIR_LIMIT`. Mutation failures return error text
containing JSON with `error`, `rollback_applied`, `rollback_error`, `backup_id`, and `backup_path`.
Rollback is attempted only when revision and geometry still match; it verifies restored data.
Concurrent changes, process loss, or native hangs can prevent recovery. A lost HTTP response is
an unknown outcome, not proof of failure; inspect state and geometry before retrying.

**Rendering requirement:** a stock hair fixture exhibited persistent pixel flicker with MSAA 4.
The prepared development app uses `msaa_samples:1`, `render_scale:2`; this produced exact stable
frames. Change the servers JSON and restart to apply. Unstable previews fail with a rollback attempt;
the implementation does not weaken the three-frame equality requirement or change render settings
silently. See [hair implementation findings](hair-editing-plan.md).

## Garment mesh editing

Use the [Blender add-on](../tools/garment-bridge/vroid_garment.py) or call these tools directly.
Open a model and finish native body and clothing fit adjustments first. All coordinates are
renderer-local **bind space in metres**, after the plugin's fit operations and before skinning.
These are geometric surfaces including alpha-hidden fabric. Body is a reference only.

1. `garment_list()` returns `revision`, `session`, `items`, `stored_targets`, and `error`.
   Use an editable item's **target** as the `group` argument. The short names `Tops`, `Bottoms`
   and `Shoes` also work for single layers. Repeated material names are common. The layer token
   includes a hash of base positions, UVs and ordered submesh indices. Indistinguishable layers
   are refused. Stock body-composited socks, Face Bridge additions and arbitrary external meshes
   are outside this tool's scope.
2. `garment_export(group)` returns `path`, `group` (resolved token), `revision`, `session`,
   `source` (current geometry hash) and vertex count. The new JSON under
   `workspace_root/garments` includes `mesh` and optional `body`, each with `vertices`
   (XYZ triples), `uv` (pairs) and flat `triangles` (zero-based triples). Unity XYZ maps to
   Blender XZY, with reversed winding.
3. Pick one edit method, using the export's revision and identifiers without modification.
   - `garment_brush(group,expected_revision,session,source,vertex,radius,dx,dy,dz)`
     displaces points around one vertex. The multiplier is `t²(3−2t)` where
     `t=max(0,1−distance/radius)`. Radius is in (0,1] m. The sphere can reach the opposite
     side of thin fabric. Use a sparse patch when this is undesirable.
   - `garment_apply(group,expected_revision,input_path)` reads a regular workspace JSON file
     up to 8 MiB. Supply `session`, `source`, `indices` and `offsets`. Pair each unique
     zero-based vertex index with one incremental XYZ triple in metres. No full mesh import.
     Up to 100,000 entries per layer, 64 layers and 8 MiB per embedded stack. Each displacement
     and its cumulative length must be finite and at most 0.25 m. A nondegenerate triangle
     that reverses, turns at least 90 degrees or loses more than 99% of its area is rejected.
4. `garment_restore(group,expected_revision)` removes the entire stored edit for one layer.
   Use a full token from `stored_targets` to remove a stale edit. Always relist after changes.

Example with an MCP client's keyword-based call function:

```python
layer = next(x for x in call("garment_list")["items"] if x["editable"])
snap = call("garment_export", group=layer["target"])
result = call("garment_brush", group=snap["group"], expected_revision=snap["revision"],
              session=snap["session"], source=snap["source"], vertex=0, radius=0.08,
              dx=0, dy=0.002, dz=0)
```

Mutations first save a whole-model checkpoint, **changing the active save path**. Use Save As
to another file to preserve it. They commit through native clothing history, wait for a rebuild,
check storage and three stable preview frames, and return the new revision, checkpoint path,
stable preview hash, group, embedded flag and submitted vertex count (null for restore).
If post-commit verification fails, reopen the reported checkpoint. Inspect multiple views.
Hidden fabric or an overlay can obscure a real edit. No collision solver runs.

Each clothing group stores offsets together on one active transferable. Replacing the carrier
can remove that group's edits. A different base mesh can make a patch stale, disabling direct
edits until the source is restored or stale patches are removed. Back up before changing presets.
The plugin is required to reconstruct the saved edits on reopen. `vrm_export` applies them
to the builder mesh. VRM 0.x and 1.0 were checked on the stock female T-shirt. The separate
Face Bridge still requires its own handoff.

### Blender workflow

Install the single Python file via Preferences → Add-ons → Install from Disk and enable
**VRoid Garment Bridge**. The add-on connects to the local default MCP endpoint on port 17891
and reads its workspace directly. In Object Mode, open **N → VRoid → Refresh layers** and click
one layer. Edit the garment in Edit Mode, return to Object Mode and choose **Send edit to VRoid**.
Sending is explicit and synchronous. It checks the source, topology, UVs and vertex IDs, then
compares the new bind positions with the Blender mesh to within 2 micrometres. Keep the object
transform at identity. Avoid modifiers, shape keys, remeshing, or deleting the vertex ID attribute.
Scene materials and the wire body are not sent. After reopening a saved pair, refresh and use
**Reconnect matching layer** to rebind to the same source. If the source changed, pull again.

Run the integration test only with a dedicated prepared app at its model menu. It creates a stock
model, edits it via Blender and MCP, runs negative tests, saves/reopens and restores, and leaves
the app at its menu. Use a new output directory.

```sh
blender --background --factory-startup --python-exit-code 1 --python tools/garment-bridge/test_live_blender.py -- run/qa/garment-live
```

## Custom outfits

The same [Blender add-on](../tools/garment-bridge/vroid_garment.py) can create a new
skinned layer with arbitrary topology. Stock clothing stays on the model. Keep the original
`.blend` for editing. The app stores one multipart outfit per active BodySkin carrier.

1. Open a model in the prepared app. In Blender Object Mode choose **N → VRoid → Custom
   Outfit → Load body reference** to load a wire body in metres. **Connect / refresh**
   gets the same bind data without adding an object. Previously loaded wires are static.
2. Select all clothing meshes for this outfit. **Preview selected meshes** submits their
   evaluated geometry, including modifiers, world transforms, split normals and active UVs.
   Use an opaque Principled Base Color or an Image Texture wired directly to that input
   (loaded RGBA, up to 4 megapixels per image). Bake complex shaders first.
3. **Live sync selected** watches those objects across Object and Edit Mode. After about
   350 ms of idle time the add-on synchronously submits changed geometry and materials.
   Large meshes can pause Blender. **Stop live sync** leaves the last preview in place.
   Preview once more after any unsent edits. **Discard preview** restores the saved outfit.
4. Review intersecting triangle counts and approximate near-inside vertices. **Push out
   near body (3 mm)** is an explicit undoable Blender edit for local single-user base meshes
   without modifiers or shape keys. It moves points within 20 mm of the nearest body surface
   towards 3 mm outside. Preview again. This checks only the bind body. Folds, nearby limbs,
   other clothing, deep intersections and motion still need manual inspection.
5. **Commit preview** or **Replace saved outfit** applies the last preview in one history
   command. **Remove saved outfit** clears the layer. Both save a whole-model checkpoint
   first and change the app's save path. **Save As** a new file immediately to preserve the
   checkpoint. Reopening requires this plugin. Use MCP `vrm_export` for VRM 0.x or 1.0.

Rebuilding the avatar discards pending previews. Body geometry changes can invalidate the
saved fingerprint. Reconnect, refit and replace the outfit, or remove it. Replacing the
BodySkin carrier can drop the saved package entirely. Keep a backup before switching presets.

### Spring panels

Use Blender add-on 1.4 or later with a matching plugin. In **N → VRoid → Custom Outfit**,
connect, stop live sync and choose **Spring skirt** (closed) or **Coat tails** (open front).
Set length, flare, pleat depth and the coat opening. The generator adds a lower panel only.
Select the underlayer and any other outfit parts you want to keep along with the panel.
Preview, commit and **Save As**. The editor shows ordinary body skinning. Only MCP
`vrm_export` creates the moving rig in the exported VRM. Re-export after changing a panel.

Edit vertex positions and the texture while keeping the smooth grid, one material per
panel, the seam and original active UVs. Avoid modifiers, cuts, hard edges and repacking.
The add-on tags a separate part with `hem` set to `skirt` or `coat`. Untagged pieces
retain their normal skinning. Open panels use 13 chains with independent edges. Closed
panels use 12 with interpolation across the seam. Each chain has four weighted joints
and a tip. A narrow waistband follows the hips. Twenty-two shared spheres follow the
hips, thighs and calves. These approximate the body and do not model fabric self-contact.
Invalid tagged export geometry raises `VRM_EXPORT_CLOTH`. Use `outfit_physics="off"`
to export with regular body weights while repairing the Blender source.

#### Motion inspection and correction

From the repository root, install the pinned dependencies once using Node.js 22+ and npm.
The last path is optional. Omit it for inspection alone. Use new output paths.

```sh
npm ci --prefix tools/cloth-motion --ignore-scripts
node tools/cloth-motion/check.mjs input.vrm report.json candidate.vrm
```

The offline tool runs three-vrm spring physics at 60 Hz and samples every third frame
across bind, walking, running, sitting and a kick on each side. It checks the skinned
panel triangles against visible non-hair body and underlayer primitives in the same
exported mesh. Counts represent unique intersecting panel triangles per sample, summed
over 106 samples. Reports include the worst frame and zero-based primitive triangle IDs
for each motion. They do not measure depth, containment, panel-to-panel collision or
intersections between samples. Compare scores only on the same mesh and motion suite.

When a candidate path is supplied, the tool tries seven combinations of collision radius
and stiffness on generated cloth chains only. It writes a separate VRM only when total
intersections decrease without raising any motion's total or peak. The input, mesh data,
native springs, generated hair and saved project stay unchanged. Inspect the resulting
silhouette and residual intersections in the target runtime, especially during high kicks.

### Body Fit

In Blender add-on 1.2, use **N → VRoid → Body Fit**. Connect to the prepared app with an
open model. Save a separate copy and clear any interfering stock clothing on that copy.
The add-on leaves existing wardrobe layers intact. Fit uses the body renderer only.
Separate hands, feet and head meshes are outside its scope.

1. Choose **Suit**, **Top** or **Leggings**, set regional clearances (0.5–30 mm), and click
   **Create fitted mesh**. The joint-based cuts are starting points. For precise boundaries
   choose **Selected body faces → Pick faces on body copy**, select faces in Edit Mode
   and click **Create fitted mesh**. The copy is hidden after extraction.
2. The new object uses body UVs and vertex IDs. Assign your own opaque material. Change
   regional values, then **Refit to current body** in Object Mode. For individual areas
   use **Set selected** or **Reset selected** in Edit Mode. Overrides follow coincident
   seam vertices. Refitting recomputes all positions, replacing manual sculpt edits.
   Delete faces to trim. Use **Detach for free editing** before changing topology or
   adding modifiers. Detached meshes use nearest-surface weights and cannot mask skin.
3. Optionally enable **Hide covered skin** for all linked pieces in the submission.
   **Preview selected meshes** refreshes the mask. The plugin matches oriented source
   triangles, rejects inverted or distant coverage and leaves a ring at uncovered faces.
   It filters body indices on a temporary mesh and during MCP export. Source body data
   remains intact. Check openings, UV seams, other clothing and extreme poses manually.
4. **Check displayed outfit in 7 poses** stops live sync and checks the last displayed
   preview or committed garment. The panel counts intersecting garment triangles against
   unmasked skin and against all body faces. The test uses linear blend skinning with the
   displayed weights, bind pivots and fixed joint rotations for bind, left/right walk,
   left/right run, seated and raised-arm samples. These are discrete approximations.
   It does not simulate cloth, garment self-contact, motion between samples or gameplay
   animation clips. Zero unmasked crossings can coexist with covered intersections.
5. In add-on 1.5, **Correct in 7 poses on copy** stops live sync and works on the active
   linked Body Fit object in Object Mode. Use an unsculpted local mesh with its original
   fit IDs. The solver tries regional changes of up to 3 mm along the body normals, with
   a two-ring falloff, matching seam offsets and a bind triangle orientation/area check.
   It counts crossings against **all** body faces, independent of the skin mask. It
   creates a separate object only if the sum decreases without increasing any pose count.
   The original is hidden locally and can be unhidden. The copy stores clearance overrides
   and the initial counts in `fit_crossings_before` and `fit_crossings_after` (bind, walk
   L/R, run L/R, sit, arms up). These counts describe the solve, not subsequent edits.
   Preview the selected copy, include other outfit pieces as needed and repeat step 4.
   The app preview does not change until you send. This produces one static fit and
   cannot guarantee clearance during animation or repair body self-intersections.
6. Commit in **Custom Outfit**, then **Save As**. After a compatible body change,
   **Connect / refresh**, select the original Blender object, refit, preview and replace.
   A different triangle layout requires a new fitted mesh. Keep a copy before replacing
   BodySkin. The same checkpoint and persistence rules apply to fitted and free outfits.

Run the fitted workflow test with a dedicated app at its menu and a new directory.

```sh
blender --background --factory-startup --python-exit-code 1 --python tools/garment-bridge/test_fit_blender.py -- run/qa/fit-live
```

### MCP contract

- `outfit_status()` returns `session`, `revision`, nullable SHA-256 digests `saved` and
  `preview`, `active`, `error`, and counts `vertices`, `multi_weight`, `linked_vertices`
  and `hidden_faces` for the displayed layer.
- `outfit_reference()` adds `body` (bind mesh fingerprint) and `path` pointing to a new JSON
  file under `workspace_root/garments` with `body`, XYZ `vertices`, flat `triangles`, `uv`,
  four `joints` and `weights` per vertex, and `rig` (name, bind pivot and child-to-root
  humanoid chain per bone). This always returns the complete unmasked body.
- `outfit_probe(session,expected_revision,preview)` returns `body` and a workspace `path`
  containing the displayed `garment` (vertices, triangles, joints and weights) and
  `hidden_faces` (zero-based body triangle numbers). The add-on consumes this temporary file.
- `outfit_preview(session,expected_revision,preview,input_path)` validates a regular workspace
  JSON file, binds the mesh and returns status. Pass the latest preview digest or the
  literal string `none` when absent. No history entry or checkpoint is made.
- `outfit_cancel(session,expected_revision,preview)`, `outfit_commit(session,expected_revision,preview)`
  and `outfit_remove(session,expected_revision,preview)` require the same current tokens.
  Commit and remove also return `checkpoint_path` and `stable_preview_hash`. Remove and
  VRM export require no pending preview. Export verifies skinned part index counts in the GLB.

Use the add-on's `outfit_data` as the reference encoder. The JSON package is limited to
24 MiB. It includes the reference `body` digest and equal-length arrays of `vertices` and
`normals` (XYZ in app bind space, Y up), `uv` (pairs), `anchors` (zero-based body triangle
numbers) and `bary` (three nonnegative weights in body triangle order summing to one).
The app interpolates the body's bone influences at each anchor, smooths loose panels and
normalizes up to four weights per vertex. The `parts` array contains one object per material
with flat zero-based `triangles` and a base64 `png` (8-bit RGBA). Limits are 65,000 split
vertices, 200,000 triangles, 16 materials and 16 megapixels total. Stay within 1 m of the body.

An optional `source_vertices` array supplies a body vertex ID per split garment vertex
or −1 for free pieces. Each face must be entirely free or match a source triangle with
the same winding. Linked vertices must be within 50 mm of the matching body vertex and
use its exact weights. Optional `hide_covered` defaults to false. Only outward-facing
matching triangles with all offsets within 31 mm qualify for masking.

Run with a dedicated app at the model menu and a fresh output directory. This test creates
a pleated skirt, exercises live sync and clearance, checks persistence, inspects both VRMs
and removes the outfit.

```sh
blender --background --factory-startup --python-exit-code 1 --python tools/garment-bridge/test_outfit_blender.py -- run/qa/outfit-live
```

## Editable textures

These tools operate on the current model's editable raster layers. They cover active
leaf-transferable images and prepared shared hair images in the base collection. The engine
group type determines the section for leaf transferables. Shared hair targets use
`section=Hairstyle`, `group_type=SharedHairMaterial` and supply `material_id` and `keys`.
`MainTexture` and `ShadeTexture` can share one raster. `EmissionMapTexture` is the highlight.
The observed normal map remained embedded after preparation. Use `NormalMapWeight` for strength.
After hair preparation or copying, refresh `texture_targets` and `texture_layers` before I/O.

| Tool | Arguments | Result |
|---|---|---|
| `texture_targets` | optional `section` | `{targets:[{target_id,section,group_type,image_id,width,height,revision,uv_guide_path}],workspace_root,revision}` |
| `texture_prepare` | `group_type,expected_revision` | `{ok,revision,checkpoint_path,targets}`; no-op also returns `already_prepared:true` |
| `texture_layers` | `target_id` | `{target_id,layers:[{layer_id,order,name,visible,opacity,width,height,editable}],revision}` |
| `texture_layer_info` | `target_id,layer_id` | dimensions, PNG `sha256`, raw RGBA `pixel_sha256`, current `revision` |
| `texture_export` | `target_id,layer_id,output_path` | same metadata plus `texture_path`; creates a new PNG |
| `texture_project` | `target_id,layer_id,input_path,output_path,expected_revision,mapping` | [Reference projection](#reference-projection) to a new PNG without editing the model |
| `texture_import` | `target_id,layer_id,input_path,expected_revision,[alpha_mode]` | `{ok,target_id,layer_id,revision,backup_id,backup_path,pixel_sha256,alpha_mode,model_ready,stable_preview_hash}` |
| `texture_restore` | `backup_id,expected_revision` | same as import; backs up the current layer before restoring |

The same argument order is used by the raw protocol. All calls use the existing main-thread queue.
`texture_prepare` accepts `TransferableGroupType.N00.Level1.FacePaint`, `.Tops`, `.Bottoms`,
`.Onepiece`, `.Socks` and `.BodySkin` with a nonempty active preset. All six use the same prefix.
For BodySkin, only `Level1BodySkin_MainImage` is converted. Leave the normal map in its original
format to preserve lighting. Use `texture_targets(section="Body")` after preparation. A stock
grayscale layer controls tonal variation under the existing skin tint. Keep its alpha intact.
Some stock images are assets rather than editable raster layers,
so they are absent from `texture_targets` until prepared. The command uses engine-declared image
keys and the stock `BeginAdvancedEditCommand.OverlayInput` / `SimpleTextureKey` conversion. It
uses `BeginClothingAdvancedEditCommand` for clothing, including its body-mask images. The
FacePaint conversion does not recolor or bake skin tint. It saves a unique `.vroid` under `texture_workspace/preparation/`
before conversion, waits for model rebuild, verifies revision and discovery, and invalidates all
texture IDs. **The checkpoint save changes the current model's save path**; explicitly save-as
to a new output after editing. Preparation itself does not require stable render equality; the
acceptance harness verifies unchanged stable renders and exact contents of existing layers.

Already prepared images are a no-op with unchanged revision, no checkpoint and no ID invalidation.
Missing presets, unsupported groups and stale revisions fail before conversion. Errors after
conversion begins include `checkpoint_path`; preparation is not automatically reversed. Inspect
state before further work, or return to the menu and open the checkpoint to recover the original
structure. PNG-layer restore only restores pixels; it does not undo asset-to-layer conversion.
For dresses use the `Onepiece` group. Inspect each exported image to identify the fabric
and body visibility mask before editing. Face skin and shoes remain outside the supported groups.
The live `clothing_prepare_tests.py` fixture covers schema, revision guards, no-ops, stable
previews and UV probe immutability. Use `--dress` with a prepared dress and an active bridge
instead of the separates fixture.

Target IDs expire on session/context changes or replacement of transferable groups (including
presets). Layer IDs are engine node IDs within a target. Import and restore require an exact current
revision from `texture_layer_info` or `texture_export`; **do not reuse** IDs after model/preset changes.
Changing a preset can replace previously imported pixels. Choose presets before editing textures.

Set `texture_workspace` in the servers JSON; default `<app>/texture-workspace`, relative to the app
root. All texture paths must be PNGs inside this directory, relative or absolute. Parent traversal,
alternate data streams and reparse points are rejected. Existing exports are not overwritten.
The input limit is 64 MiB / 16 megapixels, PNG 8-bit RGBA, exactly matching layer dimensions.
`alpha_mode` is case-sensitive: `preserve` (default) rejects any alpha difference; `replace`
explicitly permits the candidate's alpha, allowing makeup silhouette/opacity edits. Neither mode
alters the submitted pixels. Invalid modes fail before reading the input or changing the model.
The same dimension, path, revision, backup and RGBA verification checks apply in both modes.
`texture_restore` restores all original RGBA channels regardless of current alpha and reports
`alpha_mode:restore`; it requires no replacement option. Full transparency and full opacity are
allowed in replacement mode, so review the candidate and multiple model views before applying.
There is no automatic resize or implicit alpha repair. The external bridge can explicitly copy the
source alpha before import. Export preserves stored pixels, including RGB under transparent pixels;
the app's color parameters still affect the final rendered result. UV guides are not available
(`uv_guide_path:null`).

Import saves an original PNG before issuing the engine history command. It waits for a model rebuild,
compares exact decoded pixels, then requires three consecutive identical nonempty preview frames.
Success confirms those checks, not visual similarity or UV quality. A no-op import still records an
engine history change. Restore verifies that the backup's pixels still match the recorded original.
Backup IDs are session-local; PNG files remain on disk after invalidation/restart for manual recovery.

Errors retain the existing MCP `isError:true` text contract. Preflight messages begin with codes such
as `NOT_IN_EDIT_MODE`, `MODEL_NOT_READY`, `UNKNOWN_TEXTURE_TARGET`, `STALE_TEXTURE_TARGET`,
`INVALID_PNG`, `INVALID_PNG_DIMENSIONS`, `INVALID_ALPHA_MODE`, or `PATH_NOT_ALLOWED`. File-system exceptions can also be
returned as text. After a mutation, failure text contains JSON with `ok:false`, `code`, `error`,
`rollback_applied`, `rollback_error`, `backup_id` and `backup_path`. Rollback uses the original history
command and verifies read-back. Concurrent edits, a busy engine or lost session can prevent recovery;
these report `ROLLBACK_FAILED`, not success. A client/network timeout does not cancel a queued
operation: inspect `status` and layer state before retrying. Process crashes require manual recovery.

The companion [ComfyUI bridge](../tools/comfy-bridge/README.md) performs HTTP/inference waits outside
the plugin. It defaults to preview-only; `--apply` explicitly enables import. It validates dimensions
and alpha, keeps job manifests and backups, and never interrupts other users' ComfyUI jobs globally.
Use its `--allow-alpha-change` to forward `alpha_mode:replace`; it is mutually exclusive with
`--restore-source-alpha`. The manifest records the chosen mode. [Makeup findings](makeup-editing.md)
document the tested one-sided stock eyeline atlas and remaining scope.

### Reference projection

For a local interactive editor, open a model in the app and run
`node tools/texture-studio/studio.mjs` with Node.js 22+ on the same computer. Open the
printed loopback URL in one browser tab. No npm install or remote service is needed.
The editor lists currently editable layers. Prepare any shared hair or clothing images
first. The browser converts the reference to RGBA PNG and the local server saves it,
the original export, each candidate and a JSON mapping record in
`texture_workspace/reference/<session>/`. These files remain on disk. Keep the URL
private and stop the server with Ctrl+C after use.

Drag on each canvas to select a region, add cross sections to follow curves and drag
numbered endpoints. Use the wheel to zoom and right-drag to pan. Preview creates a file
only. Inspect coverage and hold Compare to see the original. Apply uses `texture_import`
with the preview revision and permits alpha replacement only when the preview reports
alpha changes. Restore reverts the last studio import in the same live session. Re-read
the layer after editing in another client. Use Save As in the app for persistence.

Two additional browser modes preprocess the source locally. Their saved recipes belong
in the studio's mapping loader. The server records the resulting `color` mapping under
`projection` and the derived input PNG by hash. Keep the original art for reuse.

* **윗속눈썹 추출** traces a dark upper lash inside the bounding rectangle selected on
  the source. Select a single eye with some skin above and below, excluding the brow.
  The tool follows a continuous dark path across the upper 64% of the box. It measures
  17 smoothed height and thickness samples. The reported percentage counts supported
  columns, not likeness. Check the two colored guide curves. Stray bangs and the
  pupil can disturb the path. Set **바깥쪽이 왼쪽** if the temple is on the left in
  the source. Tip length controls synthesized taper accents. Use zero for no accents.
  Adjust the destination strip to match the liner atlas. Preserve alpha for recoloring,
  use **위에 덧칠** for additional coverage. A layer with no supporting mesh cannot
  extend the 3D silhouette.
* **헤어 채색** samples five tones from a hair rectangle containing the base, shadow and
  highlight. It maps these onto the luminance distribution inside the destination
  rectangle. Select a main or shade texture, never a normal map. The region must have
  some existing contrast. Adjust highlight brightness, temperature and opacity. Alpha
  stays fixed. All strands using that shared material are affected. Native tint still
  applies. Copy the hair material first if only one group should change.

For the live regression fixture use a disposable app, an existing project with one
brush hair material and the stock 1024×256 eyeline. Run
`node tools/texture-studio/check-portrait.mjs <new-directory> <fixture.vroid> <leveled.png> tools/face-bridge/render/headset-portrait.json`
with the same dependencies as `check.mjs`. The test prepares hair, exercises both modes,
restores, reapplies and verifies both layers after saving and reopening a new project.
For exported VRM geometry see [portrait fitting](face-bridge.md#portrait-fitting).

For MCP clients, `input_path` is a workspace RGBA PNG that may differ in size from the
layer. Use a fresh workspace PNG as `output_path` and pass `mapping` as a JSON-encoded
string. Example decoded mapping for the left half of an illustrative 1024×512 iris atlas:

```json
{
  "source": [[16,12,16,44],[34,10,34,46],[52,12,52,44]],
  "target": [[145,135,145,386],[258,135,258,386],[371,135,371,386]],
  "mode": "iris", "alpha": "preserve", "opacity": 1, "feather": 0,
  "rim": 0.11, "pupil": 0.25, "aspect": 1.65, "glint": 0.08
}
```

- Each row gives two endpoints `[x0,y0,x1,y1]` in pixel-edge coordinates from the top
  left. Use 2–16 rows per strip with matching counts, up to 8192 JSON characters.
  Cells must be convex and consistently oriented without self-intersections. Reversing
  row order on one side mirrors the mapping. Each cell splits into two affine triangles.
  The combined area of target cell bounding boxes is limited to 8,388,608 pixels.
- `color` (default) bilinearly samples source color with premultiplied alpha.
  `ink` retains dark detail, `light` bright detail. Both use a smooth luminance ramp
  between `low` and `high` (defaults 60 and 180, 0 ≤ low < high ≤ 255). `opacity`
  is 0–1 (default 1), `feather` is 0–512 target pixels (default 0).
- `alpha` defaults to `preserve`, including untouched RGB at zero alpha. `over` adds
  coverage via source-over. `replace` blends toward the masked source including
  transparency and can erase existing artwork inside the strip.
- `iris` samples a four-color palette from the selected region and draws a new iris at
  layer resolution. Select the iris alone, avoiding sclera, bangs and lashes. Shape is
  procedural. Rim width (0–0.3), pupil radius (0.05–0.5) and glint radius (0–0.2) are
  fractions of the horizontal radius. Pupil aspect (0.5–2.5) scales its height. Defaults
  are shown above. Set glint to zero if a separate highlights layer is already active.
  Requires preserved alpha. Optional `second_target` uses the same number of rows to
  the right of the first target. The browser's paired option derives rectangles from
  nontransparent pixels in each horizontal half. Inspect the guides and use manual
  placement for other atlas layouts. Native material tint and geometry still apply.
- Results include `texture_path`, dimensions, revision, source PNG `source_sha256`,
  candidate RGBA `pixel_sha256`, `changed_pixels`, `alpha_changes`, optional iris
  `palette` and changed `bounds` (exclusive right/bottom, null for no change).

For live checks, run `npm ci --prefix tools/face-bridge/render` once and use an isolated
app at the main menu with Chrome installed. Run
`node tools/texture-studio/check.mjs <new-directory> [reference.png mapping.json]`.
The test creates a disposable model, checks guards, compares stable renders, restores
the layer and verifies the saved candidate after reopening. It returns to the menu.

## Shader preview

`shader_preview(preset, [strength])` temporarily lights the viewport or grades its colors.
Use `studio`, `dusk` or `night` for color grading. The Stage 45 bundle also
supports `toon` for the combined lighting preset and `skin`, `hair` or
`fabric` for a single group. Each choice replaces the previous effect.
Use a finite strength from 0 to 1 (default 1). The combined preset scales
skin, hair and fabric by 0.78, 0.82 and 0.88 respectively. Single groups use
the requested strength directly. The `slots` object counts matching draws
per group. The toon pass uses a camera-relative light, skinned renderers
and existing opaque depth. Transparent parts, unknown materials and eye
textures are excluded. A model rebuild clears the toon pass.
Use `status` or `off` without a strength. The raw line equivalent is
`shader_preview dusk 0.8`. The result includes `installed`, `active`, `preset`,
`strength`, `camera` and `preview_hash`. Status checks for the bundle file
without loading it. Applying a grade requires a ready model and a rendering
NormalLayerCamera. The handler waits for three matching nonempty preview
frames. An unstable view causes the pass to be removed. Leaving the edit
session and beginning plugin VRM export also clear it. Screenshots include
the grade. The command never writes model materials or accepts shader paths.

Build the plugin with the AssetBundle interop module and install the updated
DLL. For the optional bundle use the Unity project with the local
`com.skylight.vroid-runtime` package and `BuildCinemaPreview.cs` under
Assets/Editor. Run Unity in batch mode with
`-buildTarget Win64 -executeMethod BuildCinemaPreview.Run -quit`.
Copy `CinemaBundle/vertexcinema` into `BepInEx/plugins` and restart the app.
Tested with Unity 6000.3.27f1 targeting Windows x64 and the app 2.14.0 on
D3D11. The editor post-process does not load arbitrary shaders or import
VRM-only hair, rig or material edits.

With an open still avatar use `tools/engine-handoff/Preview-Cinema.ps1`
to switch grades on the default local MCP endpoint. Q restores the initial
grade. A single command such as `-Preset night -Strength 0.5` leaves the
effect on until changed. To test from an off state, run
`python tools/api-tests/cinema_preview.py NEW_DIRECTORY`. Add `--toon`
with a Stage 45 installation and all three groups visible. Keep the viewport
visible. A hidden launch can leave the render target black.

## Actions

- `select_preset(section, category, index, [params])` — by the index from `presets`. The Clear preset
  is the one whose `name` is `"(clear)"`; without one, index 0 is the first real preset. The Clear
  preset calls `ClearTransferableGroup()`. Returns the applied preset's `name` (label, else resource
  id) or `"cleared"`; `resourceName` is never exposed. With `params=true` it returns an object
  `{name, category, kind, has_clear_preset, parameters, item?}` (the same payload as `enter`), which
  lets an Outfit client obtain the new item's sliders without a second `enter`.
- `set_param(...)` — the single setter for numeric/combined and color values; the global `path` from
  `enter` is preferred, `index` is short-lived.
- `save [path]` — without a path, saves in place (`saved`); with a path, performs save-as
  (`MainActionHandler.SaveSync(path)`, no dialog) and returns the resolved path. Both variants are
  confirmed by a signal rather than a fixed pause (save-as: the file appears; in-place: the dirty flag
  `IsUnSaved` clears); otherwise `{ok:false,error}`. After save-as the path is registered on the
  engine, so a later `save` without a path writes to the new file.
- `presets(section, category)` → `[{index,name}]` (`name`: label, else resource id; Clear:
  `"(clear)"`). The label machinery is internal.
- `create <female|male>` — a new character from a built-in template (the same choice as the stock
  "Create New Model" dialog). Blocking, like `open`: on return the model is built and
  `state.ready=true`. Valid only from the start screen; with a model open it returns
  "first save/main_menu", forcing the caller to resolve pending changes explicitly (`save` →
  `main_menu`, or `main_menu` to discard). Returns `{gender, variant}`.
- `preset_preview_list(section, category, indexes)` and
  `preset_preview_range(section, category, start, count)` — visual selection of presets. The list
  variant takes 1..12 explicit indexes; the range variant walks consecutive presets (`count` 1..12;
  out-of-range is an error, not trimmed). Each result element carries `{index, name}` (the same
  `name` as in `presets`), so no manual join is needed. In MCP the images arrive as inline image
  blocks; `mode` controls writing `preset_<i>.png`. `b64` (range only) returns base64 PNG inline for
  the VLM harness. Caveats: some Face overlays (lips/lashes/cheeks) render on a generic head rather
  than the current model; clothing/hairstyle/eyes reflect the real preset. All previews carry the
  editor's fixed light/self-shadowing (e.g. a pink shadow on the neck), which is not a parameter and
  cannot be removed (the Look section is outside the API).
- `screenshot(mode)` — preview-only PNG. `inline` (MCP default) returns a base64 image without writing
  to disk; `file` writes `screenshot.png` (raw-protocol default); `both` does both. Requires an open
  model; `ui_screenshot` is the exception and works without one.
- `main_menu()` — return to the main menu (resets the dirty flag, no dialog).
- **`batch`** — an array of operations executed sequentially on the main thread with a per-element
  result: `{method, args}` objects (MCP) or an array of commands (raw protocol). MCP `batch` accepts
  any tool name, including `help`. For image-returning operations (`screenshot`, `ui_screenshot`,
  `preset_preview_*` with `inline`/`both`) it appends inline image blocks, each preceded by an
  `[op N] <method>` text marker, capped at 12 images / 8 MB per batch (excess dropped). The raw
  protocol returns text only. Batch size is bounded by `max_batch_ops` (`servers.json`, default 200,
  0 = unlimited); exceeding it is an error before the batch starts. Operation arguments live in
  `args` (raw protocol also accepts `params`); a leading repeat of the method name is tolerated.
  Array values (e.g. `indexes`) are comma-joined.
- **`status`** (MCP) — a liveness/queue probe answered **outside the main-thread queue** (like the
  JSON-RPC `ping`), so it works during a mutation or batch. Returns `{inflight?, inflight_seconds?,
  queued, batch?}`: the current command (if running > 3 s), the queue length, and the batch position
  `{index,total,method}`. Useful to recognize that a timed-out batch is still applying and avoid
  repeating it. No model required.

## Camera

Subcommands: `reset`, `frame`, `angles`, `zoom`, `pan`, `projection`, `rotate`, `view`, `probe`.
Each call is blocking, waits for application, and returns
`{angles:{yaw,pitch}, distance, position, rotation, projection, fov}`; an unknown subcommand or a
missing/non-numeric argument yields `{"ok":false,"error":…}`.

- **`frame <region> [angle]`** — the primary inspection command. `region` sets the framing and orbit
  center: `body|face|head|upper|legs|feet`. `angle` (default `front`):
  `front|back|left|right|threequarter_left|threequarter_right`. E.g. `frame face right` (profile),
  `frame legs threequarter_left`.
- **`angles x y`** rotates around the current center (`x=yaw`, `y=pitch`; model front is `yaw 180`)
  and preserves the current distance and pan — it does not reframe. For a new region or angle use
  `frame`.
- **`projection`** toggles the projection; it is "sticky" — only `projection` changes it, `reset`
  restores the projection captured at open, and `frame`/`angles`/`zoom`/`pan`/`view` leave it alone.
- `frame` and an explicit `<region>` on `enter` re-aim from the front (yaw returns to front); pass an
  `angle` or follow with `camera angles` for other views.
- `rotate` takes a `CameraRotationMode` index; the valid values are listed in the tool schema and by
  `help('camera')` (resolved from the enum at runtime). `view` (numeric) is manual calibration and
  `probe` is diagnostics.
- Requires an open model (`no model open` otherwise).

### Camera policy

The plugin uses its own category→view policy. `ThumbnailCameraConfigResolver.Resolve(tgtype)` returns
the default for every category outside preview generation, so it cannot be reused. The policy maps:
Face → `face`; back hair → `head:back`, side hair → `head:threequarter_*`;
Body/Tops/Bottoms/Dresses → `body`; Socks/Shoes → `feet`; neck/hand accessories → `upper`.

Framing uses `SetCustomView(pos, center)`, where the center (and orbit center) is a fraction of the
avatar height from the renderer bounds and the distance is a fraction of the default; `frame` also
sets the angle. Each camera command waits for the rotation coroutine and one frame
(`WaitCameraIdle`), so `camera …` followed by `screenshot` in one `batch` yields a fresh frame.

## Exit

The agent must not be left with the "unsaved changes" dialog.

- `SaveAndExit()` — save, wait, quit.
- `ExitWithoutSave()` — reset dirty (`MainActionHandler.IsUnSaved=false`), then `Application.Quit()`.
- `BackToModelSelect()` — return to the main menu, also resetting dirty.
- Plugin surface: `QuitClean()`, the `exit` command/tool (`save`/`discard`), and `main_menu`.
  `exit save` waits for the in-place save to finish (with a timeout) before quitting; `discard`
  resets dirty and quits.

## VRM export

`vrm_export(output_path, format?, title?, author?, hair_physics?, outfit_physics?)` writes the open model as a VRM through the app's
own exporter, without the file dialog. `output_path` is an absolute `.vrm` path in an existing
directory; an existing file is replaced. `format` is `vrm0` (default) or `vrm1`. The command opens
the app's export screen, exports, and returns to the editor; the model revision advances. Result:
`{path, bytes, format, callback_fired, face_package_included, face_package_active, hair_physics, outfit_physics}`.

`outfit_physics` controls [spring panels](#spring-panels) independently with `auto` (default),
`soft`, `firm` or `off`. The corresponding result is
`{mode, panels, chains, weighted_bones, added_colliders}`. Counts are zero if disabled or
the outfit has no tagged panels.

`hair_physics` selects the response of [generated hair](#hair-mesh-bridge). Use `auto`
(default), `soft` for more swing, `firm` for less, or `off` to retain the original head binding.
The response includes `{mode, rigged_locks, chains, weighted_bones, added_colliders}` under
`hair_physics`. Counts are zero when disabled or no locks qualify. An unsupported skin or
buffer layout raises `VRM_EXPORT_HAIR` and leaves the app's unprocessed export in place.

Verified on 2.14.0 with `vrm0` and `vrm1`: a 17.5 MiB binary glTF (UniGLTF 2.64.1, 3 meshes, 12
MToon materials, 57 face morphs, 54 humanoid bones, spring bones), `title`/`author` present in the
meta, byte-identical across two runs. Limits: reduction/atlas options are whatever the export
screen holds; Blender face-bridge geometry and textures are **not** exported
(`face_package_included` is always `false`). To deliver a model with its package to Unity, use the
[engine handoff](engine-handoff.md), which merges the package into the file.

## Blender face bridge

Experimental, same-source Blender face restoration. Requires an open, ready model and this
plugin on every reopen. The package is embedded through native FacePaint history/serialization;
no external assets are needed after saving. This does not implement a plugin-free native mesh
importer or validated VRM export. See [the workflow and limitations](face-bridge.md).

| Tool | Arguments | Result |
|---|---|---|
| `face_probe` | none | `probe_path`, renderer count. Exports Face/Head, active bridge geometry and world `position`/`rotation` of every `J_*` joint (`joints`). Active accessory-only packages include [`accessory_binding`](face-bridge.md#opaque-rigid-additions) with `sha256`, per-bone `source_to_current` matrices (four rows each) and native `rest_world` vertices. |
| `face_package_export` | none | `package_path`, `sha256`, `bytes`, `revision`; writes the embedded package to `face-bridge/exported/<sha256>.json` in the workspace. Read-only |
| `face_bridge_status` | none | stored/active flags, embedded/active SHA-256, byte and added-vertex counts, revision, runtime error, `plugin_required:true`, `sweeps_survived` and `carried` counters (see [persistence](face-bridge.md#compatibility-and-recovery)) |
| `face_import` | `input_path`, `expected_revision` | status plus whole-model `checkpoint_path` and stable preview hash |
| `face_restore` | `expected_revision` | status after removing the package and settling the native preview |

Raw commands use the same names and positional argument order. Import accepts a regular `.json`
file inside `workspace_root`, excluding reparse points, up to 32 MiB. Schema is
`vroid-face-bridge/1`: at most 20,000 source vertices, 64 additions and 60,000 added vertices
(120,000 in the runtime for `accessories_only`),
finite bounded pose arrays, valid UVs/triangle indices and embedded 8-bit RGBA PNGs. Source
vertex count, UV/triangle SHA-256 and rest-world geometry must match. Malformed input, stale
revision and path/compatibility failures are rejected before checkpoint creation or mutation.

An addition may set `bone_name` to `J_Bip_C_Head`, `J_Bip_C_UpperChest`, `J_Bip_C_Hips`, `J_Bip_C_Neck`,
`J_Bip_L_LowerArm` or `J_Bip_R_LowerArm`. Omission retains
the existing head binding and face-morph following. Explicit bone-bound additions use a rigid
single-bone binding and do not inherit facial expressions or sampled blinks. Unknown or absent
binding bones fail validation before checkpoint creation. This supports fitted ribbons, collars,
rolled cuffs and wrist bands. `accessory_binding_tests.py` checks active weights and guards;
it does not validate arbitrary animation combinations. This does not support arbitrary bone
weights, native clothing items, cloth physics or general rig import.

For opaque rigid meshes alone, set top-level `accessories_only:true`. Keep `vertex_count`,
`topology_sha256` and `reference_rest_world` from the native source. Omit the skin, face deltas,
closure mask and neutral offset. Supply at least one addition. Each needs an explicit supported
`bone_name`, `base_world`, `uv`, `triangles` and `rgba_png`. Use a unique `name` for export.
The optional `outline_width_m` is 0–0.003 metres (default 0). Positive widths require
`outline_rgb`, three sRGB components in [0,1]. This mode keeps the original materials and
expressions. By default it leaves face geometry unchanged. With a `J_Bip_C_Head` addition,
an optional `contour_delta_world` array offsets a copy of the native face. Supply one finite
XYZ vector per native face vertex, in source world metres, each component within ±0.015.
Import replaces the whole embedded package, including any earlier
face corrections. The optional `source_to_bind` entry maps anchor names to invertible 4×4 affine
matrices in row order. It retains earlier source coordinates across a new import after a body
change. See [rigid export](face-bridge.md#opaque-rigid-additions).

Import saves a new `.vroid` checkpoint, uses `ReplaceTransferableCommand`, waits for a completed
model rebuild, confirms active runtime restoration and requires three identical nonempty preview
frames. Save the imported model explicitly to persist the embedded extension. Failed application
reports the checkpoint when available; inspect status and reopen the checkpoint for full
recovery. Restoration removes the package from native history; save to persist that removal.

Errors include `STALE_FACE_TARGET`, `FACE_PACKAGE_SCHEMA`, `FACE_PACKAGE_GEOMETRY`,
`FACE_PACKAGE_TEXTURE`, `FACE_TOPOLOGY_MISMATCH`, `FACE_SOURCE_POSE_MISMATCH` and
`FACE_TARGET_MISSING`. A stored package can remain inactive after a source mismatch; status
reports the reason instead of applying it to incompatible geometry.

## Developer and debug surface

The raw line protocol additionally exposes commands not published over MCP. They are intended for
reverse-engineering and tooling (label overlays, i18n dumps, render-quality probes, the settings
dialog, full-window screenshots) and are documented in [`internal-api.md`](internal-api.md). Preset
icons are exported by the `icons` command and keyed by `resourceName`; raw `resourceName`/`itemId`
stay on the developer surface (identifier parsing — `internal-api.md` §5).

## Implementation notes

- **Network:** `HttpListener` binds `0.0.0.0:17891`, so the MCP handler explicitly rejects
  non-loopback clients (`RemoteEndPoint` → `403`). The raw command server binds `127.0.0.1:17890`
  directly. Remote clients are not supported.
- **HTTP framing:** every MCP response is sent with an explicit `Content-Length` and
  `Connection: close` (`KeepAlive=false`). Otherwise the runtime uses `Transfer-Encoding: chunked`,
  whose terminator is not flushed under Wine on non-keep-alive connections — the client hangs,
  connections leak, and the listener stops accepting after roughly 140 sequential requests
  (covered by `protocol` → `sequential-300`).
- **Undo/redo** exists in the engine history (`Context`) but is not exposed yet.
- `IsChecked` (`ColorViewModelBase`) toggles an overlay (`*_OverlayColorDisableFlag`); the UI has
  almost no explicit checkboxes, and it is not needed for the current surface.
