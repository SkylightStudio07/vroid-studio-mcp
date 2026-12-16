# Engine handoff (Unity)

`tools/engine-handoff/` takes the model open in the app to a Unity project in one command: VRM
export through the app, optional merge of the embedded [face-bridge](face-bridge.md) package, a
container check, and an in-place replacement of the asset so Unity reimports it. Unreal is not
implemented.

## Use

Copy `config.example.json`, set `project` to the Unity project root, then with a model open:

```bash
python tools/engine-handoff/handoff.py --config <config.json> --name <asset-name> \
  [--title <t>] [--author <a>] [--install-univrm] [--no-merge] [--source <existing.vrm>] \
  [--expressions-from <extended.vrm>]
```

| Profile key | Meaning |
|---|---|
| `engine` | `unity` |
| `project` | Unity project root (`Packages/manifest.json` and `Assets/` must exist) |
| `folder` | destination inside `Assets/`, default `Assets/Characters` |
| `format` | `vrm1` (default) or `vrm0` |
| `univrm_version` | UniVRM git tag used by `--install-univrm`, default `v0.131.5` |

The tool prints one JSON object: asset path, size, SHA-256, mesh summary, package state, the
`vrm_export` result, the merge report and warnings. It exits non-zero with `{"ok":false,"error"}`
on failure and leaves the previous asset untouched (the file is staged, then renamed over it).
The existing `.meta` is kept, so the asset GUID and scene/prefab references survive a re-handoff.

**UniVRM.** `vrm1` needs `com.vrmc.gltf` + `com.vrmc.vrm`; `vrm0` needs `com.vrmc.gltf` +
`com.vrmc.univrm`. Without them Unity does not import `.vrm`. The tool only reports what is missing
unless `--install-univrm` is passed; then it adds the git URLs
(`https://github.com/vrm-c/UniVRM.git?path=/Packages/<UniGLTF|VRM|VRM10>#<tag>`) to
`Packages/manifest.json` and keeps `manifest.json.before-vroid-handoff`. UniVRM 0.128+ supports
Unity 2022.3 or later.

## Keep custom face expressions after re-export

The app saves its built-in expression recipes in the model. A separate VRM may have extra
expressions authored after export. Keep a copy of that VRM and pass it to `--expressions-from`
when handing off the same face after clothing or material edits. The tool runs after the optional
face-bridge merge. It also works with `--source`. The JSON report includes the added names, changed
preset overrides and maximum rest-position difference in millimetres.

To make a separate file without a Unity project, use Python with NumPy and a new output path.

```bash
python tools/engine-handoff/carry_expressions.py --source edited.vrm \
  --expressions-from extended.vrm --output combined.vrm
```

Both inputs must be app-style VRMs of the same version, either 0.x or 1.0. The single `Face`
mesh must have the same indexed triangles, vertex order and rest positions within 0.02 mm.
The extended mesh must start with the complete target-name list of the fresh export. Each
additional target must be neutral at rest with one full-weight, same-named custom expression
bound to it. The tool copies position and optional normal deltas, updates primitive names and
weights, and remaps face node or mesh indices. It preserves the fresh export's base morphs.
For the five standard VRM 1.0 moods it also carries blink and mouth overrides when the
underlying face bindings agree.

This path does not support cross-character retargeting, extra expressions that animate
materials, secondary meshes that follow face morphs, sparse or interleaved face accessors, or
adding controls to the app's expression editor. A matching mesh alone cannot establish visual
likeness. Check each added expression, blink, and lip sync after import. Run the offline tests
with `python tools/engine-handoff/test_carry_expressions.py`.

## Face-bridge merge

The app's exporter does not know the package, so a plain export has the stock face and none of the
added meshes. When the open model embeds a package, `handoff.py` calls
`face_package_export` and `face_probe` and runs `merge_face.py` on the exported file (also usable
standalone: `--vrm --package --probe --output`). It mirrors `FaceBridgeRuntime` on the file:

- **Space.** Export space is editor world space mirrored in X, re-posed per bone. Geometry bound to
  bone `B` maps through `exportWorld(B) · mirrorX · editorWorld(B)⁻¹`, with the editor transform
  from the probe's `joints`. This carries arm-bound parts from the editor A-pose to the export
  T-pose.
- **Face.** Exported face vertices are matched to `reference_rest_world` within 0.02 mm. Matched
  vertices get `delta_open + reference_neutral_offset`; `Fcl_ALL_*` targets lose the neutral
  offset; `Fcl_EYE_Close`/`_L`/`_R` get `delta_closed − delta_open − neutral offset` on masked
  vertices. The export merges the ears into the face mesh and drops cleared items (for example
  eyelash/highlight); those vertices are left as exported.
