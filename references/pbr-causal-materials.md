# Stage 1 Reference: Causal Multi-Channel PBR Materials

## Table of Contents

1. [Core Principle: Causal Shared-Mask Coupling](#1-core-principle-causal-shared-mask-coupling)
2. [Physical Roughness & Metalness Baseline Table](#2-physical-roughness--metalness-baseline-table)
3. [Archetype A: Industrial Hard Surfaces](#3-archetype-a-industrial-hard-surfaces)
4. [Archetype B: Interior Soft Surfaces & Organics](#4-archetype-b-interior-soft-surfaces--organics)
5. [Three.js & Procedural UV Hygiene](#5-threejs--procedural-uv-hygiene)
6. [Stage 1 Exit Criteria](#6-stage-1-exit-criteria)

---

## 1. Core Principle: Causal Shared-Mask Coupling

The primary cause of the "AI plastic toy" look is assigning a flat albedo color plus constant `roughness` and `metalness` scalars across an entire surface. Even with 1M+ polygons, a constant roughness reflects a dead uniform white specular blob.

Replace isolated random noise with **causal coupling**: derive one or more physical event masks (edge wear, scratches, oxidation/rust, water accumulation, dust settle, weave/pile structure) and drive **all four PBR channels simultaneously** from those same masks:

- **Albedo (`map`)**: Color shift caused by the event (paint → bare steel, dry gray → darkened wet concrete, clean cloth → shadowed weave).
- **Tangent Normal (`normalMap`)**: Micro-height transition at the exact mask boundary (paint-chip lip, scratch groove, knit rib, concrete aggregate).
- **Roughness (`roughnessMap`)**: Specular spread change (matte paint/rust/dry concrete/fabric vs glossy exposed steel/puddle water).
- **Metalness (`metalnessMap`)**: Dielectric (`0.0`) on paint, rust, dust, concrete, wood, and fabric; conductor (`0.85–1.0`) strictly on exposed bare metal.

> **Verification rule:** Inspect a close-up hero prop (e.g., crate corner or floor puddle). One single scratch or chip must visibly shift **color, relief, and reflection together** at the exact same pixel coordinates.

---

## 2. Physical Roughness & Metalness Baseline Table

Never guess arbitrary `0.3` / `0.5` values. Stay within realistic physical intervals and modulate across the surface using fBM/curvature/wear masks:

| Material Surface | Albedo (sRGB brightness) | Roughness Range | Metalness | Micro-Normal Character |
| --- | --- | --- | --- | --- |
| Painted industrial steel (intact) | Mid-low saturation (25–55% luma) | `0.55 – 0.78` | `0.0` | Subtle orange-peel + grime blotches |
| Chipped bare steel / aluminum edge | Bright neutral cool gray (65–82%) | `0.20 – 0.38` | `0.88 – 0.98` | Step-down edge lip + directional scratch grooves |
| Surface rust / heavy oxidation | Warm dark rust-brown (18–40%) | `0.85 – 0.97` | `0.0` | High-frequency pitted grit |
| Dry poured concrete | Neutral cool/warm gray (35–55%) | `0.80 – 0.96` | `0.0` | Broad trowel mottling + fine aggregate pores |
| Wet concrete puddle | **40–55% darker** than dry base | `0.04 – 0.12` | `0.0` | Flattened water film (suppress underlying micro-bump) |
| Cotton bedding / duvet | Soft muted tone (avoid >85% white) | `0.85 – 0.96` | `0.0` | Macro cloth fold waves + fine plain weave |
| Chunky knit throw blanket | Desaturated accent | `0.88 – 0.98` | `0.0` | Strong braided/ribbed stitch relief |
| Carpet / rug pile | Low-value neutral | `0.90 – 0.99` | `0.0` | High-frequency stippled fiber fuzz |
| Matte lacquered / oiled wood | Warm mid-low tone | `0.38 – 0.68` | `0.0` | Anisotropic grain streaks + wear near touch zones |
| Matte painted drywall / plaster | Off-white / muted gray (60–80%) | `0.78 – 0.92` | `0.0` | Low-amplitude roller stipple + subtle tonal patches |

**Albedo ceiling rule:** Pure white (`#ffffff`) and pure black (`#000000`) do not exist in physical materials. Keep dielectrics within roughly sRGB `30–225` (`0.02–0.78` linear) so lighting and tone mapping retain headroom.

---

## 3. Archetype A: Industrial Hard Surfaces

Target look: grounded tactical / sci-fi / warehouse environments (crates, lockers, pillars, concrete barriers, wet floors).

1. **Painted Metal Props (`crates`, `doors`, `machinery`)**:
   - Generate an **edge-proximity / curvature wear mask** concentrated along outer borders and structural ribs.
   - Layer directional **linear scratch streaks** (anisotropically stretched fBM noise) onto the bare-metal mask.
   - Generate a **rust & grime mask** biased toward lower panels, crevices, and chipped-paint boundaries; force `metalness = 0.0` and `roughness = 0.88–0.96` wherever rust covers steel.
   - Start quickly with `templates/threejs-causal-pbr.js` (`createWornPaintedMetalPBR`).
2. **Wet/Dry Concrete Floors**:
   - Build a low-frequency **puddle mask** (`smoothstep` on 4-octave tileable fBM) plus a wider **damp halo** around each puddle.
   - Inside wet zones: darken albedo by ~40–50% (water reduces diffuse scatter), flatten micro-normal by ~90%, and drop roughness to `0.05–0.10`.
   - Keep dry concrete highly matte (`0.82–0.95`) so the wet/dry specular contrast reads sharply once Stage 3 reflections turn on.
   - Start quickly with `templates/threejs-causal-pbr.js` (`createWetDryConcretePBR`).

---

## 4. Archetype B: Interior Soft Surfaces & Organics

Target look: architectural interiors, bedrooms, living spaces, natural daylight storytelling.

1. **Bedding & Drapery**:
   - Separate **macro geometry folds** (mesh displacement / `sagAt` / `drape` curves or cloth simulation) from **micro textile normals** (weave + secondary wrinkle height map).
   - Never lower fabric roughness below `0.80`; sheen/velvet softness belongs in subtle grazing-angle sheen (`MeshPhysicalMaterial` `sheen` / Blender Principled `Sheen Weight`), not plastic specular gloss.
2. **Knit Blankets & Rugs**:
   - Use distinct spatial frequencies per surface so adjacent fabrics separate visually: smooth folded duvet (low-freq folds), chunky knit throw (mid-freq stitch pattern), carpet (high-freq fiber noise).
   - Start quickly with `templates/threejs-causal-pbr.js` (`createWovenFabricPBR`).
3. **Walls, Trim & Wood**:
   - Break up large walls with very subtle large-scale tonal variation (`±4–6%` albedo) and mild roughness variation (`0.78–0.90`) so grazing window light reveals wall texture instead of a flat shader plane.

---

## 5. Three.js & Procedural UV Hygiene

- Set `map.colorSpace = THREE.SRGBColorSpace` for albedo maps **only**; leave `normalMap`, `roughnessMap`, `metalnessMap`, and `aoMap` in linear color space (`NoColorSpace`).
- When binding `roughnessMap` in Three.js, set scalar `roughness: 1.0` (because Three.js multiplies `roughness * roughnessMap.g`). Similarly set `metalness: 1.0` whenever using a `metalnessMap` that encodes the full `0..1` range.
- Enable `tex.anisotropy = Math.min(8, renderer.capabilities.getMaxAnisotropy())` on floors and grazing surfaces to prevent blurred puddles and muddy normals at oblique camera angles.
- Verify UVs do not stretch non-uniformly on long walls/pillars; scale `tex.repeat` proportionally to world-space meters.

---

## 6. Stage 1 Exit Criteria

Before moving to Stage 2 lighting, confirm all four checks:

1. Zero hero meshes rely solely on flat `color` + constant `roughness`/`metalness` (verify via `scripts/audit_threejs_scene.py`).
2. Close-up inspection shows clear material separation (paint vs bare metal vs rust, dry vs wet floor, duvet vs knit vs carpet) with causal alignment across albedo, normal, and roughness.
3. Specular plastic white spots are gone.
4. **Expected intermediate state:** If the overall frame still looks pale, flat, or like a fluorescent-lit engineering preview with "dead" unreflective floor puddles, **stop editing textures and proceed to Stage 2**. Trying to fix flat lighting by over-saturating or crushing albedo textures destroys physical accuracy.
