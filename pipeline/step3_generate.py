#!/usr/bin/env python3
"""
Step 3 — T2V Video Generation (WAN 2.7 via SiliconFlow)
读取 output/prompts.json，调用 WAN API，轮询结果，下载视频到 draft/sample/generated/
Output: output/manifest.json (记录每个 gap 对应的生成文件路径)
"""

import json
import os
import time
import urllib.request
import urllib.error
from pathlib import Path

ROOT = Path(__file__).parent


def load_config():
    import re
    with open(ROOT / "config.json") as f:
        raw = f.read()
    def _sub(m):
        return os.environ.get(m.group(1), m.group(0))
    raw = re.sub(r'\$\{(\w+)\}', _sub, raw)
    return json.loads(raw)


def load_prompts():
    p = ROOT / "output" / "prompts.json"
    if not p.exists():
        raise FileNotFoundError("prompts.json not found — run step2_prompts.py first")
    with open(p) as f:
        return json.load(f)


# ─── SiliconFlow WAN T2V API ──────────────────────────────────────────

def submit_job(cfg, prompt_obj: dict) -> str | None:
    """
    提交 T2V 生成任务，返回 request_id。
    SiliconFlow endpoint: POST /v1/video/submit
    """
    wan  = cfg["wan_t2v"]
    base = wan["api_url"].rstrip("/")

    payload = json.dumps({
        "model":           wan["model"],
        "prompt":          prompt_obj["prompt"],
        "negative_prompt": prompt_obj["negative_prompt"],
        "image_size":      wan["resolution"],
        "num_frames":      wan["num_frames"],
        "num_inference_steps": 30,
        "seed":            42,
    }).encode("utf-8")

    req = urllib.request.Request(
        f"{base}/video/submit",
        data=payload,
        headers={
            "Content-Type":  "application/json",
            "Authorization": f"Bearer {wan['api_key']}",
        },
        method="POST"
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = json.load(resp)
        request_id = data.get("requestId") or data.get("request_id") or data.get("id")
        print(f"    ✅ submitted  request_id={request_id}")
        return request_id
    except urllib.error.HTTPError as e:
        body = e.read().decode()
        print(f"    ❌ submit error {e.code}: {body[:300]}")
        return None


def poll_status(cfg, request_id: str) -> dict | None:
    """
    轮询任务状态。
    SiliconFlow: GET /v1/video/status/{request_id}
    返回 {"status": "Succeed", "videos": [{"url": "..."}]} 或 "InQueue"/"Generating"
    """
    wan  = cfg["wan_t2v"]
    base = wan["api_url"].rstrip("/")
    url  = f"{base}/video/status/{request_id}"

    req = urllib.request.Request(
        url,
        headers={"Authorization": f"Bearer {wan['api_key']}"},
        method="GET"
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            return json.load(resp)
    except urllib.error.HTTPError as e:
        body = e.read().decode()
        print(f"    ⚠ poll error {e.code}: {body[:200]}")
        return None


def download_video(url: str, dest: Path) -> bool:
    """下载生成的视频到目标路径"""
    dest.parent.mkdir(parents=True, exist_ok=True)
    try:
        urllib.request.urlretrieve(url, dest)
        size = dest.stat().st_size
        print(f"    ⬇ downloaded {dest.name}  ({size//1024}KB)")
        return True
    except Exception as e:
        print(f"    ❌ download failed: {e}")
        return False


def wait_for_video(cfg, request_id: str) -> str | None:
    """
    轮询直到视频生成完成，返回视频 URL。
    超时返回 None。
    """
    wan          = cfg["wan_t2v"]
    interval     = wan["poll_interval_s"]
    max_wait     = wan["max_wait_s"]
    elapsed      = 0

    print(f"    ⏳ polling", end="", flush=True)
    while elapsed < max_wait:
        time.sleep(interval)
        elapsed += interval
        print(".", end="", flush=True)

        data = poll_status(cfg, request_id)
        if not data:
            continue

        status = data.get("status", "")
        if status == "Succeed":
            videos = data.get("videos") or data.get("results") or []
            if videos:
                url = videos[0].get("url") or videos[0].get("video_url") or videos[0]
                print(f" ✅ done ({elapsed}s)")
                return url
        elif status in ("Failed", "Error"):
            print(f" ❌ failed: {data.get('message','')}")
            return None
        # else: InQueue / Generating — keep polling

    print(f" ⏰ timeout after {max_wait}s")
    return None


# ─── 每个 gap 的生成入口 ───────────────────────────────────────────────

def generate_clip(cfg, prompt_obj: dict, out_dir: Path) -> dict:
    """
    提交 → 等待 → 下载，返回 manifest 条目。
    若 API 不可用，返回 skipped 状态。
    """
    gap_id   = prompt_obj["gap_id"]
    filename = f"{gap_id}.mp4"
    dest     = out_dir / filename

    print(f"\n  🎬 [{gap_id}]  gen={prompt_obj['gen_duration_s']:.1f}s")
    print(f"     prompt: {prompt_obj['prompt'][:70]}...")

    manifest_entry = {
        "gap_id":         gap_id,
        "segment_id":     prompt_obj["segment_id"],
        "shot_idx":       prompt_obj["shot_idx"],
        "timeline_s":     prompt_obj["timeline_s"],
        "gen_duration_s": prompt_obj["gen_duration_s"],
        "filename":       filename,
        "filepath":       str(dest),
        "status":         "pending",
        "video_url":      None,
    }

    # 1) Submit
    request_id = submit_job(cfg, prompt_obj)
    if not request_id:
        manifest_entry["status"] = "api_error"
        return manifest_entry

    manifest_entry["request_id"] = request_id

    # 2) Poll
    video_url = wait_for_video(cfg, request_id)
    if not video_url:
        manifest_entry["status"] = "timeout_or_failed"
        return manifest_entry

    manifest_entry["video_url"] = video_url

    # 3) Download
    ok = download_video(video_url, dest)
    manifest_entry["status"] = "downloaded" if ok else "download_failed"
    return manifest_entry


def main():
    cfg         = load_config()
    prompts_data = load_prompts()
    prompts     = prompts_data["prompts"]

    out_dir = (ROOT / cfg["paths"]["sample_dir"] / "generated").resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    print(f"\n🚀  Generating {len(prompts)} clips → {out_dir}")
    print(f"    Model: {cfg['wan_t2v']['model']}")
    print(f"    API:   {cfg['wan_t2v']['api_url']}")

    manifest_entries = []
    for prompt_obj in prompts:
        entry = generate_clip(cfg, prompt_obj, out_dir)
        manifest_entries.append(entry)

        # save incrementally in case of crash
        _save_manifest(manifest_entries)

    _print_summary(manifest_entries)
    return manifest_entries


def _save_manifest(entries: list):
    out = ROOT / "output" / "manifest.json"
    ok  = [e for e in entries if e["status"] == "downloaded"]
    data = {
        "total":      len(entries),
        "downloaded": len(ok),
        "entries":    entries,
    }
    with open(out, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def _print_summary(entries: list):
    ok   = [e for e in entries if e["status"] == "downloaded"]
    fail = [e for e in entries if e["status"] != "downloaded"]
    print(f"\n{'='*55}")
    print(f"  Generation complete:  ✅ {len(ok)}  ❌ {len(fail)}")
    if ok:
        for e in ok:
            print(f"  ✅  {e['filename']}")
    if fail:
        for e in fail:
            print(f"  ❌  {e['gap_id']:20s}  status={e['status']}")
    manifest_path = ROOT / "output" / "manifest.json"
    print(f"\n✅  Manifest saved → {manifest_path.relative_to(ROOT.parent)}")


if __name__ == "__main__":
    main()