- **Skin texture.** The face skin material takes `skin_png` with the runtime's flat look (black
  base and shade, texture as emission, no outline).
- **Additions.** One skinned mesh for parts that follow face morphs (all face targets, with the
  expression binds duplicated onto it) and one rigid mesh for the rest, each addition a primitive
  with its own flat transparent MToon material. Bindings are single-bone, as in the runtime.

For [opaque rigid packages](face-bridge.md#opaque-rigid-additions), the merge checks face
alignment and leaves the source binary buffers, face, morphs and materials intact. It appends
a skinned `FaceBridgeAccessories` mesh with one opaque primitive per part and baked color
textures. The app's VRM 0.x export supports explicit head, upper chest and hips bindings.
It mirrors Z about the corresponding pivot using the normalized export skeleton. VRM 1.0 uses the
per-bone mapping above. Other packages require VRM 1.0. A VRM 0.x merge of those packages
fails with `MERGE_FORMAT`. Use `--no-merge` to retain the plain export.

## Accessory springs

For `accessories_only` packages with [Blender armatures](face-bridge.md#opaque-rigid-additions),
both merge entry points consume `export_springs` automatically. The app's native export and
`--no-merge` omit these parts. The Blender rig stays editable in the source study.

`spring_chains.py` maps rest points through the parent transform (head by default,
upper chest or hips), creates one unbranched hierarchy per armature and extends the accessory
skin and inverse binds.
Each entry of `parts` maps an addition name to one coordinate per UV-split vertex. For
example, 1.25 gives 75% to the second bone and 25% to the third. With `blend_parent`
enabled, coordinate zero refers to the explicit parent and one to the first spring bone.
Optional `body_weights[part][bone]` arrays assign absolute weights to existing humanoid
bones. The chain shares the remaining weight. The endpoint has no weights.
Unlisted parts retain their regular bindings. Verify both files against the original rest
positions and test poses after export.

VRM 0.x uses a root in `secondaryAnimation.boneGroups` with the legacy spelling
`stiffiness`. VRM 1.0 uses explicit [spring joint pairs](https://github.com/vrm-c/vrm-specification/blob/master/specification/VRMC_springBone-1.0/README.md)
and a final tip node. The merger references existing collider groups by bone name and
appends separate groups for fitted spheres, leaving stock spring assignments unchanged.
It converts offsets to each body's local space. Legacy sphere XYZ is Unity-local even
though the glTF skeleton mirrors Z. Missing requested groups, duplicate bindings, invalid
points or weights fail the merge. Inspect the `spring_chains` report for node and group IDs.

## Verification

`verify_unity.py --unity <Unity.exe> --project <root> --asset <Assets/...vrm> [--shots <dir>]`
copies `unity-check/VroidHandoffCheck.cs` into the project, runs Unity in batch mode, reports
importer, renderer/vertex/blend-shape/material counts, humanoid validity and height, optionally
renders front/side/blink views, and removes the fixture. The project must not be open in the editor.

Checked on 2026-12-12 with Unity 6000.3.27f1, UniVRM v0.131.5, a new built-in-pipeline project and
the V49 study model (package `c0a9e93d…`, 43 additions, 36,559 added vertices):

| Check | Result |
|---|---|
| Plain `vrm1` import | `VrmScriptedImporter`, 3 renderers, 12 MToon10 materials, 57 blend shapes, valid humanoid, 1.62 m |
| Merged import | 5 renderers, 55 materials, no missing shaders, valid humanoid; 3,467 of 3,979 face vertices matched (the rest are ears) |
| Front renders | Reviewed against the app preview: eye shape, lash ink, crease, blush, halo, ribbons, choker, collar, cuffs and wrist scrunchie present and placed; the plain export shows the stock face |
| Blink | `Fcl_EYE_Close` closes the eye and the added lash/crease meshes follow |
| Determinism | Two exports of the same model were byte-identical |

Limits of the V49 checks:

- Side/back views, other expressions, spring-bone interaction and animation were not reviewed.
- Lighting differs from the app (hair reads lighter under the test light); no material tuning is done.
- The merged file is about twice the plain size (41 embedded PNGs, 43 extra materials/draw calls).
- A thin light streak beside the fringe in the close-up was not traced to a specific addition.
- The first import right after `--install-univrm` logged one failed attempt before succeeding on
  reimport; a later clean import showed no error.
- URP/HDRP projects and VRM 0.x merging are untested.
