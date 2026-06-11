'use client'

import { useState, useRef, useEffect } from 'react'
import caseData from '@/lib/case_analysis.json'
import hnyData from '@/lib/hny_annotation.json'

// ─── types ────────────────────────────────────────────────────────────────────
type Tab = 'decompose' | 'migrate' | 'gap' | 'result'

interface Segment { id: string; label: string; start_time: number; duration: number
  shot_count: number; shots_detected?: number; emotion: string; beat_density: string
  subtitle_content: string; structural_role: string; visual_description?: string }

interface Shot { shot_idx: number; start_time: number; end_time: number; duration: number
  keyframe: string; segment_id: string | null; segment_label: string; emotion: string
  beat_density: string; needs_review: boolean; visual_description?: string }

interface RhythmWindow { window_start: number; window_end: number; shot_count: number
  avg_shot_duration: number; pace: string }

// ─── constants ────────────────────────────────────────────────────────────────
const EMOTION_COLOR: Record<string, string> = {
  anticipation: '#8b5cf6',
  excitement:   '#f97316',
  warmth:       '#f59e0b',
  euphoria:     '#ec4899',
  nostalgic:    '#6366f1',
  resolution:   '#10b981',
  unknown:      '#71717a',
}

const EMOTION_ZH: Record<string, string> = {
  anticipation: '蓄力期待',
  excitement:   '兴奋高燃',
  warmth:       '温暖共鸣',
  euphoria:     '情绪爆发',
  nostalgic:    '怀旧回望',
  resolution:   '收尾定格',
}

const ROLE_ZH: Record<string, string> = {
  hook_builder:         '开场钩子',
  peak_accelerator:     '节奏加速',
  warmth_narrative:     '情感叙述',
  euphoria_release:     '情绪爆发',
  nostalgic_reflection: '怀旧反思',
  cta_close:            'CTA 收束',
}

const BEAT_ZH: Record<string, string> = {
  low: '慢', medium: '中', high: '快', very_high: '极快', unknown: '?',
}

const segments   = caseData.structure_segments  as Segment[]
const shots      = caseData.shots               as Shot[]
const rhythmData = caseData.rhythm_curve        as RhythmWindow[]
const totalDur   = caseData.video_meta.duration

// ─── sub-components ───────────────────────────────────────────────────────────

function SegmentPill({ seg, active, onClick }: {
  seg: Segment; active: boolean; onClick: () => void
}) {
  const c = EMOTION_COLOR[seg.emotion] ?? '#71717a'
  return (
    <button onClick={onClick} style={{
      alignItems: 'center', background: active ? c + '33' : 'transparent',
      border: `1.5px solid ${active ? c : c + '66'}`, borderRadius: 8,
      color: active ? c : '#a1a1aa', cursor: 'pointer', display: 'flex',
      flexDirection: 'column', gap: 2, padding: '8px 12px', transition: 'all .15s',
    }}>
      <span style={{ fontSize: 11, fontWeight: 700, letterSpacing: 1, textTransform: 'uppercase' }}>
        {seg.id}
      </span>
      <span style={{ fontSize: 12 }}>{seg.label}</span>
    </button>
  )
}

function StatBadge({ label, value, sub }: { label: string; value: string | number; sub?: string }) {
  return (
    <div style={{ background: 'rgba(255,255,255,.06)', borderRadius: 10,
      padding: '10px 16px', textAlign: 'center', minWidth: 80 }}>
      <div style={{ color: '#fafafa', fontSize: 22, fontWeight: 700 }}>{value}</div>
      <div style={{ color: '#a1a1aa', fontSize: 11, marginTop: 2 }}>{label}</div>
      {sub && <div style={{ color: '#71717a', fontSize: 10, marginTop: 1 }}>{sub}</div>}
    </div>
  )
}

