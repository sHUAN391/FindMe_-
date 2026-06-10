#!/usr/bin/env python3
"""
Step 4 — Update HyperFrames index.html
读取 output/manifest.json，将已生成的 clips 更新进 video/index.html 对应的 <video> src

规则:
  - gap_id = cnt_bg_X  → 替换 id="cnt-video-bg" 的 src（倒数背景）
  - gap_id = v1_style_X → 替换 id="v1-sX" 的 src
  - gap_id = br_warm_X  → 替换 id="br-sX" 的 src
  - 同时将生成的 .mp4 复制到 video/ 目录

Output: video/index.html (in-place update), output/hf_update_log.json
"""

import json
import re
import shutil
from pathlib import Path

ROOT = Path(__file__).parent


def load_config():
    with open(ROOT / "config.json") as f:
        return json.load(f)


def load_manifest():
    p = ROOT / "output" / "manifest.json"
    if not p.exists():
        raise FileNotFoundError("manifest.json not found — run step3_generate.py first")
    with open(p) as f:
        return json.load(f)


# ─── gap_id → HTML element id 映射 ──────────────────────────────────
def gap_to_element_id(gap_id: str) -> str | None:
    """
    cnt_bg_5  → cnt-video-bg   (倒数背景只有一个视频元素，用统一背景)
    v1_style_9  → v1-s9
    v1_style_11 → v1-s11
    br_warm_21  → br-s21
    """
    if gap_id.startswith("cnt_bg_"):
        return "cnt-video-bg"
    m = re.match(r"v1_style_(\d+)", gap_id)
    if m:
        return f"v1-s{m.group(1)}"
    m = re.match(r"br_warm_(\d+)", gap_id)
    if m:
        return f"br-s{m.group(1)}"
    return None


def update_html(html: str, elem_id: str, new_src: str) -> tuple[str, bool]:
    """
    在 HTML 中找到 id="<elem_id>" 的 <video> 元素，替换其 src 属性。
    返回 (updated_html, changed)
    """
    # 匹配  id="elem_id"  之后最近的  src="..."
    pattern = rf'(id="{re.escape(elem_id)}"[^>]*?\n\s*src=")([^"]+)(")'
    replacement = rf'\g<1>{new_src}\g<3>'
    new_html, n = re.subn(pattern, replacement, html, count=1)
    if n == 0:
        # 尝试同一行的情况
        pattern2 = rf'(id="{re.escape(elem_id)}"[^>]*?src=")([^"]+)(")'
        new_html, n = re.subn(pattern2, replacement, html, count=1)
    return new_html, n > 0


def main():
    cfg      = load_config()
    manifest = load_manifest()
    entries  = manifest.get("entries", [])

    video_dir = (ROOT / cfg["paths"]["video_dir"]).resolve()
    html_path = video_dir / "index.html"

    if not html_path.exists():
        print(f"❌ index.html not found at {html_path}")
        return

    html = html_path.read_text(encoding="utf-8")
    log  = []

    for entry in entries:
        if entry["status"] != "downloaded":
            print(f"  ⏭  skip {entry['gap_id']} (status={entry['status']})")
            continue

        src_path = Path(entry["filepath"])
        if not src_path.exists():
            print(f"  ⚠  file missing: {src_path}")
            continue

        # 1) copy clip to video/ dir
        dest_clip = video_dir / entry["filename"]
        shutil.copy2(src_path, dest_clip)
        print(f"  📁  copied → video/{entry['filename']}")

        # 2) find HTML element
        elem_id = gap_to_element_id(entry["gap_id"])
        if not elem_id:
            print(f"  ⚠  no HTML element mapping for {entry['gap_id']}")
            continue

        # 3) update src
        new_html, changed = update_html(html, elem_id, entry["filename"])
        if changed:
            html = new_html
            print(f"  ✏  updated #{elem_id}  src → {entry['filename']}")
            log.append({"gap_id": entry["gap_id"], "elem_id": elem_id,
                        "new_src": entry["filename"], "status": "updated"})
        else:
            print(f"  ⚠  element #{elem_id} not found in HTML")
            log.append({"gap_id": entry["gap_id"], "elem_id": elem_id,
                        "status": "elem_not_found"})

    # 4) write back
    html_path.write_text(html, encoding="utf-8")
    print(f"\n✅  index.html updated — {len([l for l in log if l['status']=='updated'])} elements changed")

    # 5) save log
    log_path = ROOT / "output" / "hf_update_log.json"
    with open(log_path, "w", encoding="utf-8") as f:
        json.dump({"total_updated": len(log), "entries": log}, f, ensure_ascii=False, indent=2)
    print(f"✅  Update log → {log_path.relative_to(ROOT.parent)}")


if __name__ == "__main__":
    main()
