# Fitted garments

Use this when a garment bridges a hollow, a panel kinks in profile, fasteners stretch
or skin seems to show through. Preserve the approved body, costume cut and coverage
unless the requested change includes them.

## Locate the defect

Capture the reported camera, front, both obliques, profile and a low angle. Move arms
clear for the side view and restore the intended pose for comparison. Compare plain
geometry, final materials and the same garment with separate trim hidden. Keep the
original level of zoom for judging the result.

| Symptom | Evidence and first action |
|---|---|
| Both skin and garment have the wrong outline | Check pose and scale. If body changes are in scope, compare width in front and projection in profile separately. |
| Fabric spans a hollow or slopes straight into the waist | Compare corresponding skin and cloth cross sections at several heights. Trace the centre, side seams and first row of ties. Review cloth curvature even when clearance is positive. |
| A dark line appears only at certain angles | Isolate outline extrusion, overlapping trim, material boundaries and normals. A raised edge with its own outline can make a broken second line. |
| Skin appears at an opening | Check the skin visibility mask, garment cut and lining. Compare posed surfaces and their weights before painting over a gap. |
| A button floats or laces stretch during a turn | Compare attachment points in rest and posed space. Refit the anchors and their weights to the local panel. |

## Choose the edit

**Native app.** Discover the current Body parameters with `enter`. On a supported
single-material `_Tops_` mesh, including a dress using that mesh type, start from a
saved baseline. Vary `tops_center_fit` and `tops_underbust_fit` independently.
Use `tops_fit` for the waist and hip region. These fit controls leave the neckline cut
and skin mask intact. Finish choosing the preset and fit before edits bound to a
specific mesh fingerprint. `bust_width` and `bust_projection` move **both** the body
and fabric. Use them only for an intended proportion change. See the Body controls
in `docs/external-api.md` for ranges and persistence.

**Blender or a direct VRM revision.** When the panel lacks a smooth transition, trace
curves across the panel and down into the waist. Shape the return under the bust
with a gradual falloff into untouched cloth. Preserve the opening, placket alignment
and UV seams. Inspect the side silhouette and the spacing of each lace crossing.
In the Sirius study the top pair stretched across a broad diagonal even though the
shell cleared the skin. Reshaping the panel and refitting the ties solved both symptoms.

- For flexible trim, locate each attachment on the edited garment triangle. Interpolate
  position, normal and joint weights with the same barycentric coordinates. Resolve UV
  overlaps against the intended island and side. Reject samples outside the triangle.
  A nearest point in 3D can jump from a cuff to the torso or from cloth to lining.
- Offset along the surface normal. Keep braid crossings at distinct depths. For a
  rigid button, give the entire piece its anchor's weights. For piping, share each
  sample's weights around its cross section. Combine weights by joint, retain the
  influences supported by the export and renormalize.
- Keep fine stitch marks in the texture. Give raised edges, rolled hems and fasteners
  geometry when their depth is visible. Check with [separate parts hidden](blender-props.md)
  for duplicate baked details. Preserve an editable source or generator.

## Verify the fitted region

1. Check finite coordinates, triangle area and orientation, normals, valid joints and
   normalized weights. Compare the locked body, face, rig, textures and expressions
   with the parent. Document any intentional exceptions.
2. Evaluate skinned geometry in a common coordinate system. For a bodice, useful
   poses include rest, arms lowered and raised, twisting each way, leaning forward
   and arching back. Inspect attachment motion and test relevant intermediate poses.
3. For a local Blender BVH check, select the region on the rest mesh and follow those
   triangles through each pose. Report shell against skin separately from shell
   against itself. For self-overlap, exclude shared boundaries. Treat UV splits
   as adjacent only when they represent the same seam and move together. Never weld
   independent layers merely because they touch in one frame.
4. Record the tested region, omitted trim and any intended embedded roots. Inspect
   rendered masks and side views too. Triangle overlap alone misses a floating part
   or an angular silhouette. Reopen the exact export and repeat matched stills.
   Report static pose coverage separately from spring motion, cloth simulation and
   verification in another host.
