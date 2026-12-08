#!/usr/bin/env python3
"""
Static code auditor for Three.js / WebGL 3D scenes.

Detects the primary causes of the "AI plastic toy" look across three stages:
  Stage 1 (Materials): flat solid-color MeshStandardMaterial with constant roughness/metalness and no PBR maps
  Stage 2 (Lighting): high-intensity AmbientLight/HemisphereLight washout, missing soft shadows or GI/IBL
  Stage 3 (Post/Space): missing AO (GTAO/SSAO), missing reflections, missing filmic tone mapping / film pass

Usage:
    python3 audit_threejs_scene.py /path/to/src
    python3 audit_threejs_scene.py /path/to/main.js --json
"""

import argparse
import json
import re
import sys
from pathlib import Path

SOURCE_EXTS = {".js", ".mjs", ".cjs", ".ts", ".jsx", ".tsx"}
SKIP_DIRS = {"node_modules", "dist", "build", ".git", ".next", "coverage"}


def iter_source_files(target: Path):
    if target.is_file():
        yield target
        return
    for p in sorted(target.rglob("*")):
        if p.is_file() and p.suffix.lower() in SOURCE_EXTS:
            if not any(part in SKIP_DIRS for part in p.parts):
                yield p


def line_number_at(text: str, pos: int) -> int:
    return text.count("\n", 0, pos) + 1


def strip_comments(text: str) -> str:
    # Preserve line count while masking // and /* */ comments
    def repl_block(m):
        return "\n" * m.group(0).count("\n")

    no_block = re.sub(r"/\*[\s\S]*?\*/", repl_block, text)
    no_line = re.sub(r"//[^\n]*", "", no_block)
    return no_line


