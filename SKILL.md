---
name: cinematic-3d-scene-pipeline
description: "Production workflow and quantitative audit pipeline for turning flat, plastic-looking AI-generated or real-time 3D scenes into cinematic photorealistic environments without bloating polygon count (3D场景去AI味与电影级质感制作流程). Covers causal multi-channel procedural PBR materials, subtractive physical lighting and GI, GTAO contact shadows, roughness-modulated real-time reflections, filmic post-processing (ACES/AgX, vignette, grain), and Luma Histogram / Three.js code verification. Use whenever building a photorealistic or cinematic 3D scene from scratch, fixing plastic or washed-out CG renders, upgrading Three.js / WebGL / Vibe Coding 3D scenes, or executing lookdev, lighting, and post-processing passes in Blender, Unreal, or Unity."
---

# Cinematic 3D Scene Pipeline

Transform plastic-looking 3D scenes (especially AI / Vibe Coding WebGL builds and raw engine blockouts) into film-grade environments through a strict **five-stage, control-variable workflow**. Do **not** chase realism by piling on polygons: human visual perception of 3D realism is governed primarily by **micro-surface variation** (Rademacher & Whitted, EGWR 2001) and **real-world lighting contrast / soft shadows** that wake up surface reflectance (Fleming et al., MIT Vision Lab 2003).

## Bundled Resources

- **Quantitative Luma Auditor**: `scripts/audit_luma_histogram.py` — computes Rec.709 luminance stats (`0–64` shadow share, `P5–P95` spread, clipping) and optionally outputs a Before/After histogram comparison chart.
- **Three.js Static Code Auditor**: `scripts/audit_threejs_scene.py` — scans JS/TS source files for flat constant-roughness PBR materials, washout `AmbientLight`/`HemisphereLight` fill, and missing shadows, GI/IBL, AO, reflections, or filmic post passes.
- **Stage 1 PBR Material Recipes**: `references/pbr-causal-materials.md` — physical roughness/metalness baselines, industrial wear/wet-concrete & interior fabric recipes, UV/color-space rules.
- **Stages 2–4 Lighting & Film Recipes**: `references/lighting-gtao-film.md` — subtractive lighting patterns, Luma Histogram targets by mood, GTAO & planar/SSR reflection tuning, ACES/AgX + vignette + grain dosing.
- **Engine Mapping & 3-Round AI Protocol**: `references/engine-mapping.md` — concrete mappings for Three.js, Blender (Cycles/EEVEE), and Unreal/Unity, plus the 3-round Vibe Coding guardrail.
- **Ready-to-Use Three.js Templates**:
  - `templates/threejs-causal-pbr.js` — zero-dependency procedural 4-channel PBR CanvasTexture generators (`createWornPaintedMetalPBR`, `createWetDryConcretePBR`, `createWovenFabricPBR`).
  - `templates/threejs-cinematic-post.js` — washout light stripper + `RenderPass -> GTAOPass -> CinematicFilmShader` composer.

## Core Execution Workflow

Execute stages sequentially and isolate variables. Never mix geometry remodeling, material repainting, and lighting tweaks in a single unverified pass.

```text
Stage 0: Modular Geometry & Camera Lock (Freeze topology)
   ↓
Stage 1: Causal Multi-Channel PBR Materials (Tier 1 -> Tier 2: kill plastic look)
   ↓  [Capture Tier 2 baseline render]
Stage 2: Subtractive Lighting & Real GI/IBL (Kill flat washout, commit to shadows)
   ↓
Stage 3: Contact AO (GTAO) & Spatial Reflections (Ground objects, wake wet/glossy surfaces)
   ↓
Stage 4: Virtual Camera Film Pass (ACES/AgX tone mapping + subtle vignette + fine grain)
   ↓  [Audit code + Before/After Luma Histogram]
```

### Stage 0 — Lock Modular Structure & Benchmark Camera

1. Separate scene geometry (`parts/*.js` or Blender Collections), lighting (`lighting.js`), and post-processing (`main.js`) cleanly so later tiers touch zero mesh code.
2. Verify metric proportions, clean UVs, subtle edge bevels on hard surfaces, and realistic macro folds on cloth. Stop subdividing once silhouette and macro form hold; high vertex counts alone never remove plastic artifacts.
3. Lock 1–2 fixed benchmark cameras (one establishing shot, one material close-up) and record baseline vertex count and FPS.

### Stage 1 — Replace Constant Materials with Causal Multi-Channel PBR (Tier 1 → Tier 2)

Read `references/pbr-causal-materials.md` when authoring materials. For Three.js projects, start directly from `templates/threejs-causal-pbr.js`.

