# Blender props and rear views

## Decide what needs geometry

Start from the original silhouette and list the objects, their wearer-side location,
attachment, motion and any surfaces hidden in the drawing. Use approved turnaround views
to resolve gaps. Keep the visible design and the artist's line weight.

| What the viewer sees | Build it this way |
|---|---|
| A case, pouch, helmet, mask, earpiece or raised sole | Give it thickness, a back, a readable edge and a fitted contact surface. Keep removable pieces separate in the source. |
| A strap passing over clothing, a buckle, loop or cable | Trace the entire path, including anchors and the return around the body. Model the bridge over gaps and the clearance through the loop. |
| A coat opening, rolled sleeve, hood or pocket | Build the rim, lining, underside and overlap where they become visible. Check the back panel and seams under the hair. |
| A ponytail, braid or tail | Establish the root, main volumes and bends in profile. Add tapered locks and inner colour once the mass works from behind. |
| A print, seam, stitching, scuff or small badge design | Paint it on the correct UV surface. A raised patch can have a thin modeled base. If asked to replace a recognizable insignia, design a simple original motif. |

For ambiguous parts, turn the camera and hide the prop. If the object should shift against
the garment, open a gap or reveal a contact surface, model it. If a complete second image
of the object remains on the clothing, remove the baked copy. Restore the fabric underneath.
Avoid projecting the reference pose, highlights or fixed shadows onto the back.

## Build and inspect

1. Fit the base clothing before placing anchors. Block out the largest objects in a neutral
   pose. Inspect the front, profile, rear three-quarter and back at the same scale. Hide hair
   and bags temporarily to find unfinished seams. Check the underside from a low angle.
2. Check a plain material view for flat cards, open edges, intersecting shells, floating
   fasteners and normals. Add bevels, UV trim and controlled shading after the volume reads.
   Compare again with final materials and outlines. Match the size of fine accents to the art.
3. Bind rigid pieces to the intended bone. Weight sections that cross joints separately.
   Turn the head, lift an arm and bend the hip where relevant. Refit after body changes.
   Check clearance both at the pose extremes and during the transition.
4. Keep an editable Blender source or generator with named parts, materials and attachment
   data. For removable variants, group related straps, outlines and fasteners with the part.
   Check the stripped version for remnants and holes before saving each requested variant.

## Confirm the handoff

Use the repository's `docs/face-bridge.md` and `docs/engine-handoff.md`. Save a fresh
`.vroid`, reopen it with the plugin and compare the stored and active bridge package.
Inspect the merged VRM separately for mesh presence, binding, outlines and motion. State
which controls live in Blender, which additions require the plugin in the app and which
motions run only in the VRM host. A successful import cannot establish visual likeness.