def audit_target(target: Path):
    files = list(iter_source_files(target))
    if not files:
        return {"error": f"No JS/TS source files found under {target}"}

    findings = []
    signals = {
        "pbr_materials_total": 0,
        "pbr_materials_flat": 0,
        "non_pbr_lit_materials": 0,
        "flat_fill_lights": 0,
        "has_shadow_map": False,
        "has_soft_shadows": False,
        "has_gi_or_ibl": False,
        "has_ao": False,
        "has_reflection": False,
        "has_filmic_tonemap": False,
        "has_film_post": False,
    }

    mat_re = re.compile(
        r"new\s+(?:THREE\.)?(MeshStandardMaterial|MeshPhysicalMaterial)\s*\(\s*\{([\s\S]{0,1200}?)\}\s*\)"
    )
    non_pbr_re = re.compile(r"new\s+(?:THREE\.)?(MeshLambertMaterial|MeshPhongMaterial)\s*\(")
    amb_re = re.compile(r"new\s+(?:THREE\.)?AmbientLight\s*\(([^)]*)\)")
    hemi_re = re.compile(r"new\s+(?:THREE\.)?HemisphereLight\s*\(([^)]*)\)")

    for fpath in files:
        raw = fpath.read_text(encoding="utf-8", errors="ignore")
        code = strip_comments(raw)
        rel = str(fpath)

        # Stage 1: Material checks
        for m in mat_re.finditer(code):
            signals["pbr_materials_total"] += 1
            body = m.group(2)
            has_any_map = bool(re.search(r"\b(roughnessMap|normalMap|bumpMap|metalnessMap|map|aoMap)\s*:", body))
            has_const_rough = bool(re.search(r"\broughness\s*:\s*[0-9.]+", body))
            if not has_any_map:
                signals["pbr_materials_flat"] += 1
                ln = line_number_at(code, m.start())
                findings.append({
                    "stage": "Stage 1 (Materials)",
                    "severity": "FAIL" if has_const_rough else "WARN",
                    "code": "FLAT_CONSTANT_PBR_MATERIAL",
                    "file": rel,
                    "line": ln,
                    "detail": (
                        f"{m.group(1)} defines static parameters without roughnessMap/normalMap/metalnessMap/map. "
                        "Replace fixed constants with shared-mask procedural or baked PBR maps."
                    ),
                })

        for m in non_pbr_re.finditer(code):
            signals["non_pbr_lit_materials"] += 1
            findings.append({
                "stage": "Stage 1 (Materials)",
                "severity": "WARN",
                "code": "NON_PBR_MATERIAL",
                "file": rel,
                "line": line_number_at(code, m.start()),
                "detail": f"{m.group(1)} cannot express realistic microsurface energy conservation. Prefer MeshStandardMaterial or MeshPhysicalMaterial.",
            })

        # Stage 2: Lighting washout checks
        for m in amb_re.finditer(code):
            args = [a.strip() for a in m.group(1).split(",") if a.strip()]
            intensity = 1.0
            if len(args) >= 2:
                try:
                    intensity = float(args[1])
                except ValueError:
                    intensity = 1.0
            if intensity >= 0.4:
                signals["flat_fill_lights"] += 1
                findings.append({
                    "stage": "Stage 2 (Lighting)",
                    "severity": "FAIL",
                    "code": "HIGH_AMBIENT_WASHOUT",
                    "file": rel,
                    "line": line_number_at(code, m.start()),
                    "detail": (
                        f"AmbientLight intensity={intensity} washes out dark tones and puts PBR materials to sleep. "
                        "Remove it or drop intensity below 0.15 in favor of directional key + GI/IBL."
                    ),
                })

        for m in hemi_re.finditer(code):
            args = [a.strip() for a in m.group(1).split(",") if a.strip()]
            intensity = 1.0
            if len(args) >= 3:
                try:
                    intensity = float(args[2])
                except ValueError:
                    intensity = 1.0
            if intensity >= 0.5:
                signals["flat_fill_lights"] += 1
                findings.append({
                    "stage": "Stage 2 (Lighting)",
                    "severity": "FAIL",
                    "code": "HIGH_HEMISPHERE_WASHOUT",
                    "file": rel,
                    "line": line_number_at(code, m.start()),
                    "detail": (
                        f"HemisphereLight intensity={intensity} flattens room contrast. "
                        "Remove or cut below 0.25 and replace with directional light + real bounce/IBL."
                    ),
                })

        # Project-wide capability signals
        if re.search(r"shadowMap\.enabled\s*=\s*true", code):
            signals["has_shadow_map"] = True
        if re.search(r"PCFSoftShadowMap|VSMShadowMap|PCSS", code):
            signals["has_soft_shadows"] = True
        if re.search(r"PMREMGenerator|scene\.environment\s*=|RGBELoader|EXRLoader|RoomEnvironment|giScale|lightMap", code):
            signals["has_gi_or_ibl"] = True
        if re.search(r"GTAOPass|SSAOPass|N8AOPass|SAOPass|aoMap", code):
            signals["has_ao"] = True
        if re.search(r"Reflector|SSRPass|uReflK|planarReflection|MeshReflectorMaterial|envMapIntensity", code):
            signals["has_reflection"] = True
        if re.search(r"ACESFilmicToneMapping|AgXToneMapping|acesFilm|agxTone", code, re.IGNORECASE):
            signals["has_filmic_tonemap"] = True
        if re.search(r"FilmPass|createCinematicFilmPass|vignette|filmGrain|uGrain|addPass\s*\(\s*film", code, re.IGNORECASE):
            signals["has_film_post"] = True

    # Project-level missing capabilities
    if not signals["has_shadow_map"] or not signals["has_soft_shadows"]:
        findings.append({
            "stage": "Stage 2 (Lighting)",
            "severity": "WARN",
            "code": "MISSING_SOFT_SHADOWS",
            "file": str(target),
            "line": 0,
            "detail": "Enable renderer.shadowMap.enabled = true with PCFSoftShadowMap or VSMShadowMap.",
        })
    if not signals["has_gi_or_ibl"]:
        findings.append({
            "stage": "Stage 2 (Lighting)",
            "severity": "WARN",
            "code": "MISSING_GI_OR_IBL",
            "file": str(target),
            "line": 0,
            "detail": "No PMREM/HDRI environment reflection or custom GI bounce detected. Materials look lifeless without environmental illumination.",
        })
    if not signals["has_ao"]:
        findings.append({
            "stage": "Stage 3 (AO & Reflection)",
            "severity": "WARN",
            "code": "MISSING_CONTACT_AO",
            "file": str(target),
            "line": 0,
            "detail": "No GTAOPass / SSAOPass / aoMap detected. Add GTAO to ground objects and anchor contact shadows.",
        })
    if not signals["has_reflection"]:
        findings.append({
            "stage": "Stage 3 (AO & Reflection)",
            "severity": "WARN",
            "code": "MISSING_SURFACE_REFLECTION",
            "file": str(target),
            "line": 0,
            "detail": "No real-time reflection (Planar/SSR/Reflector) or explicit envMapIntensity tuning detected for wet/glossy surfaces.",
        })
    if not signals["has_filmic_tonemap"]:
        findings.append({
            "stage": "Stage 4 (Camera & Film)",
            "severity": "FAIL",
            "code": "MISSING_FILMIC_TONEMAPPING",
            "file": str(target),
            "line": 0,
            "detail": "Set renderer.toneMapping = THREE.ACESFilmicToneMapping (or THREE.AgXToneMapping) for natural highlight roll-off.",
        })
    if not signals["has_film_post"]:
        findings.append({
            "stage": "Stage 4 (Camera & Film)",
            "severity": "WARN",
            "code": "MISSING_FILM_OPTICS_PASS",
            "file": str(target),
            "line": 0,
            "detail": "No subtle vignette + film grain post pass detected. Add a light film pass to break digital banding and anchor framing.",
        })

    fail_count = sum(1 for f in findings if f["severity"] == "FAIL")
    warn_count = sum(1 for f in findings if f["severity"] == "WARN")
    overall = "FAIL" if fail_count > 0 else ("WARN" if warn_count > 0 else "PASS")

    return {
        "target": str(target),
        "files_scanned": len(files),
        "overall": overall,
        "fail_count": fail_count,
        "warn_count": warn_count,
        "signals": signals,
        "findings": findings,
    }


