# Render contract

Everything here is the difference between a scene that looks generated and one that looks made.
Apply it to every scene, procedural or GLB.

## Renderer

`WebGLRenderer({ antialias: true, alpha: true })`, `outputColorSpace = SRGBColorSpace`, ACES
Filmic tone mapping, `setPixelRatio(Math.min(devicePixelRatio, 2))`. A PMREM room environment as
`scene.environment` is what makes materials read as real; add it whenever the scene has any
metal, glass, or polished surface.

Composition over decoration: the canvas is the hero region, full-bleed. Do not shrink it into a
card with a stats panel around it.

## Automatic framing — never hardcode

Never use one magic scale or one magic Y offset. Measure, then derive:

1. Compute a `Box3` over the subject (or the whole group for a multi-object scene), get its size
   and center; recenter the root at the origin.
2. Derive camera distance from the largest dimension and the camera FOV so the subject fills
   roughly 75% of the frame.
3. Derive near/far planes and any ground lift from the measured bounds, not from constants.
4. Reframe on resize — the same derivation, re-run. Wire it through a `ResizeObserver` or the
   `resize` event, and update `aspect` + `updateProjectionMatrix()`.
5. Preserve existing normals on loaded geometry; compute them only when absent.

This is what makes an unknown model — a 0.02-unit chair or a 4000-unit spaceship — arrive framed.

## Lighting

A restrained key / fill / rim rig plus the environment map. One coherent contact shadow grounds
the subject; a floating object with no shadow reads as a sticker. Keep light direction and color
temperature consistent across every layer of the scene — background, subject, props.

Do not stack six lights to brute-force brightness. Raise exposure instead.

## Controls

`OrbitControls` with damping on. Disable pan and constrain zoom (`minDistance` / `maxDistance`
derived from the measured bounds) so the user cannot fly out into the void. Slow auto-rotation is
welcome for showcase scenes; stop it on user interaction and do not resume mid-drag.

For a subject that should rotate independently of the camera, rotate the object and leave the
camera fixed — do not fake it by orbiting.

## Scene patterns

**Staged showcase.** One full-bleed world: background gradient or environment, a fixed pedestal,
the hero mesh, a couple of foreground props, minimal UI. Bind every layer with one palette, one
horizon, one light direction. Drag rotates the subject only. Never bake the pedestal into the
rotating subject.

**Multi-object diorama.** Two to four subjects in one renderer, camera, environment, and light
rig. Compute a single group bound and frame the composition once, not each object.

**System / orbit scenes.** Drive motion from one clock, not from accumulated per-frame deltas.
Scale distances and radii logarithmically when the real ratios would make everything invisible —
and say so in one line of UI rather than silently lying about scale.

**Living companion.** For an unrigged mesh, animate the root honestly: bob, sway, breathing,
look-at, tap squash. Do not claim skeletal animation you do not have.

**Vertex deformation** (pinch, poke, squeeze). Only on a suitable non-skinned mesh. Store
immutable base positions plus typed-array displacement and velocity. Raycast the grab point, drag
on a camera-facing plane, transform into root-local space, apply Gaussian falloff, integrate
separate held/released spring parameters. Clamp frame delta, soft-limit pull distance, avoid
per-vertex allocation in the loop, and keep the actively deformed budget near 20k vertices.
Recompute normals only where needed. CSS `scale` is not mesh deformation.

## Loop and teardown

One `requestAnimationFrame` loop drives everything. Clamp the frame delta (a backgrounded tab
returns a huge one and launches your physics into orbit).

Honor `prefers-reduced-motion`: no auto-rotate, no idle drift, still fully interactive.

Dispose on teardown — animation frame, controls, event listeners, observers, geometries,
materials, textures, PMREM resources, renderer. A scene that leaks a WebGL context per reload
kills the preview tab.

## Loading states

If the scene loads anything over the network, show a designed loading state, not a blank canvas.
On failure, render the procedural fallback and label the situation honestly — never present a
still image as a live 3D view.