// ─── Tab 1: 样例拆解 ──────────────────────────────────────────────────────────
function DecomposeTab() {
  const videoRef = useRef<HTMLVideoElement>(null)
  const [activeSeg, setActiveSeg] = useState<string | null>(null)

  const filteredShots = activeSeg
    ? shots.filter(s => s.segment_id === activeSeg)
    : shots

  function seekTo(t: number) {
    if (videoRef.current) { videoRef.current.currentTime = t; videoRef.current.play() }
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 28 }}>
      {/* top row: player + segment blocks */}
      <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 20 }}>
        {/* player */}
        <div style={{ background: '#000', borderRadius: 12, overflow: 'hidden',
          border: '1px solid rgba(255,255,255,.1)', aspectRatio: '3/4' }}>
          <video ref={videoRef} src="/case/Case.mp4" controls
            style={{ width: '100%', height: '100%', objectFit: 'contain', display: 'block' }} />
        </div>

        {/* right: timeline + stats */}
        <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
          {/* proportional segment bar */}
          <div>
            <p style={{ color: '#a1a1aa', fontSize: 12, marginBottom: 8 }}>
              结构时间轴（点击高亮）
            </p>
            <div style={{ borderRadius: 8, display: 'flex', height: 36,
              overflow: 'hidden', width: '100%' }}>
              {segments.map(seg => (
                <div key={seg.id} onClick={() => {
                    setActiveSeg(activeSeg === seg.id ? null : seg.id)
                    seekTo(seg.start_time)
                  }}
                  title={`${seg.label}  ${seg.start_time}s–${seg.start_time+seg.duration}s`}
                  style={{
                    background: activeSeg === seg.id
                      ? EMOTION_COLOR[seg.emotion]
                      : EMOTION_COLOR[seg.emotion] + 'aa',
                    cursor: 'pointer', flex: seg.duration,
                    transition: 'background .2s',
                  }}
                />
              ))}
            </div>
            <div style={{ display: 'flex', marginTop: 4 }}>
              {segments.map(seg => (
                <div key={seg.id} style={{ flex: seg.duration,
                  color: EMOTION_COLOR[seg.emotion], fontSize: 9,
                  overflow: 'hidden', textOverflow: 'clip', whiteSpace: 'nowrap' }}>
                  {seg.id}
                </div>
              ))}
            </div>
          </div>

          {/* segment cards */}
          <div style={{ display: 'flex', flexDirection: 'column', gap: 8,
            flex: 1, overflowY: 'auto' }}>
            {segments.map(seg => {
              const c = EMOTION_COLOR[seg.emotion]
              const isActive = activeSeg === seg.id
              return (
                <div key={seg.id} onClick={() => {
                    setActiveSeg(isActive ? null : seg.id)
                    seekTo(seg.start_time)
                  }}
                  style={{
                    background: isActive ? c + '1a' : 'rgba(255,255,255,.04)',
                    border: `1px solid ${isActive ? c + '88' : 'rgba(255,255,255,.1)'}`,
                    borderLeft: `3px solid ${c}`, borderRadius: 8, cursor: 'pointer',
                    padding: '10px 14px', transition: 'all .15s',
                  }}>
                  <div style={{ alignItems: 'center', display: 'flex',
                    justifyContent: 'space-between' }}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                      <span style={{ color: c, fontSize: 12, fontWeight: 700,
                        textTransform: 'uppercase' }}>{seg.id}</span>
                      <span style={{ color: '#fafafa', fontSize: 13 }}>{seg.label}</span>
                    </div>
                    <div style={{ alignItems: 'center', display: 'flex', gap: 6 }}>
                      <span style={{ background: c + '33', border: `1px solid ${c}66`,
                        borderRadius: 4, color: c, fontSize: 10, padding: '2px 6px' }}>
                        {ROLE_ZH[seg.structural_role] ?? seg.structural_role}
                      </span>
                    </div>
                  </div>
                  <div style={{ color: '#71717a', fontSize: 11, marginTop: 4,
                    display: 'flex', gap: 12 }}>
                    <span>⏱ {seg.start_time}s–{(seg.start_time + seg.duration).toFixed(1)}s</span>
                    <span>🎬 {seg.shots_detected ?? seg.shot_count} 镜</span>
                    <span>💓 {BEAT_ZH[seg.beat_density]}</span>
                    <span>🎭 {EMOTION_ZH[seg.emotion]}</span>
                  </div>
                </div>
              )
            })}
          </div>
        </div>
      </div>

      {/* stats row */}
      <div style={{ display: 'flex', gap: 12, flexWrap: 'wrap' }}>
        <StatBadge label="总时长" value="49s" />
        <StatBadge label="镜头数" value={shots.length} sub="（自动检测）" />
        <StatBadge label="平均镜长" value="1.49s" />
        <StatBadge label="段落数" value={segments.length} />
        <StatBadge label="帧率" value="30fps" />
        <StatBadge label="分辨率" value="720×960" sub="竖屏 9:4" />
      </div>

      {/* keyframe strip */}
      <div>
        <p style={{ color: '#a1a1aa', fontSize: 12, marginBottom: 8 }}>
          关键帧（{filteredShots.length} 张
          {activeSeg ? ` · 已筛选 ${activeSeg}` : ''}）
          {activeSeg && <button onClick={() => setActiveSeg(null)}
            style={{ background: 'none', border: 'none', color: '#6366f1',
              cursor: 'pointer', fontSize: 11, marginLeft: 6 }}>清除筛选 ×</button>}
        </p>
        <div style={{ display: 'flex', gap: 6, overflowX: 'auto', paddingBottom: 6 }}>
          {filteredShots.map(shot => {
            const c = EMOTION_COLOR[shot.emotion] ?? '#71717a'
            const kf = shot.keyframe.replace('keyframes/', '')
            return (
              <div key={shot.shot_idx} onClick={() => seekTo(shot.start_time)}
                style={{ cursor: 'pointer', flex: '0 0 auto' }}>
                <div style={{ border: `2px solid ${c}88`, borderRadius: 6, overflow: 'hidden',
                  width: 72, height: 96 }}>
                  <img src={`/case/keyframes/${kf}`} alt={`shot ${shot.shot_idx}`}
                    style={{ width: '100%', height: '100%', objectFit: 'cover', display: 'block' }}
                    onError={e => { (e.target as HTMLImageElement).style.display = 'none' }} />
                </div>
                <div style={{ color: '#71717a', fontSize: 9, textAlign: 'center',
                  marginTop: 2 }}>{shot.start_time}s</div>
              </div>
            )
          })}
        </div>
      </div>

      {/* rhythm curve */}
      <div>
        <p style={{ color: '#a1a1aa', fontSize: 12, marginBottom: 10 }}>节奏曲线（每 5s 窗口）</p>
        <div style={{ alignItems: 'flex-end', display: 'flex', gap: 4, height: 80 }}>
          {rhythmData.map(w => {
            const pct = (w.shot_count / 8) * 100
            const barColor = w.pace === 'fast' ? '#f97316'
              : w.pace === 'medium' ? '#6366f1' : '#10b981'
            return (
              <div key={w.window_start} style={{ alignItems: 'center', display: 'flex',
                flex: 1, flexDirection: 'column', gap: 4 }}>
                <div style={{ fontSize: 10, color: '#a1a1aa' }}>{w.shot_count}</div>
                <div style={{ background: barColor, borderRadius: '3px 3px 0 0',
                  height: `${pct}%`, transition: 'height .3s', width: '100%' }} />
                <div style={{ color: '#71717a', fontSize: 9 }}>{w.window_start}s</div>
              </div>
            )
          })}
        </div>
        <div style={{ color: '#71717a', fontSize: 10, marginTop: 4 }}>
          🟠 快&nbsp; 🟣 中&nbsp; 🟢 慢
        </div>
      </div>
    </div>
  )
}

