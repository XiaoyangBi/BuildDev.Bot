以下是原始工作方法和示例。工具名称、运行环境和交付方式以本 Skill 的 BuildDev.Bot 入口及当前连接为准。

## Working context and technique selection
Read the actual user request, current design direction, project code and dependencies, available
assets, required interactions, and target devices. Do not wait for or invent a structured request
object. Do not ask the user to name technique IDs. Select techniques from the concrete visual,
spatial, motion, and runtime requirements.

Invoking this Skill leaves any unresolved subject-source choice open. In App work,
read and apply `builddev-bot-frontend-design`'s Decide the Required 3D Assets section within
the current creation or design flow before producing a subject for final use whose source is undecided.
Honor explicit creator choices and suitable existing implementations; an Agent's
tentative procedural plan or temporary stand-in alone does not settle the source.

- For a code-built subject, start with `subject-craft`; add `profile-loft` only when a section's
  centre must travel along the body, and add `joint-rig` for rigid parts that move against each other.
- For water, terrain, atmosphere, stylized rendering, crowds, particles, or locomotion, combine
  only the matching techniques that serve the requested experience.
- For an existing GLB or GLTF viewer, preserve the exact model source and use `GLTFLoader`; do not
  regenerate, replace, or procedurally rebuild the model, and do not add unrelated shaders or
  particles.
- A committed model remains the subject's geometry source. Use its available controls for
  runtime motion and expression; procedural techniques also serve the world and loading stand-in.

Technique IDs are internal recipe names, not caller-facing parameters. Use the smallest set that
makes the requested behavior real.

## Implementation laws
Two laws govern every entry:

- **Reference, never transcription.** Each entry names a working principle, not code to copy.
  Rewrite it for the current project's installed Three.js runtime, one frame loop, capped pixel
  ratio, responsive behavior, reduced motion, and complete teardown. Palette, proportions,
  density, and speed come from the current request and design direction, never example defaults.
- **Every technique serves the requested experience.** Use a technique only when it makes a
  promised surface, mood, motion, or interaction real. A technique that does not serve the current
  work stays out, however impressive.

Use the project's installed `three` version and its matching `three/addons` modules. Never mix core
and addon versions. Prefer named imports such as
`import { Water } from "three/addons/objects/Water.js"`.

## Surfaces
- `ocean-surface` — open expressive water. Use the official `Water` addon
  (`three/addons/objects/Water.js`: mirrored reflection plus normal-map distortion), typically
  under a `Sky`-lit scene. When the request needs hand-written swell instead, use Gerstner waves:
  vertices move horizontally toward crests as well as vertically. Death: vertical-only sine waves
  that read as a rubber sheet. Source: examples/#webgl_shaders_ocean
- `ripple-water` — touch-reactive calm water. Use a GPU height-field ping-pong simulation: pointer
  hits write bounded impulses, a compute pass propagates rings, and the surface reads the height
  texture for displacement and normals. Death: canned ripple sprites that ignore where the user
  touched. Source: examples/#webgl_gpgpu_water
- `heightfield-terrain` — rolling ground. Displace a plane with layered noise, recompute normals,
  and color by height and slope; keep the traveled band denser than the horizon. Death: uniform
  grid density everywhere or stretched textures on steep slopes. Source:
  examples/#webgl_geometry_terrain
- `lava-flow` — molten surface. Composite scrolling dual-noise textures in a fragment shader with
  emissive grading; pair with `bloom-pass` only when heat glow is part of the request. Death: a
  static orange texture translated linearly. Source: examples/#webgl_shader_lava

## Sky and atmosphere
- `atmosphere-sky` — physical sky dome. Use the official `Sky` addon
  (`three/addons/objects/Sky.js`): sun position drives noon, dusk, or twilight, while lights and fog
  follow the same sun. Death: recoloring the sky while the light rig remains at noon. Source:
  examples/#webgl_shaders_sky
- `volumetric-cloud` — enterable clouds. Raymarch 3D noise inside a box volume with few steps,
  dithering, and distance fade. Reserve it for one hero cloud bank rather than filling the sky.
  Death: covering the scene with expensive raymarch volumes. Source: examples/#webgl_volume_cloud
- `god-rays` — light shafts from one bright source through real occluders. Use post-process radial
  sampling toward the source's screen position. Death: rays with no visible source or occluder.
  Source: examples/#webgl_postprocessing_godrays
- `ambient-drift` — airborne matter that belongs to the place and weather. Use one instanced or
  `Points` field around the camera, moved by a shared wind and lit by the scene lights. Death:
  uniform specks with no depth or wind.