def format_markdown(report: dict) -> str:
    if "error" in report:
        return f"Error: {report['error']}"
    s = report["signals"]
    lines = [
        f"## Three.js Cinematic Pipeline Audit — **{report['overall']}**",
        f"Scanned `{report['files_scanned']}` file(s) under `{report['target']}` | FAIL: {report['fail_count']} | WARN: {report['warn_count']}",
        "",
        "### Pipeline Signals",
        f"- Stage 1 PBR Materials: {s['pbr_materials_total']} total, {s['pbr_materials_flat']} flat/unmapped, {s['non_pbr_lit_materials']} non-PBR",
        f"- Stage 2 Lighting: {s['flat_fill_lights']} washout fill light(s) | Soft shadows: {s['has_shadow_map'] and s['has_soft_shadows']} | GI/IBL: {s['has_gi_or_ibl']}",
        f"- Stage 3 Space: Contact AO (GTAO/SSAO): {s['has_ao']} | Surface Reflection: {s['has_reflection']}",
        f"- Stage 4 Camera: Filmic Tone Mapping: {s['has_filmic_tonemap']} | Film Optics Pass: {s['has_film_post']}",
        "",
        "### Findings",
    ]
    if not report["findings"]:
        lines.append("- All static checks passed. Proceed to visual + Luma Histogram verification.")
    else:
        for f in report["findings"]:
            loc = f"`{Path(f['file']).name}:{f['line']}`" if f["line"] else f"`{Path(f['file']).name}`"
            lines.append(f"- **[{f['severity']}]** `{f['stage']}` `{f['code']}` ({loc}): {f['detail']}")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description="Audit Three.js source files for plastic/flat-lighting anti-patterns.")
    parser.add_argument("target", help="File or directory containing Three.js source code.")
    parser.add_argument("--json", action="store_true", help="Output structured JSON.")
    args = parser.parse_args()

    report = audit_target(Path(args.target))
    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        print(format_markdown(report))
    sys.exit(0 if report.get("overall") != "FAIL" else 1)


if __name__ == "__main__":
    main()
