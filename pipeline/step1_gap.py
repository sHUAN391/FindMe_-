#!/usr/bin/env python3
"""
Step 1 — Gap Analysis
读取 Case_analysis_full.json，对照 sample 库，输出每个缺失画面的 Gap 清单
Output: output/gaps.json
"""

import json
import os
from pathlib import Path

ROOT = Path(__file__).parent

def load_config():
    with open(ROOT / "config.json") as f:
        return json.load(f)

def load_case(cfg):
    p = (ROOT / cfg["paths"]["case_json"]).resolve()
    with open(p) as f:
        return json.load(f)

# ─── 人工维护的 sample 覆盖映射 ──────────────────────────────────────
# key = segment_id  |  value = list of sample aliases that cover it
SAMPLE_COVERAGE = {
    "intro":     [],                             # 纯动效，无须素材
    "countdown": ["clip_cinematic"],             # 暗烛光走廊作背景 — 部分覆盖
    "verse1":    ["clip_wishes"],                # 电影对白 — 视觉风格有偏差
    "chorus":    ["clip_wish1","clip_wish2","clip_wish3"],   # 三个专属 wish 片段 ✅
    "bridge":    ["clip_cinematic"],             # 暗调素材 — 情绪偏差大
    "outro":     [],                             # 纯动效，无须素材
}

# 每个 segment 的"理想画面类型"来自 Case JSON visual_description
# Gap = 现有 sample 与理想类型之间的偏差
GAP_SEVERITY = {
    "intro":     "low",       # 纯动效，不需要素材
    "countdown": "moderate",  # 有暗调素材但缺少"爆炸粒子/派对狂欢"画面
    "verse1":    "moderate",  # clip_wishes 覆盖但风格不是"动漫/盖茨比"
    "chorus":    "none",      # wish1/2/3 完美匹配
    "bridge":    "critical",  # clip_cinematic 与"金色许愿/摇滚现场"风格相差最大
    "outro":     "low",       # 纯动效
}