1. **Eliminate plastic anti-patterns**: Ban hero materials using only solid `color` + constant `roughness` / `metalness` scalars.
2. **Drive four channels from shared physical masks**: Use the same physical event mask (edge chipping, scratches, rust, puddles, fabric knit/weave, carpet fuzz) to drive **Albedo (`map`)**, **Tangent Normal (`normalMap`)**, **Roughness (`roughnessMap`)**, and **Metalness (`metalnessMap`)** simultaneously so one scratch or chip changes color, relief, and reflection together.
3. **Check color-space discipline**: Keep `map` in sRGB; keep `normalMap`, `roughnessMap`, and `metalnessMap` linear; set scalar `roughness: 1.0` and `metalness: 1.0` in Three.js when full-range maps are bound.
4. **Stage 1 Gate**: Confirm plastic glare blobs are gone on close-up inspection. Capture the **Tier 2 baseline screenshot** from the locked camera. If the full room still looks like a pale fluorescent-lit engineering preview with unreflective puddles, **do not over-darken textures** — advance immediately to Stage 2.

### Stage 2 — Subtractive Lighting & Motivated GI (Tier 2 → Tier 3, Part 1)

Read `references/lighting-gtao-film.md` before tuning lights.

1. **Cut washout fill first** (Roger Deakins' Rule 1): Remove or disable high-intensity `AmbientLight` (`>= 0.4`) and `HemisphereLight` (`>= 0.5`) that uniformly lift corners. In Three.js, use `stripFlatFillLights()` from `templates/threejs-cinematic-post.js`.
2. **Place motivated directional keys with color & distance contrast**:
   - *Natural interiors*: Single cool window/dawn portal light with real distance falloff into deep room shadows + soft GI bounce (`giScale`, lightmap, or matched PMREM).
   - *Industrial / sci-fi interiors*: Focused overhead shaft/spot light (`PCFSoftShadowMap` / `VSMShadowMap` + restrained volumetric dust cone) opposed by warm practical accent lights.
3. **Preserve dark values**: Commit to real shadows so luminance spreads across the histogram rather than piling up in bright gray.

### Stage 3 — Contact AO & Roughness-Modulated Reflections (Tier 2 → Tier 3, Part 2)

1. **Add GTAO contact shadows**: Insert `GTAOPass` (Three.js) or Raytraced AO / Cycles GI (Blender) to anchor furniture bases, barriers, cloth creases, and room corners so nothing appears to float.
2. **Wake up specular & wet surfaces**: Enable Planar Reflection (`Reflector` / reflection render target) or SSR for wet floors and mirror surfaces, scaled by the Stage 1 `roughnessMap` (dry matte areas stay unreflective; puddles crisply reflect overhead lights and vertical geometry). Ensure `scene.environment` IBL matches the room's actual lighting mood.

### Stage 4 — Cinema Camera Optics Pass (Tier 2 → Tier 3, Part 3)

Apply Roger Deakins' Rule 2 at the end of the pipeline (`templates/threejs-cinematic-post.js`):

1. **Filmic Tone Mapping**: Apply `ACESFilmic` or `AgX` exactly once (never double tone-map between renderer and composer).
2. **Subtle Vignette**: Gently darken corners (`strength ~0.22–0.32`) to pull focus inward without creating an obvious black border.
3. **Fine Film Grain**: Add low-amplitude grain (`~0.018–0.028`, tapered in highlights) to remove 8-bit shadow banding and sterile digital smoothness.

## Mandatory Verification Gates

Before declaring a 3D scene complete, run both deterministic checks whenever applicable:

1. **Static Code Audit (Three.js / WebGL)**:
   ```bash
   python3 "<skill-dir>/scripts/audit_threejs_scene.py" "<project-src-path>"
   ```
   Resolve all `FAIL` findings (unmapped constant-roughness hero materials, washout fill lights, missing filmic tone mapping).
2. **Quantitative Luma Histogram Audit (All Engines)**:
   Capture the locked benchmark camera at Tier 2 and Tier 3 (use `--crop x,y,w,h` to exclude UI overlays) and run:
   ```bash
   python3 "<skill-dir>/scripts/audit_luma_histogram.py" \
     --before tier2.png --after tier3.png --chart luma_compare.png
   ```
   Confirm `WASHED_OUT_FILL_LIGHT` is absent, dark-pixel share (`0–64`) matches the scene's target mood (typically `15%–35%` high-key daylight, `35%–65%` moody dawn interior, `45%–75%` dark industrial/noir), `P5–P95` spread is broad (`>= 105`), and clipped white (`>= 250`) stays `<= 5%`.

## Routing by User Request

- **Building or fixing a Three.js / WebGL scene**: Follow Stages 0–4 directly, reuse `templates/threejs-causal-pbr.js` and `templates/threejs-cinematic-post.js`, and run both scripts in `scripts/`.
- **Building or upgrading a Blender / Unreal / Unity scene**: Read `references/engine-mapping.md` for engine-specific node/renderer mappings, then audit renders with `scripts/audit_luma_histogram.py`.
- **Auditing an existing plastic-looking scene**: Start immediately with `scripts/audit_threejs_scene.py` (if WebGL) and `scripts/audit_luma_histogram.py` on a current screenshot, report the exact failing stage(s), and upgrade only from the first failing stage onward.
- **Prompting / orchestrating AI coding passes**: Follow the 3-round guardrail in `references/engine-mapping.md` so geometry, causal PBR, and lighting/post are locked in separate passes.