// ─── Tab 2: 结构迁移 ──────────────────────────────────────────────────────────
function MigrateTab() {
  const hnySegs = (hnyData as any).segments as any[]
  const hnyMap: Record<string, any> = {}
  hnySegs.forEach(s => { hnyMap[s.id] = s })

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 20 }}>
      <div style={{ background: 'rgba(99,102,241,.1)', border: '1px solid rgba(99,102,241,.3)',
        borderRadius: 10, padding: '14px 18px' }}>
        <p style={{ color: '#a5b4fc', fontSize: 13, margin: 0 }}>
          <strong>迁移策略：</strong>
          样例 Case（49s / 6段）→ 新内容 2027_HNY（12s / 4段）。
          情绪框架不变，素材替换为新影片片段。3 段存在素材缺口（GAP）。
        </p>
      </div>

      {/* mapping rows */}
      <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
        {segments.map(seg => {
          const c = EMOTION_COLOR[seg.emotion]
          // find matching hny seg
          const match = hnyMap[seg.id] ?? hnyMap[seg.id + '_overlay'] ?? null
          const isGap = !match || (hnyData as any).missingSegments?.some((m: any) => m.id === seg.id)
          const missingInfo = (hnyData as any).missingSegments?.find((m: any) => m.id === seg.id)

          return (
            <div key={seg.id} style={{ alignItems: 'stretch', display: 'grid',
              gap: 12, gridTemplateColumns: '1fr 40px 1fr' }}>
              {/* Case segment */}
              <div style={{ background: 'rgba(255,255,255,.04)',
                border: `1px solid ${c}55`, borderLeft: `3px solid ${c}`,
                borderRadius: 8, padding: '12px 14px' }}>
                <div style={{ display: 'flex', justifyContent: 'space-between',
                  alignItems: 'center' }}>
                  <span style={{ color: c, fontSize: 12, fontWeight: 700,
                    textTransform: 'uppercase' }}>{seg.id}</span>
                  <span style={{ color: '#71717a', fontSize: 11 }}>
                    {seg.duration.toFixed(1)}s / {seg.shots_detected ?? seg.shot_count}镜
                  </span>
                </div>
                <div style={{ color: '#fafafa', fontSize: 13, marginTop: 4 }}>{seg.label}</div>
                <div style={{ color: '#71717a', fontSize: 11, marginTop: 3 }}>
                  {EMOTION_ZH[seg.emotion]} · {BEAT_ZH[seg.beat_density]}节奏
                </div>
              </div>

              {/* arrow */}
              <div style={{ alignItems: 'center', display: 'flex', justifyContent: 'center' }}>
                <span style={{ color: isGap ? '#ef4444' : '#10b981', fontSize: 18 }}>
                  {isGap ? '✕' : '→'}
                </span>
              </div>

              {/* New content / gap */}
              {isGap ? (
                <div style={{ background: 'rgba(239,68,68,.08)',
                  border: '1px dashed rgba(239,68,68,.4)', borderRadius: 8,
                  padding: '12px 14px' }}>
                  <div style={{ color: '#f87171', fontSize: 12, fontWeight: 700 }}>
                    ⚠ GAP — 素材缺口
                  </div>
                  <div style={{ color: '#fca5a5', fontSize: 12, marginTop: 4 }}>
                    {missingInfo?.description ?? '缺失对应素材'}
                  </div>
                </div>
              ) : (
                <div style={{ background: 'rgba(16,185,129,.08)',
                  border: `1px solid rgba(16,185,129,.3)`,
                  borderLeft: '3px solid #10b981', borderRadius: 8, padding: '12px 14px' }}>
                  <div style={{ display: 'flex', justifyContent: 'space-between',
                    alignItems: 'center' }}>
                    <span style={{ color: '#10b981', fontSize: 12, fontWeight: 700 }}>
                      ✓ 已迁移
                    </span>
                    <span style={{ color: '#71717a', fontSize: 11 }}>
                      {match.duration?.toFixed(1)}s
                    </span>
                  </div>
                  <div style={{ color: '#fafafa', fontSize: 13, marginTop: 4 }}>{match.label}</div>
                  {match.sourceClips && (
                    <div style={{ color: '#71717a', fontSize: 11, marginTop: 4 }}>
                      {match.sourceClips.map((c: any, i: number) => (
                        <div key={i}>📽 {c.content?.slice(0, 40)}…</div>
                      ))}
                    </div>
                  )}
                  {match._note && (
                    <div style={{ color: '#fbbf24', fontSize: 10, marginTop: 3 }}>
                      ⚡ {match._note}
                    </div>
                  )}
                </div>
              )}
            </div>
          )
        })}
      </div>

      {/* summary */}
      <div style={{ display: 'flex', gap: 12, flexWrap: 'wrap', marginTop: 4 }}>
        <StatBadge label="完整迁移" value="2 / 6" sub="段" />
        <StatBadge label="字幕补全" value="1 / 6" sub="段" />
        <StatBadge label="GAP缺口" value="3 / 6" sub="段" />
        <StatBadge label="素材覆盖率" value="50%" sub="warmth+nostalgic" />
      </div>
    </div>
  )
}

