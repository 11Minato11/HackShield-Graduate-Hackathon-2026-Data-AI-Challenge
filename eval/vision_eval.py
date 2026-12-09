"""Vision evaluation (CLIP zero-shot) -> results/metrics_vision.json.

    python eval/vision_eval.py

No labelled photo exists for the claims, so the sets are drawn from the 3
official illustrations (data/sample-claim) with labels known by construction:

  dev   12 drawings: the 3 originals, the side view mirrored (left -> right),
        the red damage patch removed or added elsewhere. Used to choose the
        prompts, the tiling and the thresholds (vericlaim/vision_models.py).
  test  36 drawings never seen while tuning: other body colours, other
        backgrounds, other damage styles (orange patch, scratch lines, crumpled
        shape without the dashed frame), other positions and sizes.
  official  the 3 official illustrations, labelled by looking at the drawing.

Every <text>, <title> and <desc> element is removed before rendering (the
vision agent does the same), so the model never reads the answer.

Reported: view accuracy (front / rear / side, abstentions counted as errors and
also reported), damaged / intact accuracy, precision and recall of "damaged",
and the accuracy of the confident answers (confidence >= 0.6, the threshold
used by the consistency auditor).
"""

from __future__ import annotations

import json
import random
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from vericlaim import config  # noqa: E402
from vericlaim.nodes.vision_agent import clean_svg, render_svg  # noqa: E402
from vericlaim.vision_models import load_zone_model  # noqa: E402

OUT_DIR = config.DATA_DIR / "generated" / "vision"
METRICS = config.RESULTS_DIR / "metrics_vision.json"
HEAD = '<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="700" viewBox="0 0 1200 700">'


def _src(name: str) -> str:
    return clean_svg((config.SAMPLE_DIR / name).read_text(encoding="utf-8"))


def _inner(svg: str) -> str:
    return re.search(r"<svg[^>]*>(.*)</svg>", svg, re.S).group(1)


def _mirror(svg: str) -> str:
    return HEAD + f'<g transform="translate(1200,0) scale(-1,1)">{_inner(svg)}</g></svg>'


def _add(svg: str, extra: str) -> str:
    return svg.replace("</svg>", extra + "</svg>")


def red_patch(x, y, w=150, h=90):
    """Damage as drawn in the official illustration (dev style)."""
    return (f'<path d="M{x} {y} l{w} 0 l0 {h} l-{w} 0 Z" fill="#dc4b4b" fill-opacity=".72" stroke="#a82222" '
            f'stroke-width="10" stroke-dasharray="18 12"/>'
            f'<path d="M{x + 30} {y + 35} l25 30 30 -45 25 35" fill="none" stroke="#fff" stroke-width="12"/>')


def orange_patch(x, y, w, h):
    return (f'<ellipse cx="{x + w / 2}" cy="{y + h / 2}" rx="{w / 2}" ry="{h / 2}" fill="#e8833a" fill-opacity=".8" '
            f'stroke="#b4561a" stroke-width="8"/>')


def scratches(x, y, w, h):
    lines = "".join(f'<path d="M{x + i * w / 5} {y + h} L{x + i * w / 5 + w / 3} {y}" stroke="#7a1d1d" '
                    f'stroke-width="7" stroke-linecap="round"/>' for i in range(4))
    return f'<g>{lines}</g>'


def crumple(x, y, w, h):
    pts = [(0, .3), (.2, 0), (.45, .25), (.7, 0), (1, .35), (.8, .6), (1, 1), (.55, .75), (.3, 1), (0, .7), (.2, .5)]
    d = " ".join(f"{'M' if i == 0 else 'L'}{x + px * w:.0f} {y + py * h:.0f}" for i, (px, py) in enumerate(pts))
    return f'<path d="{d} Z" fill="#c0392b" fill-opacity=".85" stroke="#5c1010" stroke-width="6"/>'


def recolor(svg: str, body: str, bg: str) -> str:
    """Change the body fill (the light car colour) and the background rectangle."""
    for original in ("#f7f8f9", "#f9fbfa", "#fbfaf7"):          # body colour of the 3 official drawings
        svg = svg.replace(f'fill="{original}"', f'fill="{body}"')
    return re.sub(r'<rect width="1200" height="700" fill="[^"]+"', f'<rect width="1200" height="700" fill="{bg}"',
                  svg)


def base_views() -> dict[str, tuple[str, str]]:
    left = _src("damage-left-side.svg")
    left_intact = re.sub(r'<path d="M465 280[^>]*/>\s*<path d="M500 320[^>]*/>', "", left)
    assert left_intact != left
    return {"side": (left_intact, "left"), "front": (_src("damage-front-bumper.svg"), "front"),
            "rear": (_src("damage-rear-view.svg"), "rear")}


# damage regions (x, y, w, h) on the car body, per view
REGIONS = {"side": [(470, 285, 140, 100), (650, 290, 140, 90), (220, 400, 150, 60), (900, 380, 110, 70)],
           "front": [(320, 440, 200, 70), (520, 250, 160, 80), (700, 430, 180, 70), (300, 360, 120, 60)],
           "rear": [(600, 370, 200, 70), (420, 230, 160, 90), (380, 370, 180, 70), (860, 300, 70, 120)]}


