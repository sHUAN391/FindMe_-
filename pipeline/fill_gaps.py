"""
Gap 填充流水线 — 阿里云 DashScope Wan 2.7 T2V
并发提交 4 个 Gap 任务 → 轮询 → 下载 → 复制到 public/video/ → 自动 patch HTML

用法:
    python3 pipeline/fill_gaps.py                     # 从 .env.local 读取 DASHSCOPE_API_KEY
    python3 pipeline/fill_gaps.py --key sk-xxxx       # 指定 key
    python3 pipeline/fill_gaps.py --dry-run           # 仅打印 prompt，不提交
    python3 pipeline/fill_gaps.py --skip-existing     # 跳过已有生成文件
    python3 pipeline/fill_gaps.py --gaps cnt_bg cho_a # 只生成指定 gap
"""

import argparse, os, sys, time, json, re, shutil
import urllib.request, urllib.error
from concurrent.futures import ThreadPoolExecutor, as_completed

# ── 路径 ─────────────────────────────────────────────────────────────────────
ROOT         = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GENERATED    = os.path.join(ROOT, "draft", "sample", "generated")
PUBLIC_VIDEO = os.path.join(ROOT, "public", "video")
HTML_PATHS   = [
    os.path.join(ROOT, "video",        "index.html"),
    os.path.join(ROOT, "public", "video", "index.html"),
]

# ── DashScope API ─────────────────────────────────────────────────────────────
BASE        = "https://dashscope.aliyuncs.com/api/v1"
SUBMIT_PATH = "/services/aigc/video-generation/video-synthesis"
TASK_PATH   = "/tasks/{task_id}"

MODELS = ["wan2.7-t2v-plus", "wan2.1-t2v-plus", "wanx2.1-t2v-plus"]

# ── Gap 定义 ──────────────────────────────────────────────────────────────────
# 每个 Gap 对应 index.html 里一个 id，以及要替换的 src 文件名
GAPS = [
    {
        "id":          "cnt_bg",
        "label":       "COUNTDOWN 背景 (3.7→11.0s)",
        "output":      "gen_cnt_bg.mp4",
        "element_id":  "cnt-video-bg",
        "duration":    8,           # 秒，>= data-duration=7.333
        "size":        "720*1280",  # 9:16 竖版
        "prompt": (
            "Cinematic new year countdown celebration, euphoric crowd in slow motion, "
            "golden confetti and glitter raining from above, warm bokeh lights filling the frame, "
            "dramatic atmosphere, shallow depth of field, vertical 9:16 composition, "
            "film grain, emotional uplifting energy, cinematic color grade, high quality"
        ),
    },
    {
        "id":          "cho_a",
        "label":       "CHORUS-A 高潮快切A (0.67s slot)",
        "output":      "gen_cho_a.mp4",
        "element_id":  "cho-a",
        "duration":    5,
        "size":        "720*1280",
        "prompt": (
            "Extreme close-up fireworks explosion bursting into brilliant gold and silver sparks, "
            "pure black night sky background, vertical 9:16 composition, ultra slow motion, "
            "intense saturated colors, cinematic quality, new year celebration peak moment, "
            "high dynamic range, stunning visual impact"
        ),
    },
    {
        "id":          "cho_b",
        "label":       "CHORUS-B 高潮快切B (0.73s slot)",
        "output":      "gen_cho_b.mp4",
        "element_id":  "cho-b",
        "duration":    5,
        "size":        "720*1280",
        "prompt": (
            "Young crowd at new year party explosion of pure joy, hands raised toward sky, "
            "colorful confetti burst in all directions, euphoric energy, vibrant saturated colors, "
            "vertical 9:16 composition, motion blur on crowd, cinematic wide shot, "
            "celebration climax moment, warm party lighting"
        ),
    },
    {
        "id":          "cho_c",
        "label":       "CHORUS-C 高潮快切C (0.73s slot)",
        "output":      "gen_cho_c.mp4",
        "element_id":  "cho-c",
        "duration":    5,
        "size":        "720*1280",
        "prompt": (
            "Champagne bottle popping in extreme slow motion, golden liquid and bubbles "
            "exploding through the air, warm golden backlit glow, vertical 9:16 close-up, "
            "luxury celebration aesthetic, highly saturated warm color grade, cinematic quality, "
            "new year toast celebration moment"
        ),
    },
]

GAP_BY_ID = {g["id"]: g for g in GAPS}

# ── 工具 ──────────────────────────────────────────────────────────────────────

def load_key(cli_key: str) -> str:
    if cli_key:
        return cli_key
    env_path = os.path.join(ROOT, ".env.local")
    if os.path.exists(env_path):
        for line in open(env_path):
            line = line.strip()
            if line.startswith("DASHSCOPE_API_KEY="):
                val = line.split("=", 1)[1].strip()
                if val and val != "your_dashscope_api_key_here":
                    return val
    print("❌  未找到 DASHSCOPE_API_KEY，请在 .env.local 中设置或通过 --key 传入")
    sys.exit(1)