// ─── Tab 3: Gap 识别 + Wan T2V 补全 ──────────────────────────────────────────
interface T2VGap {
  id: string; label: string; segment: string; output: string
  elementId: string; placeholder: string; prompt: string
  generated: boolean; sizeMB: number
}

function GapTab() {
  const missing = (hnyData as any).missingSegments as any[]
  const [t2vGaps,    setT2vGaps]    = useState<T2VGap[]>([])
  const [t2vLoading, setT2vLoading] = useState(true)
  const [polling,    setPolling]    = useState(false)

  // 拉取生成状态
  const fetchStatus = async () => {
    try {
      const res  = await fetch('/api/t2v')
      const data = await res.json()
      setT2vGaps(data.gaps ?? [])
    } catch { /* ignore */ } finally {
      setT2vLoading(false)
    }
  }

  useEffect(() => { fetchStatus() }, [])

  // 生成完成前每 15s 自动刷新一次
  useEffect(() => {
    if (!polling) return
    const id = setInterval(fetchStatus, 15_000)
    return () => clearInterval(id)
  }, [polling])

  const generatedCount = t2vGaps.filter(g => g.generated).length
  const allDone        = t2vGaps.length > 0 && generatedCount === t2vGaps.length

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 24 }}>

      {/* 原理说明 */}
      <div style={{ background: 'rgba(251,191,36,.08)', border: '1px solid rgba(251,191,36,.3)',
        borderRadius: 10, padding: '14px 18px' }}>
        <p style={{ color: '#fbbf24', fontSize: 13, margin: 0 }}>
          <strong>Gap 识别原理：</strong>
          将样例结构的 6 个槽位与新内容素材逐一匹配，
          标记无法直接填充的位置为 GAP，并通过 Wan 2.7 T2V 生成定制素材补全。
        </p>
      </div>

      {/* gap cards */}
      {missing.map(m => {
        const c = EMOTION_COLOR[m.emotion] ?? '#ef4444'
        return (
          <div key={m.id} style={{ background: 'rgba(239,68,68,.06)',
            border: '1px solid rgba(239,68,68,.3)', borderRadius: 12, padding: 20 }}>
            <div style={{ alignItems: 'center', display: 'flex', gap: 10, marginBottom: 12 }}>
              <div style={{ background: c + '33', border: `1px solid ${c}`,
                borderRadius: 6, color: c, fontSize: 11, fontWeight: 700,
                padding: '3px 8px', textTransform: 'uppercase' }}>{m.id}</div>
              <span style={{ color: '#fafafa', fontSize: 15, fontWeight: 600 }}>{m.label}</span>
              <span style={{ background: 'rgba(239,68,68,.2)', borderRadius: 4,
                color: '#f87171', fontSize: 10, marginLeft: 'auto', padding: '2px 8px' }}>
                ⚠ 素材缺口
              </span>
            </div>
            <div style={{ color: '#a1a1aa', fontSize: 13, lineHeight: 1.6,
              borderLeft: '3px solid rgba(239,68,68,.4)', paddingLeft: 12, marginBottom: 12 }}>
              {m.description}
            </div>
            <div style={{ background: 'rgba(16,185,129,.1)', border: '1px solid rgba(16,185,129,.3)',
              borderRadius: 8, padding: '10px 14px' }}>
              <div style={{ color: '#10b981', fontSize: 11, fontWeight: 700, marginBottom: 4 }}>
                💡 补全建议
              </div>
              <div style={{ color: '#d1fae5', fontSize: 12, lineHeight: 1.6 }}>{m.suggestion}</div>
            </div>
            <div style={{ color: '#71717a', fontSize: 11, marginTop: 10 }}>
              情绪：{EMOTION_ZH[m.emotion]} · 节奏密度：{BEAT_ZH[m.beatDensity]}
            </div>
          </div>
        )
      })}

      {/* ── Wan 2.7 T2V 补全面板 ── */}
      <div style={{ background: 'rgba(99,102,241,.06)', border: '1px solid rgba(99,102,241,.35)',
        borderRadius: 14, padding: 20 }}>

        {/* 标题栏 */}
        <div style={{ alignItems: 'center', display: 'flex', gap: 12, marginBottom: 16 }}>
          <div style={{ fontSize: 22 }}>🎬</div>
          <div>
            <div style={{ color: '#fafafa', fontSize: 15, fontWeight: 700 }}>
              Wan 2.7 T2V · Gap 自动补全
            </div>
            <div style={{ color: '#71717a', fontSize: 11, marginTop: 2 }}>
              阿里云 DashScope · 4 个 Gap 位置 · 并发生成 · 自动集成进 HyperFrames
            </div>
          </div>
          {/* 总进度徽章 */}
          <div style={{ marginLeft: 'auto', textAlign: 'right' }}>
            <div style={{
              background: allDone ? 'rgba(16,185,129,.2)' : 'rgba(99,102,241,.2)',
              border: `1px solid ${allDone ? '#10b981' : '#6366f1'}`,
              borderRadius: 8, color: allDone ? '#6ee7b7' : '#a5b4fc',
              fontSize: 12, fontWeight: 700, padding: '4px 12px'
            }}>
              {t2vLoading ? '检测中…' : `${generatedCount} / ${t2vGaps.length} 已生成`}
            </div>
          </div>
        </div>

        {/* Gap 状态卡片列表 */}
        <div style={{ display: 'flex', flexDirection: 'column', gap: 10, marginBottom: 16 }}>
          {t2vLoading
            ? <div style={{ color: '#52525b', fontSize: 13, textAlign: 'center', padding: 16 }}>
                检测生成状态…
              </div>
            : t2vGaps.map(g => (
              <div key={g.id} style={{
                alignItems: 'flex-start', display: 'flex', gap: 12,
                background: g.generated ? 'rgba(16,185,129,.08)' : 'rgba(255,255,255,.03)',
                border: `1px solid ${g.generated ? 'rgba(16,185,129,.3)' : 'rgba(255,255,255,.1)'}`,
                borderRadius: 10, padding: '12px 14px',
              }}>
                {/* 状态图标 */}
                <div style={{ fontSize: 18, marginTop: 2, flexShrink: 0 }}>
                  {g.generated ? '✅' : '⏳'}
                </div>
                {/* 内容 */}
                <div style={{ flex: 1, minWidth: 0 }}>
                  <div style={{ alignItems: 'center', display: 'flex', gap: 8, marginBottom: 4 }}>
                    <span style={{ color: '#fafafa', fontSize: 13, fontWeight: 600 }}>
                      {g.label}
                    </span>
                    <span style={{ color: '#52525b', fontSize: 10 }}>{g.segment}</span>
                    {g.generated && (
                      <span style={{ color: '#6ee7b7', fontSize: 10, marginLeft: 'auto' }}>
                        {g.sizeMB} MB · {g.output}
                      </span>
                    )}
                  </div>
                  <div style={{ color: '#71717a', fontSize: 11, lineHeight: 1.5,
                    fontFamily: 'monospace', background: 'rgba(0,0,0,.25)',
                    borderRadius: 4, padding: '4px 8px',
                    overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                    {g.prompt}
                  </div>
                  <div style={{ color: '#52525b', fontSize: 10, marginTop: 4 }}>
                    id={g.elementId} · 占位素材: {g.placeholder} → <strong style={{ color: '#a5b4fc' }}>{g.output}</strong>
                  </div>
                </div>
              </div>
            ))
          }
        </div>

        {/* 运行命令 */}
        <div style={{ background: 'rgba(0,0,0,.4)', borderRadius: 8, padding: '10px 14px',
          marginBottom: 14, fontFamily: 'monospace', fontSize: 12, color: '#a5b4fc' }}>
          <div style={{ color: '#52525b', fontSize: 10, marginBottom: 4 }}>
            # 在项目根目录运行（需在 .env.local 设置 DASHSCOPE_API_KEY）
          </div>
          <div>python3 pipeline/fill_gaps.py</div>
          <div style={{ color: '#52525b', marginTop: 4 }}>
            # 仅生成指定 gap：--gaps cnt_bg cho_a cho_b cho_c
          </div>
          <div style={{ color: '#52525b' }}>
            # 跳过已存在文件：--skip-existing
          </div>
        </div>

        {/* 操作按钮 */}
        <div style={{ display: 'flex', gap: 10 }}>
          <button
            onClick={() => { fetchStatus(); setPolling(true) }}
            style={{
              flex: 1, background: 'rgba(99,102,241,.8)',
              border: '1px solid #6366f1', borderRadius: 8,
              color: '#fff', cursor: 'pointer', fontSize: 13, fontWeight: 600,
              padding: '10px 0',
            }}>
            🔄  刷新状态
          </button>
          {allDone && (
            <div style={{
              alignItems: 'center', background: 'rgba(16,185,129,.15)',
              border: '1px solid rgba(16,185,129,.4)', borderRadius: 8,
              color: '#6ee7b7', display: 'flex', fontSize: 12, fontWeight: 600,
              padding: '10px 16px',
            }}>
              ✅ 全部生成完成，成片已自动更新
            </div>
          )}
        </div>
      </div>
    </div>
  )
}