- `light-grade` — the frame's tone and light. Tune tone mapping, exposure, sky-tinted fog, and soft
  shadows together to the direction's palette. Death: default output with flat fog and black
  shadows.

## Stylized rendering
- `toon-ramp` — stepped cartoon shading. Use `MeshToonMaterial` with an explicit gradient map: a
  tiny grayscale `DataTexture` in `THREE.RedFormat`, three to five steps, `NearestFilter`, and no
  mipmaps. The step count is an art decision. `THREE.RGBFormat` no longer exists in current Three.js,
  while `gradientMap: null` silently falls back to two steps. Death: default two-step shading
  presented as a deliberate cel treatment. Source: examples/#webgl_materials_toon
- `outline-pass` — ink contour lines. Use `OutlinePass`
  (`three/addons/postprocessing/OutlinePass.js` on an `EffectComposer`) for per-object edges, or
  backface-expanded shells for a cheap always-on contour; pick one, not both. Death: promising a cel
  look with no outline. Source: examples/#webgl_postprocessing_outline
- `pixelate-pass` — retro pixel 3D. Use `RenderPixelatedPass`
  (`three/addons/postprocessing/RenderPixelatedPass.js`) with a snapped low-resolution target and
  motion slow enough for the grid to read. Death: a CSS pixelation filter over a blurry canvas.
  Source: examples/#webgl_postprocessing_pixel
- `bloom-pass` — glow for neon and emissive worlds. Use `UnrealBloomPass`
  (`three/addons/postprocessing/UnrealBloomPass.js`), tuning the threshold so only intended emitters
  bloom; use a selective layer or mask when lit and glowing objects share the scene. Death:
  whole-frame glow soup. Source: examples/#webgl_postprocessing_unreal_bloom

## Camera and locomotion rigs
- `fps-rig` — first-person walking world. Use pointer-lock look, capsule collision against an
  octree, gravity, and jump. Death: a camera that walks through walls. Source: examples/#games_fps
- `fly-rig` — free flight. Integrate damped velocity on every axis and include visible speed cues,
  such as restrained FOV response or streaks, so motion reads. Death: instant unsmoothed rotation.
  Source: examples/#misc_controls_fly

## Runtime strategy
- Reuse the available native `three` version and existing loaders. Do not introduce another render
  architecture, mix core and addon versions, or add a generic scene framework.
- Use procedural geometry for parametric forms, data-driven shapes, fields, and code-authored
  objects.
- Use shader materials for effects that genuinely require vertex or fragment programs.
- Use particles only when motion and density communicate the requested behavior; cap work for
  representative mobile devices.
- When consuming an existing model, use `GLTFLoader`, keep the exact source continuous, compute
  bounds, and frame the loaded object from its real dimensions.
- Keep camera, lighting, controls, hit testing, and UI state explicit. A decorative canvas does not
  satisfy a requested interaction.

For motion within a loaded asset, inspect its actual bones, skinning, morph target names and movable
parts. Drive the controls needed for the requested behavior while preserving the rest shape.
Give each animated channel one coordinated update so clip playback and runtime control do not
overwrite each other. Rigid part movement and continuous surface deformation need different
controls. Identify missing controls as asset-authoring work.

## Lifecycle
Own loading, ready, empty when applicable, failed, retry, resize, visibility, and reduced-motion
behavior. Pause animation when hidden. Cancel animation frames, remove listeners, and dispose
geometries, materials, textures, render targets, controls, and the renderer during cleanup.

Keep pointer and touch controls inside the intended interaction surface without blocking page
scroll elsewhere. Supply keyboard or ordinary UI controls when the requested action needs an
accessible non-pointer path.

## Completion and verification
Run the result in a browser and verify:

- the canvas has non-zero dimensions and the intended subject is visible;
- model loading, camera framing, lighting, resize, controls, and retry work when applicable;
- requested body motion and expressions work through the complete behavior;
  input-driven behavior responds to its intended controls, and deformation, attachments
  and required contact remain coherent;
- shader and particle behavior remains stable at phone and desktop sizes;
- near scene objects carry the form detail their reference shows;
- reduced motion and tab visibility pause expensive animation;
- cleanup does not leave animation loops, listeners, or GPU resources alive;
- no runtime error, blank canvas, clipped subject, or static screenshot substitutes for the live
  result.

A completed operation is a reusable native Three.js runtime result, not a generated image, model
asset, or complete application.
