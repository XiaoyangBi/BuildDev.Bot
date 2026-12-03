# Quadruped ARP rigging

Read when a quadruped character requires ARP rigging. Follow the character workflow for
reference creation, model preparation, adapter commands, animation and delivery.

## Choose and fit a preset

The adapter supports `dog` and `horse` quadruped presets. These are skeleton templates,
not a species whitelist. Choose a structurally suitable preset and fit it to the actual
animal; a cat may use the dog template with feline proportions. Compatibility depends on
the model's anatomy. If neither preset fits, report the limitation rather than forcing it.

Keep the confirmed natural standing pose, with four paws on a common ground plane,
relaxed anatomical joints and the tail clear of the torso and legs. Preserve actual
paw or hoof structure and proportions when locating joints.

The adapter records the preset, uses Multi-Ped controller
orientation and retains the animal preset's leg settings. Before fitting/binding it configures the
tail with at least eight real chain bones and ARP's export-compatible `tail_bendy_count=1`. This
keeps source and GLB deformation consistent; it does not flatten an already animated B-Bone tail. Do not use Smart/AI human marker placement.
The preset must be fitted before `generate`: establish the muzzle/neck, chest, pelvis, shoulder/elbow/
carpus and hip/stifle/hock, all four paw contacts and tail root/tip from the mesh and the three views.
Fit spine, facial/ear references and tail as well as the legs; uniform scaling alone is insufficient.
Use the animal's actual proportions. Preserve ARP bone names and control hierarchy.

In these dog/horse presets, the additional foreleg pair carries `_dupli_001` names; these are
not human arms. Inspect actual reference bone positions to confirm front/rear and left/right after
fitting. Each chain includes `thigh_b_ref`, `thigh_ref`, `leg_ref`, `foot_ref`, `toes_ref` with its
suffix. `c_foot_ik.l/.r` and `c_foot_ik_dupli_001.l/.r` control the four feet after generation.
Do not replace the hock/carpus with a human knee or reduce the preset to a two-bone leg for convenience.

Continue with the v2 reference → fitting → generate → bind steps, including all deforming
meshes. Preserve the fitted source for local bone and weight corrections.

## Check the quadruped binding

Start with a separate diagnostic action: lift each paw individually, flex both fore/hind chains,
turn the head and swing the tail if present. Watch front, side and rear; inspect body support, limb
collapse, paw orientation, belly clearance and tail-root continuity.

On the saved BLEND run `inspect_character.py --rig-profile arp --require-animation --mesh Animal
--quad-mesh Animal` (substitute actual mesh names) with frames covering all diagnostic extremes.
Require weighted joints for `foot.l`, `foot.r`, `foot_dupli_001.l`, `foot_dupli_001.r` and `head.x`.
For a four-leg diagnostic/walk require each `c_leg_stretch` variant (the weighted TWIST_BASED bones) as `--moving-joint`; the inspector
compares it with its anatomical upper segment rather than the shared global motion controller.
When the action uses the head/tail, require `head.x` and the actual moving `c_tail_XX.x` segment too.
Use Mesh:Bone selectors, e.g. `--moving-joint Animal:c_leg_stretch_dupli_001.l`.
A deliberately planted leg in a final gesture needs binding/contact evidence, not invented movement
to satisfy a test. Keep the all-leg diagnostic report separate from performance evidence.
