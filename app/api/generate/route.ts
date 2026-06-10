import { NextRequest, NextResponse } from 'next/server';

// 火山方舟 Doubao-Seed-2.0-lite
// Keys loaded from environment — set ARK_API_KEY and ARK_MODEL_ENDPOINT in .env.local
const ARK_API_URL = 'https://ark.cn-beijing.volces.com/api/v3/chat/completions';
const ARK_API_KEY = process.env.ARK_API_KEY ?? '';
const MODEL_EP    = process.env.ARK_MODEL_ENDPOINT ?? '';

// ─── 请求体类型 ───────────────────────────────────────────────
interface GenerateRequest {
  task: 'subtitles' | 'gap_analysis' | 'structure_copy';
  theme?: string;       // 迁移后的主题
  segment?: string;     // 片段名称 (intro/verse1/bridge/outro)
  caseContext?: string; // 原版文案 / 结构描述 (可选, 用于结构复制)
  prompt?: string;      // 完全自定义 prompt (覆盖内置模板)
}

// ─── 内置 Prompt 模板 ────────────────────────────────────────
function buildPrompt(req: GenerateRequest): string {
  const theme = req.theme ?? '准备好迎接你的2027了吗？';

  if (req.prompt) return req.prompt;

  switch (req.task) {
    case 'subtitles':
      return `你是一名抖音爆款短视频文案专家，擅长"情感共鸣型年终混剪"风格。

主题: "${theme}"
片段位置: ${req.segment ?? '未指定'}
参考原版文案: ${req.caseContext ?? '（无）'}

请为该片段生成 1~2 句字幕文案，要求：
1. 繁体中文，情感浓烈、有力量感
2. 搭配一句英文副标题（8~12字，全小写，/// 开头）
3. 不超过 18 个汉字
4. 直接输出 JSON：{ "zh": "...", "en": "///..." }`;

    case 'gap_analysis':
      return `你是爆款视频结构分析师。

主题: "${theme}"
原版结构参考: ${req.caseContext ?? '6段：intro→countdown→verse1→chorus→bridge→outro'}

请分析以下素材缺口，并给出每个 Gap 的补全策略。输出 JSON 数组：
[
  { "gap": "gap名称", "severity": "critical|moderate|low", "strategy": "补全方式", "reason": "原因" }
]`;

    case 'structure_copy':
      return `你是爆款结构迁移引擎，负责把爆款视频的结构"移植"到新主题。

原版爆款结构: ${req.caseContext ?? '（未提供）'}
迁移主题: "${theme}"

请输出迁移后每个片段的:
1. 内容描述（2~3句）
2. 字幕文案（ZH+EN）
3. 素材建议（是否需要AIGC补全）

输出格式 JSON:
{ "segments": [{ "name": "...", "description": "...", "subtitle_zh": "...", "subtitle_en": "...", "material": "real|aigc|reuse" }] }`;

    default:
      return `请以爆款短视频文案专家身份，围绕主题"${theme}"生成创意内容。`;
  }
}

// ─── API Handler ─────────────────────────────────────────────
export async function POST(req: NextRequest) {
  try {
    const body = (await req.json()) as GenerateRequest;
    const userPrompt = buildPrompt(body);

    const arkRes = await fetch(ARK_API_URL, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'Authorization': `Bearer ${ARK_API_KEY}`,
      },
      body: JSON.stringify({
        model: MODEL_EP,
        messages: [
          {
            role: 'system',
            content: '你是爆款结构迁移引擎，专注于抖音短视频的结构分析、文案生成和 Gap 识别。回答简洁、专业、只输出 JSON，不要加 Markdown 代码块。',
          },
          {
            role: 'user',
            content: userPrompt,
          },
        ],
        max_tokens: 800,
        temperature: 0.85,
      }),
    });

    if (!arkRes.ok) {
      const errText = await arkRes.text();
      return NextResponse.json(
        { error: `Ark API error ${arkRes.status}`, detail: errText },
        { status: arkRes.status }
      );
    }

    const data = await arkRes.json();
    const raw = data?.choices?.[0]?.message?.content ?? '';

    // 尝试解析为 JSON（模型应该返回 JSON）
    let parsed: unknown = raw;
    try {
      parsed = JSON.parse(raw);
    } catch {
      // 不是合法 JSON，原样返回文本
      parsed = { text: raw };
    }

    return NextResponse.json({ ok: true, result: parsed, usage: data?.usage });
  } catch (err: unknown) {
    const message = err instanceof Error ? err.message : String(err);
    return NextResponse.json({ error: message }, { status: 500 });
  }
}

// ─── GET — 快捷测试 /api/generate?task=subtitles&segment=intro ─
export async function GET(req: NextRequest) {
  const { searchParams } = new URL(req.url);
  const task    = (searchParams.get('task') ?? 'subtitles') as GenerateRequest['task'];
  const segment = searchParams.get('segment') ?? 'intro';
  const theme   = searchParams.get('theme') ?? '准备好迎接你的2027了吗？';

  // 转 POST
  const fakeReq = new NextRequest(req.url, {
    method: 'POST',
    body: JSON.stringify({ task, segment, theme }),
    headers: { 'Content-Type': 'application/json' },
  });
  return POST(fakeReq);
}
