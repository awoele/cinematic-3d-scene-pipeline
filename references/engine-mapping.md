# Cross-Engine Execution Mapping & AI Collaboration Protocol

## Table of Contents

1. [Cross-Platform Mapping Table](#1-cross-platform-mapping-table)
2. [Blender Execution Checklist (Cycles & EEVEE / MCP)](#2-blender-execution-checklist-cycles--eevee--mcp)
3. [Unreal / Unity Real-Time Checklist](#3-unreal--unity-real-time-checklist)
4. [Three-Round AI Collaboration Protocol (Vibe Coding Guardrail)](#4-three-round-ai-collaboration-protocol-vibe-coding-guardrail)
5. [Scope Boundary: Forward Physical Pipeline vs Alternative Shortcuts](#5-scope-boundary-forward-physical-pipeline-vs-alternative-shortcuts)

---

## 1. Cross-Platform Mapping Table

| Pipeline Stage | Three.js / WebGL | Blender (Cycles / EEVEE) | Unreal Engine / Unity |
| --- | --- | --- | --- |
| **Stage 0: Modular Base** | Split `parts/*.js`, clean `BufferGeometry`, locked camera & vertex HUD | Organized Collections, real-world meters, Bevel modifier on hard edges | Modular Prefabs/Actors, metric scale, clean lightmap UVs |
| **Stage 1: Causal PBR** | `MeshStandardMaterial` + shared-mask procedural `map`/`normalMap`/`roughnessMap`/`metalnessMap` (`templates/threejs-causal-pbr.js`) | `Principled BSDF` with shared `Noise` + `Ambient Occlusion`/`Geometry Pointiness` masks driving Base Color, Roughness, Metallic, Bump/Normal | Master Material / Substance with shared curvature/grime/puddle mask driving Albedo, ORM (AO/Roughness/Metallic), Normal |
| **Stage 2: Subtractive Light & GI** | Remove default `Ambient`/`HemisphereLight`; motivated directional/spot + soft shadows + custom `giScale` / lightmap / local PMREM + volumetric cone | Darken World shader (`Strength <= 0.1` for interiors) or physical Nishita Sky strictly outside windows; single motivated Area/Spot key + `Principled Volume` dust shaft | Zero uniform ambient; Lumen or Baked Lightmap + motivated directional/rect/spot key + Volumetric Fog |
| **Stage 3: AO & Reflections** | `GTAOPass` + Planar `Reflector`/SSR modulated by floor `roughnessMap` (`uReflK`) | Cycles: native path-traced GI & reflections. EEVEE Next: enable Raytracing + Fast GI + GTAO + Reflection Probes | Lumen Reflections / Planar Reflection / SSR + GTAO / Contact Shadows |
| **Stage 4: Camera & Film** | `EffectComposer` + `createCinematicFilmPass` (ACES/AgX + Vignette + Grain) (`templates/threejs-cinematic-post.js`) | Color Management: **AgX** (`Medium High Contrast` or `High Contrast`); Compositor: Lens Vignette + subtle Noise Grain + restrained Fog Glow Glare | Post Process Volume: ACES Filmic Tone Mapper, Vignette (`0.25–0.4`), Film Grain (`0.05–0.15`), manual/clamped Exposure |

---

## 2. Blender Execution Checklist (Cycles & EEVEE / MCP)

When executing this pipeline inside Blender (including via Blender MCP):

1. **Stage 0 (Lock Scale & Bevels)**:
   - Confirm metric scale (`1 Blender unit = 1 meter`), apply transforms (`Ctrl+A` / `bpy.ops.object.transform_apply(scale=True)`), and add subtle `Bevel` modifiers (`0.003–0.012 m`, 2–3 segments) to sharp mechanical/architectural edges so specular grazing highlights catch naturally.
   - Save a fixed comparison `Camera` and capture a Stage 1 baseline screenshot.
2. **Stage 1 (Shared-Mask Shader Nodes)**:
   - Never leave a Principled BSDF with a bare color and single `Roughness` slider.
   - Build one shared mask node group per hero material:
     - **Worn Metal**: `Geometry.Pointiness` (or `ShaderNodeAmbientOcclusion` with `Inside=True`) multiplied with multi-scale `Noise Texture` → `ColorRamp` → feeds `Mix Color` (paint vs steel), `Map Range` (roughness `0.68 -> 0.28`), `Metallic` (`0.0 -> 0.92`), and `Bump` height.
     - **Wet Concrete**: Low-frequency `Noise Texture` → `ColorRamp` puddle mask → darkens `Base Color`, drops `Roughness` (`0.88 -> 0.06`), and masks micro-bump strength down to `0.05` inside puddles.
     - **Fabrics**: Layer `Wave`/`Brick` micro-weave + `Noise` macro folds into `Bump`, keep `Roughness` `0.85–0.96`, add subtle `Sheen Weight` (`0.2–0.4`).
3. **Stage 2–3 (Subtractive World & Motivated Key)**:
   - Set `World` background strength near `0.0` for enclosed dark rooms, or position a physical `Nishita Sky` outside an actual window opening so light enters strictly through architecture.
   - Use **Area Lights** (`Spread` `45°–90°` for focused window/overhead beams) rather than omnidirectional `Point` lights.
   - For atmospheric shafts (e.g., basement vent beam), place a bounded cube with `Principled Volume` (`Density: 0.01–0.03`, `Anisotropy: 0.5–0.7`) rather than filling the entire world with thick fog.
   - In EEVEE, enable Raytracing, Screen Space Reflections, and Ambient Occlusion; in Cycles, set `Max Bounces` (`Diffuse >= 4`, `Glossy >= 4`) and enable OpenImageDenoise.
4. **Stage 4 (AgX + Compositor Film Layer)**:
   - Set `scene.view_settings.view_transform = 'AgX'` and `look = 'AgX - Medium High Contrast'` (avoid legacy `Standard` sRGB clipping).
   - Add a minimal Compositor chain: `Render Layers` → subtle `Glare (Fog Glow, High Threshold)` → gentle radial `Ellipse Mask + Blur + Mix(Multiply)` vignette → very fine grain overlay.
   - Audit the final render with `scripts/audit_luma_histogram.py --before stage1_or_2.png --after stage3.png`.

---

## 3. Unreal / Unity Real-Time Checklist

- **Stage 1**: Pack AO (R), Roughness (G), Metallic (B) into ORM textures driven by the same wear/wetness masks; avoid uniform scalar roughness material instances on hero props.
- **Stage 2**: Disable flat skylight boost (`SkyLight` intensity kept subordinate to key); let Lumen / baked lightmaps supply colored indirect bounce; place volumetric fog/local light shafts strictly at motivated openings.
- **Stage 3**: Enable GTAO + Contact Shadows on key directional/spot lights; place Planar Reflections or Box Reflection Captures aligned to wet floors and enclosed corridors.
- **Stage 4**: Lock manual or tightly clamped auto-exposure (auto-exposure fighting dark shadows recreates the washed-out engineering look!), enable ACES Filmic, add subtle vignette (`0.25–0.35`) and fine grain.

---

## 4. Three-Round AI Collaboration Protocol (Vibe Coding Guardrail)

Never ask an LLM in a single prompt to "build a cinematic photorealistic 3D scene" — it will reliably produce Stage 1 plastic geometry wrapped in flat fill lights. Enforce three discrete turns:

1. **Round 1 — Geometry & Camera Lock Only**:
   - Build modular scene parts (`parts/*.js`), real-world proportions, clean UVs, and a fixed benchmark camera + vertex/FPS readout.
   - Explicitly forbid polishing lights or post-processing yet. Inspect silhouette and layout, then freeze vertex geometry.
2. **Round 2 — Causal PBR Material Pass Only**:
   - Freeze mesh code. Ban solid colors with scalar `roughness`/`metalness` on hero surfaces.
   - Require shared physical event masks generating synchronized Albedo, Normal, Roughness, and Metalness textures.
   - Run `scripts/audit_threejs_scene.py` and verify close-up material differentiation. Capture the Tier 2 reference screenshot.
3. **Round 3 — Subtractive Lighting, GTAO, Reflections & Film Pass**:
   - Freeze geometry and materials. Strip default `AmbientLight` and high-intensity `HemisphereLight`.
   - Implement motivated directional/volumetric key + GI/IBL, `GTAOPass`, roughness-modulated floor reflection, and ACES/AgX + vignette + grain film pass.
   - Run `scripts/audit_threejs_scene.py` and `scripts/audit_luma_histogram.py --before tier2.png --after tier3.png` to confirm shadow commitment and dynamic range before declaring completion.

---

## 5. Scope Boundary: Forward Physical Pipeline vs Alternative Shortcuts

This skill implements the **forward physical-graphics pipeline** (causal PBR micro-imperfections + subtractive directional lighting/GI + GTAO/reflections + film optics), ideal when you control real-time 3D geometry and shaders (Three.js, Blender, UE, Unity).

If the user explicitly has very crude base geometry and wants a **non-PBR shortcut** (such as 3D Gaussian Splatting / photogrammetry scanning, camera-projected photo baking, AI neural re-rendering / ControlNet restyling, or intentionally stylized cel/low-poly shading), discuss that trade-off directly rather than forcing heavy PBR texture authoring onto an incompatible approach.
