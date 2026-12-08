/**
 * Cinematic Lighting & Post-Processing Stack for Three.js
 *
 * Implements Stages 2–4:
 *   1. Strip or attenuate washout AmbientLight / HemisphereLight fill
 *   2. Configure physical soft shadows + Filmic tone mapping on the renderer
 *   3. Compose RenderPass -> GTAOPass (contact shadows) -> Film Optics ShaderPass
 *      (ACES Filmic roll-off, subtle vignette, fine anti-banding film grain)
 */

import * as THREE from 'three';
import { EffectComposer } from 'three/examples/jsm/postprocessing/EffectComposer.js';
import { RenderPass } from 'three/examples/jsm/postprocessing/RenderPass.js';
import { GTAOPass } from 'three/examples/jsm/postprocessing/GTAOPass.js';
import { ShaderPass } from 'three/examples/jsm/postprocessing/ShaderPass.js';

/**
 * Remove or sharply attenuate flat fill lights that wash out dark values.
 * Call before introducing directional key lights + GI/IBL.
 */
export function stripFlatFillLights(scene, { maxAmbient = 0.0, maxHemisphere = 0.0 } = {}) {
  const removed = [];
  scene.traverse((obj) => {
    if (obj.isAmbientLight && obj.intensity > maxAmbient) {
      obj.intensity = maxAmbient;
      if (maxAmbient <= 0) obj.visible = false;
      removed.push({ type: 'AmbientLight', name: obj.name || '(unnamed)' });
    } else if (obj.isHemisphereLight && obj.intensity > maxHemisphere) {
      obj.intensity = maxHemisphere;
      if (maxHemisphere <= 0) obj.visible = false;
      removed.push({ type: 'HemisphereLight', name: obj.name || '(unnamed)' });
    }
  });
  return removed;
}

/**
 * Configure renderer for physically grounded shadow softness and color management.
 * When using EffectComposer with createCinematicFilmPass({ applyACES: true }),
 * leave renderer.toneMapping = THREE.NoToneMapping to avoid double tone mapping.
 */
export function configureCinematicRenderer(renderer, { useComposerToneMap = true, exposure = 1.0 } = {}) {
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  renderer.toneMapping = useComposerToneMap ? THREE.NoToneMapping : THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = exposure;
}

const CinematicFilmShader = {
  uniforms: {
    tDiffuse: { value: null },
    uExposure: { value: 1.0 },
    uApplyACES: { value: 1.0 },
    uVignetteStrength: { value: 0.28 },
    uVignetteSoftness: { value: 0.65 },
    uGrainAmount: { value: 0.022 },
    uTime: { value: 0.0 },
  },
  vertexShader: /* glsl */ `
    varying vec2 vUv;
    void main() {
      vUv = uv;
      gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
    }
  `,
  fragmentShader: /* glsl */ `
    uniform sampler2D tDiffuse;
    uniform float uExposure;
    uniform float uApplyACES;
    uniform float uVignetteStrength;
    uniform float uVignetteSoftness;
    uniform float uGrainAmount;
    uniform float uTime;
    varying vec2 vUv;

    // Krzysztof Narkowicz ACES Filmic approximation
    vec3 acesFilmic(vec3 x) {
      const float a = 2.51;
      const float b = 0.03;
      const float c = 2.43;
      const float d = 0.59;
      const float e = 0.14;
      return clamp((x * (a * x + b)) / (x * (c * x + d) + e), 0.0, 1.0);
    }

    float hash12(vec2 p) {
      vec3 p3 = fract(vec3(p.xyx) * 0.1031);
      p3 += dot(p3, p3.yzx + 33.33);
      return fract((p3.x + p3.y) * p3.z);
    }

    void main() {
      vec4 texel = texture2D(tDiffuse, vUv);
      vec3 col = texel.rgb * uExposure;

      if (uApplyACES > 0.5) {
        col = acesFilmic(col);
      }

      // Linear -> sRGB encoding before optical vignette & grain
      col = pow(max(col, 0.0), vec3(1.0 / 2.2));

      // Subtle optical lens vignette
      vec2 centered = vUv - 0.5;
      float dist = length(centered * vec2(1.15, 1.0));
      float vig = smoothstep(0.85, 0.85 - uVignetteSoftness, dist);
      col *= mix(1.0 - uVignetteStrength, 1.0, vig);

      // Fine zero-mean film grain (stronger in shadows/midtones, tapered in highlights)
      float luma = dot(col, vec3(0.2126, 0.7152, 0.0722));
      float n = hash12(gl_FragCoord.xy + fract(uTime * 17.31) * 100.0) - 0.5;
      float grainMask = (1.0 - smoothstep(0.65, 1.0, luma));
      col += n * uGrainAmount * grainMask;

      gl_FragColor = vec4(clamp(col, 0.0, 1.0), texel.a);
    }
  `,
};

export function createCinematicFilmPass({
  exposure = 1.0,
  applyACES = true,
  vignetteStrength = 0.28,
  vignetteSoftness = 0.65,
  grainAmount = 0.022,
} = {}) {
  const pass = new ShaderPass(CinematicFilmShader);
  pass.uniforms.uExposure.value = exposure;
  pass.uniforms.uApplyACES.value = applyACES ? 1.0 : 0.0;
  pass.uniforms.uVignetteStrength.value = vignetteStrength;
  pass.uniforms.uVignetteSoftness.value = vignetteSoftness;
  pass.uniforms.uGrainAmount.value = grainAmount;
  return pass;
}

/**
 * Assemble the Stage 3–4 post-processing composer:
 *   RenderPass -> GTAOPass -> Film Optics Pass
 */
export function createCinematicComposer({
  renderer,
  scene,
  camera,
  width,
  height,
  gtaoOptions = {},
  filmOptions = {},
}) {
  const composer = new EffectComposer(renderer);
  composer.setSize(width, height);

  const renderPass = new RenderPass(scene, camera);
  composer.addPass(renderPass);

  const gtaoPass = new GTAOPass(scene, camera, width, height);
  gtaoPass.output = GTAOPass.OUTPUT.Default;
  gtaoPass.updateGtaoMaterial({
    radius: gtaoOptions.radius ?? 0.35,
    distanceExponent: gtaoOptions.distanceExponent ?? 1.5,
    thickness: gtaoOptions.thickness ?? 0.85,
    scale: gtaoOptions.scale ?? 1.1,
    samples: gtaoOptions.samples ?? 16,
  });
  composer.addPass(gtaoPass);

  const filmPass = createCinematicFilmPass(filmOptions);
  composer.addPass(filmPass);

  return {
    composer,
    renderPass,
    gtaoPass,
    filmPass,
    resize(w, h) {
      composer.setSize(w, h);
      gtaoPass.setSize(w, h);
    },
    render(elapsedSeconds = 0) {
      filmPass.uniforms.uTime.value = elapsedSeconds;
      composer.render();
    },
  };
}