def api_post(url: str, key: str, body: dict) -> dict:
    data = json.dumps(body).encode()
    req  = urllib.request.Request(url, data=data, method="POST", headers={
        "Authorization":     f"Bearer {key}",
        "Content-Type":      "application/json",
        "X-DashScope-Async": "enable",
    })
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        return {"_http_error": e.code, "_body": e.read().decode()}


def api_get(task_id: str, key: str) -> dict:
    url = BASE + TASK_PATH.format(task_id=task_id)
    req = urllib.request.Request(url, method="GET", headers={
        "Authorization": f"Bearer {key}",
    })
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        return {"_http_error": e.code, "_body": e.read().decode()}


def detect_model(key: str) -> str:
    """找到第一个可用的 Wan 模型名。"""
    print("🔍  探测可用 Wan 模型...")
    url = BASE + SUBMIT_PATH
    for m in MODELS:
        body = {"model": m, "input": {"prompt": "test"},
                "parameters": {"size": "720*1280", "duration": 3}}
        resp = api_post(url, key, body)
        err  = resp.get("_http_error")
        code = resp.get("code", "")
        if err == 401 or code in ("InvalidApiKey", "Unauthorized"):
            print("❌  API Key 无效 (401)")
            sys.exit(1)
        if err == 404 or code in ("ModelNotExist", "ModelNotFound"):
            print(f"  ⏭  {m} — 不存在")
            continue
        print(f"  ✅  {m} — 可用")
        return m
    print("❌  未找到可用 Wan 模型")
    sys.exit(1)


# ── 单任务：提交 → 轮询 → 下载 ───────────────────────────────────────────────

def run_gap(gap: dict, model: str, key: str, skip_existing: bool) -> dict:
    """返回 {"id": ..., "status": "ok"|"skipped"|"failed", "path": ...}"""
    gid    = gap["id"]
    label  = gap["label"]
    out_fn = gap["output"]
    out_path = os.path.join(GENERATED, out_fn)

    if skip_existing and os.path.exists(out_path):
        print(f"  ⏭  [{gid}] 文件已存在，跳过")
        return {"id": gid, "status": "skipped", "path": out_path}

    # 1. 提交
    url  = BASE + SUBMIT_PATH
    body = {
        "model": model,
        "input": {"prompt": gap["prompt"]},
        "parameters": {"size": gap["size"], "duration": gap["duration"]},
    }
    print(f"  📤  [{gid}] 提交任务...")
    resp = api_post(url, key, body)

    if resp.get("_http_error"):
        msg = f"HTTP {resp['_http_error']}: {resp.get('_body','')[:120]}"
        print(f"  ❌  [{gid}] 提交失败: {msg}")
        return {"id": gid, "status": "failed", "error": msg}

    task_id = resp.get("output", {}).get("task_id") or resp.get("task_id")
    if not task_id:
        msg = f"无 task_id: {json.dumps(resp, ensure_ascii=False)[:120]}"
        print(f"  ❌  [{gid}] {msg}")
        return {"id": gid, "status": "failed", "error": msg}

    print(f"  ✅  [{gid}] task_id={task_id}")

    # 2. 轮询
    interval = 20
    elapsed  = 0
    video_url = None
    while True:
        time.sleep(interval)
        elapsed += interval
        r      = api_get(task_id, key)
        output = r.get("output", {})
        st     = output.get("task_status", r.get("task_status", "UNKNOWN"))

        print(f"  ⏳  [{gid}] {elapsed:>4}s  {st}")

        if st == "SUCCEEDED":
            video_url = (output.get("video_url")
                         or output.get("url")
                         or (output.get("results") or [{}])[0].get("url")
                         or (output.get("results") or [{}])[0].get("video_url"))
            break
        if st in ("FAILED", "CANCELED"):
            msg = f"生成失败: {output.get('message', st)}"
            print(f"  ❌  [{gid}] {msg}")
            return {"id": gid, "status": "failed", "error": msg}

    if not video_url:
        msg = f"SUCCEEDED 但无 video_url: {json.dumps(r, ensure_ascii=False)[:200]}"
        print(f"  ❌  [{gid}] {msg}")
        return {"id": gid, "status": "failed", "error": msg}

    # 3. 下载
    os.makedirs(GENERATED, exist_ok=True)
    print(f"  📥  [{gid}] 下载 → {out_path}")
    urllib.request.urlretrieve(video_url, out_path)
    size_mb = os.path.getsize(out_path) / 1_000_000
    print(f"  ✅  [{gid}] {size_mb:.1f} MB  {label}")
    return {"id": gid, "status": "ok", "path": out_path}


# ── HTML patch ────────────────────────────────────────────────────────────────

