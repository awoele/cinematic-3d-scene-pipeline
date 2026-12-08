#!/usr/bin/env python3
"""
Quantitative Luma Histogram auditor for 3D scene renders and viewport captures.

Checks whether a 3D frame suffers from flat fill-light washout (engineering preview look)
or achieves balanced photographic contrast with committed shadows and controlled highlights.

Usage:
    python3 audit_luma_histogram.py render.png
    python3 audit_luma_histogram.py --before tier2.png --after tier3.png --chart compare.png
    python3 audit_luma_histogram.py render.png --crop 0,0,544,400 --json
"""

import argparse
import json
import math
import sys
from pathlib import Path

try:
    from PIL import Image, ImageDraw, ImageFont
except ImportError:
    print("Error: Pillow (PIL) is required. Install with: pip install Pillow", file=sys.stderr)
    sys.exit(2)


def compute_luma_stats(image_path: Path, crop_box=None):
    img = Image.open(image_path).convert("RGB")
    if crop_box:
        x, y, w, h = crop_box
        img = img.crop((x, y, x + w, y + h))

    # Downsample very large renders while preserving statistical distribution
    max_side = 1280
    if max(img.size) > max_side:
        scale = max_side / float(max(img.size))
        img = img.resize((int(img.width * scale), int(img.height * scale)), Image.Resampling.BILINEAR)

    # Compute Rec.709 luma histogram (0..255)
    # PIL convert('L') uses Rec.601; compute Rec.709 directly via point matrix for accuracy
    r, g, b = img.split()
    r_data = r.tobytes()
    g_data = g.tobytes()
    b_data = b.tobytes()
    n = len(r_data)
    hist = [0] * 256
    luma_sum = 0.0
    luma_sq_sum = 0.0

    for i in range(n):
        y = int(0.2126 * r_data[i] + 0.7152 * g_data[i] + 0.0722 * b_data[i] + 0.5)
        if y > 255:
            y = 255
        hist[y] += 1
        luma_sum += y
        luma_sq_sum += y * y

    mean = luma_sum / n
    variance = max(0.0, (luma_sq_sum / n) - mean * mean)
    std = math.sqrt(variance)

    def percentile(p: float) -> int:
        target = n * p
        acc = 0
        for idx, count in enumerate(hist):
            acc += count
            if acc >= target:
                return idx
        return 255

    dark_0_64 = sum(hist[0:65]) / n * 100.0
    mid_65_191 = sum(hist[65:192]) / n * 100.0
    bright_192_255 = sum(hist[192:256]) / n * 100.0
    crushed_0_5 = sum(hist[0:6]) / n * 100.0
    clipped_250_255 = sum(hist[250:256]) / n * 100.0

    p5 = percentile(0.05)
    p50 = percentile(0.50)
    p95 = percentile(0.95)
    dynamic_spread = p95 - p5

    flags = []
    if dark_0_64 < 8.0 and p5 > 40:
        flags.append({
            "code": "WASHED_OUT_FILL_LIGHT",
            "severity": "FAIL",
            "message": (
                f"Dark pixels (0-64) are only {dark_0_64:.2f}% (P5={p5}). "
                "Scene looks like a flat engineering preview. Disable or sharply cut "
                "AmbientLight/HemisphereLight fill and introduce directional key light + GTAO."
            ),
        })
    elif dark_0_64 < 15.0 and mean > 135:
        flags.append({
            "code": "SHALLOW_SHADOW_FLOOR",
            "severity": "WARN",
            "message": (
                f"Dark pixels (0-64) are {dark_0_64:.2f}% with bright mean ({mean:.1f}). "
                "Verify this is an intentionally high-key daylight shot; otherwise deepen shadows and AO."
            ),
        })

    if dynamic_spread < 85:
        flags.append({
            "code": "LOW_DYNAMIC_CONTRAST",
            "severity": "WARN",
            "message": (
                f"P5-P95 luminance spread is narrow ({p5}..{p95}, width={dynamic_spread}). "
                "Add stronger key-to-fill contrast and directional light falloff."
            ),
        })

    if clipped_250_255 > 8.0:
        flags.append({
            "code": "CLIPPED_HIGHLIGHTS",
            "severity": "WARN",
            "message": (
                f"{clipped_250_255:.2f}% of pixels are near-clipped (>=250). "
                "Apply ACES Filmic / AgX tone mapping and lower exposure or key intensity."
            ),
        })

    if crushed_0_5 > 45.0:
        flags.append({
            "code": "CRUSHED_SHADOWS",
            "severity": "WARN",
            "message": (
                f"{crushed_0_5:.2f}% of pixels are crushed black (<=5). "
                "Add subtle indirect bounce (GI / low-intensity IBL / rim fill) to preserve readable form."
            ),
        })

    if not flags:
        verdict = "PASS"
    elif any(f["severity"] == "FAIL" for f in flags):
        verdict = "FAIL"
    else:
        verdict = "WARN"

    return {
        "file": str(image_path),
        "width": img.width,
        "height": img.height,
        "verdict": verdict,
        "dark_0_64_pct": round(dark_0_64, 2),
        "mid_65_191_pct": round(mid_65_191, 2),
        "bright_192_255_pct": round(bright_192_255, 2),
        "crushed_0_5_pct": round(crushed_0_5, 2),
        "clipped_250_255_pct": round(clipped_250_255, 2),
        "mean": round(mean, 2),
        "std": round(std, 2),
        "p5": p5,
        "p50": p50,
        "p95": p95,
        "dynamic_spread_p95_p5": dynamic_spread,
        "flags": flags,
        "hist": hist,
    }


