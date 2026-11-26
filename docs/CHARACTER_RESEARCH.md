# Character generator: research notes and process

How the base-body and tailor generators (`ling/chargen.ling`) arrive at their numbers, and how to use them to get from a
Wind Waker hero to a Twilight Princess one.

## 1. What the research found

**Wind Waker (2002) Link**
* About 1,674 vertices / 2,802 triangles for the whole character. Flat colours; the body shares a tiny texture and many
  solid-colour areas (the hair) all sample a single texel.
* The face is not part of the head mesh: eyes, eyebrows and mouth are separate meshes floating a hair above the face (and the
  pupil sits a hair above the eye to avoid z-fighting). Link's face set is 7 eye shapes, 6 eyebrows, 9 mouths and 1 pupil;
  the pupil is a mask, so looking around is a UV shift, not geometry.
* The look was deliberate: loose, stubby, 3-heads-tall proportions and big expressive eyes (Aonuma: the expressions came out
  of the cel-shading decision). The developers later admitted the proportions were too short for riding, which is why the
  follow-up became Twilight Princess.
* Source: [Link's Expressions (Medium analysis)](https://medium.com/@gordonnl/eb7beae2c62c),
  [Nintendo Life interview](https://www.nintendolife.com/news/2016/12/eiji_aonuma_and_satoru_takizawa_on_the_fate_of_wind_waker_2),
  [Polycount threads](https://polycount.com/discussion/comment/1655607).

**Twilight Princess (2006)**
* Realistic direction (answer to fan feedback): about 6,900 polygons for Link (2,800 for Wind Waker); characters sit in the
  3,000 to 7,000 triangle band with small 256 x 256 textures. Link is a lean ~7-7.5 head figure.
* Reference heights (fan-maintained list built from figure scales, treat as estimates): Ganondorf 2.30 m, Zant 2.08 m,
  Zelda 1.68 m. Midna in her imp form is a small, big-headed creature with thin limbs (design: Yusuke Nakano).
* Source: [Zelda Wiki measurements](https://zeldawiki.wiki/wiki/User:SnorlaxMonster/Measurements),
  [polygon-count compilation](https://arunbains.blogspot.com/2011/05/poly-count-research.html),
  [Midna](https://en.wikipedia.org/wiki/Midna).

**Face topology (professional practice)**
* Edge loops follow the muscle rings: a loop around each eye, a loop around the mouth, joined by loops over the cheeks; the
  nose is built from quads; 3- and 5-sided poles are placed away from the eye and mouth loops, never 6+.
* Stylised faces enlarge the eyes on purpose and add loops for lids and creases; narrower neighbouring edges make a sharper crease
  once smoothed.
* Block out big to small: sphere, then chin / jaw / cheek / brow planes, eye sockets, nose, mouth, ears.
* Sources: [Gnomon topology workshop](https://www.thegnomonworkshop.com/workshops/topology-for-animated-characters),
  [Blender Artists: head with face loops](https://blenderartists.org/t/modeling-a-head-using-face-loops/395092),
  [Proko: building facial features](https://www.proko.com/lesson/building-facial-features-step-by-step).

**Tailoring (how the clothing generator thinks)**
* A tailor takes bust/chest, waist, hip, neck, shoulder width, sleeve and inseam measurements, drafts each pattern piece from
  fractions of them (quarter chest, quarter waist ...), adds ease and seam allowance, and tests the fit before the final cut.
* In `chargen.ling` the "measurements" are the body's own cross-sections (torso, arm, leg and foot rings), every garment is a loft
  through those rings pushed out by *fit ease* + *cloth thickness*, and flare, hem, sleeve and collar are just offsets along them.

## 2. Measured from a professional character (queen.glb, VRM rig)

A rigged anime-style model from the Soul Symphony project, measured with `tools/glb2lmesh.py`'s loader (all as fractions of
the head height, unless noted):

| Landmark | Value |
|---|---|
| Total height | 4.9 heads |
| Head width / depth | 0.96 / 0.61 head-heights (wide, shallow face plane) |
| Eye line (chin = 0, crown = 1) | 0.37, i.e. well *below* the head's middle (realistic is about 0.5) |
| Brow | 0.55 |
| Nose tip | 0.24 |
| Mouth | 0.15 |
| Eye (white) width | 0.31 of head height each; iris about 0.85 of the eye width |
| Crotch height | 0.49 of total height (legs about 2.4 heads) |
| Shoulder joint half-width | 0.075 of height; wrist half-span 0.39 of height (T-pose) |
| Upper arm / forearm | 0.16 / 0.15 of height; thigh / shin 0.17 / 0.21 |

Verbal contour description of the head, front to back and top to bottom: a wide, rounded cranium; a flat forehead plane that
falls to a shallow brow; eyes set low and wide, each taking nearly a third of the head's width; a small, low nose that barely
leaves the face plane; a very short philtrum with a tiny mouth near the chin; a jaw that tapers quickly into a pointed chin;
ears level with the eyes. That is the recipe for the "big eyes, small nose and mouth, low features" cartoon face, and it is what
the Wind Waker and chibi presets lean towards (flat decal eyes, nose length 0.05 to 0.1, eye height lowered 0.12 to 0.14).

## 3. The process the base body follows

All sizes are in head units; the preset sets the numbers, the dialog adjusts them.

1. **Landmarks**: heads tall = leg + torso + neck + 1. The character's height divides into those parts.
2. **Torso**: one loft through ellipse rings at hip, waist, ribs, chest, shoulder line, neck base and neck (muscle widens the
   chest and trapezius, fat the waist and hips).
3. **Legs / feet / arms / hands**: lofts through rings (thigh, knee, calf, ankle; shoulder, deltoid, elbow, forearm, wrist);
   feet are a loft along Z; hands are a palm loft plus either a mitten or four finger lofts and a splayed thumb.
4. **Head**: a sphere displaced by gaussian landmarks. Each feature is a bump or dent in sphere coordinates (u across, v up):
   jaw taper and chin length / point, cheeks, brow ridge, eye sockets (flat, deep, hooded, puffy), nose bridge, tip, wings and the
   recess under it, lip mound and mouth corners, back of the skull.
5. **Eyes** are separate meshes (like the game): a sclera ellipsoid (a ball, or flattened to a decal), a limbal ring, an iris and
   a pupil patch (round, vertical slit, horizontal goat, diamond, star) plus a highlight. Eye shape, tilt, size, spacing, height,
   socket style and set-in depth are parameters.
6. **Brows and lips** are ribbons laid on the face surface (smile / frown curve, thickness, tilt, arch).
7. **Ears** are tapered lofts; round to elf-pointed is one slider.
8. **Hair** is a shell (cap) with tuft, long or spiky variants.
9. **Colour** is per face (`fcol`): skin tone ramp with an optional tint (blue-grey imp, green), iris hue / saturation / brightness,
   hair HSV.

## 4. Presets (head units)

| Preset | Heads | Character |
|---|---|---|
| 0 Wind Waker Link | 3.0 | 1.25 m, huge round head, stubby limbs, mitten hands, big flat decal eyes, almost no nose |
| 1 Twilight Link | 7.3 | 1.75 m, lean athlete, hooded eyes, soft elf ears, split fingers |
| 2 Midna (imp) | 3.4 | 1.05 m, thin long arms, oversized head, pointed chin, blue-grey skin, orange eyes with horizontal pupils |
| 3 Ganondorf | 8.2 | 2.3 m, broad frame, heavy brow ridge, deep sockets, slit-pupil gold eyes |
| 4 Zelda / slender elf | 7.5 | 1.68 m, narrow shoulders, long neck, almond eyes, long elf ears |
| 5 Chibi | 2.6 | 0.9 m, giant flat eyes |

Six more everyday presets sit beside them: 6 Villager (man), 7 Villager (woman), 8 Child (~4.7 heads), 9 Elder (thin, grey, heavy
brow, long nose and ears), 10 Brute (huge, heavy, short neck), 11 Anime hero (tall, huge tilted flat eyes, spiky blue hair).

In the dialog the presets are buttons across the top. Clicking one resets every slider to its neutral value, so the preset looks as
designed, and then you tweak (**Reset sliders** goes back to the chosen preset). A live 3D preview sits to the right of the sliders
(Body / Face views, drag to orbit, wheel to zoom, Spin, Live or Update). It rebuilds when you let go of a slider; it uses the same
code as Generate (at a slightly coarser mesh detail), so the result matches. The tailor dialog has the same presets (outfits) and
preview, drawn on the last generated body. The preview objects live only while the dialog is open: they are not in the scene,
the selection and your tailor measurements are put back when you cancel.

Every preset is only a set of base values: you can start from Wind Waker and push `Leg length` to 1.6 and `Head width` down to
get a "Twilight-ish" body, or sculpt anything between Midna and Ganondorf.

## 5. Using it

* **Generate > Character Base Body (WW .. TP)** opens the 8-tab dialog (Size, Torso, Limbs, Head, Eyes, Face, Colour, Hair).
  Values are adjustments of the preset: `m` rows multiply it, `a` rows add to it, rows marked "-1 preset" replace it.
  "Separate part objects" builds Head, Eye.L / .R, Brow, Mouth, Torso, Arm / Hand / Leg / Foot .L / .R, Ear, Hair as objects;
  otherwise one merged, optionally rigged (19 bones + auto weights) mesh.
* **Generate > Character Tailor (clothing)** fits garments to the last body: top (tunic / shirt / robe / armour surcoat),
  sleeves, belt, skirt, trousers / shorts / leggings, boots / shoes, gloves, breastplate, pauldrons, scarf, cape, hat (pointed cap,
  hood, circlet, helmet). Outfit presets: hero, commoner, royal robe, armour, imp wrap, custom. Garments are separate objects with
  per-face colours (trim bands, dye gradient) and a draw *layer* so clothes always paint over skin.
* Garments are not rigged. To pose a dressed character, bind each garment to the same bones (Rig mode) or bake the pose first.
* The measurements the tailor uses are kept for the session, not in the .lmesh file: generate the body, then tailor it.
