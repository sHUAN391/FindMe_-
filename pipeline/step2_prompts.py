#!/usr/bin/env python3
"""
Step 2 — T2V Prompt Generation (via Doubao)
读取 output/gaps.json，为每个 Gap 调用 Doubao API 生成 WAN T2V 的专业 prompt
Output: output/prompts.json
"""

import json
import os
import time
import urllib.request
import urllib.error
from pathlib import Path

ROOT = Path(__file__).parent


def load_config():
    with open(ROOT / "config.json") as f:
        raw = f.read()
    # resolve ${ENV_VAR} placeholders from environment
    import re
    def _sub(m):
        return os.environ.get(m.group(1), m.group(0))
    raw = re.sub(r'\$\{(\w+)\}', _sub, raw)
    return json.loads(raw)


def load_gaps():
    p = ROOT / "output" / "gaps.json"
    if not p.exists():
        raise FileNotFoundError("gaps.json not found — run step1_gap.py first")
    with open(p) as f:
        return json.load(f)


def call_doubao(cfg, user_prompt: str) -> str:
    """调用火山方舟 Doubao API，返回模型输出文本"""
    db = cfg["doubao"]
    payload = json.dumps({
        "model": db["model_ep"],
        "messages": [
            {
                "role": "system",
                "content": (
                    "你是专业的文生视频(T2V) prompt 工程师，擅长为 WAN 2.7 模型生成"
                    "英文 prompt。你的 prompt 要求：\n"
                    "1. 纯英文，描述具体画面，不超过 80 词\n"
                    "2. 包含镜头运动（slow pan / static / gentle zoom）\n"
                    "3. 包含灯光色调（warm golden light / cool cinematic / etc.）\n"
                    "4. 符合 9:16 竖版构图\n"
                    "5. 直接输出 JSON：{\"prompt\": \"...\", \"negative_prompt\": \"...\"}"
                )
            },
            {"role": "user", "content": user_prompt}
        ],
        "max_tokens": db["max_tokens"],
        "temperature": db["temperature"],
    }).encode("utf-8")

    req = urllib.request.Request(
        db["api_url"],
        data=payload,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {db['api_key']}",
        },
        method="POST"
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = json.load(resp)
        raw = data["choices"][0]["message"]["content"]
        # 尝试解析 JSON
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            # 尝试提取 JSON 块
            import re
            m = re.search(r'\{.*\}', raw, re.DOTALL)
            if m:
                return json.loads(m.group())
            return {"prompt": raw.strip(), "negative_prompt": "blurry, text, watermark"}
    except urllib.error.HTTPError as e:
        body = e.read().decode()
        print(f"  ⚠ Doubao API error {e.code}: {body[:200]}")
        return None


# ─── 备用 prompt 模板（API 失败时使用）────────────────────────────
FALLBACK_PROMPTS = {
    "countdown_background": {
        "cnt_bg_5": {
            "prompt": "New Year countdown party, colorful confetti falling, excited crowd raising hands, warm golden bokeh lights, vertical 9:16 shot, slow upward tilt, cinematic",
            "negative_prompt": "blurry, watermark, text overlay, dark, horror"
        },
        "cnt_bg_4": {
            "prompt": "fireworks bursting close-up over city skyline at midnight, vibrant colors red gold blue, slow motion, vertical 9:16 composition, dramatic cinematic",
            "negative_prompt": "blurry, watermark, daylight, indoors"
        },
        "cnt_bg_3": {
            "prompt": "outdoor New Year celebration, crowd cheering arms up, city lights bokeh background, warm amber tones, vertical shot slow pan, cinematic 2027",
            "negative_prompt": "blurry, watermark, text, empty scene"
        },
        "cnt_bg_2": {
            "prompt": "dramatic movie-style explosion of sparks and light, particle effects, dark background, high contrast, vertical 9:16 cinematic, slow motion impact",
            "negative_prompt": "blurry, watermark, realistic fire injury, daylight"
        },
        "cnt_bg_1": {
            "prompt": "epic cinematic spotlight on lone figure, bright backlit halo, dramatic reveal moment, dark background, vertical composition, slow zoom in, 2027 celebration",
            "negative_prompt": "blurry, watermark, crowded, daytime"
        },
    },
    "visual_style_mismatch": {
        "default": {
            "prompt": "golden hour New Year celebration, warm bokeh lights, joyful faces raising glasses, Gatsby-era glamour, vertical 9:16 composition, gentle pan, cinematic warmth",
            "negative_prompt": "blurry, watermark, modern phone, dark scene"
        }
    },
    "emotional_tone_mismatch": {
        "default": {
            "prompt": "nostalgic warm golden candlelight, two people sharing a quiet New Year moment, soft bokeh, emotional close-up, vertical 9:16, static hold, cinematic",
            "negative_prompt": "blurry, watermark, cold blue tone, crowded, action"
        }
    }
}