def _load_font(size: int):
    candidates = [
        "/System/Library/Fonts/Helvetica.ttc",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    ]
    for path in candidates:
        if Path(path).exists():
            try:
                return ImageFont.truetype(path, size)
            except Exception:
                pass
    return ImageFont.load_default()


def render_histogram_chart(out_path: Path, after_stats: dict, before_stats: dict = None):
    W, H = 960, 420
    pad_l, pad_r, pad_t, pad_b = 56, 32, 74, 58
    plot_w = W - pad_l - pad_r
    plot_h = H - pad_t - pad_b

    canvas = Image.new("RGB", (W, H), (16, 18, 22))
    draw = ImageDraw.Draw(canvas)
    font_title = _load_font(20)
    font_sub = _load_font(14)
    font_axis = _load_font(12)

    # Shaded 0-64 dark zone
    x64 = pad_l + int(64 / 255.0 * plot_w)
    draw.rectangle([pad_l, pad_t, x64, pad_t + plot_h], fill=(28, 34, 46))
    draw.rectangle([pad_l, pad_t, pad_l + plot_w, pad_t + plot_h], outline=(68, 74, 86), width=1)

    # Vertical reference guides at 64, 128, 192
    for val in (64, 128, 192):
        xv = pad_l + int(val / 255.0 * plot_w)
        draw.line([(xv, pad_t), (xv, pad_t + plot_h)], fill=(48, 52, 62), width=1)

    def normalize(hist):
        total = float(sum(hist)) or 1.0
        # Smooth slightly (3-bin moving average) for clean curve readability
        smoothed = []
        for i in range(256):
            lo = max(0, i - 1)
            hi = min(255, i + 1)
            smoothed.append(sum(hist[lo:hi + 1]) / (hi - lo + 1) / total)
        return smoothed

    after_norm = normalize(after_stats["hist"])
    before_norm = normalize(before_stats["hist"]) if before_stats else None

    def to_points(norm):
        # Normalize each curve independently (with gentle P99.5 cap) so narrow
        # flat-lit spikes never crush a wide cinematic distribution.
        sorted_vals = sorted(norm)
        cap = max(sorted_vals[int(len(sorted_vals) * 0.992)], max(norm) * 0.35, 1e-6)
        pts = []
        for i, val in enumerate(norm):
            ratio = min(1.0, val / cap)
            x = pad_l + int(i / 255.0 * plot_w)
            y = pad_t + plot_h - int(ratio * (plot_h - 14))
            pts.append((x, y))
        return pts

    # Fill after curve
    after_pts = to_points(after_norm)
    poly = [(pad_l, pad_t + plot_h)] + after_pts + [(pad_l + plot_w, pad_t + plot_h)]
    draw.polygon(poly, fill=(66, 128, 180))
    draw.line(after_pts, fill=(135, 206, 250), width=2)

    # Overlay before curve in dashed/amber style
    if before_norm:
        before_pts = to_points(before_norm)
        for i in range(0, len(before_pts) - 1, 2):
            draw.line([before_pts[i], before_pts[i + 1]], fill=(245, 176, 65), width=2)

    # Labels
    if before_stats:
        title = (
            f"Luma Histogram Compare | Dark (0-64): "
            f"{before_stats['dark_0_64_pct']:.2f}% -> {after_stats['dark_0_64_pct']:.2f}%"
        )
        sub = (
            f"Before [Amber Dashed]: Spread P5-P95={before_stats['p5']}..{before_stats['p95']} ({before_stats['verdict']})   |   "
            f"After [Blue Fill]: Spread P5-P95={after_stats['p5']}..{after_stats['p95']} ({after_stats['verdict']})"
        )
    else:
        title = (
            f"Luma Histogram Audit [{after_stats['verdict']}] | "
            f"Dark (0-64): {after_stats['dark_0_64_pct']:.2f}%"
        )
        sub = (
            f"Mean={after_stats['mean']:.1f}  P5={after_stats['p5']}  P50={after_stats['p50']}  "
            f"P95={after_stats['p95']}  Spread={after_stats['dynamic_spread_p95_p5']}  "
            f"Clipped(>=250)={after_stats['clipped_250_255_pct']:.2f}%"
        )

    draw.text((pad_l, 16), title, fill=(240, 244, 248), font=font_title)
    draw.text((pad_l, 44), sub, fill=(175, 184, 198), font=font_sub)

    for val, lbl in ((0, "0 (Black)"), (64, "64 (Shadow Gate)"), (128, "128 (Mid)"), (192, "192"), (255, "255 (White)")):
        xv = pad_l + int(val / 255.0 * plot_w)
        offset = -45 if val == 255 else (-24 if val > 0 else 0)
        draw.text((xv + offset, pad_t + plot_h + 12), lbl, fill=(160, 168, 180), font=font_axis)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out_path)


