# vroid-studio-mcp

[한국어](README.ko.md) | [English](README.md) | [Русский](README.ru.md)

![vroid-studio-mcp promo](docs/media/promo.gif)

`vroid-studio-mcp` is a **VRoid Studio 2.14.0 extension with an MCP interface**. A BepInEx plugin
inside the app lets AI agents create and edit characters through its internal API. Experimental
tools also connect the app to ComfyUI for textures and Blender for custom face geometry and
accessories.

MCP is the control interface. The plugin also supplies the runtime that displays custom geometry
inside VRoid Studio and restores it from saved models.

## From illustration to VRM

Each portrait row shows the **2D reference**, a **3D portrait** at a similar angle and a **wider view** of the same model.
Both studies went through repeated fitting and review. The 3D panels show the exported VRMs in a web viewer.

### Sirius · Azur Lane · v41

A front portrait generated with NovelAI guided the face. Separate iris and eyelid meshes let the eyes
follow a target while the lashes move with the lids.

![Sirius in the NovelAI reference, the v41 VRM at the same angle and a three-quarter view showing the lace headband and dress](docs/images/studies/sirius-v41.jpg)

<details>
<summary>Compare the original costume illustration with the front and back of the model</summary>

The study focuses on the maid outfit. It omits the ship equipment and sword.

![Sirius in the original Azur Lane illustration beside front and rear views of the dress, apron and waist bow](docs/images/studies/sirius-outfit.jpg)

</details>

### Engineer · Vertex Headset · v49

The portrait follows the tilt of the original illustration to show the gold eyes and how the hair fits
around the headphones. The wider view shows the wrench modeled in Blender.

![Engineer in the original illustration, the v49 VRM at a matching tilt and a wider view with the headset and blue-handled wrench](docs/images/studies/engineer-v49.jpg)

<details>
<summary>Compare the full illustration with the front and back of the model</summary>

![Engineer in the full illustration beside front and rear views showing the long ponytail, tool belt and tail](docs/images/studies/engineer-outfit.jpg)

</details>

[Image sources and rendering notes](docs/images/studies/README.md) · The character model files are excluded from this repository.

## What is saved, and what needs the plugin?

| Layer | Role | Reopening |
|---|---|---|
| Native VRoid edits | Presets, parameters, colors, native hair and editable textures | Saved as native model data; independent of the custom-geometry runtime |
| Experimental geometry extension | Same-source face corrections and fitted details such as liner, scalp insets, collars, ribbons and halo | Package and textures embedded in `.vroid`; this plugin must be loaded to display them |
| External authoring tools | ComfyUI texture workflows and Blender mesh/bake work | Needed for the corresponding authoring step; not needed just to reopen an embedded result |

### Open an extended model correctly

1. Launch **the VRoid Studio installation containing BepInEx and `VroidStudioMcp.dll`**. If you keep a
   separate working copy, launch its `VRoidStudio.exe` explicitly. Double-clicking a `.vroid` can
   launch a different, unmodified installation through the file association.
2. Open the saved `.vroid` from inside that app and let the model finish loading. The plugin
   restores the embedded geometry automatically; no separate JSON import or running Blender/ComfyUI
   session is required for a saved embedded result.