def patch_html(html: str, element_id: str, new_src: str) -> str:
    """在 id="element_id" 的 video/audio 标签中，将 src="..." 替换为 new_src。"""
    def replacer(m):
        tag = m.group(0)
        tag = re.sub(r'\bsrc="[^"]*"', f'src="{new_src}"', tag)
        return tag
    pattern = (
        r'<(?:video|audio)\b[^>]*\bid="' + re.escape(element_id) + r'"[^>]*/?>|'
        r'<(?:video|audio)\b[^>]*\bid="' + re.escape(element_id) + r'"[^>]*>'
    )
    new_html, n = re.subn(pattern, replacer, html)
    return new_html, n


def integrate_into_html(results: list[dict]) -> None:
    """把成功的生成结果 src 更新到所有 index.html 中。"""
    ok = [r for r in results if r["status"] in ("ok", "skipped")]
    if not ok:
        print("\n⚠️   没有成功的生成结果，跳过 HTML patch")
        return

    for html_path in HTML_PATHS:
        if not os.path.exists(html_path):
            print(f"  ⚠️   HTML 不存在: {html_path}")
            continue

        html = open(html_path, encoding="utf-8").read()
        patched = 0
        for r in ok:
            gap       = GAP_BY_ID[r["id"]]
            new_src   = gap["output"]
            elem_id   = gap["element_id"]
            html, n   = patch_html(html, elem_id, new_src)
            patched  += n
            if n:
                print(f"  🔧  [{html_path.split('/')[-2]}/index.html] "
                      f"id={elem_id}  src → {new_src}")

        with open(html_path, "w", encoding="utf-8") as f:
            f.write(html)
        print(f"  💾  已写入 {html_path}  ({patched} 处修改)")


def copy_to_public(results: list[dict]) -> None:
    """把生成文件复制到 public/video/ 供 Next.js serve。"""
    os.makedirs(PUBLIC_VIDEO, exist_ok=True)
    for r in results:
        if r["status"] not in ("ok", "skipped"):
            continue
        src  = r["path"]
        dst  = os.path.join(PUBLIC_VIDEO, os.path.basename(src))
        if os.path.exists(src):
            shutil.copy2(src, dst)
            print(f"  📂  复制 → public/video/{os.path.basename(src)}")


# ── 主流程 ────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="Gap 填充流水线 — Wan T2V")
    parser.add_argument("--key",           default="",      help="DashScope API Key")
    parser.add_argument("--model",         default="",      help="强制指定模型名")
    parser.add_argument("--dry-run",       action="store_true", help="打印 prompt，不提交")
    parser.add_argument("--skip-existing", action="store_true", help="跳过已存在的生成文件")
    parser.add_argument("--gaps", nargs="+", default=[],
                        help=f"只生成指定 gap，可选: {list(GAP_BY_ID)}")
    args = parser.parse_args()

    # 选择要处理的 gap
    target_gaps = [GAP_BY_ID[g] for g in args.gaps if g in GAP_BY_ID] if args.gaps else GAPS
    if not target_gaps:
        print(f"❌  --gaps 中没有有效的 gap id，可选: {list(GAP_BY_ID)}")
        sys.exit(1)

    print("=" * 60)
    print("  爆款结构迁移引擎 — Gap T2V 填充流水线")
    print("=" * 60)
    print(f"  目标 Gap: {[g['id'] for g in target_gaps]}")
    print()

    # Dry-run 模式
    if args.dry_run:
        for gap in target_gaps:
            print(f"[{gap['id']}] {gap['label']}")
            print(f"  size={gap['size']}  duration={gap['duration']}s")
            print(f"  prompt: {gap['prompt']}")
            print()
        return

    key   = load_key(args.key)
    print(f"🔑  Key: {key[:12]}…{key[-4:]}\n")

    model = args.model or detect_model(key)
    print(f"🎬  模型: {model}\n")

    # 并发提交 + 轮询（每个 gap 在独立线程）
    print(f"🚀  并发提交 {len(target_gaps)} 个 Gap 任务...\n")
    results = []
    with ThreadPoolExecutor(max_workers=len(target_gaps)) as pool:
        futures = {
            pool.submit(run_gap, gap, model, key, args.skip_existing): gap["id"]
            for gap in target_gaps
        }
        for future in as_completed(futures):
            results.append(future.result())

    print()
    print("=" * 60)
    print("  生成汇总")
    print("=" * 60)
    for r in results:
        icon = {"ok": "✅", "skipped": "⏭", "failed": "❌"}.get(r["status"], "?")
        print(f"  {icon}  {r['id']:12s}  {r.get('path', r.get('error',''))}")

    # 复制到 public/video/
    print("\n📂  同步到 public/video/...")
    copy_to_public(results)

    # 更新 HTML
    print("\n🔧  更新 index.html...")
    integrate_into_html(results)

    ok_count   = sum(1 for r in results if r["status"] == "ok")
    fail_count = sum(1 for r in results if r["status"] == "failed")
    print(f"\n{'✅' if not fail_count else '⚠️ '}  完成: {ok_count} 成功, "
          f"{fail_count} 失败, {len(results) - ok_count - fail_count} 跳过")
    if ok_count:
        print("  成片已自动更新，刷新 localhost:3000 → 成片预览 即可查看")


if __name__ == "__main__":
    main()