def dev_set() -> list[dict]:
    v = base_views()
    left = _src("damage-left-side.svg")
    side_intact = v["side"][0]
    items = [
        ("left_damaged", left, "side", True), ("left_intact", side_intact, "side", False),
        ("right_damaged", _mirror(left), "side", True), ("right_intact", _mirror(side_intact), "side", False),
        ("left_damaged_rear_door", _add(side_intact, red_patch(650, 290, 140, 90)), "side", True),
        ("right_damaged_rear_door", _mirror(_add(side_intact, red_patch(650, 290, 140, 90))), "side", True),
        ("front_intact", v["front"][0], "front", False),
        ("front_damaged_bumper", _add(v["front"][0], red_patch(320, 440, 200, 80)), "front", True),
        ("front_damaged_hood", _add(v["front"][0], red_patch(520, 260, 160, 80)), "front", True),
        ("rear_intact", v["rear"][0], "rear", False),
        ("rear_damaged_bumper", _add(v["rear"][0], red_patch(600, 370, 200, 80)), "rear", True),
        ("rear_damaged_window", _add(v["rear"][0], red_patch(420, 230, 160, 90)), "rear", True),
    ]
    return [{"name": n, "svg": s, "view": vw, "damaged": d} for n, s, vw, d in items]


def test_set(seed: int = 7) -> list[dict]:
    rng = random.Random(seed)
    colours = [("#dfe9f5", "#f6f1e7"), ("#e9e2d0", "#e8eef3"), ("#d9dde2", "#f4f8f2")]
    styles = {"orange": orange_patch, "scratches": scratches, "crumple": crumple}
    items = []
    for view, (svg, _) in base_views().items():
        for ci, (body, bg) in enumerate(colours):
            base = recolor(svg, body, bg)
            for mirror in (False, True) if view == "side" else (False,):
                b = _mirror(base) if mirror else base
                tag = f"{view}{'_mirror' if mirror else ''}_c{ci}"
                items.append({"name": f"{tag}_intact", "svg": b, "view": view, "damaged": False})
                for style, fn in styles.items():
                    x, y, w, h = rng.choice(REGIONS[view])
                    s = _add(base, fn(x, y, w, h))
                    items.append({"name": f"{tag}_{style}", "svg": _mirror(s) if mirror else s, "view": view,
                                  "damaged": True})
    # keep the set balanced enough to read: 36 drawings
    rng.shuffle(items)
    return sorted(items[:36], key=lambda i: i["name"])


def official_set() -> list[dict]:
    return [{"name": "damage-left-side", "svg": _src("damage-left-side.svg"), "view": "side", "damaged": True},
            {"name": "damage-front-bumper", "svg": _src("damage-front-bumper.svg"), "view": "front",
             "damaged": False},
            {"name": "damage-rear-view", "svg": _src("damage-rear-view.svg"), "view": "rear", "damaged": False}]


def evaluate(items: list[dict], model, folder: Path) -> dict:
    import cv2
    import numpy as np

    folder.mkdir(parents=True, exist_ok=True)
    rows, times = [], []
    for it in items:
        (folder / f"{it['name']}.svg").write_text(it["svg"], encoding="utf-8")
        png = render_svg(it["svg"])
        rgb = cv2.cvtColor(cv2.imdecode(np.frombuffer(png, np.uint8), cv2.IMREAD_COLOR), cv2.COLOR_BGR2RGB)
        t = time.perf_counter()
        p = model.predict(rgb)
        times.append(time.perf_counter() - t)
        rows.append({"name": it["name"], "view": it["view"], "damaged": it["damaged"], "pred_view": p.zone,
                     "view_conf": p.zone_confidence, "pred_damaged": p.damaged, "conf": p.confidence,
                     "p_damaged": p.probs.get("damaged")})
    n = len(rows)
    tp = sum(r["damaged"] and r["pred_damaged"] for r in rows)
    fp = sum(not r["damaged"] and r["pred_damaged"] for r in rows)
    fn = sum(r["damaged"] and not r["pred_damaged"] for r in rows)
    confident = [r for r in rows if r["conf"] >= 0.6]
    return {
        "n": n,
        "view_accuracy": round(sum(r["pred_view"] == r["view"] for r in rows) / n, 3),
        "view_abstentions": sum(r["pred_view"] == "unknown" for r in rows),
        "damage_accuracy": round(sum(r["pred_damaged"] == r["damaged"] for r in rows) / n, 3),
        "damage_precision": round(tp / (tp + fp), 3) if tp + fp else None,
        "damage_recall": round(tp / (tp + fn), 3) if tp + fn else None,
        "damage_confusion": {"tp": tp, "fp": fp, "fn": fn, "tn": n - tp - fp - fn},
        "confident_share": round(len(confident) / n, 3),
        "confident_damage_accuracy": round(sum(r["pred_damaged"] == r["damaged"] for r in confident)
                                           / len(confident), 3) if confident else None,
        "latency_ms_mean": round(1000 * sum(times) / n, 1),
        "rows": rows,
    }


def main() -> None:
    model = load_zone_model()
    if model is None:
        sys.exit("CLIP is not available (python scripts/download_models.py, or VERICLAIM_VISION=0 is set)")
    out = {"model": model.name, "note": "labels known by construction; synthetic illustrations, not real photos"}
    for name, items in (("dev", dev_set()), ("test", test_set()), ("official", official_set())):
        out[name] = evaluate(items, model, OUT_DIR / name)
        m = out[name]
        print(f"{name:8s} n={m['n']:2d}  view={m['view_accuracy']:.2f} (abstain {m['view_abstentions']})  "
              f"damage acc={m['damage_accuracy']:.2f} P={m['damage_precision']} R={m['damage_recall']}  "
              f"confident={m['confident_share']:.2f} acc={m['confident_damage_accuracy']}  "
              f"{m['latency_ms_mean']} ms/img")
    METRICS.write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"-> {METRICS.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