// ─── Tab 4: 成片预览 ──────────────────────────────────────────────────────────
function ResultTab() {
  const videoRef = useRef<HTMLVideoElement>(null)
  const [playing, setPlaying] = useState(false)
  const [elapsed, setElapsed] = useState(0)
  const timerRef = useRef<ReturnType<typeof setInterval> | null>(null)

  const playVideo = () => {
    const v = videoRef.current
    if (!v) return
    v.play()
    setPlaying(true)
    if (timerRef.current) clearInterval(timerRef.current)
    timerRef.current = setInterval(() => {
      setElapsed(v.currentTime)
    }, 100)
  }

  const resetVideo = () => {
    const v = videoRef.current
    if (!v) return
    v.pause()
    v.currentTime = 0
    setPlaying(false)
    setElapsed(0)
    if (timerRef.current) clearInterval(timerRef.current)
  }

  const progress = Math.min((elapsed / 47) * 100, 100)

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 24 }}>

      {/* banner */}
      <div style={{ background: 'rgba(16,185,129,.08)', border: '1px solid rgba(16,185,129,.3)',
        borderRadius: 10, padding: '14px 18px' }}>
        <p style={{ color: '#6ee7b7', fontSize: 13, margin: 0 }}>
          <strong>成片说明：</strong>
          6 段完整合成（47s）｜INTRO → COUNTDOWN → VERSE1 → CHORUS → BRIDGE → OUTRO｜
          HyperFrames 引擎 · 5 种真实素材 · Case JSON 精准卡点 · 新 BGM bgm_new.aac
        </p>
      </div>

      {/* main layout: player (9:16) + stats */}
      <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 24, alignItems: 'start' }}>

        {/* ── 9:16 成片预览播放器 ── */}
        <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
          <p style={{ color: '#a1a1aa', fontSize: 12, margin: 0 }}>
            成片预览 · 1080×1920 (9:16 抖音竖版)
          </p>

          {/* native <video> — no iframe, no GPU compositing issues */}
          <div style={{ width: 270, height: 480, margin: '0 auto',
            borderRadius: 18, overflow: 'hidden',
            border: '1px solid rgba(99,102,241,.4)',
            boxShadow: '0 0 40px rgba(99,102,241,.25)' }}>
            <video
              ref={videoRef}
              src="/video/preview.mp4"
              width={270}
              height={480}
              playsInline
              onEnded={() => { setPlaying(false); if (timerRef.current) clearInterval(timerRef.current) }}
              style={{ width: '100%', height: '100%', objectFit: 'cover', display: 'block' }}
            />
          </div>

          {/* progress bar */}
          <div style={{ background: 'rgba(255,255,255,.08)', borderRadius: 4, height: 4, overflow: 'hidden' }}>
            <div style={{ width: `${progress}%`, height: '100%',
              background: 'linear-gradient(90deg, #6366f1, #ec4899)',
              transition: 'width .1s linear' }} />
          </div>
          <div style={{ display: 'flex', justifyContent: 'space-between',
            color: '#71717a', fontSize: 11 }}>
            <span>{elapsed.toFixed(1)}s</span><span>47.0s</span>
          </div>

          {/* controls */}
          <div style={{ display: 'flex', gap: 10 }}>
            <button onClick={playVideo} disabled={playing} style={{
              flex: 1,
              background: playing ? 'rgba(99,102,241,.2)' : 'rgba(99,102,241,.85)',
              border: '1px solid #6366f1', borderRadius: 8, color: '#fff',
              cursor: playing ? 'not-allowed' : 'pointer',
              fontSize: 13, fontWeight: 600, padding: '10px 0' }}>
              {playing ? '▶ 播放中…' : '▶  播放合成'}
            </button>
            <button onClick={resetVideo} style={{
              background: 'rgba(255,255,255,.05)', border: '1px solid rgba(255,255,255,.15)',
              borderRadius: 8, color: '#a1a1aa', cursor: 'pointer',
              fontSize: 13, padding: '10px 18px' }}>
              ↺
            </button>
          </div>
        </div>

        {/* ── 右侧：对比数据 + 素材追踪 ── */}
        <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>

          {/* 对比表 */}
          <div>
            <p style={{ color: '#a1a1aa', fontSize: 12, marginBottom: 8 }}>样例 vs 迁移成片 对比</p>
            <div style={{ borderRadius: 10, overflow: 'hidden', border: '1px solid rgba(255,255,255,.1)' }}>
              {([
                ['指标',      '样例 Case.mp4',          '迁移成片 2027.mp4'],
                ['总时长',    '49 s',                    '47 s'],
                ['镜头数',    '33 自动 / 27 手工',       '29 镜（Case JSON 精准卡点）'],
                ['平均镜长',  '1.49 s',                  '1.62 s'],
                ['段落数',    '6 段',                    '6 段（100% 覆盖）'],
                ['BGM',       'case_bgm.aac',            'bgm_new.aac (56.7s)'],
                ['素材来源',  '抖音爆款混剪',            '5种真实 sample 片段'],
                ['渲染方式',  '剪辑软件',                'HyperFrames HTML+GSAP'],
              ] as string[][]).map(([label, a, b], i) => (
                <div key={i} style={{
                  alignItems: 'center',
                  background: i === 0 ? 'rgba(255,255,255,.07)' : (i % 2 === 0 ? 'rgba(255,255,255,.02)' : 'transparent'),
                  display: 'grid', gridTemplateColumns: '1fr 1fr 1fr',
                  borderBottom: i < 7 ? '1px solid rgba(255,255,255,.07)' : 'none',
                  padding: '8px 12px',
                }}>
                  <span style={{ color: i === 0 ? '#a1a1aa' : '#71717a', fontSize: 11, fontWeight: i === 0 ? 600 : 400 }}>{label}</span>
                  <span style={{ color: i === 0 ? '#a1a1aa' : '#d4d4d8', fontSize: 12, fontWeight: i === 0 ? 600 : 400 }}>{a}</span>
                  <span style={{ color: i === 0 ? '#a1a1aa' : '#6ee7b7', fontSize: 12, fontWeight: i === 0 ? 600 : 400 }}>{b}</span>
                </div>
              ))}
            </div>
          </div>

          {/* 素材追踪卡 */}
          <div>
            <p style={{ color: '#a1a1aa', fontSize: 12, marginBottom: 8 }}>素材 → 段落 映射</p>
            <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
              {[
                { clip: 'clip_cinematic', seg: 'COUNTDOWN bg + BRIDGE', dur: '20.2s', color: '#8b5cf6', note: '暗烛光走廊+烟花' },
                { clip: 'clip_wishes',    seg: 'VERSE1 (9 shots)',       dur: '12.1s', color: '#f59e0b', note: '电影 HNY 台词混剪' },
                { clip: 'clip_wish1',     seg: 'CHORUS-A',               dur: '2.2s',  color: '#ec4899', note: '西装男祝语' },
                { clip: 'clip_wish2',     seg: 'CHORUS-B',               dur: '1.6s',  color: '#ec4899', note: '开心女生' },
                { clip: 'clip_wish3',     seg: 'CHORUS-C',               dur: '1.2s',  color: '#ec4899', note: '古装女' },
              ].map(item => (
                <div key={item.clip} style={{
                  alignItems: 'center', display: 'grid', gridTemplateColumns: '9fr 6fr 3fr',
                  background: 'rgba(255,255,255,.03)', borderRadius: 7,
                  border: `1px solid ${item.color}33`,
                  padding: '8px 12px', gap: 8,
                }}>
                  <div>
                    <span style={{ color: item.color, fontSize: 12, fontWeight: 700 }}>{item.clip}</span>
                    <span style={{ color: '#52525b', fontSize: 11, marginLeft: 6 }}>{item.note}</span>
                  </div>
                  <span style={{ color: '#71717a', fontSize: 11 }}>{item.seg}</span>
                  <span style={{ color: '#a1a1aa', fontSize: 11, textAlign: 'right' }}>{item.dur}</span>
                </div>
              ))}
            </div>
          </div>

          {/* Gap 提示 */}
          <div style={{ background: 'rgba(234,88,12,.07)', border: '1px solid rgba(234,88,12,.25)',
            borderRadius: 8, padding: '10px 14px' }}>
            <p style={{ color: '#fb923c', fontSize: 12, margin: 0, fontWeight: 600, marginBottom: 4 }}>
              🟡 12 个 Gap 待 WAN T2V 补全
            </p>
            <p style={{ color: '#71717a', fontSize: 11, margin: 0, lineHeight: 1.5 }}>
              5 个 countdown 背景（派对/爆炸粒子）· 2 个 verse1 视觉风格（动漫/盖茨比）·
              5 个 bridge 暖调（金色许愿/摇滚现场）— prompts 已就绪，等待有效 API key 后自动填充
            </p>
          </div>
        </div>
      </div>
    </div>
  )
}

