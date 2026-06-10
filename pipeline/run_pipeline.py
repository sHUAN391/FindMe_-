#!/usr/bin/env python3
"""
爆款结构迁移引擎 — 完整视频生成流水线
═══════════════════════════════════════════════════════════════
流程:
  STEP 1  Gap Analysis     Case JSON × sample库 → gaps.json
  STEP 2  Prompt Gen       Doubao API           → prompts.json
  STEP 3  T2V Generation   WAN 2.7 API          → draft/sample/generated/*.mp4
  STEP 4  HF Update        manifest → index.html src 替换

用法:
  python run_pipeline.py              # 全流程
  python run_pipeline.py --from 2     # 从 step 2 开始
  python run_pipeline.py --only 1     # 只跑 step 1
  python run_pipeline.py --no-api     # 不调用 API（使用 fallback）
  python run_pipeline.py --dry-run    # 只跑 step 1+2，不生成视频
═══════════════════════════════════════════════════════════════
"""

import sys
import json
import time
from pathlib import Path

ROOT = Path(__file__).parent
sys.path.insert(0, str(ROOT))


def banner(step: int, title: str):
    print(f"\n{'═'*60}")
    print(f"  STEP {step}  {title}")
    print(f"{'═'*60}")


def run_step1():
    banner(1, "Gap Analysis — Case JSON × sample库")
    import step1_gap
    return step1_gap.main()


def run_step2(use_api: bool = True):
    banner(2, f"Prompt Generation — Doubao API {'ON' if use_api else '(fallback)'}")
    import step2_prompts
    return step2_prompts.main(use_api=use_api)


def run_step3():
    banner(3, "T2V Generation — WAN 2.7 via SiliconFlow")
    import step3_generate
    return step3_generate.main()


def run_step4():
    banner(4, "HyperFrames Update — inject generated clips")
    import step4_update_hf
    return step4_update_hf.main()


def print_pipeline_summary():
    """读取 output/ 下的所有 JSON，打印整体摘要"""
    output_dir = ROOT / "output"
    print(f"\n{'═'*60}")
    print(f"  Pipeline Summary")
    print(f"{'═'*60}")

    # gaps
    gaps_p = output_dir / "gaps.json"
    if gaps_p.exists():
        with open(gaps_p) as f:
            g = json.load(f)
        print(f"\n  📊 Gaps:     {g['total_gaps']} total  "
              f"(🔴 critical={g['summary']['critical']}  "
              f"🟡 moderate={g['summary']['moderate']})")

    # prompts
    prompts_p = output_dir / "prompts.json"
    if prompts_p.exists():
        with open(prompts_p) as f:
            p = json.load(f)
        api_ct = len([x for x in p["prompts"] if x["source"] == "doubao_api"])
        fb_ct  = len([x for x in p["prompts"] if x["source"] == "fallback"])
        print(f"  📝 Prompts:  {p['total']} total  (API={api_ct}  fallback={fb_ct})")

    # manifest
    mani_p = output_dir / "manifest.json"
    if mani_p.exists():
        with open(mani_p) as f:
            m = json.load(f)
        print(f"  🎬 Generated: {m['downloaded']}/{m['total']} clips downloaded")
        for e in m.get("entries", []):
            icon = "✅" if e["status"] == "downloaded" else "❌"
            print(f"     {icon} {e['gap_id']:20s}  {e['status']}")

    # hf update log
    hf_p = output_dir / "hf_update_log.json"
    if hf_p.exists():
        with open(hf_p) as f:
            hf = json.load(f)
        print(f"  ✏  HF updates: {hf['total_updated']} elements patched in index.html")

    print(f"\n  Output dir: {output_dir.relative_to(ROOT.parent)}/")
    print(f"  Generated clips: draft/sample/generated/")


def main():
    args     = sys.argv[1:]
    use_api  = "--no-api"   not in args
    dry_run  = "--dry-run"  in args

    from_step = 1
    only_step = None
    for a in args:
        if a.startswith("--from="):
            from_step = int(a.split("=")[1])
        elif a.startswith("--from"):
            i = args.index(a)
            from_step = int(args[i+1]) if i+1 < len(args) else 1
        elif a.startswith("--only="):
            only_step = int(a.split("=")[1])
        elif a.startswith("--only"):
            i = args.index(a)
            only_step = int(args[i+1]) if i+1 < len(args) else None

    t0 = time.time()
    print(f"\n🚀  爆款结构迁移引擎 — Video Generation Pipeline")
    print(f"    from_step={from_step}  only={only_step}  use_api={use_api}  dry_run={dry_run}")

    steps = [1, 2, 3, 4] if not dry_run else [1, 2]
    if only_step:
        steps = [only_step]
    else:
        steps = [s for s in steps if s >= from_step]

    for step in steps:
        try:
            if step == 1:
                run_step1()
            elif step == 2:
                run_step2(use_api=use_api)
            elif step == 3:
                run_step3()
            elif step == 4:
                run_step4()
        except FileNotFoundError as e:
            print(f"\n❌ Step {step} failed: {e}")
            print(f"   Run earlier steps first.")
            sys.exit(1)
        except Exception as e:
            print(f"\n❌ Step {step} error: {e}")
            import traceback; traceback.print_exc()
            # continue to next step

    elapsed = time.time() - t0
    print_pipeline_summary()
    print(f"\n⏱  Total elapsed: {elapsed:.1f}s")


if __name__ == "__main__":
    main()
