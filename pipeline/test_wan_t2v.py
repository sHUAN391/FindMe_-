"""
阿里云 DashScope — WAN 2.7 T2V 验证脚本
文档: https://help.aliyun.com/zh/model-studio/wan

用法:
    python3 pipeline/test_wan_t2v.py --key sk-xxxx
    python3 pipeline/test_wan_t2v.py   # 从 .env.local 读取 DASHSCOPE_API_KEY
"""

import argparse, os, sys, time, json, urllib.request, urllib.error

# ── 配置 ──────────────────────────────────────────────────────────────────────
DASHSCOPE_BASE = "https://dashscope.aliyuncs.com/api/v1"
SUBMIT_PATH    = "/services/aigc/video-generation/video-synthesis"
TASK_PATH      = "/tasks/{task_id}"

# WAN 2.7 可用模型名（按优先级尝试）
MODELS = [
    "wan2.7-t2v-plus",
    "wan2.1-t2v-plus",
    "wanx2.1-t2v-plus",
]

OUTPUT_DIR = os.path.join(os.path.dirname(__file__), "..", "draft", "sample", "generated")

# BRIDGE gap — 暖光氛围感慢镜
TEST_PROMPT = (
    "Cinematic slow motion close-up, warm golden bokeh lights, "
    "shallow depth of field, soft lens flare, new year celebration, "
    "confetti falling gently, vertical composition, film grain, "
    "emotional uplifting mood, high quality"
)


# ── 工具函数 ──────────────────────────────────────────────────────────────────

def load_key(cli_key: str) -> str:
    if cli_key:
        return cli_key
    env_path = os.path.join(os.path.dirname(__file__), "..", ".env.local")
    if os.path.exists(env_path):
        for line in open(env_path):
            if line.strip().startswith("DASHSCOPE_API_KEY="):
                return line.split("=", 1)[1].strip()
    print("❌  未找到 API Key"); sys.exit(1)


def post(url: str, key: str, body: dict) -> dict:
    data = json.dumps(body).encode()
    req  = urllib.request.Request(url, data=data, method="POST", headers={
        "Authorization":   f"Bearer {key}",
        "Content-Type":    "application/json",
        "X-DashScope-Async": "enable",   # 异步模式
    })
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        txt = e.read().decode()
        print(f"  HTTP {e.code}: {txt}")
        return {"_error": e.code, "_body": txt}


def get_task(task_id: str, key: str) -> dict:
    url = DASHSCOPE_BASE + TASK_PATH.format(task_id=task_id)
    req = urllib.request.Request(url, method="GET", headers={
        "Authorization": f"Bearer {key}",
    })
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        return {"_error": e.code, "_body": e.read().decode()}


# ── 主流程 ────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--key", default="")
    parser.add_argument("--model", default="")
    args   = parser.parse_args()
    key    = load_key(args.key)

    print(f"🔑  Key: {key[:12]}…{key[-4:]}\n")

    # 1. 找到可用模型
    model = args.model
    if not model:
        print("🔍  探测可用模型...")
        url = DASHSCOPE_BASE + SUBMIT_PATH
        for m in MODELS:
            body = {
                "model": m,
                "input": {"prompt": "test"},
                "parameters": {"size": "1280*720", "duration": 5},
            }
            resp = post(url, key, body)
            err  = resp.get("_error")
            code = resp.get("code", "")
            # 401 = key 无效, 404 = 模型不存在, 任何其他 = 模型存在(含参数错误)
            if err == 401 or code in ("InvalidApiKey", "Unauthorized"):
                print(f"  ❌  Key 无效 (401)，请检查 key")
                sys.exit(1)
            if err == 404 or code == "ModelNotExist":
                print(f"  ⏭  {m} — 不存在")
                continue
            # 有 task_id 或其他业务错误 = 模型存在
            task_id = resp.get("output", {}).get("task_id") or resp.get("task_id")
            if task_id:
                print(f"  ✅  {m} — 可用，且 test 任务已提交 (task_id={task_id})")
                model = m
                break
            else:
                print(f"  ✅  {m} — 模型存在，错误: {resp.get('code','')} {resp.get('message','')[:60]}")
                model = m
                break
        if not model:
            print("❌  未找到可用的 WAN 模型"); sys.exit(1)

    # 2. 提交正式任务
    print(f"\n📤  提交生成任务 (model={model})...")
    print(f"    Prompt: {TEST_PROMPT[:80]}...")
    url  = DASHSCOPE_BASE + SUBMIT_PATH
    resp = post(url, key, {
        "model": model,
        "input": {"prompt": TEST_PROMPT},
        "parameters": {
            "size":     "1280*720",   # 先用横版测通，竖版用 720*1280
            "duration": 5,            # 5 秒
        },
    })

    if resp.get("_error"):
        print(f"❌  提交失败: HTTP {resp['_error']}\n{resp['_body']}")
        sys.exit(1)

    task_id = resp.get("output", {}).get("task_id") or resp.get("task_id")
    status  = resp.get("output", {}).get("task_status", "")
    if not task_id:
        print(f"❌  未拿到 task_id，返回: {json.dumps(resp, ensure_ascii=False)}")
        sys.exit(1)

    print(f"✅  任务已提交！task_id = {task_id}  初始状态: {status}")

    # 3. 轮询
    print(f"\n⏳  等待生成（通常 3～8 分钟）...")
    interval = 15
    elapsed  = 0
    video_url = None
    while True:
        time.sleep(interval)
        elapsed += interval
        r      = get_task(task_id, key)
        output = r.get("output", {})
        st     = output.get("task_status", r.get("task_status", "UNKNOWN"))
        msg    = output.get("message", "")

        bar = "█" * min(24, elapsed // 15)
        print(f"\r  [{bar:<24}] {elapsed:>4}s  {st} {msg[:30]}", end="", flush=True)

        if st == "SUCCEEDED":
            video_url = output.get("video_url") or output.get("url")
            results   = output.get("results") or []
            if not video_url and results:
                video_url = results[0].get("url") or results[0].get("video_url")
            print(f"\n✅  生成完成！")
            break
        if st in ("FAILED", "CANCELED"):
            print(f"\n❌  生成失败: {output}")
            sys.exit(1)

    if not video_url:
        print(f"❌  Succeeded 但没有 video_url，完整返回:\n{json.dumps(r, indent=2, ensure_ascii=False)}")
        sys.exit(1)

    print(f"    video_url: {video_url}")

    # 4. 下载
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    out_path = os.path.join(OUTPUT_DIR, f"wan_t2v_{task_id[:8]}.mp4")
    print(f"\n📥  下载 → {out_path}")
    urllib.request.urlretrieve(video_url, out_path)
    size_mb = os.path.getsize(out_path) / 1_000_000
    print(f"✅  完成！{size_mb:.1f} MB  →  {out_path}")


if __name__ == "__main__":
    main()
