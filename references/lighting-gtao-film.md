# Stages 2–4 Reference: Subtractive Lighting, GTAO, Real-Time Reflections & Film Optics

## Table of Contents

1. [Stage 2: Subtractive Lighting & Real GI/IBL](#1-stage-2-subtractive-lighting--real-giibl)
2. [Luma Histogram Targets by Scene Mood](#2-luma-histogram-targets-by-scene-mood)
3. [Stage 3: Contact AO (GTAO) & Surface Reflections](#3-stage-3-contact-ao-gtao--surface-reflections)
4. [Stage 4: Filmic Tone Mapping, Vignette & Grain](#4-stage-4-filmic-tone-mapping-vignette--grain)
5. [Troubleshooting Common Failure Modes](#5-troubleshooting-common-failure-modes)

---

## 1. Stage 2: Subtractive Lighting & Real GI/IBL

Per MIT Vision Lab (2003), physically accurate PBR materials remain perceptually "asleep" under flat uniform lighting. Per cinematographer Roger Deakins' first rule, great lighting begins by **turning off artificial everywhere-fill lights and committing to darkness and shadow**.

### Step 2.1 — Strip Washout Fill Lights

Remove or disable typical AI-generated flat fill lights:

```js
// Anti-pattern: washes every corner equally and collapses contrast
// scene.add(new THREE.HemisphereLight(0x9ebbd0, 0x39342c, 1.2));
// scene.add(new THREE.AmbientLight(0x73818a, 1.2));
```

If an emergency floor fill is strictly needed for real-time readability without baked GI, keep `AmbientLight <= 0.08` or `HemisphereLight <= 0.15` and tint sky/ground with realistic hue contrast rather than neutral white.

### Step 2.2 — Build Motivated Directional Key + Warm/Cool Contrast + Falloff

Every light must correspond to a visible or believable physical source in the scene:

- **Archetype A — Natural Window Daylight / Dawn (e.g., 6:51 AM Bedroom)**:
  - Primary key: Single cool sky/dawn directional or area portal light entering strictly from the window opening (`color` ~5800–7500K cool cyan-white).
  - Spatial falloff: Strong luminance gradient from window side (bright) across the room into bed creases, under-bed space, and far wall (deep shadow).
  - Indirect bounce (GI): Supply soft indirect sky/floor bounce (`u.giScale`, baked `lightMap`, or low-exposure `PMREMGenerator` room/sky environment) so shadow areas retain subtle sculpted form rather than solid black slabs.
- **Archetype B — Artificial Industrial / Tactical Space (e.g., Sublevel 07)**:
  - Primary key: Motivated overhead shaft / skylight cool spot (`SpotLight` with soft `penumbra: 0.45–0.8`, physical decay `decay: 2`) paired with a subtle translucent volumetric light cone + sparse floating dust motes.
  - Accent / Counter-temperature: Distant warm amber/red practical lights (warning strips, lockdown doors, indicators) creating cool-vs-warm depth separation.
  - Shadows: Always use soft shadow filtering (`PCFSoftShadowMap` / `VSMShadowMap` in Three.js; area lights with realistic size in Cycles/EEVEE). Tune `shadow.bias` (`-0.0003` to `-0.0008`) and `shadow.normalBias` (`0.02`–`0.05`) to avoid both shadow acne and floating Peter-Panning.

---

## 2. Luma Histogram Targets by Scene Mood

Run `scripts/audit_luma_histogram.py` on fixed-camera renders (exclude HUD/UI overlays with `--crop`) to verify shadow commitment objectively instead of eyeballing:

| Scene Archetype / Mood | Dark Pixels (0–64) Target | P5–P95 Dynamic Spread | Clipped White (>=250) | Notes |
| --- | --- | --- | --- | --- |
| Flat Engineering Preview (FAIL) | `< 8%` (often `0.08%–2%`) | `< 85` (clustered right) | Any | Caused by `Ambient`/`Hemisphere` washout |
| High-Key Daylight Interior | `15% – 35%` | `>= 110` | `<= 5%` | Bright window area balanced by grounded furniture shadows |
| Moody Dawn / Overcast Interior | `35% – 65%` | `>= 105` | `<= 4%` | Reference benchmark: `1.39% -> 60.3%` dark shift |
| Industrial / Sci-Fi / Noir | `45% – 75%` | `>= 115` | `<= 5%` | Deep architectural shadow anchored by crisp rim/practical highlights |

---

## 3. Stage 3: Contact AO (GTAO) & Surface Reflections

Once directional lighting establishes macro contrast, add two spatial micro-light systems that ground objects and wake up glossy/wet surfaces:

### 3.1 — Ground Truth Ambient Occlusion (GTAO)

Add `GTAOPass` (Three.js) / Raytraced AO (Blender/Engine) to tighten micro-shadows in crevices where shadow maps are too coarse:

- Under furniture legs, beds, concrete barriers, and crate bases (eliminates "floating CG object" syndrome).
- Inside cloth folds, wall-floor corners, and recessed door frames.
- **Tuning discipline:** Keep `radius` proportional to scene scale (`0.25–0.55` m for room-scale scenes). Over-cranked AO creates ugly dirty black halos around objects; aim for tight, dark crease contact.

### 3.2 — Real-Time Spatial Reflections (Planar / SSR / Local IBL)

Wet puddles and exposed metal look "dead" unless they mirror actual overhead lights, pillars, and nearby colored props:

- **Flat wet floors / water surfaces (highest visual ROI):** Use a Planar Reflection pass (e.g., `Reflector` or custom reflection render target mixed by a uniform like `uReflK` ≈ `0.95–1.15`) **modulated by the Stage 1 `roughnessMap`**.
  - High roughness (`0.85` dry concrete) → reflection masked to ~0.
  - Low roughness (`0.06` wet puddle) → crisp reflection of overhead light strips, doorway glow, and vertical columns, slightly perturbed by normal map.
- **General glossy/metallic props:** Pair with a local `PMREMGenerator` environment cube/HDRI (`scene.environment`) calibrated to match the room's actual light direction and color temperature (never leave a bright sunny outdoor HDRI reflecting inside a dark underground bunker).

---

## 4. Stage 4: Filmic Tone Mapping, Vignette & Grain

Apply a restrained cinema camera layer at the very end of the rendering pipeline (`templates/threejs-cinematic-post.js`):

1. **Tone Mapping (`ACESFilmic` or `AgX`)**:
   - Compresses HDR highlights into smooth, film-like desaturation instead of harsh RGB clipping.
   - **Critical pitfall:** Do not double tone-map. If applying ACES inside a custom `ShaderPass`, set `renderer.toneMapping = THREE.NoToneMapping`. If relying on `renderer.toneMapping = THREE.ACESFilmicToneMapping` / `AgXToneMapping` with `EffectComposer`, place Three.js `OutputPass` once at the end and disable ACES inside custom film passes.
2. **Subtle Optical Vignette (`strength: 0.20–0.35`, `softness: 0.55–0.75`)**:
   - Gently tapers corner luminance like a real cinema lens to pull viewer attention toward the focal subject.
   - Never create a heavy dark tunnel border; the viewer should feel focus, not notice a black ring.
3. **Fine Film Grain (`amount: 0.015–0.030`)**:
   - Breaks 8-bit shadow banding in smooth dark gradients and removes sterile digital smoothness.
   - Taper grain strength in bright highlights (`1 - smoothstep(0.65, 1.0, luma)`) to emulate real film stock response.
4. **Optional Restrained Bloom**:
   - Use only when bright practical light strips, emissive HUD elements, or window portals exist. Keep high threshold (`>= 1.0` linear) and low intensity (`0.15–0.35`) so matte walls never glow.

---

## 5. Troubleshooting Common Failure Modes

| Visual Symptom | Root Cause | Exact Fix |
| --- | --- | --- |
| Still pale/washed out after switching materials | Residual `AmbientLight`/`HemisphereLight` or overly bright `scene.environmentIntensity` | Run `audit_threejs_scene.py`; zero flat fill lights and drop `environmentIntensity` to `0.2–0.5` |
| Wet floor reflects bright white sky in a dark basement | Mismatched outdoor HDRI in `scene.environment` | Capture an in-scene `CubeCamera` / `PMREM` or use a dark interior HDRI + planar reflection |
| Objects appear to hover above the floor | Missing GTAO or excessive `shadow.normalBias` | Enable `GTAOPass` (`radius ~0.35`) and reduce `shadow.normalBias` / tighten shadow frustum |
| Muddy gray shadows with zero pop | Double tone mapping or sRGB encoded twice | Check `renderer.toneMapping` vs `ShaderPass`/`OutputPass` so ACES + sRGB encode happen exactly once |
| Noisy speckled specular shimmer in motion | Missing mipmaps / low anisotropy on high-frequency normal maps | Enable `anisotropy = 8`, soften extreme normal strength (`<= 2.5`), and enable AA/FXAA/SMAA |
