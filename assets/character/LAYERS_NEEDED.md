# Quptan: Live2D model brief

Runtime chosen: **Live2D Cubism**, driven from Python through `live2d-py`. Her current art is one flattened illustration cut into 15 rigid parts. A bent elbow or knee shows a cut edge, and the cuts leave a light fringe. This brief is what an artist and a rigger need to deliver.

## Who does what

1. **Artist:** a layered PSD (rules below).
2. **Rigger:** builds the model in Cubism Editor and exports it.
   - A PSD alone can't run; it has to be rigged by hand.
   - **Deliverables:**
     - `quptan.model3.json`
     - `quptan.moc3`
     - texture PNG(s)
     - `quptan.physics3.json` (hijab and jacket sway)
     - a `.cdi3.json` with the parameter names
3. **Quptan's code:** drives the parameters every frame from the scene system (walk, dances, gestures, face). It also moves, rotates and flips the whole model for walking across the screen, lying down and the spin.

## Editor version and licence notes (checked 30 Nov 2026)

**Cubism Editor FREE limits:**
- 30 parameters
- 100 art meshes
- 50 deformers
- 30 parts
- one texture, up to 2048 px

**The contract below needs about 34 parameters, more than FREE allows.** Either the rigger uses PRO, or we drop the optional ones (marked *opt*) to fit 30.

**SDK licence:**
- Individuals and small businesses (under ¥10M a year in sales) are exempt from the publication licence. "Expandable applications" (avatar tools and the like) are not exempt.
- Live2D's Core binary can only be redistributed under the rules in its `RedistributableFiles.txt`.

**Live2D's sample models:** internal testing only; never shipped.

## PSD rules

- **Size:** about 2600 px tall. The texture is packed later; one 2048 px texture is the FREE limit.
- **Background:** fully transparent, exported with straight alpha. No white matte (the cause of today's fringe).
- **Pose:** front-facing and neutral.
  - Arms slightly away from the body.
  - **Hands out of the pockets.**
  - Feet a little apart.
- **One layer per moving piece.** No merged groups. Name layers in English.
- **Overlap under every joint.** Each piece keeps going past its joint, with a rounded end painted underneath its neighbour:
  - **Shoulder:** the top of the upper arm, about 15% of its length under the jacket shoulder.
  - **Elbow:** the forearm top, as a rounded cap under the upper sleeve, and the upper arm's end past the elbow.
  - **Wrist:** the base of the hand, under the cuff.
  - **Neck:** the bottom of the neck, under the hijab and collar.
  - **Hip:** the top of each thigh, under the jeans waist.
  - **Knee:** the top of the shin, as a rounded cap behind the thigh.
  - **Ankle:** the top of the boot, under the jeans cuff.
- **Shadows:** none painted across a joint.

## Layers, back to front

1. Hijab back drape.
2. Far arm (her left): upper arm, forearm, hand.
3. Far leg: thigh, shin, boot.
4. Near leg: thigh, shin, boot.
5. Jeans waist and hips, with the belt.
6. Shirt and neck.
7. Jacket back panel and shoulders.
8. Jacket front flap, left; jacket front flap, right.
9. Jacket hem, and both jeans cuffs, each its own layer.
10. Head base: skin with no features. Ears, if visible.
11. Hijab front frame.
12. Face features, each its own layer:
    - eye whites
    - irises and highlights
    - upper and lower lids
    - closed-eye line
    - happy eye arcs
    - left and right brows
    - mouth: upper lip, lower lip, mouth inside, teeth, tongue
    - blush
    - tears
13. Near arm (her right): upper arm, forearm, hand.
14. Extra hand drawings, both sides:
    - fist
    - pointing
    - waving
    - half of a heart-hands shape
    - holding (curled around an object)

## Parameter contract

The rig must expose exactly these IDs, so the existing action library can drive the model. Angles are in degrees, at the joint pivot (the centre of the rounded overlap).

| ID | Range | Meaning |
|---|---|---|
| `ParamAngleX` / `ParamAngleY` / `ParamAngleZ` | -30..30 | Head turn, nod, tilt |
| `ParamBodyAngleX` / `ParamBodyAngleY` / `ParamBodyAngleZ` | -10..10 | Torso turn, lean, tilt |
| `ParamBreath` | 0..1 | Breathing |
| `QArmLUpper`, `QArmRUpper` | -180..180 | Shoulder swing (0 = arm hanging) |
| `QArmLLower`, `QArmRLower` | 0..150 | Elbow bend |
| `QHandL`, `QHandR` | 0..4 | Hand shape: 0 open, 1 fist, 2 point, 3 wave, 4 heart-half (switch part opacity) |
| `QHip` | -20..20 | Hip sway |
| `QLegLUpper`, `QLegRUpper` | -100..100 | Hip joint swing (90 = sitting) |
| `QLegLLower`, `QLegRLower` | 0..120 | Knee bend |
| `QFootL`, `QFootR` *opt* | -30..30 | Ankle |
| `ParamEyeLOpen`, `ParamEyeROpen` | 0..1 | Blink |
| `ParamEyeLSmile`, `ParamEyeRSmile` *opt* (one shared is fine) | 0..1 | Happy arcs |
| `ParamEyeBallX`, `ParamEyeBallY` | -1..1 | Gaze |
| `ParamBrowLY`, `ParamBrowRY` | -1..1 | Brows up/down |
| `ParamBrowLForm` (shared) | -1..1 | Worried ↔ angry |
| `ParamMouthOpenY` | 0..1 | Talking |
| `ParamMouthForm` | -1..1 | Frown ↔ smile |
| `ParamCheek` | 0..1 | Blush |
| `QTears` *opt* | 0..1 | Tears |
| `QArmsFront` | 0..1 | **Draw-order switch:** forearms and hands in front of the face (cover face, wipe tears, blow a kiss, hand to mouth) |

**Physics** (hijab, jacket hem, sleeves) is driven by the angle parameters through `physics3.json` and needs no extra IDs.

**Handled outside the model:** her position on screen, the lie-down rotation, the flip used for spins, and props.

## Optional, later

The same set for a three-quarter view, a side view and a back view, for real turns and spins.
