/**
 * Causal Multi-Channel Procedural PBR Texture Generator for Three.js
 *
 * Principle: One physical event mask (edge wear, scratch, rust, water puddle, fabric knit)
 * drives Albedo (map), Tangent Normal (normalMap), Roughness (roughnessMap), and
 * Metalness (metalnessMap) together so surfaces never look like flat plastic.
 *
 * Zero external asset dependencies; runs on browser Canvas2D with deterministic seeds.
 */

import * as THREE from 'three';

function hash2d(ix, iy, seed) {
  let n = Math.imul(ix, 374761393) + Math.imul(iy, 668265263) + Math.imul(seed, 1442695041);
  n = (n ^ (n >>> 13)) * 1274126177;
  return ((n ^ (n >>> 16)) >>> 0) / 4294967295;
}

function valueNoise(x, y, period, seed) {
  const xi = Math.floor(x);
  const yi = Math.floor(y);
  const xf = x - xi;
  const yf = y - yi;
  const u = xf * xf * (3 - 2 * xf);
  const v = yf * yf * (3 - 2 * yf);
  const x0 = ((xi % period) + period) % period;
  const x1 = (x0 + 1) % period;
  const y0 = ((yi % period) + period) % period;
  const y1 = (y0 + 1) % period;

  const a = hash2d(x0, y0, seed);
  const b = hash2d(x1, y0, seed);
  const c = hash2d(x0, y1, seed);
  const d = hash2d(x1, y1, seed);
  return (a + (b - a) * u) + ((c + (d - c) * u) - (a + (b - a) * u)) * v;
}

function fbmTileable(u, v, baseFreq, octaves, seed) {
  let sum = 0;
  let amp = 0.5;
  let norm = 0;
  let freq = baseFreq;
  for (let o = 0; o < octaves; o++) {
    sum += valueNoise(u * freq, v * freq, freq, seed + o * 31) * amp;
    norm += amp;
    amp *= 0.5;
    freq *= 2;
  }
  return sum / norm;
}

function clamp01(v) {
  return v < 0 ? 0 : v > 1 ? 1 : v;
}

function smoothstep(e0, e1, x) {
  const t = clamp01((x - e0) / (e1 - e0));
  return t * t * (3 - 2 * t);
}

function lerp(a, b, t) {
  return a + (b - a) * t;
}

function makeCanvas(size) {
  const c = document.createElement('canvas');
  c.width = size;
  c.height = size;
  return c;
}

function heightToNormalImageData(heightField, size, strength) {
  const data = new Uint8ClampedArray(size * size * 4);
  const at = (x, y) => heightField[((y + size) % size) * size + ((x + size) % size)];
  for (let y = 0; y < size; y++) {
    for (let x = 0; x < size; x++) {
      // Tileable Sobel gradient
      const tl = at(x - 1, y - 1), tc = at(x, y - 1), tr = at(x + 1, y - 1);
      const ml = at(x - 1, y),                        mr = at(x + 1, y);
      const bl = at(x - 1, y + 1), bc = at(x, y + 1), br = at(x + 1, y + 1);
      const dx = (tr + 2 * mr + br - (tl + 2 * ml + bl)) * strength;
      const dy = (bl + 2 * bc + br - (tl + 2 * tc + tr)) * strength;
      const dz = 1.0;
      const invLen = 1.0 / Math.hypot(dx, dy, dz);
      const idx = (y * size + x) * 4;
      data[idx]     = Math.round(((-dx * invLen) * 0.5 + 0.5) * 255);
      data[idx + 1] = Math.round(((-dy * invLen) * 0.5 + 0.5) * 255);
      data[idx + 2] = Math.round((( dz * invLen) * 0.5 + 0.5) * 255);
      data[idx + 3] = 255;
    }
  }
  return data;
}

function finalizePBRTextures({ size, albedoData, roughData, metalData, heightField, normalStrength, repeat = [1, 1] }) {
  const buildTex = (rgba, isColor) => {
    const canvas = makeCanvas(size);
    const ctx = canvas.getContext('2d');
    ctx.putImageData(new ImageData(rgba, size, size), 0, 0);
    const tex = new THREE.CanvasTexture(canvas);
    tex.wrapS = THREE.RepeatWrapping;
    tex.wrapT = THREE.RepeatWrapping;
    tex.repeat.set(repeat[0], repeat[1]);
    tex.anisotropy = 8;
    if (isColor) tex.colorSpace = THREE.SRGBColorSpace;
    tex.needsUpdate = true;
    return tex;
  };

  const normalData = heightToNormalImageData(heightField, size, normalStrength);
  return {
    map: buildTex(albedoData, true),
    normalMap: buildTex(normalData, false),
    roughnessMap: buildTex(roughData, false),
    metalnessMap: buildTex(metalData, false),
  };
}