def analyze_gaps(case_data, cfg):
    """
    对比 Case JSON 的每个 segment + shot，判断 gap 类型，
    并为每个需要 AIGC 补全的镜头生成一条 gap 记录。
    """
    segments = {s["id"]: s for s in case_data["structure_segments"]}
    inventory = {item["alias"]: item for item in cfg["sample_inventory"]}
    gaps = []

    for seg_id, coverage in SAMPLE_COVERAGE.items():
        if seg_id not in segments:
            continue
        seg = segments[seg_id]
        severity = GAP_SEVERITY.get(seg_id, "low")

        if severity in ("none", "low"):
            continue  # 跳过已完全覆盖或不需要素材的段落

        # 找出此段需要 T2V 生成的镜头
        shots_in_seg = [s for s in case_data["shots"] if s["segment_id"] == seg_id]

        if seg_id == "countdown":
            # 倒数：为 5 个数字分别生成背景视频
            cnt_shots = [s for s in shots_in_seg if s["shot_idx"] <= 6]  # idx 2-6 = numbers 5→1
            for shot in cnt_shots:
                number = 6 - shot["shot_idx"] + 1  # idx2→5, idx3→4, ...
                gap = {
                    "gap_id":      f"cnt_bg_{number}",
                    "segment_id":  seg_id,
                    "shot_idx":    shot["shot_idx"],
                    "number":      number,
                    "type":        "countdown_background",
                    "severity":    severity,
                    "timeline_s":  {"start": shot["start_time"], "end": shot["end_time"],
                                    "duration": shot["duration"]},
                    "case_description": shot.get("visual_description", seg["visual_description"]),
                    "target_style":  "2027 New Year countdown party, cinematic",
                    "current_asset": "clip_cinematic (暗调走廊，风格不匹配)",
                    "aigc_needed":   True,
                    "gen_duration_s": max(3.0, shot["duration"] + 0.5),
                }
                gaps.append(gap)

        elif seg_id == "verse1":
            # verse1: clip_wishes 覆盖了时长，但视觉风格偏差
            # 只针对有字幕的长镜头生成补充素材
            key_shots = [s for s in shots_in_seg
                         if s["duration"] >= 1.5 and s.get("visual_description")]
            for shot in key_shots[:3]:  # 最多取3个关键镜头
                gap = {
                    "gap_id":      f"v1_style_{shot['shot_idx']}",
                    "segment_id":  seg_id,
                    "shot_idx":    shot["shot_idx"],
                    "type":        "visual_style_mismatch",
                    "severity":    "moderate",
                    "timeline_s":  {"start": shot["start_time"], "end": shot["end_time"],
                                    "duration": shot["duration"]},
                    "case_description": shot.get("visual_description", ""),
                    "target_style":  "2027 New Year warmth, golden bokeh, celebration",
                    "current_asset": "clip_wishes (电影对话，风格偏差)",
                    "aigc_needed":   True,
                    "gen_duration_s": max(4.0, shot["duration"] + 1.0),
                }
                gaps.append(gap)

        elif seg_id == "bridge":
            # bridge: 情感叙事段 — 现有 clip_cinematic 太暗太冷
            # 针对有字幕的情感镜头生成暖调素材
            emotion_shots = [s for s in shots_in_seg if s["duration"] >= 0.8]
            for shot in emotion_shots[:5]:  # 取前5个
                gap = {
                    "gap_id":      f"br_warm_{shot['shot_idx']}",
                    "segment_id":  seg_id,
                    "shot_idx":    shot["shot_idx"],
                    "type":        "emotional_tone_mismatch",
                    "severity":    "critical",
                    "timeline_s":  {"start": shot["start_time"], "end": shot["end_time"],
                                    "duration": shot["duration"]},
                    "case_description": shot.get("visual_description", seg["visual_description"]),
                    "target_style":  "nostalgic warm golden light, 2027 New Year emotional",
                    "current_asset": "clip_cinematic (暗调，情绪偏差大)",
                    "aigc_needed":   True,
                    "gen_duration_s": max(4.0, shot["duration"] + 1.0),
                }
                gaps.append(gap)

    return gaps


def print_gap_report(gaps):
    critical = [g for g in gaps if g["severity"] == "critical"]
    moderate = [g for g in gaps if g["severity"] == "moderate"]
    print(f"\n{'='*60}")
    print(f"  Gap Analysis Report — 共 {len(gaps)} 个 Gap")
    print(f"  🔴 Critical: {len(critical)}  🟡 Moderate: {len(moderate)}")
    print(f"{'='*60}")
    for g in gaps:
        emoji = "🔴" if g["severity"] == "critical" else "🟡"
        dur = g["timeline_s"]["duration"]
        gen = g["gen_duration_s"]
        print(f"\n{emoji} [{g['gap_id']}]  type={g['type']}")
        print(f"   timeline: {g['timeline_s']['start']:.3f}→{g['timeline_s']['end']:.3f}s  (原镜{dur:.2f}s → 生成{gen:.1f}s)")
        print(f"   case: {g['case_description'][:80]}...")
        print(f"   style: {g['target_style']}")
        print(f"   current: {g['current_asset']}")


def main():
    cfg      = load_config()
    case     = load_case(cfg)
    gaps     = analyze_gaps(case, cfg)

    out_path = ROOT / "output" / "gaps.json"
    out_path.parent.mkdir(exist_ok=True)

    output = {
        "source":   "Case_analysis_full.json",
        "theme":    "准备好迎接你的2027了吗？",
        "total_gaps": len(gaps),
        "summary": {
            "critical": len([g for g in gaps if g["severity"] == "critical"]),
            "moderate": len([g for g in gaps if g["severity"] == "moderate"]),
            "aigc_needed": len([g for g in gaps if g["aigc_needed"]]),
        },
        "gaps": gaps
    }

    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, indent=2)

    print_gap_report(gaps)
    print(f"\n✅  Gap list saved → {out_path.relative_to(ROOT.parent)}")
    return output


if __name__ == "__main__":
    main()
