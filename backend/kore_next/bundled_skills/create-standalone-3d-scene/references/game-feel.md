# Game feel

Use when the scene has a goal, a score, pieces, or any loop the user plays rather than just looks
at: dice rollers, marble mazes, stackers, merge boards, target shooters, collection scenes,
virtual pets.

Skip for a pure showcase or a data visualization.

## Composition contract

1. **Populate the board in the initial state.** A static preview of an empty playfield is a
   failure. The user should land on something already alive.
2. **One compact primary stat** — score, best, or count. Do not stack a row of equal HUD chips.
3. **The playfield owns roughly 55-75% of the usable height.** In 3D that means the camera frames
   the play area, not the sky above it.
4. **Never blur a glass panel over playable content.** Frame the playfield; do not cover it.
5. **Pieces large enough to identify and hit.** If the user has to aim carefully at a 12px target
   on a phone, the piece is too small.
6. **One primary action** — drop, roll, launch, tap, drag. At most one or two secondary icon
   controls (reset, sound). No settings panel, no tab bar.

## Juice

- Spring feedback on the primary action — the thing you press should visibly respond.
- A bounded score pop or particle burst on success. Bounded: it must not shift the layout.
- Gentle idle movement on resting pieces so the scene never looks frozen.
- Clear collision / merge / collect feedback — a sound-shaped visual even without sound.
- All of it in the single `requestAnimationFrame` loop. Never drive per-frame physics from UI
  event handlers or timers.

## Physics without a library

Most small games need no physics engine — one is a large CDN dependency and a large failure
surface. Prefer:

- Fixed-timestep integration with a clamped accumulator, so behavior is frame-rate independent.
- Sphere / AABB tests and plane reflections for bounces.
- A restitution and friction constant you tune by feel, not by realism.

Reach for a physics library only when the request genuinely needs stacking, joints, or convex
collisions — and then pin the version in the same importmap.

## Input

Handle pointer events (`pointerdown` / `pointermove` / `pointerup`), not mouse events — that is
what makes it work on a phone. Set `touch-action: none` on the canvas so dragging does not scroll
the page. Raycast from normalized device coordinates computed off `getBoundingClientRect()`, not
off `innerWidth`.

If `OrbitControls` and a drag interaction compete for the same gesture, disable the controls while
the drag is active rather than fighting over the event.

## Avoid

- Empty boards, tiny pieces, vast dead space.
- Frosted blur over gameplay.
- Score, best, next, currency, filters, and a tutorial competing for attention at once.
- A generic bottom navigation bar around one focused game.
- A "start" screen that hides the game behind a click for no reason.
