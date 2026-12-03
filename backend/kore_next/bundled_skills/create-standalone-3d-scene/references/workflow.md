以下是原始工作方法和示例。工具名称、运行环境和交付方式以本 Skill 的 BuildDev.Bot 入口及当前连接为准。

## Skeleton
Pin one Three.js version across every import. Never mix versions, never use a bare `import
'three'` without the importmap — there is no bundler here.

```html
<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
  <title>...</title>
  <style>
    html, body { margin: 0; height: 100%; overflow: hidden; background: #0b0d12; }
    canvas { display: block; }
  </style>
  <script>
    window.__BuildDev.BotErrors = [];
    addEventListener('error', e => __BuildDev.BotErrors.push(String(e.message || e.error)));
    addEventListener('unhandledrejection', e => __BuildDev.BotErrors.push('rejection: ' + e.reason));
  </script>
  <script type="importmap">
  {
    "imports": {
      "three": "https://cdn.jsdelivr.net/npm/three@0.185.1/build/three.module.js",
      "three/addons/": "https://cdn.jsdelivr.net/npm/three@0.185.1/examples/jsm/"
    }
  }
  </script>
</head>
<body>
  <script type="module">
    import * as THREE from 'three';
    import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
    // GLTFLoader / RoomEnvironment from 'three/addons/...' only when actually used
  </script>
</body>
</html>
```

Read `references/render-contract.md` before writing the renderer, camera, or lights.
Read `references/game-feel.md` when the scene has a score, a goal, pieces, or any loop the user
plays rather than just looks at.

## Assets
Two legitimate sources, in this order:

1. **Procedural geometry** — spheres, boxes, tori, lathes, extrusions, instanced meshes,
   `BufferGeometry` you build yourself. This is the default and it is enough for most requests.
2. **A public GLB URL the user gave you, or one you have verified loads.** Never invent a model
   URL, never guess a path, never ship a `GLTFLoader` pointed at a URL you have not seen return
   200. If a load fails, say so and fall back to procedural geometry in the same turn.

If the platform later hands you a generated model URL, prefer it over procedural geometry for the
subject it depicts, and follow the same framing math — nothing else in this contract changes.

Textures follow the same rule: generate them (canvas gradients, noise, `DataTexture`) rather than
hotlinking images you have not verified.

## Verify before you claim
The `browser` tool drives a real headless Chrome inside this sandbox. Use it — reading your own
code back is not verification, and a 200 from curl only proves the file is served, not that it
rendered.

After writing the file:

1. `curl -fsS -o /dev/null -w '%{http_code}' http://localhost:3000/` returns 200.
2. Reuse one preview tab at `http://localhost:3000`, then
   `browser(action="act", kind="evaluate", js="...")` to read the runtime truth:

   ```js
   (() => {
     const c = document.querySelector('canvas');
     return JSON.stringify({
       canvas: c ? [c.width, c.height] : null,
       errors: window.__BuildDev.BotErrors || [],
     });
   })()
   ```

   `window.__BuildDev.BotErrors` is populated by the error hook in the skeleton above — keep it as the
   first script in `<head>` or this check silently returns an empty array.

   No canvas, a 0×0 canvas, or a non-empty `errors` array means the scene is broken. Fix it before
   replying — importmap version mismatch, a top-level `await` on a failed model load, and a render
   loop that was defined but never started are the three usual causes.
3. `browser(action="screenshot")` and actually look at it. You are checking for things only a
   picture shows: a black frame, the subject off-screen or clipped by the near plane, everything
   silhouetted because a light is missing, geometry z-fighting. A dark frame with nothing in it is
   the single most common failure and it passes every code-level check.
   Close the preview tab when the scene is verified.
4. Tell the user what to do with it in one sentence: what to drag, click, or press.

If `browser` reports it is not configured, say so plainly and fall back to step 1 + 2 via curl —
never silently claim the scene renders.

An empty scene, a black canvas, or "it should work" is a failure.