/**
 * Preset 1: Worn painted industrial steel (crates, lockers, machinery).
 * Shared wear/chip/scratch/rust masks drive all 4 channels simultaneously.
 */
export function createWornPaintedMetalPBR({
  size = 512,
  seed = 17,
  paintRGB = [82, 98, 62],
  steelRGB = [178, 184, 190],
  rustRGB = [118, 56, 30],
  edgeWearAmount = 0.72,
  rustAmount = 0.45,
  normalStrength = 2.6,
  repeat = [1, 1],
} = {}) {
  const albedoData = new Uint8ClampedArray(size * size * 4);
  const roughData = new Uint8ClampedArray(size * size * 4);
  const metalData = new Uint8ClampedArray(size * size * 4);
  const heightField = new Float32Array(size * size);

  for (let y = 0; y < size; y++) {
    const v = y / size;
    for (let x = 0; x < size; x++) {
      const u = x / size;
      const nMacro = fbmTileable(u, v, 6, 4, seed);
      const nMicro = fbmTileable(u, v, 32, 3, seed + 101);
      const nScratch = fbmTileable(u * 1.0, v * 8.0, 12, 3, seed + 203);

      // Edge proximity mask (UV border wear) + chip noise
      const edgeDist = Math.min(u, 1 - u, v, 1 - v);
      const edgeBand = 1.0 - smoothstep(0.015, 0.11, edgeDist);
      const chipMask = smoothstep(0.54 - edgeBand * 0.34 * edgeWearAmount, 0.68 - edgeBand * 0.25 * edgeWearAmount, nMacro * 0.75 + nMicro * 0.25);
      const scratchMask = smoothstep(0.84, 0.93, nScratch) * 0.85;
      const bareSteel = clamp01(Math.max(chipMask, scratchMask));

      // Rust concentrates near chipped boundaries and low-frequency grime patches
      const rustMask = clamp01(
        smoothstep(0.58, 0.82, fbmTileable(u, v, 8, 4, seed + 409)) * rustAmount * (0.35 + edgeBand * 0.9) * (1 - bareSteel * 0.7)
      );

      // Albedo: paint + micro tonal variation -> bare steel -> rust
      const grime = lerp(0.84, 1.08, nMacro * 0.6 + nMicro * 0.4);
      let r = paintRGB[0] * grime;
      let g = paintRGB[1] * grime;
      let b = paintRGB[2] * grime;

      r = lerp(r, steelRGB[0] * lerp(0.88, 1.08, nMicro), bareSteel);
      g = lerp(g, steelRGB[1] * lerp(0.88, 1.08, nMicro), bareSteel);
      b = lerp(b, steelRGB[2] * lerp(0.88, 1.08, nMicro), bareSteel);

      r = lerp(r, rustRGB[0] * lerp(0.8, 1.15, nMicro), rustMask);
      g = lerp(g, rustRGB[1] * lerp(0.8, 1.15, nMicro), rustMask);
      b = lerp(b, rustRGB[2] * lerp(0.8, 1.15, nMicro), rustMask);

      // Roughness: matte oxidized paint (~0.62..0.78), shiny exposed steel (~0.24..0.36), gritty rust (~0.88..0.96)
      let rough = lerp(0.60, 0.80, nMacro * 0.5 + nMicro * 0.5);
      rough = lerp(rough, lerp(0.22, 0.36, nMicro), bareSteel);
      rough = lerp(rough, lerp(0.86, 0.96, nMicro), rustMask);

      // Metalness: painted/rust = 0.0, exposed bare steel = 0.92
      const metal = clamp01(bareSteel * 0.92 * (1 - rustMask));

      // Height: intact paint sits slightly above chipped bare steel; scratches recess; rust adds grit
      const height = 0.65 - bareSteel * 0.28 - scratchMask * 0.16 + nMicro * 0.07 + rustMask * (nMicro - 0.5) * 0.14;

      const idx = (y * size + x) * 4;
      albedoData[idx]     = Math.round(clamp01(r / 255) * 255);
      albedoData[idx + 1] = Math.round(clamp01(g / 255) * 255);
      albedoData[idx + 2] = Math.round(clamp01(b / 255) * 255);
      albedoData[idx + 3] = 255;

      const rByte = Math.round(clamp01(rough) * 255);
      roughData[idx] = roughData[idx + 1] = roughData[idx + 2] = rByte;
      roughData[idx + 3] = 255;

      const mByte = Math.round(metal * 255);
      metalData[idx] = metalData[idx + 1] = metalData[idx + 2] = mByte;
      metalData[idx + 3] = 255;

      heightField[y * size + x] = height;
    }
  }

  return finalizePBRTextures({ size, albedoData, roughData, metalData, heightField, normalStrength, repeat });
}

/**
 * Preset 2: Dry concrete with wet puddle patches.
 * Shared wetness mask darkens albedo, flattens micro-normal, and drops roughness to ~0.07
 * so Stage 3 planar/SSR reflections wake up only where water sits.
 */
