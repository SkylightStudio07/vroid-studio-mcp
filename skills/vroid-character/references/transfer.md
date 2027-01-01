# Transfer a portrait workflow to a different character

## First trial

Pick one costume and one authoritative illustration. Keep other costumes out of the
measurement set. Record the allowed use of inferred views, the wearer-side convention,
and three features that make the character recognizable without props. Scope the first
trial to the head and shoulders when the user wants to evaluate transfer. Continue into
the rest of the brief when requested.

1. Start clean. Save the base, document the live model and capture a plain portrait.
   Inventory face surfaces, eye pivots, rest pose, expression names, hair layers, material
   names and UV islands. Record hashes of actual inputs and the first exported VRM.
2. Match camera elevation, perspective, expression and visible head height. Keep an
   original-pose comparison separate from the neutral geometry review. Align the portrait
   by a similarity transform. Record crop coordinates and scale. Leave occluded landmarks
   unknown. Use generated angles to diagnose continuity within the approved scope.
   For an eight-view review, retain the approved front and pair ±45°, ±90° and ±135°
   with a rear view. Record the source of each angle. Two drawings derived from
   the same model can repeat its jaw shape. Check asymmetric details and seams
   between adjacent views before accepting an inferred feature.
3. Test the face, one hair overlap, one raised detail and one material boundary early.
   Carry that small sample through save, reopen and a clean export. Record which steps
   ran unchanged, needed new measurements, needed code or remain unverified. This
   separates a reusable method from a character-specific demonstration.
4. Save reference, unchanged parent, candidate and restored parent at matching views.
   Wait for the app's completion signal and three identical nonempty frames for stills.
   Compare the whole frame and the affected region. Inspect both sides even for a
   symmetric design. Keep motion checks separate from still-frame checks.

## Diagnose before adding another layer

Use the named sections of `docs/face-bridge.md` as worked examples. Many
`headset_*.py` tools reject different hashes, topology or slots by design. Preserve
these guards. Rebuild correspondences and tests from the new asset. A shared illustration
style may transfer stroke ratios and palette relationships. It conveys no permission
to reuse face geometry, material masks or the previous character's measurements.

### Face, jaw and line work

- Trace cheek widths at eye, nose and mouth heights, the turn into the jaw and the last
  arc of the chin. Normalize to head width. Compare front, both obliques, profiles and
  high/low views. A triangular face can come from a straight cheek-to-tip segment.
  Adjust curvature locally and keep chin length and upper cheek width separate.
- Compare a flat silhouette, shaded surface and outlines in the same camera. Inspect
  the neck separately if it protrudes behind the jaw. Ripples appearing only with
  ink or side light call for checking outline width, split normals and shadows.
- Preserve expression deltas when moving the rest surface. Sample a smile, speech
  and closure through the transition. Try view-dependent correction only after the
  static mesh holds up. Sweep through camera boundaries and back to detect jumps.
  See Headset jaw, upper cheek, face outline, face SDF and multiview fit.

### Eyes and gaze

- From each original crop record the upper band thickness at several points, medial
  drop, outer corner angle, lower contour, crease hue, lash accents, exposed iris height
  and pupil position. Divide distances by that eye's width. Identify deliberate left/right
  differences before mirroring. See [Face review](face-review.md).
- Separate aperture, ink, iris shading and eye scale in comparisons. Trace the moving
  lid boundary for liner and tapered lash roots. Keep a skin-colored crease separate
  from dark makeup. Inspect the orbital cavity from above and the far eye in profile.
- Preserve the selected pair in a neutral fit. Default to independent iris surfaces
  even for a single source image. Follow [the eye motion checks](face-review.md#add-motion-on-a-separate-copy)
  on the new face. Compare neutral gaze with tracking disabled, then move left,
  right, up, down and back to center. Inspect both white
  wedges and pupil centers. Check pivot, projection, depth and host look-at transforms
  before repainting. Scale around each eye's own center. Headset's 105% was a choice
  for one face. Reassess aperture, iris exposure, lash roots and brows on the new face.
- Verify both eyes at intermediate blink weights, closed, winking and reset. Look for
  liner crossing the iris, leaked pupil color, lash detachment and white fringes.
  See Headset gaze alignment, burgundy liner, aperture and iris values, temples and eye scale.

### Hair, attachments and cloth

- Build scalp coverage, crown flow, nape, inner locks and outer silhouette in that order
  when blocking hair. Inspect behind accessories with them on and off from both
  profiles and rear obliques. Check backface culling, normals and binding before filling
  a gap. Carry highlight position and strand direction across new locks using the
  neighboring material and appropriate UVs.
- Give an exposed ear or layered ornament a rounded edge, recessed interior and
  tapered, uneven groups. Inspect the roots, underside and silhouette. A painted dark
  sawtooth can read as a seam in close-up. See Headset coverage checks and ear sculpt.
- Use [Blender construction](blender-props.md) for shaped details. Check evaluated
  triangles after modifiers, including fasteners, folds and joint transitions.
  Separate intentional embedded roots from unwanted gear intersections. Check both
  ends of travel and intermediate poses for held objects. Preserve a clean rest asset.
- Fit cloth and lining first. For stretched closures, a sharp fold or a suspected
  intersection, use [Fitted garments](garment-fit.md). Test a turn and return for
  moving hems and hair in the target host. A rigid app preview establishes attachment only.

### Rendering and delivery

- Begin with unmodified lighting. Keep the illustrated face and eyes readable.
  Tune hair highlight direction, face shadows and local outlines independently.
  Compare under a moving key light before baking highlights. Look for double shading.
- To combine toon and physical reflections, identify fabric, leather, polymer and metal
  on this costume. Check shared skin atlases with a visible mask. Toggle each response
  separately and inspect light and dark angles. Compare the disabled pass with the
  saved baseline. See Headset toon lighting, hybrid lighting and cinema.
- Distinguish native app edits, embedded bridge additions, post-export geometry and
  viewer or Unity effects. Reopen the saved source and independently import the exact
  shipped VRM. Test a neutral fallback without custom rendering. Use
  `docs/engine-handoff.md` for merge, version compatibility and Unity checks.
- For an offline comparison viewer, verify the embedded model against the delivered
  file by hash. Hold framing, orbit, pose, light, expression, blink and gaze across
  version switches. Switch back and compare the restored view. Exercise reset and a
  narrow viewport. Camera or pointer input tests the viewer's gaze driver only.
- Record actual inputs, version, changed parts, locked-region comparisons, view labels,
  unsupported features, known defects and review status in the session. If packaging
  was requested, include editable sources or generators, profiles, previews and host
  instructions. Extract to a fresh location and compare file hashes before delivery.
  Keep local study assets and credentials out of the code repository.