def get_fallback(gap: dict) -> dict:
    gap_type = gap["type"]
    gap_id   = gap["gap_id"]
    fb = FALLBACK_PROMPTS.get(gap_type, {})
    if gap_id in fb:
        return fb[gap_id]
    if "default" in fb:
        return fb["default"]
    return {
        "prompt": f"cinematic 2027 New Year {gap_type} scene, vertical 9:16, warm golden tones",
        "negative_prompt": "blurry, watermark, text"
    }


def build_user_prompt(gap: dict, theme: str) -> str:
    return f"""为以下画面缺口生成 WAN 2.7 T2V 的专业英文 prompt：

迁移主题: "{theme}"
段落位置: {gap['segment_id']} — {gap['type']}
镜头时长: {gap['timeline_s']['duration']:.2f}s（将生成 {gap['gen_duration_s']:.1f}s 以便 FTC 裁切）
Case 原版画面描述: {gap['case_description'][:200]}
目标风格: {gap['target_style']}
构图要求: 9:16 竖版（1080x1920），适合抖音

请生成能还原或迁移这个情绪/视觉风格的 T2V prompt。
"""


def generate_prompts(cfg, gaps_data: dict, use_api: bool = True) -> list:
    theme  = gaps_data.get("theme", "准备好迎接你的2027了吗？")
    gaps   = gaps_data["gaps"]
    results = []

    for i, gap in enumerate(gaps):
        print(f"\n  [{i+1}/{len(gaps)}] {gap['gap_id']} ({gap['type']})")

        prompt_obj = None
        if use_api:
            user_prompt = build_user_prompt(gap, theme)
            print(f"    → 调用 Doubao API...", end="", flush=True)
            prompt_obj = call_doubao(cfg, user_prompt)
            if prompt_obj:
                print(f" ✅")
            else:
                print(f" ❌ fallback")

        if not prompt_obj:
            prompt_obj = get_fallback(gap)
            print(f"    → 使用 fallback prompt")

        result = {
            "gap_id":         gap["gap_id"],
            "segment_id":     gap["segment_id"],
            "shot_idx":       gap["shot_idx"],
            "type":           gap["type"],
            "severity":       gap["severity"],
            "timeline_s":     gap["timeline_s"],
            "gen_duration_s": gap["gen_duration_s"],
            "prompt":         prompt_obj.get("prompt", ""),
            "negative_prompt": prompt_obj.get("negative_prompt", "blurry, watermark, text"),
            "resolution":     cfg["wan_t2v"]["resolution"],
            "source":         "doubao_api" if (use_api and prompt_obj != get_fallback(gap)) else "fallback",
        }
        print(f"    prompt: {result['prompt'][:80]}...")
        results.append(result)

        if use_api:
            time.sleep(0.3)  # rate limit

    return results


def main(use_api: bool = True):
    cfg       = load_config()
    gaps_data = load_gaps()

    print(f"\n📝  Generating T2V prompts for {gaps_data['total_gaps']} gaps...")
    print(f"    API mode: {'Doubao' if use_api else 'Fallback only'}")

    prompts = generate_prompts(cfg, gaps_data, use_api=use_api)

    out_path = ROOT / "output" / "prompts.json"
    output = {
        "theme":       gaps_data.get("theme"),
        "total":       len(prompts),
        "wan_model":   cfg["wan_t2v"]["model"],
        "resolution":  cfg["wan_t2v"]["resolution"],
        "prompts":     prompts
    }
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, indent=2)

    print(f"\n✅  Prompts saved → {out_path.relative_to(ROOT.parent)}")
    return output


if __name__ == "__main__":
    import sys
    no_api = "--no-api" in sys.argv
    main(use_api=not no_api)