export function createWetDryConcretePBR({
  size = 512,
  seed = 73,
  dryRGB = [118, 122, 124],
  puddleCoverage = 0.38,
  normalStrength = 2.0,
  repeat = [4, 4],
} = {}) {
  const albedoData = new Uint8ClampedArray(size * size * 4);
  const roughData = new Uint8ClampedArray(size * size * 4);
  const metalData = new Uint8ClampedArray(size * size * 4);
  const heightField = new Float32Array(size * size);

  const puddleThreshold = 1.0 - clamp01(puddleCoverage);

  for (let y = 0; y < size; y++) {
    const v = y / size;
    for (let x = 0; x < size; x++) {
      const u = x / size;
      const nBroad = fbmTileable(u, v, 4, 4, seed);
      const nAgg = fbmTileable(u, v, 24, 4, seed + 53);
      const nPore = fbmTileable(u, v, 64, 2, seed + 137);

      const wetMask = smoothstep(puddleThreshold - 0.06, puddleThreshold + 0.06, nBroad);
      const dampHalo = smoothstep(puddleThreshold - 0.16, puddleThreshold - 0.03, nBroad);

      // Wet concrete darkens substantially due to internal light absorption
      const tone = lerp(0.84, 1.12, nAgg * 0.7 + nPore * 0.3) * lerp(1.0, 0.56, dampHalo * 0.5 + wetMask * 0.5);
      const rough = lerp(lerp(0.82, 0.95, nAgg), 0.06, wetMask);
      const height = lerp(nAgg * 0.55 + nPore * 0.25, 0.42, wetMask * 0.92);

      const idx = (y * size + x) * 4;
      albedoData[idx]     = Math.round(clamp01((dryRGB[0] * tone) / 255) * 255);
      albedoData[idx + 1] = Math.round(clamp01((dryRGB[1] * tone) / 255) * 255);
      albedoData[idx + 2] = Math.round(clamp01((dryRGB[2] * tone) / 255) * 255);
      albedoData[idx + 3] = 255;

      const rByte = Math.round(clamp01(rough) * 255);
      roughData[idx] = roughData[idx + 1] = roughData[idx + 2] = rByte;
      roughData[idx + 3] = 255;

      metalData[idx] = metalData[idx + 1] = metalData[idx + 2] = 0;
      metalData[idx + 3] = 255;

      heightField[y * size + x] = height;
    }
  }

  return finalizePBRTextures({ size, albedoData, roughData, metalData, heightField, normalStrength, repeat });
}

/**
 * Preset 3: Woven textile / knit throw / carpet pile.
 * Combines directional weave/knit relief with macro soft-fold shading and matte roughness.
 */
export function createWovenFabricPBR({
  size = 512,
  seed = 31,
  baseRGB = [176, 172, 166],
  weaveFreq = 48,
  normalStrength = 2.4,
  repeat = [3, 3],
} = {}) {
  const albedoData = new Uint8ClampedArray(size * size * 4);
  const roughData = new Uint8ClampedArray(size * size * 4);
  const metalData = new Uint8ClampedArray(size * size * 4);
  const heightField = new Float32Array(size * size);

  for (let y = 0; y < size; y++) {
    const v = y / size;
    for (let x = 0; x < size; x++) {
      const u = x / size;
      const fold = fbmTileable(u, v, 5, 3, seed);
      const fuzz = fbmTileable(u, v, 64, 2, seed + 89);

      const warp = Math.sin(u * Math.PI * 2 * weaveFreq) * 0.5 + 0.5;
      const weft = Math.sin(v * Math.PI * 2 * weaveFreq) * 0.5 + 0.5;
      const knit = (warp * 0.55 + weft * 0.45) * 0.7 + fuzz * 0.3;

      const shade = lerp(0.82, 1.08, fold * 0.55 + knit * 0.45);
      const rough = lerp(0.84, 0.98, 1.0 - knit * 0.35);
      const height = fold * 0.45 + knit * 0.55;

      const idx = (y * size + x) * 4;
      albedoData[idx]     = Math.round(clamp01((baseRGB[0] * shade) / 255) * 255);
      albedoData[idx + 1] = Math.round(clamp01((baseRGB[1] * shade) / 255) * 255);
      albedoData[idx + 2] = Math.round(clamp01((baseRGB[2] * shade) / 255) * 255);
      albedoData[idx + 3] = 255;

      const rByte = Math.round(clamp01(rough) * 255);
      roughData[idx] = roughData[idx + 1] = roughData[idx + 2] = rByte;
      roughData[idx + 3] = 255;

      metalData[idx] = metalData[idx + 1] = metalData[idx + 2] = 0;
      metalData[idx + 3] = 255;

      heightField[y * size + x] = height;
    }
  }

  return finalizePBRTextures({ size, albedoData, roughData, metalData, heightField, normalStrength, repeat });
}