3. If custom parts are missing, check that the plugin loaded and inspect `face_bridge_status`
   through MCP. An active package should report matching saved/active hashes and no runtime error.
   Source-mesh changes or loss of the package carrier require the recovery steps in the
   [bridge guide](docs/face-bridge.md#compatibility-and-recovery).

**Opening in an unmodified VRoid Studio does not activate the custom geometry.** Saving a `.vroid`
does not make these additions native editable VRoid items. Arbitrary Blender-scene import, native
VRM export of the extension, cloth simulation and comprehensive expression/animation support are
outside the verified workflow. Keep the extended model and a checkpoint before further native edits.

## Features

- **Garment editing** — install [vroid_garment.py](tools/garment-bridge/vroid_garment.py)
  in Blender. In Object Mode open **N → VRoid → Refresh layers**, pull a top, bottom or
  shoe layer, edit vertex positions and send it back in Object Mode. Keep topology and UVs
  intact. The [MCP brush](docs/external-api.md#garment-mesh-editing) also works without Blender.
  After sending, **Save As** a new file to keep the checkpoint. Reopening requires the plugin.
- **[Custom outfits](docs/external-api.md#custom-outfits)** — in the same add-on, open
  **N → VRoid → Custom Outfit → Load body reference**. Select your own Blender meshes and
  preview or live-sync one multipart outfit with automatic skin weights and opaque materials.
  Check body intersections in bind pose. Commit, then **Save As** and keep the source
  `.blend`. Reopening requires the plugin. Use `vrm_export` for VRM 0.x or 1.0.
- **[Skirt and coat physics](docs/external-api.md#spring-panels)** — Blender add-on 1.4 adds
  **Spring skirt** and **Coat tails** in **Custom Outfit**. Commit all pieces together and
  **Save As**. MCP `vrm_export` rigs these panels in VRM 0.x and 1.0. The offline motion
  checker tests intersections and can save an improved copy. Extreme poses can still clip.
- **[Body Fit](docs/external-api.md#body-fit)** — in **N → VRoid → Body Fit**, generate
  a suit, top, leggings or a selection of body faces. Adjust clearance in millimetres,
  inherit exact skin weights, optionally hide covered skin and check seven static poses.
  Reconnect and refit after compatible shape changes. Stock clothing remains in place.
  In Blender add-on 1.5, **Correct in 7 poses on copy** adjusts local gaps on a duplicate
  only if the total drops and no sampled pose gets worse. Some intersections may remain.
- **[Unity equipment and expressions](docs/engine-handoff.md#avatar-runtime)** — install
  the local package in a Unity 6 project with UniVRM 1.0. Toggle material groups, hide
  covered layers, attach rigid props to humanoid bones and mix custom expressions, vowels,
  blink and gaze. Changes apply to the scene instance. The source VRM stays intact.
- **[Body shading](docs/external-api.md#editable-textures)** — `texture_prepare` with
  `TransferableGroupType.N00.Level1.BodySkin` prepares only the main skin image and leaves the normal map intact.
- **[Dress textures](docs/external-api.md#editable-textures)** — use `texture_prepare` with
  `TransferableGroupType.N00.Level1.Onepiece`. Check the fabric and body mask separately.
  Conversion changes the save path to a checkpoint, so use **Save As** after editing.
- **[Reference textures](docs/external-api.md#reference-projection)** — open a model, run
  `node tools/texture-studio/studio.mjs` with Node.js 22+ and open the printed local URL.
  Match points to transfer colors, ink or highlights, or reconstruct irises from sampled colors.
  Paired fitting expects separate left/right iris regions. Set glint to zero for a separate highlight
  layer. Preview, apply and **Save As**. Eye geometry stays intact and material tint still applies.
  Trace the dark upper lash in a selected eye box and adjust thickness and tip length, or map five
  hair tones to existing strand shading. All strands sharing that material change together.
  The separate [VRM fitter](docs/face-bridge.md#portrait-fitting) adjusts upper lids, blinks and
  winks on compatible styled VRM 1.0 copies. Align the reference and rendered eye boxes first.
  The Headset [hair and fabric pass](docs/face-bridge.md#hair-and-fabric-finish) adds fringe
  highlights, ponytail sheen, painted folds and stitches to a VRM copy. Moving reflections need
  MToon. Optional Neon feedback in the separate sculpt study sends art and renders externally.
  The offline [surface style and camera tools](docs/face-bridge.md#surface-style-and-review-camera)
  classify named MToon materials, combine sampled illustration palettes with a reusable contrast
  profile and fit a review pose to manually marked joints. They write a VRM 1.0 copy and keep
  the pose in the preview only. Check the material list before applying.
  [Illustration profiles](docs/face-bridge.md#illustrated-hair-and-contact-shadows) for Rose and
  Headset add hair glints, static contact shading and colored MToon outlines to VRM copies.
  Contact shading uses background Blender and adjusts UVs within supported palette rows.
  The supplied profiles preserve face and eye materials.
  The [cel pass](docs/face-bridge.md#cel-shading-and-projected-bangs) adds skin tones and
  MToon shading to these copies. Use Cel.vrm for fixed fringe shadows or UnityBase.vrm
  with [VertexCelLighting](docs/engine-handoff.md#vertex-cel-lighting) for directional
  shadows and rim lighting. Tested on Unity 6 Built-in with D3D11.
  The offline [illustration comparison](docs/face-bridge.md#illustration-comparison) shows
  matched VRM renders, regional color differences, visible coverage and missing props.
  The Rose and Headset examples require the original artwork and fitted cameras.
  Artists choose the version after review.
  [Jaw fitting](docs/face-bridge.md#jaw-fitting) reads marked illustration edges and reshapes
  the lower face on a VRM copy. The supplied profiles require the matching Rose or Headset
  face geometry. Open seams, eye geometry and expression offsets stay fixed.
  The optional [portrait line pass](docs/face-bridge.md#portrait-line-pass) varies the
  face outline width and refines nose, lips, blush, neck shadow and hair on matching
  jaw-fit VRM copies. The neck shadow is baked. Eye materials and morphs stay fixed.
  The offline [shared ink pass](docs/face-bridge.md#shared-illustration-profile) measures
  marked Rose and Headset illustrations and adjusts iris, skin, hair and clothing on
  reviewed Ivory VRM copies. It preserves the face mesh, liner and expressions.
  The [hair flow tool](docs/face-bridge.md#reference-guided-hair-flow) fits the dark
  forelock and long hair span on those Ivory copies, sweeps locks along Blender Bézier
  curves and checks three rear spring chains. The mapping is specific to Ivory.
  The [Ivory eye pass](docs/face-bridge.md#ivory-eye-finish) adds layered violet irises,
  cool lid shadows and crimson liner while preserving gaze and blink geometry.
  Optional [Unity eye lighting](docs/engine-handoff.md#ivory-iris-lighting) moves
  reflections with a camera and directional light. Standard VRM reflections are fixed.
  [Ivory lid fitting](docs/face-bridge.md#ivory-lid-fit) refines lash depth and closure
  and adds two vertical lid expressions. [Unity portrait lighting](docs/engine-handoff.md#ivory-portrait-lighting)
  follows eye pitch and shades the cheeks, nose and neck under a directional light.
  The [Ivory lash and fringe pass](docs/face-bridge.md#ivory-lash-and-fringe-fit)
  adds moving inner corners, lash wings and eyelid folds. The Unity component
  projects the bangs onto the skin. Other players retain a faint fixed shadow.
  The [Ivory skin and hair pass](docs/face-bridge.md#ivory-skin-and-silk) bakes
  skin tones and strand highlights into a VRM copy. Unity Built-in adds
  directional skin lighting and view-dependent hair gloss.
  [Headset contours](docs/face-bridge.md#headset-contours) taper the bangs and jaw
  in a separate VRM. The optional Unity component adjusts line weight with
  distance, softens the lit cheek and shifts ink color under backlighting.
  [Headset view correction](docs/face-bridge.md#headset-view-fit) adds seven
  Blender shape keys for the far eye, cheeks, chin and profile. Automatic
  blending requires the supplied Unity component or three-vrm helper.
  The [Headset face sculpt](docs/face-bridge.md#headset-face-sculpt)
  reshapes the stage 19 face and its 76 keys in Blender. It exports a
  complete VRM and an editable face-only Blender file for each variant.
  [Headset 21](docs/face-bridge.md#headset-midface) softens the nose mark
  and lifts the blush on 20c. Optional Unity and browser shading follows
  the camera and key light. Other VRM viewers use the baked color.
  [Headset 22](docs/face-bridge.md#headset-smile) adjusts the lip curve
  and line weight in the VRM and editable Blender face. The comparison
  viewer adds expression strength, a one-sided smile and all five vowels.
  [Headset 23](docs/face-bridge.md#headset-smile-motion) couples the
  cheeks and lower lids to six expressions. Three matching closed-eye
  poses let the viewer blend a blink while the mouth holds its pose.
  [Headset 24](docs/face-bridge.md#headset-reactions) plays three timed
  reactions in a standalone 360° viewer and Unity. Gaze leads the head,
  smile and blink. The dialogue sample is silent.
  [Headset 25](docs/face-bridge.md#headset-jaw) compares the jaw against
  stage 24 from the front and below. The low-angle correction requires
  the viewer or VertexViewFit in Unity.
  [Headset 25b](docs/face-bridge.md#headset-cheek) smooths the cheek
  outline near the neck and adds comparisons at ±10°.
  [Headset 25c](docs/face-bridge.md#headset-curve) rounds the lower cheeks
  and shortens the chin while keeping all expression deltas.
  [Headset 25d](docs/face-bridge.md#headset-edge) restores a sharper chin
  and reshapes the cheeks for the original oblique view.
  [Headset 25e](docs/face-bridge.md#headset-neon) adds an alternative sculpt by Neon
  and a viewer slider to blend it with 25d.
  [Headset 25f](docs/face-bridge.md#headset-upper-cheek) preserves the 25e jaw
  and compares the shaded cheek against the unlit face mesh at five angles.
  [Headset 26](docs/face-bridge.md#headset-face-outline) keeps 25e intact and adds
  adjustable face outlines in the web viewer and Unity's built-in forward renderer.
  [Headset 27](docs/face-bridge.md#headset-face-sdf) adds directional face shading with
  adjustable strength and softness in both previews. The VRM stays unchanged.
  [Headset 28](docs/face-bridge.md#headset-hair-shader) adds a moving fringe highlight
  and ponytail shading in both previews. The web viewer can also compare a local
  jaw adjustment. The geometry report shows 25 views with neutral shading, depth and normals.
  [Headset 29](docs/face-bridge.md#headset-multiview-fit) fits the visible cheek and jaw to the
  original illustration with eight views limiting shape changes. It saves a separate VRM
  and lets you switch between 25e, 28 and 29 at the same camera angle.
  [Headset 42](docs/face-bridge.md#headset-cinema) adds four camera shots and three grades in the web viewer.
  [Headset 47](docs/face-bridge.md#headset-hybrid-lighting) adds six adjustable material profiles, woven detail and studio reflections to the 46C web viewer and Unity Built-in Forward. This layer runs outside the app and stays separate from the VRM.
  [Headset 48](docs/face-bridge.md#headset-ear-sculpt) rebuilds the ears and adds locks above the headphones in two verified VRM exports. The web viewer can switch back to the original geometry.
  [Headset 45](docs/face-bridge.md#headset-toon-lighting) adds separate skin, hair and fabric lighting in the viewer and Unity.
  For temporary toon or color previews in VRoid Studio on Windows, install the optional Stage 45 `vertexcinema` bundle
  beside the updated DLL, restart, open a model and use [shader_preview](docs/external-api.md#shader-preview).
  The effect stays out of saved models and exports. The workshop background and rim light are web-only.
  [Headset 41](docs/face-bridge.md#headset-coverage-checks) fills gaps around the earcups and nape
  and compares ten views with 40b. Its checks cover sampled contacts, head attachment and eye alignment.
  [Headset 40](docs/face-bridge.md#headset-adjustable-wrench) adds a left-hand wrench with a Blender rig,
  a fitted grip and linked jaw and screw motion in the web viewer and Unity. Other VRM viewers may leave the hand open.
  The [40b correction](docs/face-bridge.md#headset-gaze-alignment) centers each pupil horizontally
  in its iris and adds a view-matched comparison with 40.
  [Headset 39](docs/face-bridge.md#headset-gold-iris) gives the gold iris a shaded upper edge,
  a faceted pupil and a softer reflection. Portable VRMs include the neutral texture. The web
  viewer and updated Unity runtime move the reflection with the camera and light.
  [Headset 38](docs/face-bridge.md#procedural-headset-lashes) builds a skinned upper lid line
  with tapered lashes on a verified 37 copy. Toggle the mesh at the same angle and blink
  amount in the web viewer. The lower rim, crease and iris artwork stay unchanged.
  [Headset 37](docs/face-bridge.md#headset-orbit-stabilization) reduces eye corner tilt during
  camera turns in the web and Unity viewers. Compare it with 36 at the same angle.
  Viewers without orbit correction show the same neutral shape.
  [Headset 36](docs/face-bridge.md#headset-eyeliner-and-lashes) draws a new lash atlas from
  editable SVG on a verified 35 copy. The web viewer and Unity lid shader taper the inner
  corner. Generic VRM viewers show the baked strokes without the skin adjustment.
  [Headset 35](docs/face-bridge.md#headset-eye-opening) reshapes the eye openings of a
  verified 34 copy, preserves full blinks and adds a view-dependent lid tilt in the
  web viewer and Unity with VertexViewFit. Iris textures and gaze controls are unchanged.
  [Headset 34](docs/face-bridge.md#headset-ponytail-shape-and-light) refines the 33 ponytail
  and its spring response. Compare the shape, moving highlights and inter-lock shadows in
  the offline viewer. The lighting needs the viewer or the optional Unity component.
  [Headset 33](docs/face-bridge.md#headset-hairdeck-ponytail) fits long HairDeck strands
  to the existing ponytail springs in a separate VRM. Compare eight views and head motion
  with stage 32 in the offline viewer. The adapter requires Blender and the verified Headset model.
  [Headset 32](docs/face-bridge.md#headset-eyelid-shading) adds adjustable lid shadows,
  sclera tint and lash detail to the web viewer and Unity. It keeps the stage 31 irises.
  [Headset 31](docs/face-bridge.md#headset-iris-lighting) adds gold irises with a dark rim
  and small moving reflections in the web viewer and Unity. The VRM retains the stage 30 eyes.
  [Headset 30](docs/face-bridge.md#headset-vertical-view-correction) softens the chin tip from
  above and smooths the underside from below. The web and Unity view controls drive both
  morphs. The level view keeps the stage 29 shape.
- **Experimental eye makeup** — explicit alpha replacement can change eyeliner opacity and
  silhouette, with exact RGBA backup/restore. Stock eyeliner, eyelash and FacePaint eyeshadow
  edits, visible render changes and save/reopen are verified. FacePaint assets can be prepared
  as editable layers with a model checkpoint. [Scope and examples](docs/makeup-editing.md).
- **[Blender hair meshes](docs/external-api.md#hair-mesh-bridge)** — with Base Hair applied,
  open **N → VRoid → Hair Mesh** to reshape native strand vertices or generate a fringe, side
  locks, back layers and ponytails. Live-sync selected meshes to the app or follow changes in
  a separate Blender mirror. **Save As** after committing. Reopening requires the plugin.
  New locks follow the head in the editor. For VRM 0.x and 1.0, `vrm_export` adds spring bones
  to long generated locks and colliders at the shoulders and back. Set `hair_physics` to
  `auto` (default), `soft`, `firm` or `off`. Check clearance in motion in your target viewer.
- **Experimental hair geometry editing** — inspect hair groups/strands, move a non-root brush
  control point, and restore the edit. Includes backups, revision checks and render verification.
  Save/reopen is tested on a front-hair fixture; automatic hairstyle reconstruction and guide
  editing are not implemented. [Contract and rendering requirements](docs/external-api.md#hair-geometry).
- **VRM export and Unity handoff** — `vrm_export` writes VRM 0.x/1.0 through the app's own
  exporter without the file dialog, and `tools/engine-handoff` places the file in a Unity project.
  A model with Blender additions is merged into the VRM 1.0 file so Unity shows what the app shows.
  After a re-export, `--expressions-from` restores extra single-target face expressions from a
  matching VRM of the same version. The app's own expression editor still lists its built-in controls.
  Unity needs UniVRM. Unreal is not supported yet. [Workflow and limits](docs/engine-handoff.md).
- **Character creation and editing** — create or open a character, let the agent build it, and save
  it (`.vroid`).
- **Editor controls** — work through supported sections (`Face`,
  `Hairstyle`, `Body`, `Outfit`), categories, presets, and individual sliders/colors.
- **Body proportions** — adjust hip and waist width and depth, waist height and curve,
  thigh and calf girth, thigh taper and inner and outer thigh fullness. These controls
  accept −1 to +1, or −2 to +2 with `extend=true`. Use `bottoms_hem_fit` to fit shorts,
  `bottoms_leg_cut` to raise their openings along a curve and `tops_fit` to fit a loose
  shirt over the waistband. On single-material tops and dresses using a `_Tops_` mesh,
  `tops_center_fit` and `tops_underbust_fit` shape the fabric between and below the bust
  independently. `bust_width` and `bust_projection` adjust bust width and forward depth
  together with the clothing. All seven range from 0 to 1. `bottoms_leg_cut_shape` adjusts
  the curve from a flatter hem (−1) to a higher outer rise (+1).
  The plugin saves the settings in `.vroid` and applies them to skin and clothing in previews
  and VRM exports. [Controls and limits](docs/external-api.md#body-proportions)
- **Live visual feedback** — the agent receives rendered previews of the model and preset
  thumbnails, so it decides by looking instead of guessing.
- **High-quality preview render** — configurable MSAA and supersampling (SSAA) plus anisotropic
  filtering keep the preview clean and crisp for the agent to judge.
- **Readable preset names** — VRoid ships no human-friendly names; the plugin supplies them, so
  presets are told apart by meaning rather than an internal id.
- **Corrected English labels** — the editor's English translation gives different sliders the same
  name; the plugin fixes these in the interface.

## How it works

- The plugin attaches to VRoid Studio's **own internal API** and calls it directly. Commands use
  engine methods rather than mouse/keyboard simulation; visual feedback comes from rendered previews.
- Blender additions use a custom renderer managed by the plugin. The matching package is embedded
  through the app's serializer and restored after opening or supported model rebuilds. See the
  [face and accessory bridge](docs/face-bridge.md).
- **[Reference face fitting](docs/face-bridge.md#reference-face-fitting)** — experimental
  offline tool for VRM 1.0. Mark the eyes, lips, jaw and skin sample on aligned crops.
  The tool renders candidates and compares eye and mouth measurements. The included
  profile targets the Headset model with amber eyes. It leaves the editor project intact.
  An optional Headset pass samples five colors from the illustration, reshapes the lids
  and bakes the iris and eyeliner into a separate VRM with MToon contours.
- **[Reusable face styles and eye editor](docs/face-bridge.md#reusable-face-styles)** — transfer
  an annotated portrait profile to compatible VRoid VRM 1.0 faces. The offline editor previews
  eyelid edits, gaze and blinks and exports a copy. Skin shading includes a fixed fringe shadow.
- Because it never touches the GUI, it **keeps working while the window is in the background or
  minimized** — start a long edit, switch to another app, and the agent keeps going.
- **Wine is supported out of the box.** If you run VRoid Studio through Wine on Linux, paths are
  translated in both directions automatically, so agents and scripts on your computer can just use
  normal Linux paths for open/save — there is nothing to configure.

## Requirements

- **VRoid Studio 2.14.0** (Windows, or run through Wine) — [official website](https://vroid.com/en/studio).
- **BepInEx 6 for Unity IL2CPP** — download
  [BepInEx-Unity.IL2CPP-win-x64-6.0.0-be.788](https://builds.bepinex.dev/projects/bepinex_be/788/BepInEx-Unity.IL2CPP-win-x64-6.0.0-be.788%2B5b766a3.zip).
  BepInEx bundles everything else the plugin needs.
- **Optional authoring tools:** ComfyUI for external texture workflows, Blender and Python for the
  experimental geometry bridge. They are separate installations and are not required for basic
  editor control or reopening an already embedded model.

## Installation

1. Install the BepInEx build from **Requirements** into your VRoid Studio folder, then launch the app
   once so BepInEx finishes setting itself up.
2. Copy the plugin file into BepInEx's plugin folder, so you end up with:
   ```
   <VRoidStudio>/BepInEx/plugins/VroidStudioMcp.dll
   ```
3. Copy the two data folders into the VRoid Studio folder (the one containing `VRoidStudio.exe`):
   ```
   <VRoidStudio>/i18n/      # corrected English labels
   <VRoidStudio>/labels/    # readable preset names
   ```
4. Optional: copy the included BepInEx config to keep log files off:
   ```
   <VRoidStudio>/BepInEx/config/BepInEx.cfg
   ```
5. Start VRoid Studio. The plugin is now serving an MCP endpoint at
   `http://127.0.0.1:17891/mcp`.

### What's in the release

The archive ships **only this plugin and its data** — never VRoid Studio itself and never BepInEx
(both are things you install separately):

```
BepInEx/plugins/VroidStudioMcp.dll   the plugin
BepInEx/config/BepInEx.cfg      BepInEx config with logging turned off
i18n/                           corrected English labels
labels/                         readable preset names
README.md  README.ko.md  README.ru.md  LICENSE
```

### Do I need an installer?

The current distribution format is a **plugin/data ZIP**; a standalone installer is not provided.
Maintainers can assemble it with [the packaging script](tools/package-release.sh) after preparing
the build prerequisites in [AGENTS.md](AGENTS.md#build-and-run). An installer could later help select
the right app folder and create a launch shortcut. It would still need to load this plugin to
display extended models; VRoid Studio and BepInEx remain separate prerequisites.

## Getting started

Point your MCP client at the local endpoint. For example:

```json
{ "mcpServers": { "vroid-studio-mcp": { "url": "http://127.0.0.1:17891/mcp", "type": "http" } } }
```

Then just ask the agent for what you want, for instance: *"Create a female character, give her a
short bob and green eyes, then save it to my Documents."* The agent inspects the current sections,
presets and parameters, applies changes, and checks the result on the rendered preview.

## Configuration

Settings live in `<VRoidStudio>/BepInEx/config/com.kokokoshka.vroidstudiomcp.servers.json`. The defaults
are sensible; the ones you might care about:

| Setting | Default | What it does |
|---|---|---|
| `enabled` | `true` | turn the control server on/off |
| `msaa_samples` | `4` | smooths the preview (applied on restart) |
| `render_scale` | `2` | renders the preview at higher resolution for a crisper image |
| `aniso_filtering` | `true` | sharper textures at an angle |

If the preview feels slow, set `render_scale` to `1`.

The address (and these toggles) can also be edited inside VRoid Studio: open **Settings** from the
account icon and look for the **Programmatic Control (MCP)** section at the top.

## Experimental texture editing and ComfyUI

Editable-layer discovery, PNG export/import and backup restoration are available through MCP.
The first verified target is an iris layer: real ComfyUI/Qwen editing, changed 3D preview, exact
restore and `.vroid` save/reopen have been tested. A separate Python bridge supports configurable
API workflows, preview-only review, alpha validation and a deterministic mock mode.
See [setup and commands](tools/comfy-bridge/README.md) and [verification/limits](docs/texture-interop-findings.md).
Custom items currently support read-only discovery; import/apply and VRM export remain unimplemented.

### Recommended image workflow

**Actively use high-quality image generation/editing models, such as Duct Tape, for painted character
detail.** Model choice can materially affect texture quality. Use them for iris artwork, brows,
eyeliner and makeup masks, painted hair detail, and clothing artwork, guided by the original reference.
The bundled Qwen workflow demonstrates the pipeline; it is not a claim of the best visual quality.

1. Export the current texture and identify the exact part, UV placement and alpha mask to change.
2. Generate/edit that part with a capable image model and compare candidates with the original
   reference. Keep the reference as the design authority when reviewing generated interpretations.
3. Fit the reviewed artwork to the actual atlas. Use ComfyUI for compositing, color matching and
   alpha preparation, then import through the texture tools and inspect it on the model.
4. Check front/angled views and save/reopen. Eye openings, hair volume, attachment and collision
   still require native geometry controls or fitted Blender work.

Duct Tape is an example external authoring choice, not a bundled model or a built-in provider
integration. Use an available image tool or a configured ComfyUI workflow; access and model setup
are separate. Generated images improve artwork, but do not automatically become fitted 3D parts.

### Describing the inner eye corner

When asking a model such as Neon to draw or review the eyes, send two labeled crops, one from
the original artwork and one from the current 3D model. Show both eyes at the same angle and
scale. Call out the **inner eye corner (the nose-side end of the upper lash line)**. Describe
where the line turns, where its tip ends relative to the pupil and how it tapers. For a reference
with a downward turn, try this prompt.

> On the model, the upper lash line ends almost horizontally near the nose. Follow the original
> by turning down at the inner edge of the iris and tapering to a fine, dark point level with the
> middle of the pupil. Keep the upper lash thickness, iris position and outer corner unchanged.

Compare the result with the original head-on and from both three-quarter views. Look for a gap
between the lid and the white of the eye from above. Check that the inner tip stays attached to
the lid when the eyes are half closed and fully closed.

## Documentation for developers

- [docs/internal-api.md](docs/internal-api.md) — the reverse-engineered internal API of VRoid Studio.
- [docs/external-api.md](docs/external-api.md) — the control surface exposed to clients (MCP).
- [docs/architecture.md](docs/architecture.md) — how the plugin is built and how to extend it.
- [docs/character-editing-harness.md](docs/character-editing-harness.md) — reference-driven character
  editing, lessons from visual failures, verification gates and session records.
- [docs/quirks.md](docs/quirks.md) — engine behaviours that are easy to get wrong.
- [docs/macos.md](docs/macos.md) — macOS status.
- [AGENTS.md](AGENTS.md) — build/test workflow and conventions.

[docs/artist-agent-prompt.md](docs/artist-agent-prompt.md) is an example system prompt for an agent
that acts as a character artist.

## macOS

macOS is **still under research** and not part of this release. On Apple Silicon it is achievable
(the plugin itself is platform-independent), but it needs BepInEx/Il2CppInterop builds that are not
yet part of BepInEx upstream. See [docs/macos.md](docs/macos.md).

## Experimental Blender face bridge

Same-source Blender eye/face studies can be returned to the app with `face_import`, saved inside
a `.vroid`, and restored on reopen. The same extension supports fitted accessories with supported
bone bindings. Head accessories can carry a [face contour adjustment](docs/face-bridge.md#static-face-contours-with-accessories)
that preserves native expressions and materials. **The plugin is required to display custom geometry.** The exporter targets the
matching captured source mesh and its sampled poses; it is not a general `.blend` importer.
The app's own VRM export does not contain this geometry; the
[engine handoff](docs/engine-handoff.md) merges it into a VRM 1.0 file (checked in Unity on one model).
See the [workflow and limitations](docs/face-bridge.md) and [API](docs/external-api.md#blender-face-bridge).

## AI disclosure

Most of the reverse engineering and the initial implementation were produced with AI coding agents:
**DeepSeek V4.1 Flash** running in **OpenCode**. Every AI-generated result was manually reviewed and
verified against the running app (deterministic in-plugin tests and runtime checks); nothing was
merged without validation.

## Legal

This is an interoperability and automation project. VRoid Studio, BepInEx and other third-party
components belong to their owners and are not included. Use at your own risk.

Sirius is an unofficial fan study. This project has no affiliation with or endorsement from the
rights holders. The MIT license covers the code. Character designs, reference illustrations
and third-party assets remain with their respective owners.

## License

[MIT](LICENSE) © Ilya Chelyadin and vroid-studio-mcp contributors.
