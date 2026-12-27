# Engine handoff (Unity)

`tools/engine-handoff/` takes the model open in the app to a Unity project in one command: VRM
export through the app, optional merge of the embedded [face-bridge](face-bridge.md) package, a
container check, and an in-place replacement of the asset so Unity reimports it. Unreal is not
implemented.

## Avatar runtime

After import, install [unity-runtime](../tools/engine-handoff/unity-runtime) via Package Manager
using **Install package from disk** and select its `package.json`. Install UniVRM first. The
tested versions are Unity 6000.3.27f1 and UniVRM 0.131.5 (VRM 1.0). Select a scene instance
with a root `Vrm10Instance` and a humanoid Animator, then use **GameObject → VRoid → Set up
equipment and expressions**. Existing components keep their settings. Save the scene or a
prefab variant to retain configuration. Runtime changes do not rewrite the VRM or app project.

### Equipment

The setup command recognizes selected Face Bridge groups on the Vertex characters. For
other assets, copy exact names from **Available material names** into a layer's **Parts**.
Use a unique layer ID, one owner per part and a readable skinned mesh with one uniquely
named material per submesh. Put optional material names under **Covers** to hide them while
the layer is visible. A covered part stays hidden until all covers are off and the part's own
layer is visible. Coverage operates on whole materials. It cannot recreate skin removed
during export. Inspect what is actually underneath an outer layer.

Change fields in Play Mode and press **Apply equipment**, or use the runtime API. Each
socket group needs a single shared source bone, isolated vertices and at most four weights
per vertex on the renderer. Flexible layers support visibility only. Offsets are in the
destination bone's local frame, in metres and Euler degrees, relative to the source pivot.
Tune each grip and holster for the asset. The component does not animate fingers or run IK.

```csharp
using Skylight.VroidRuntime;
using UnityEngine;

// On the Headset wrench variant
var rig = avatar.GetComponent<EquipmentRig>();
rig.Attach("Wrench", EquipmentRig.Socket.Hips, new Vector3(.18f, -.05f, 0), new Vector3(0, 0, 90));
rig.SetVisible("Wrench", false);
rig.Attach("Wrench", EquipmentRig.Socket.Original);
rig.SetVisible("Wrench", true);
```

The rig changes submesh descriptors and skin bindings on a per-instance mesh copy.
Disabling the component restores the imported mesh, bounds and bones. Call `Release()`
before changing renderer or layer membership, then `Refresh()` to rebind.

### Expressions

Edit **Avatar Mixer** in Play Mode. Emotion names are case sensitive, including custom
clips such as `Focus`. Unknown names are skipped. Emotion and vowel weights have separate
unit budgets. Blink uses its own slider. **Drive Gaze** takes temporary control of yaw and
pitch. The mixer writes inputs before UniVRM processes expressions. UniVRM's clip overrides
and binary rules still apply, and a clip can contain mouth or lid morphs. Avoid driving
the same channels with another controller. Disabling restores previously owned inputs.

### Headset ponytail shape and light

