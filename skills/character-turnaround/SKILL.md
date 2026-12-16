---
name: character-turnaround
description: Turn one character reference into a T-pose four-view turnaround sheet (front, side, back, three-quarter) with agy's image generator (Gemini, "Nano Banana"), check the views against each other, cut part layers and depth guides, and compare a 3D render against a view by silhouette. Use when starting or reviewing a 3D character model (VRoid, Blender, VRM) from a reference image, or when the user asks for a 턴어라운드, 4면도, 삼면도, T자 시트, 분절 or 뎁스맵 of a character. Not for sprites or animation (use sprite-motion) and not for general illustration (use nai-image).
---

# Character turnaround

One reference picture shows one angle. Modelling from it means guessing the other three, and each
guess costs a model version. This skill makes the guesses once, on paper, where the user can
accept or reject them before any modelling time is spent.

## Rules

1. **The user's reference is the authority.** Every generated view is an estimate. Where a
   generated view disagrees with the reference, the reference wins and the view is regenerated or
   marked. Record which details are visible in the reference and which were invented (back of the
   hair, back of the outfit, hidden hand).
2. **Record what the user approved for each character.** Show the sheet and identify guesses
   before using it. Reuse an existing decision for that sheet. Approval for proportions and
   garment placement leaves the back undecided. If the user also approves unseen rear surfaces,
   use those views for the hidden seams, lining and attachments. Keep the original in charge of
   visible details. Record later corrections alongside the views they affect.
3. **agy runs one job at a time**, never with `--dangerously-skip-permissions`; the script grants
   per-run permissions. Do not read anything under `~/.gemini`. Never buy credits.
4. **Image quota is small and `agy usage` does not show it.** About 15 images in a few hours has
   hit a 429 before. Plan the calls, state the count to the user before a batch over five, and on
   a 429 stop and report the reset time instead of retrying.
5. Existing characters from games or anime are for the user's personal study. Do not publish the
   sheets or the model built from them.

## Folder

Keep one folder per character, outside git when the project ignores art work:

```
<character>/
  reference/        the user's originals, untouched
  turnaround/       sheet.png, views/, prompts/, sheet.json (measurements + invented details)
  parts/            layer cuts and depth guides
  review/           render-vs-view comparisons
```

## Steps

### 1. Read the reference

Look at it and write down, before generating: hair shape and colour, eye shape and colour, outfit
pieces, accessories, asymmetries (which side), body proportion in heads, and what cannot be seen.
Use the character's own left and right. Follow each visible strap, bag and hair tie from front
to side to back. Mark what disappears behind hair or a coat. Keep the untouched head and eye
crops from the original for a separate face pass.

### 2. Generate the sheet (1 image)

Write the prompt to `turnaround/prompts/sheet.txt` from the template below, then:

```
python <skill>/scripts/run_agy_image.py --prompt-file turnaround/prompts/sheet.txt \
  --ref reference/<file> --aspect 16:9 --name sheet --out turnaround
```

Run it in the background; a call takes a few minutes. The script prints the copied file and
writes `sheet.agy.log`. `ok: false` with exit 0 from agy usually means a refused tool or a 429:
read the log.

Template (fill the bracketed parts from step 1):

```
Character model sheet of the character in the reference image, for a 3D modeller.
Four full-body views of the same character in one row, left to right: FRONT, SIDE (facing
right), BACK, THREE-QUARTER. Same scale in every view: heads on one horizontal line, feet on one
horizontal line. T-pose: arms straight out horizontally, palms down, legs slightly apart
(side view: arms at the sides so the torso is visible). Orthographic, no perspective, eye-level
camera. Neutral face, mouth closed, eyes open. Hair and clothes hang still, no wind.
Keep exactly: [hair], [eyes], [outfit pieces], [accessories and which side each is on].
Preserve the original line weight, eye angles, fringe breaks, colour relationships and cel
shading. Keep the same worn accessories and attachment points as the figure turns. Show the
back of each visible layer, including [collar, straps, lining, closures]. Keep loose items
clear of the body silhouette when they would hide the garment cut. Plain white background,
no added props, no text, no labels, no ground shadow, clear empty gap between the views.
```

### 3. Check the views

```
python <skill>/scripts/sheet.py split turnaround/sheet.png --out turnaround/views
python <skill>/scripts/sheet.py measure front=turnaround/views/front.png side=... back=... quarter=...
```

`measure` fails when figure heights differ by more than 2 % or the front and back width profiles
differ by more than 2 % of the height (`front_back_worst_row` is the 1/40 band from the top where
they differ most). Numbers catch scale drift only. Then look at every view yourself for: one-sided
details on the correct side in each view, the side view agreeing with the front on fringe length
and hair length, the same outfit pieces in all four, hands with five fingers. Regenerate once with
the failure named in the prompt; after two failures show the user what keeps going wrong.

### 4. Detail views (optional, 1 image each)

For faces, start from the **original portrait and eye crops**. A generated full-body sheet
can soften the upper lashes, change the inner corners or shorten the hair. Use a separate
eye request with a bare-eye render when painting for VRoid. Pass the original's upper-line
weight, nose-side endpoint, iris exposure and gaze to the artist. If a mask conceals the
mouth, label any proposed lower face as an interpretation and keep the visible eyes locked.

For an accessory, supply the original detail and only the approved views needed to resolve
its depth or attachment. Label uncertain rear details as guesses in the handoff.

### 5. Optional parts and depth guides

Use these guides when they resolve a real uncertainty. Plan separate Blender geometry for a
part that stands proud of the body, casts a changing silhouette, swings or can be removed.
Keep painted guides out of the finished garment texture when they depict that same part.

Give the accepted view as `--ref` and ask for one layer per call on the same canvas:

```
From the reference image, output ONLY [the front hair / the back hair / the jacket / ...].
Same canvas size, same position and scale as the reference, nothing moved. Paint in the parts
that were hidden behind other layers. TRUE transparent background, alpha channel, PNG,
no checkerboard.
```

Zero alpha below 8 before use (stray specks). Stack the layers and diff against the view; a mean
difference of a few levels out of 255 is normal.

For depth, ask for "a greyscale depth map of the reference image, same canvas, white nearest,
black farthest, no outlines". The values are relative: use them to judge hair volume and accessory
thickness, not as measurements, and do not build a mesh straight from them.

### 6. Compare a render with a view

Render the model from the matching camera (front or back, T-pose or the same pose as the view,
plain background) and run:

```
python <skill>/scripts/sheet.py compare turnaround/views/front.png <render.png> --out review/front.png
```

It scales both silhouettes to the same height and writes reference | render | overlay | diff
(red = only in the reference, blue = only in the render) with IoU and the height where they differ
most. Background removal is by alpha, or by distance from the corner colour when there is no
alpha, so a gradient background gives a wrong mask: check the diff panel. A high IoU means the
outline matches; face, colour and line quality still need eyes on the overlay.

## Handing over to the model

Hand over the original crops, the permitted uses of each view, character-side asymmetries,
unknowns and a list of parts to model in Blender. Block in large props with the body, hair
and clothing so the profile and back can be judged before painting. Compare like poses and
keep the relevant comparisons next to the saved version. For a limited approval, compare
only the approved aspects of the sheet.

In `vroid-studio-mcp`, also follow `docs/character-editing-harness.md`.
