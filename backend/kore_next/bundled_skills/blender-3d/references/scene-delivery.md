# Scene review and delivery

Read when showing scene progress and before final rendering or export. Once a useful
actual scene render is available, embed it in a user-facing chat update and continue work.
Use the existing local-file media presentation with its actual saved path. Label it as a
Blender scene preview, distinct from the earlier generated reference image, and mention
remaining work briefly. Reuse inspection renders; show meaningful revisions rather than
every debug frame or duplicate image. Posting these results does not request approval or
mark the overall task complete. A sidebar listing or text-only progress report is insufficient.

Work under
`/workspace/models/blender/<scene>/<revision>/`; keep original inputs and pack textures or
use persistent relative files. Place lights and cameras in explicitly visible collections.
An add-on can leave a hidden control-shape collection active. Reopen the saved file in a
clean process to check missing textures and actual camera visibility.

Compare a low-cost final-camera render with the inspected environment reference and the
original image for recreation. Use the assembled-result checks in
[scene-assets.md](scene-assets.md): projection, subject size/placement, depth, defining
forms/materials, lighting and background joins. Inspect the permitted camera range rather
than one favorable view. Asset existence and polygon counts do not establish visual fidelity.
Apply [materials.md](scene-materials.md) to the large visible surfaces and repeated props: check
intentional appearance, texture scale, seams, reflection and transitions under the final
lighting. Resolve unintended default/blockout shading before final delivery, while keeping
an explicitly requested flat, toon or clay style. Verify the saved/exported appearance too.

For supplied characters, replay the selected actions throughout the scene. Check scale,
anatomical facing against travel, ground contact, paths, occlusion and actual contact props.
Preserve action names, timing and skinning. Do not apply import corrections independently
to mesh and armature, double root translation, or replace skeletal motion with a turntable.
Scene placement may be repaired here. Return a missing reach/grip or bad deformation to
the caller as concrete unfinished character work, preserving the scene revision and actual
prop targets. The complete performance is ready only after those corrections and replay.

An empty/static scene needs a useful still or 3D preview, not skeleton checks or invented
animation. For an animated scene, render a complete low-resolution clip before expensive
output. Use PNG frames when resumable rendering helps; encode H.264 MP4 with `yuv420p`,
even dimensions and `+faststart`. Inspect duration, dimensions and streams with `ffprobe`,
decode the result and watch it. Stills establish only sampled-pose review.

Keep `.blend` editable and export the requested scene/asset GLBs to `/workspace/models/glb/`.
Use the installed export operator's actual options. Preserve character sources; on an export
copy, bake constraints/control animation to deform bones if needed and explicitly retain
skinning and named clips. Inspect a fresh import and replay the actual exported animation.
Do not truncate skin influences silently: validate any target-viewer limit against the source.
Check scene instances/materials in the intended viewer, realizing only necessary export copies.

Texture cards, transparent layers and effects need format-specific review. Arbitrary Blender
nodes/compositor effects or Three.js code do not automatically survive GLB export. Provide
a complete rendered preview when the gallery viewer cannot reproduce them, and explain
omissions in secondary exports. A freely orbitable model may reveal flat-card edges; do
not silently restrict explicitly requested controls to hide missing scenery.

Use the existing chat/file gallery. A poster image does not establish animation playback.
Identify scene versus character-only
exports. Return actual saved paths, the selected camera and any useful contact-object names
and transforms to the caller in the conversation; no extra handoff/state manifest is needed.
When motion still needs fitting, preserve these objects while the caller adjusts the motion,
then review the complete combined result before final handoff.

An immersive app can be suggested when useful, but is not required for scene delivery.
For an explicitly requested app, the calling agent reuses the finished assets, implements
needed runtime effects and verifies framing/playback on the target screen sizes. Dialogue
gestures do not by themselves provide interactive conversation or lip synchronization.