Build the [34 copy](face-bridge.md#headset-ponytail-shape-and-light) from
the Unity 33 VRM. In built-in Forward, set **Plume Strength** on
`VertexHeadsetHair` to 1 and **Plume Shadow** to 0.88. Strength defaults to
zero for earlier models. Keep the original hair atlas and UV2 channel.
The VRM carries the shapes and spring settings. The component supplies the
moving highlight and reads UV2.x for inter-lock shadow.

Use the stage 33 check setup below with the 33 and 34 files as `Before.vrm`
and `Portrait.vrm`. Run `HeadsetDeckCheck.RunFlow` and look for
`HEADSETFLOW_COMPARE_PASS`. It checks UV2 variation on all six parts,
joint displacement and recovery, five views and shader restoration.
`DeckResults/Geometry180.png` isolates the new geometry at the old lighting.

### Headset HairDeck ponytail

Build the [stage 33 copy](face-bridge.md#headset-hairdeck-ponytail) from
the Unity baseline. Keep the existing Headset lighting components and enable
Headset Lids. The VRM contains the ponytail geometry and skin weights. Its
VRM 1.0 springs use the existing colliders. No HairDeck runtime is required.

In a disposable QA project with the runtime and UniVRM, put the two files
in `Assets/DeckQA` as `Before.vrm` and `Portrait.vrm`. Copy `PortraitCheck.cs`
and `HeadsetDeckCheck.cs` into `Assets/Editor`. Run Unity with
`-batchmode -force-d3d11 -quit -executeMethod HeadsetDeckCheck.Run`.
Check for `HEADSETDECK_COMPARE_PASS` and inspect the five pairs in
`DeckResults`. The test rotates a joint in each chain and measures the
indexed body vertices before and after restoration. Use the offline viewer
to review secondary motion separately.

### Headset eyelid shading

For [Headset 32](face-bridge.md#headset-eyelid-shading), keep the stage 31
setup below. Enable **Headset Lids** on the existing `VertexCelLighting`
component. It composites the corner and lower lid tint onto its skin target.
It also takes ownership of the sclera and eyeliner texture slots and reuses
two render textures until their inputs change. Keep other property-block
writers off those slots. The option defaults to off. Turn it off to return
to the stage 31 setup. The separate iris component keeps control of gaze
reflections. These UV functions are specific to the Headset portrait.

Use the same QA project and files as stage 31. Run Unity with
`-batchmode -force-d3d11 -quit -executeMethod HeadsetIrisCheck.RunLids`.
Look for `HEADSETLIDS_SUCCESS` and 16 pairs in `LidResults`. The checks include
eyeliner transparency, independent slider effects, reuse after blinking and
exact restoration. Review the visible lines as well as the test results.

### Headset iris lighting

For [Headset 31](face-bridge.md#headset-iris-lighting), keep the Unity stage 30
model and view, contour, cel and hair components. Add `VertexIrisLighting`
to the avatar root. Set `viewCamera` and a directional `keyLight`, or use
`Camera.main` and `RenderSettings.sun`. The component identifies Headset by
its receiver material, paired lid shapes and 2048 × 1024 iris atlas. Use
`headsetRim`, `irisLight`, `gloss` and `travel` to tune it. Give it sole
ownership of the iris material slot. Disabling it restores the property
block. The generated maps serve one camera per frame.

In a disposable built-in pipeline project put the Unity VRM at
`Assets/MotionQA/Portrait.vrm` and copy `PortraitCheck.cs` and
`HeadsetIrisCheck.cs` from `tools/engine-handoff/unity-check` to `Assets/Editor`.
Run Unity with `-batchmode -force-d3d11 -quit -executeMethod HeadsetIrisCheck.Run`
and graphics enabled. Check for `HEADSETIRIS_SUCCESS` and 15 pairs under
`IrisResults`. Five fully closed pairs must match exactly. The check also
verifies atlas reuse, gloss reset and restoration of the imported materials.

### Ivory iris lighting

Use the runtime package above with a reviewed [Ivory eye build](face-bridge.md#ivory-eye-finish).
After UniVRM imports `Eyes.vrm`, add `VertexIrisLighting` to the avatar root.
Assign one viewing camera and one directional key light. The defaults are
`Camera.main` and `RenderSettings.sun`. Missing inputs or disabling the component
restores the previous material property block. Use one owner of the iris slot.

The component renders the shared iris function to a 1024 × 512 texture when the
inputs change. It uses eye-local viewing and lighting directions and preserves the
source alpha. Only the iris base and shade maps are overridden. Tune travel, gloss,
lower light and radial detail in the inspector. The camera is shared across the frame,
so simultaneous cameras see the same highlights. The setup check uses material names
and size. Verify the specific paired-iris UV layout before adapting another avatar.

For a batch check place the three VRMs as `Ivory.vrm`, `Open.vrm`, `Stage.vrm` under
`Assets/EyeQA` in a disposable project, and copy `unity-check/IrisCheck.cs` to
`Assets/Editor`. Run the editor with `-batchmode -force-d3d11 -quit -executeMethod IrisCheck.Run`
and graphics enabled. The check retries a missing prefab after shader import, compares
stable renders at two light directions and a changed camera angle, sweeps the key
through thirteen positions, and checks pixel-exact restoration. Look for
`IRIS_SUCCESS` and `IrisResults/`. Tested with Unity 6000.3.27f1, the built-in
render pipeline, D3D11 and UniVRM 0.131.5.

### Ivory skin and strand lighting

Import [Silk.vrm](face-bridge.md#ivory-skin-and-silk) and follow the
[portrait setup](#ivory-portrait-lighting). Add `VertexSilkLighting` to
the same root. Give the iris and hair components the same camera and all
three components the same directional light. Defaults use the main camera
and scene sun. Use a single Built-in forward camera with opaque depth.
The dynamic strand pass does not support SRPs. Mobile is untested.

`VertexPortraitLighting.skinLight` controls cheek warmth and highlights on
the cheek, nose and lip. `earTransmission` adds a stylized backlight tint
on the ears, often hidden by hair. Set both to zero to restore the prior
lighting on older portraits. The baked color remains in the VRM.

`VertexSilkLighting` selects 14 Ivory hair slots and draws a depth-equal
RGB overlay after forward opaque rendering. The shader derives strand
direction from UV gradients projected onto the smooth shading plane and
compares it with the half-vector between camera and key. Adjust `gloss`,
`width` and `secondary` for strength, band width and cool reflection.
Disable the component to remove its camera command buffer. Shared materials
stay intact. The pass assumes the original UV layout and depth-writing hair.

For a graphics-enabled Unity batch check, copy both `PortraitCheck.cs` and
`SilkCheck.cs` from `tools/engine-handoff/unity-check` to `Assets/Editor`.
Put the three candidates under `Assets/EyeQA` as `Ivory.vrm`, `Open.vrm`
and `Stage.vrm` and run `-executeMethod SilkCheck.Run` with graphics enabled.
Check for `SILK_SUCCESS`. Copy each variant's PNGs from `SilkResults` to
its own `silk/Unity` directory, removing the variant prefix. The 48 files
cover 13 key directions and three camera angles with the new lights off,
skin alone and both enabled. The check also isolates ear tint in the atlas,
varies the hair light independently and verifies restoration after release.

### Ivory portrait lighting

Import a [Portrait.vrm build](face-bridge.md#ivory-lid-fit) with UniVRM and
attach `VertexPortraitLighting` and `VertexIrisLighting` to its root. Assign
the same directional light to both components and a camera to the iris component.
They can also use the scene sun and main camera. Keep these material slots
and the two lid blend shapes under a single owner's control.

The portrait component reads eye pitch relative to each eye's head-space bind
pose after animation. Ten degrees drives a full lid expression. Closure weights
suppress additive motion. The iris component samples closure and lid weights
to move a shadow over each iris. These effects are runtime-only. The ordinary
VRM retains the lash geometry, closure corrections and additional expressions.

The face pass evaluates signed distances to a curved half-plane, cheek cutout
and small nose and lip shapes in head coordinates. A second pass projects the
chin shadow onto the neck. These masks are stylized. The component overrides the original rim and both
MToon color maps via per-slot property blocks. It redraws 1024 and 2048 square
targets each active frame. Disabling it restores the captured blocks and weights.
Profile GPU cost on the target platform before using this on a crowd.

For projected bangs use the [Ivory fringe build](face-bridge.md#ivory-lash-and-fringe-fit)
with the same two components. The portrait component renders the visible
Ivory fringe, cheek bunches, silk tips and graphite ribbon to a 512 square
RHalf depth target using the first pass of `VertexFringe`. The face shader
compares nine depth samples in light space with a distance cutoff. It
attenuates grazing and rear light to keep the shadow close to the forehead.
Only the skin atlas receives this extra shade. This path needs RHalf support.
Set Fringe Strength to zero to disable projection, especially for an older
portrait with a full baked shadow. Fringe Softness Mm controls the sampling
radius. Avoid adding `VertexCelLighting` to the same face.

Use the iris test project layout with the three portrait builds, copy
`unity-check/PortraitCheck.cs` to `Assets/Editor` and substitute
`-executeMethod PortraitCheck.Run`. Check for `PORTRAIT_SUCCESS` and
`PortraitResults/`. The test renders at double resolution on each axis, compares thirteen paired light directions,
checks disabled casters and zero-strength restoration, saves two oblique views,
isolates lid response and iris shading, and checks pixel restoration. It
uses a temporary baked face for posed captures to avoid stale same-tick editor
skinning. Tested in the built-in pipeline on D3D11 with Unity 6000.3.27f1
and UniVRM 0.131.5. Recheck spring collider references after reimport if
UniVRM reports duplicate subasset identifiers.

### Headset jaw

Use the [stage 25 Unity portrait](face-bridge.md#headset-jaw) with
VertexViewFit and the reaction setup below. Keep the camera reference
current. The extra jaw motion uses the existing VertexViewLow slot.
MotionCheck.Run also saves eight stable neutral captures in MotionResults
from front, both obliques, profile, above, two lower views and a low oblique.
If a cold UniVRM import fails while shaders are compiling, reimport the
portrait after the runtime and shaders have loaded and require MOTION_SUCCESS.

### Headset reactions

Install the runtime package and attach `VertexExpressionMotion` to the
stage 23 Unity portrait root with its humanoid Animator. Choose
`Signature`, `Smirk` or `TalkWarm` as the reaction. Use `Play` to
restart, or turn off `playing` and set `seconds` to scrub. Disable the
component to restore the saved rotations and expression weights.
Keep the supplied resources with the package.

This is a portrait playback driver. Start it from a neutral pose.
It owns local head and eye rotations and eight face weights in LateUpdate
before the lighting and view drivers. Avoid simultaneous animation or
tracking writes to these channels. For integration into an existing
animation system use `VertexExpressionMotion.GetClip(id).Sample(t)`
as input to the existing mixer. The Unity driver reflects horizontal
rotation and roll to account for the UniVRM coordinate conversion.

For a graphics-enabled batch check put the Unity portrait alone in
`Assets/MotionQA` and place `PortraitCheck.cs` and `MotionCheck.cs` in
`Assets/Editor`. Run `-executeMethod MotionCheck.Run` and require
`MOTION_SUCCESS`. The test captures eight poses per reaction, checks
the neutral frame, blink correction, wrap, stop and release, and writes
60 Hz samples with both endpoints. Pass `MotionResults/Samples.jsonl`
to `node tools/face-bridge/render/test-reaction.mjs` to compare all
seven tracks with the browser sampler.

### Headset smile motion

Use the [stage 23](face-bridge.md#headset-smile-motion) Unity portrait
with the included `VertexViewFit`. It recognizes the three new closed
poses and attenuates the orbit correction during a blink. When driving
raw blend shapes at expression intensity w and closure t in [0, 1],
set the open key to 100 w (1 − t), the matching Closed key to 100 w t,
and Fcl_EYE_Close to 100 (1 − w) t. Keep the vowel weight independent
of closure. Use one driver for these weights. The VRM expression manager
also applies blink overrides, so the raw formula applies only when
controlling the mesh directly.

Use the [sculpt check layout](#headset-face-sculpt) with stage 22 and
23 and the matching runtime package. Run `-executeMethod ViewFitCheck.RunLift`
and require `LIFT_SUCCESS`. Transfer all 144 PNGs from a fresh
`SculptResults` directory into the Unity review folder. There are 33
paired conditions and six additional half and fully closed captures on
stage 23, each with view correction off and on.

### Headset smile

Use the [stage 22 portrait](face-bridge.md#headset-smile) with the same
drivers as stage 21. The new lip shape and paint are baked into the asset.
Use the [sculpt check layout](#headset-face-sculpt) with the previous
stage 21 and new stage 22 Unity files. Run
`-executeMethod ViewFitCheck.RunSmile` in a graphics-enabled project and
require `SMILE_SUCCESS`. Both avatars use the same dynamic nose setting.
Copy all 116 PNGs from a clean `SculptResults` to the Unity review folder.
The 29 conditions cover the original 23 views plus half and full Smirk
and four additional vowels. The existing Speak pose supplies A.

### Headset midface

Use the [stage 21 Unity portrait](face-bridge.md#headset-midface) with
the [sculpt setup](#headset-face-sculpt). On the existing
`VertexCelLighting` component, assign the directional key and the viewing
camera (`viewCamera`, with a main camera fallback in LateUpdate). Set
`noseStrength` to 1 for the full effect. Zero keeps the portable mark.
Only enable this on the matching Headset skin UV layout. The driver
reconstructs the underlying color on either side of the mark and blends
in a stroke controlled by the camera and light in head space. The effect
fades out in profile. Use one active view per avatar. For manual rendering
call `Apply(toLight, camera)` before capture.

Use the same two filenames and Editor scripts as the sculpt check. Run
`-executeMethod ViewFitCheck.RunMidface` and require `MIDFACE_SUCCESS`.
Copy the 140 PNGs from a fresh `SculptResults` into the review Unity folder.
The extra 48 captures pair static and dynamic shading on the revised model
in 23 conditions and compare two key directions. The test also verifies
that disabling the effect restores the original Art frame.

### Headset face sculpt

Use the Unity variant of [Portrait.vrm](face-bridge.md#headset-face-sculpt)
with the same setup as [stage 19](#headset-view-fit). The new base shape
and expression deltas are baked into the asset. Keep the view driver for
angle-dependent corrections. Check spring collider references on reimport
if UniVRM reports duplicate identifiers.

For a graphics-enabled batch run, put `PortraitCheck.cs` and
`ViewFitCheck.cs` in `Assets/Editor`. Copy `Unity/Before.vrm` and
`Unity/Model/Portrait.vrm` into `Assets/SculptQA`. Run
`-executeMethod ViewFitCheck.RunSculpt` and require `SCULPT_SUCCESS`.
Copy all 92 PNGs from `SculptResults` into the bundle's Unity folder.
Each model has 23 conditions with correction enabled and disabled.
The Talk sample combines TalkWarm with 48% Fcl_MTH_A. The offline live
viewer mixes the equivalent aa expression. The WebGL still uses TalkWarm
alone. Check the stills under matching conditions within each renderer.

### Headset view fit

Import the Unity [View.vrm build](face-bridge.md#headset-view-fit) with
UniVRM 0.131.5. Attach `VertexViewFit` at the avatar root and assign a
camera or tag the main camera. The stage 18 lighting components remain
optional. One camera drives the face for the whole frame. Keep the seven
`VertexView` weights reserved for this component.

LateUpdate computes head-relative yaw and pitch from a perspective
camera's position or an orthographic camera's viewing axis. It mirrors
the source X convention for UniVRM. The front dead zone extends four
degrees on each axis. Eye and cheek weights peak near 34 degrees of yaw,
then blend into the profile. Pitch displaces yaw correction and extreme
angles fade to zero. Explicit blink and wink weights suppress the orbit
keys. The driver leaves all expression weights and eye bones alone.
Tune strength, orbit, profile and pitch separately. Disabling the component
restores the initial weights.

For a graphics-enabled batch check, copy `PortraitCheck.cs` and
`ViewFitCheck.cs` to `Assets/Editor` and the Unity pair `Before.vrm` and
`View.vrm` to `Assets/ViewQA`. Run `-executeMethod ViewFitCheck.Run`.
Expect `VIEWFIT_SUCCESS` and 51 PNGs in `ViewResults`. Copy the PNGs to
the bundle's Unity directory. The check compares three consecutive stable
captures per condition, tests the yaw sweep in one-degree steps, verifies
restoration and exercises stage 18 lighting, gaze and sampled expressions.
It does not test every animation or multi-camera rendering.

### Headset contour lighting

Import the [Headset Unity contour build](face-bridge.md#headset-contours)
with UniVRM 0.131.5. Add `VertexContourLighting` to the avatar root. Set
`viewCamera` and `keyLight` or supply a main camera and directional scene sun.
Add `VertexCelLighting` with the same light for projected fringe shadows.
Use one camera. The tested configuration is Unity 6 Built-in with D3D11.

The component uses temporary material copies for 20 slots to preserve
the cel component's property blocks. Disable it to restore those slots.
Other scripts should leave the outline and eyelash colors under its control.
The shader modulates a 256-square face width map each frame. Adjust
`cheekPressure` for the illuminated cheek, `lashInk` for the existing liner,
`distanceCompensation` for bounded stroke scaling and `backlight` for the
rear-light tint. Light direction drives the stylization. It does not trace
occlusion or measure local irradiance.

Copy `ContourCheck.cs` and `PortraitCheck.cs` from `tools/engine-handoff/unity-check`
to `Assets/Editor`. Put the Unity pair `Before.vrm` and `Contour.vrm` in
`Assets/InkQA`. Run `-executeMethod ContourCheck.Run` with graphics enabled.
Expect `CONTOUR_SUCCESS` and 36 PNGs under `InkResults`. Copy the PNGs into
the Unity pair's directory for offline review. Left, right and backlight
captures hold scene lighting fixed to isolate outline response. The two
cel views check both binding orders and material restoration.

### Vertex cel lighting

Install the runtime package and UniVRM as above. Use the matching `UnityBase.vrm`
from the [cel pass](face-bridge.md#cel-shading-and-projected-bangs). Add
`VertexCelLighting` to the imported avatar root and assign a directional light
to **Key Light** or set the scene sun. Enter Play Mode. The component uses
the light direction, a face shading strength and a hair Fresnel rim control.
Keep the supplied shader in the package Resources folder.

The hidden shader draws the four skinned fringe submeshes into a 512-square
light-space depth map, then composites their shadow into a 1024-square face
target in UV space. It uses indexed material property blocks on the face and
fringe. Disabling it restores the original blocks and frees both targets.
Call `Release()` before replacing renderers or materials. Avoid other writers
to those property blocks while active. This is an opt-in effect per avatar with
per-frame draw cost. It requires the reviewed face UVs, humanoid eye bones,
RHalf blending and the matching Rose or Headset submesh names. The baked
`Cel.vrm` already contains a shadow and would double it. The current QA scope
is Unity 6000.3.27f1 with UniVRM 0.131.5, Built-in rendering and D3D11.
URP, HDR, animated head turns and other devices require separate checks.

For a regression run, put the three UnityBase files under distinct names in
`Assets/CelQA` of a disposable Built-in project. Copy `unity-check/CelCheck.cs`
to `Assets/Editor`. Run Unity with `-batchmode -force-d3d11 -quit -projectPath
<project> -executeMethod CelCheck.Run` and an active graphics device. The
fixture sets project quality options, captures three identical frames, compares
opposing projection directions under fixed lighting, checks material restoration
and repeats at two intensities. See `CelResults` and the editor log for
`CEL_SUCCESS`. The second lighting setup supplies the saved frames.

### Regression fixture

In a disposable project with both packages installed, copy
[`EquipmentCheck.cs`](../tools/engine-handoff/unity-check/EquipmentCheck.cs) to `Assets/Editor`
and put exactly six VRM 1.0 expression exports in `Assets/EquipmentQA`. Use Headset Wrench,
Mechanic and the Amber, Ivory, Peach and Rose Stage variants. Run the editor with
`-batchmode -nographics -quit -projectPath <project> -executeMethod EquipmentCheck.Run`.
The test checks layer masks, invalid configuration, original restoration, five rigid
groups at three sockets via baked vertices, expression weights, face morph output and
gaze reset. Visual grip placement, rendering and animation transitions need separate review.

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