// ─── main page ────────────────────────────────────────────────────────────────
export default function Home() {
  const [tab, setTab] = useState<Tab>('decompose')

  const tabs: { id: Tab; label: string; badge?: string }[] = [
    { id: 'decompose', label: '样例拆解' },
    { id: 'migrate',   label: '结构迁移' },
    { id: 'gap',       label: 'Gap 识别', badge: '3' },
    { id: 'result',    label: '成片预览' },
  ]

  return (
    <main style={{ maxWidth: 960, margin: '0 auto', padding: '24px 20px 60px' }}>
      {/* header */}
      <div style={{ marginBottom: 28 }}>
        <p style={{ color: '#c4b5fd', fontSize: 11, fontWeight: 700,
          letterSpacing: 3, margin: '0 0 6px', textTransform: 'uppercase' }}>
          ByteDance 工程训练营 · 剪辑类
        </p>
        <h1 style={{ fontSize: 'clamp(22px, 4vw, 36px)', lineHeight: 1.15,
          margin: '0 0 8px', fontWeight: 800 }}>
          爆款结构迁移引擎
        </h1>
        <p style={{ color: '#a1a1aa', fontSize: 14, margin: 0 }}>
          样例拆解 &nbsp;→&nbsp; 结构迁移 &nbsp;→&nbsp; Gap 识别 &nbsp;→&nbsp; 视频重组
        </p>
      </div>

      {/* tab nav */}
      <div style={{ borderBottom: '1px solid rgba(255,255,255,.1)',
        display: 'flex', gap: 4, marginBottom: 28 }}>
        {tabs.map(t => (
          <button key={t.id} onClick={() => setTab(t.id)} style={{
            alignItems: 'center', background: 'none', border: 'none',
            borderBottom: tab === t.id ? '2px solid #6366f1' : '2px solid transparent',
            color: tab === t.id ? '#a5b4fc' : '#71717a', cursor: 'pointer',
            display: 'flex', fontSize: 14, fontWeight: tab === t.id ? 600 : 400,
            gap: 6, marginBottom: -1, padding: '10px 16px', transition: 'all .15s',
          }}>
            {t.label}
            {t.badge && (
              <span style={{ background: '#ef4444', borderRadius: '999px',
                color: '#fff', fontSize: 10, fontWeight: 700,
                minWidth: 18, padding: '1px 5px', textAlign: 'center' }}>
                {t.badge}
              </span>
            )}
          </button>
        ))}
      </div>

      {/* tab content */}
      {tab === 'decompose' && <DecomposeTab />}
      {tab === 'migrate'   && <MigrateTab />}
      {tab === 'gap'       && <GapTab />}
      {tab === 'result'    && <ResultTab />}
    </main>
  )
}
