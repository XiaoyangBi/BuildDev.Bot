# Scene materials that match the reference

Read before choosing or applying scene materials, and when a scene looks unfinished,
uniformly plastic or different after export. The background image and original reference
remain the visual target. A downloaded texture, a PBR label or a non-default material name
does not establish a finished appearance.

## Decide the visible material families

Identify the important surfaces from the final camera: their palette, reflection/roughness,
pattern scale and direction, relief and transitions to neighboring surfaces. Describe the
few important choices in the existing scene brief; no material approval or tracking file is
needed. Prioritize large visible surfaces and contact props rather than texturing every
hidden object. Reuse a suitable generated model's materials instead of replacing them all.

For a stylized garden, examples are softly varied earth/grass, moss around selected banks
or stones, restrained stone grain and wood grain aligned with bridge boards. These are
choices for that reference, not a mandatory garden recipe. Keep detail contrast and scale
consistent with the characters. Do not add dirt, photographic grit or gloss to every surface
merely to make it seem detailed. A flat-color, toon, unlit or low-poly treatment can be
intentional; match the requested style rather than requiring an image texture everywhere.
Default gray and arbitrary one-color blockout shading are only interim previews unless
the user specifically requests a clay/blockout result. Principled BSDF itself is a valid
shader; the problem is leaving surface decisions unmade, not using a standard node.

## Reuse an appropriate source

Prefer a suitable existing asset/material. For missing surface identity, consider the
following libraries before generating another model or building a complex shader:

| Source | Useful role | Selection guidance |
|---|---|---|
| [Poly Haven](https://polyhaven.com/) | PBR textures, HDRIs and models | Choose maps for the surface and a lighting environment only if it suits the shot; retain the reference's light direction. [Asset license](https://polyhaven.com/license). |
| [ambientCG](https://ambientcg.com/) | PBR surface materials, including ground, paving and rocks | Inspect the actual map set and scale; soften or recolor detail where the reference is stylized. [Asset license](https://docs.ambientcg.com/license/). |
| [Kenney Nature Kit](https://kenney.nl/assets/nature-kit) | Reusable tree, rock and foliage models | Useful when their actual forms fit the game art; not a substitute for a missing PBR map set. Preserve palette/UV assignments. [Asset-use guidance](https://kenney.nl/support). |

These official sources identify their downloadable assets as CC0. Inspect the selected
asset page and included license; keep supplied license/source information beside its local
files. Asset licensing and access to a live service are separate. For example, follow the
current [Poly Haven API terms](https://github.com/Poly-Haven/Public-API/blob/master/ToS.md)
when using that service, rather than treating CC0 as an API access contract.

Use an available registered asset tool according to its actual description, or download
the chosen package through its official download route and import the local files. Do not
assume the installed Blender MCP exposes a library integration without inspecting its
tools. No new provider credential path or guessed API is needed. Materialize only the
selected assets under the scene's assets directory; reuse those files across instances
instead of downloading a whole catalog or depending on a live remote texture at playback.

When a library is unavailable or unsuitable, preserve good existing materials or author
the required surface in Blender. Use the existing image/model texture workflow where it
helps. A generated color image is not automatically seamless or a complete PBR map set.
Continue to inspect the result; unavailable downloads do not justify a default-material
final scene or an unbounded search/generation loop.

## Apply and inspect one representative surface

Test the material on an actual ground patch, board or prop at scene scale before sharing
it across repeated assets. Keep UV tiling physically consistent across differently sized
objects and orient grain deliberately. Check stretching, obvious repeated patches and
seams from the final camera, not only a library's preview sphere. Use modest texture sizes
first, such as 1K or 2K, then increase only where the visible result needs it; share maps
and materials where possible in the sandbox and mobile export.

For a conventional PBR material, read base-color maps as color data and roughness, metallic,
normal and height maps as Non-Color data. Feed tangent-space normals through a Normal Map
node; use the package's OpenGL convention for Blender/glTF or convert deliberately.
Height is not a normal map. Use metallic only where the surface is actually metallic;
grass, bare wood and ordinary stone should not acquire metal reflections. A texture missing
an optional map can use a deliberately chosen constant instead of a fabricated map.

Blend transitions where the reference needs them: soil into grass, localized moss on stone,
or variation between boards. Inspect geometry as well as shading. A grass texture cannot
fix a perfectly rounded artificial bank silhouette; use modest geometry or grass instances
where that visible shape/layering matters. Avoid generic high-frequency noise on every
surface. Compare a cheap final-camera render to the reference under the actual stage lights;
check light intensity, exposure and color management before replacing a plausible material.

## Preserve the appearance in delivery

Pack or retain local texture paths in the editable source. For GLB/app delivery, use the
exporter's supported material layout and bake necessary procedural blends on an export
copy. Arbitrary Blender nodes, displacement and view-dependent toon shading do not
automatically survive export. Standard glTF packing uses roughness in G and metallic in B;
keep the channels straight rather than connecting a packed image as ordinary color.
See the [Blender glTF material documentation](https://docs.blender.org/manual/en/5.0/addons/import_export/scene_gltf2.html)
and inspect the installed exporter's behavior.

Reopen the saved scene and the actual exported asset. Compare representative ground, wood,
stone and foliage with the final-camera preview, including alpha edges, normal strength,
shadows and pattern scale. Check that a repeated material actually reached all intended
objects and that a local recolor did not tint unrelated regions. Follow
[delivery.md](scene-delivery.md) for format-specific playback and limitations. A render of the
source material alone does not establish correct GLB or mobile appearance.
