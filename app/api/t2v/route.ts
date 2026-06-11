import { NextResponse } from 'next/server'
import fs from 'fs'
import path from 'path'

// Gap definitions mirrored from pipeline/fill_gaps.py
const GAPS = [
  {
    id:         'cnt_bg',
    label:      'COUNTDOWN 背景',
    segment:    '3.7→11.0s',
    output:     'gen_cnt_bg.mp4',
    elementId:  'cnt-video-bg',
    placeholder: 'clip_cinematic.mp4',
    prompt:     'Cinematic new year countdown celebration, euphoric crowd in slow motion, golden confetti and glitter raining from above, warm bokeh lights, vertical 9:16, cinematic quality',
  },
  {
    id:         'cho_a',
    label:      'CHORUS-A 快切',
    segment:    '21.8→22.4s (0.67s)',
    output:     'gen_cho_a.mp4',
    elementId:  'cho-a',
    placeholder: 'four2.mp4',
    prompt:     'Extreme close-up fireworks explosion, brilliant gold and silver sparks, black sky, vertical 9:16, ultra slow motion, cinematic',
  },
  {
    id:         'cho_b',
    label:      'CHORUS-B 快切',
    segment:    '22.4→23.2s (0.73s)',
    output:     'gen_cho_b.mp4',
    elementId:  'cho-b',
    placeholder: 'five.mp4',
    prompt:     'Young crowd at new year party, hands raised, colorful confetti burst, euphoric energy, vertical 9:16, cinematic shot',
  },
  {
    id:         'cho_c',
    label:      'CHORUS-C 快切',
    segment:    '23.2→23.9s (0.73s)',
    output:     'gen_cho_c.mp4',
    elementId:  'cho-c',
    placeholder: 'one.mp4',
    prompt:     'Champagne bottle popping in slow motion, golden liquid and bubbles flying, warm backlit glow, vertical 9:16, cinematic close-up',
  },
]

const PUBLIC_VIDEO = path.join(process.cwd(), 'public', 'video')

// GET /api/t2v — return status of each gap (generated or pending)
export async function GET() {
  const status = GAPS.map(gap => {
    const filePath = path.join(PUBLIC_VIDEO, gap.output)
    const generated = fs.existsSync(filePath)
    const sizeBytes = generated ? fs.statSync(filePath).size : 0
    return {
      ...gap,
      generated,
      sizeMB: generated ? +(sizeBytes / 1_000_000).toFixed(1) : 0,
    }
  })

  const generatedCount = status.filter(g => g.generated).length
  return NextResponse.json({ gaps: status, generatedCount, total: GAPS.length })
}