def parse_crop(text: str):
    if not text:
        return None
    parts = [int(p.strip()) for p in text.split(",")]
    if len(parts) != 4:
        raise argparse.ArgumentTypeError("Crop must be x,y,w,h")
    return tuple(parts)


def format_markdown(stats: dict, label: str = "Render") -> str:
    lines = [
        f"### {label}: `{Path(stats['file']).name}` — **{stats['verdict']}**",
        f"- Dark pixels (0–64): **{stats['dark_0_64_pct']:.2f}%** | Midtones (65–191): {stats['mid_65_191_pct']:.2f}% | Highlights (192–255): {stats['bright_192_255_pct']:.2f}%",
        f"- Dynamic range: P5={stats['p5']}, P50={stats['p50']}, P95={stats['p95']} (Spread={stats['dynamic_spread_p95_p5']}) | Mean={stats['mean']:.1f}, Std={stats['std']:.1f}",
        f"- Extremes: Crushed black (<=5)={stats['crushed_0_5_pct']:.2f}% | Clipped white (>=250)={stats['clipped_250_255_pct']:.2f}%",
    ]
    if stats["flags"]:
        for f in stats["flags"]:
            lines.append(f"- [{f['severity']}] `{f['code']}`: {f['message']}")
    else:
        lines.append("- [PASS] Shadow commitment, dynamic range, and highlight roll-off are within cinematic targets.")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description="Audit 3D render luma histogram for cinematic contrast.")
    parser.add_argument("image", nargs="?", help="Single image path to audit.")
    parser.add_argument("--before", help="Before image path (e.g., Tier 2 flat-lit render).")
    parser.add_argument("--after", help="After image path (e.g., Tier 3 cinematic render).")
    parser.add_argument("--crop", type=parse_crop, help="Optional crop box x,y,w,h (excludes UI overlays).")
    parser.add_argument("--chart", help="Optional output PNG path for histogram chart.")
    parser.add_argument("--json", action="store_true", help="Output structured JSON.")
    args = parser.parse_args()

    if args.before and args.after:
        before_stats = compute_luma_stats(Path(args.before), args.crop)
        after_stats = compute_luma_stats(Path(args.after), args.crop)
        if args.chart:
            render_histogram_chart(Path(args.chart), after_stats, before_stats)

        delta_dark = round(after_stats["dark_0_64_pct"] - before_stats["dark_0_64_pct"], 2)
        if args.json:
            payload = {
                "before": {k: v for k, v in before_stats.items() if k != "hist"},
                "after": {k: v for k, v in after_stats.items() if k != "hist"},
                "delta_dark_0_64_pct": delta_dark,
                "chart": args.chart,
            }
            print(json.dumps(payload, indent=2, ensure_ascii=False))
        else:
            print(format_markdown(before_stats, "Before (Tier 2 / Baseline)"))
            print()
            print(format_markdown(after_stats, "After (Tier 3 / Upgraded)"))
            print()
            print(f"**Shadow Shift (0–64):** `{before_stats['dark_0_64_pct']:.2f}% -> {after_stats['dark_0_64_pct']:.2f}%` (delta `{delta_dark:+.2f}%`)")
            if args.chart:
                print(f"**Chart saved:** `{args.chart}`")
        sys.exit(0 if after_stats["verdict"] != "FAIL" else 1)

    target = args.image or args.after or args.before
    if not target:
        parser.error("Provide an image path or --before/--after pair.")

    stats = compute_luma_stats(Path(target), args.crop)
    if args.chart:
        render_histogram_chart(Path(args.chart), stats)

    if args.json:
        payload = {k: v for k, v in stats.items() if k != "hist"}
        payload["chart"] = args.chart
        print(json.dumps(payload, indent=2, ensure_ascii=False))
    else:
        print(format_markdown(stats))
        if args.chart:
            print(f"**Chart saved:** `{args.chart}`")
    sys.exit(0 if stats["verdict"] != "FAIL" else 1)


if __name__ == "__main__":
    main()
