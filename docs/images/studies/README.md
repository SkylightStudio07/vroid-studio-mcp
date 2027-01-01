# Character comparison images

The left panel in each image is a 2D reference. The other two panels are stills of the
same exported 3D character. The portrait rows match the reference angle approximately.
The outfit rows show the models standing so the silhouette and back are visible.
Details hidden in the drawings are interpretations.

## Sirius · Azur Lane · v41

- [Face comparison](sirius-v41.jpg) uses the NovelAI portrait chosen for the study.
  The front and three-quarter views show the same VRM with its soft smile expression.
  The [eye workflow](../../../skills/vroid-character/references/face-review.md)
  describes how the irises move behind the lids and how the lashes follow each blink.
- [Costume comparison](sirius-outfit.jpg) uses the [default Sirius illustration archived by AzurAPI](https://raw.githubusercontent.com/AzurAPI/azurapi-js-setup/master/images/skins/371/Default/image.png).
  The costume study covers the dress, apron, ribbon and shoes. It omits the ship equipment
  and sword. The [fitting notes](../../../skills/vroid-character/references/garment-fit.md)
  cover the curved transition into the waist and the attachment of the laces.

The web renderer loaded the verified v41 VRM with three-vrm and MToon. The face
reference and the costume illustration served different purposes. The NovelAI portrait
is a study reference created separately from the game's artwork.

## Engineer · Vertex Headset · v49

- [Face comparison](engineer-v49.jpg) uses a crop of the original Vertex illustration.
  The camera follows the head tilt in the drawing. In v49 the inner corners of the upper
  lash lines sit farther apart while the irises stay in place. The wider view shows the
  [adjustable wrench](../../face-bridge.md#headset-adjustable-wrench).
- [Costume comparison](engineer-outfit.jpg) shows the full illustration beside a near-front
  view and a rear view. The model uses the revised [ears and hair above the headphones](../../face-bridge.md#headset-ear-sculpt).

The Headset viewer loaded the portable v49 export. Its [hybrid lighting](../../face-bridge.md#headset-hybrid-lighting)
and studio background are viewer effects. The background was disabled for the tilted portrait.

## Capture checks

The Sirius file matched its saved verification record. The VRM embedded in the Headset
viewer matched the portable export. Each still settled for three identical frames before
capture. The comparison sheets use cropping, uniform scaling and JPEG encoding for display.
They show the exported models in a browser. Appearance in the app or another renderer can vary.

| Export | SHA-256 of the VRM used for the captures |
|---|---|
| Sirius v41 | `2d46bece51908ea97cd8225c98b902c4a481a39080aee4b1a075e912c044074d` |
| Engineer v49 | `077ad3256ee6eca3aff8a8a1ba79190f4d2ee55d3df67dee45e36f95bc4cc181` |

Only the comparison sheets are included here. The editable projects, VRMs, source
images and generation metadata remain outside the repository.
