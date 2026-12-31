/**
 * "Réduire": pick a sensible HEVC target per file, then let the user nudge it (Moins / Plus).
 * Video: ideal bitrate from resolution and source codec, never above the source.
 * Audio: kept as is, except heavy tracks (DTS, TrueHD, FLAC…) compressed to AAC.
 */

export type Reduction = { level: number; video_kbps?: number | null }
export const IDEAL: Reduction = { level: 0 }

export const LEVELS: Record<number, { label: string; factor: number; note: string; tone: 'ok' | 'warn' | 'bad' }> = {
  [-2]: { label: 'Très léger', factor: 0.6, note: 'Perte visible sur grand écran, correct sur téléphone ou tablette', tone: 'bad' },
  [-1]: { label: 'Léger', factor: 0.8, note: 'Très bonne qualité, légère perte sur les scènes sombres ou rapides', tone: 'warn' },
  0: { label: 'Idéal', factor: 1, note: 'Aucune différence visible sur une TV', tone: 'ok' },
  1: { label: 'Haute qualité', factor: 1.25, note: "Identique à l'original, même sur grand écran", tone: 'ok' },
  2: { label: 'Qualité max', factor: 1.6, note: 'Transparent, mais gain plus faible', tone: 'ok' },
}

export type Track = { lang?: string | null; codec?: string | null; channels?: number | null; bitrate?: number | null }
type Estimable = {
  kind: string
  size_bytes: number
  meta: {
    codec?: string
    resolution?: string
    duration_ms?: number | null
    audio_tracks?: Track[]
    bitrate?: number | null
    video_bitrate?: number | null
  }
}
export type Estimate = {
  before: number
  after: number
  videoKbpsBefore: number
  videoKbpsAfter: number
  audioBefore: number
  audioAfter: number
  worthIt: boolean
}

const BYTES_PER_KBPS_S = 125 // 1 kb/s during 1 s = 1000 bits = 125 bytes

/** Typical bitrate when Plex does not report one (kb/s). */
export function trackKbps(t: Track) {
  if (t.bitrate) return t.bitrate
  const multi = (t.channels ?? 2) > 2
  const typical: Record<string, number> = { dca: 1509, dts: 1509, truehd: 3000, eac3: 640, flac: 900, mp3: 192, opus: 128 }
  const codec = t.codec?.toLowerCase() ?? ''
  if (codec in typical) return typical[codec]
  if (codec === 'ac3') return multi ? 448 : 192
  return multi ? 384 : 160 // AAC and others
}

/** Audio after: tracks above 640 kb/s (lossless, DTS) become AAC, the rest is copied untouched. */
export const trackKbpsAfter = (t: Track) => {
  const kbps = trackKbps(t)
  return kbps > 640 ? ((t.channels ?? 2) > 2 ? 384 : 160) : kbps
}

// HEVC caps (kb/s) and share of the source bitrate kept, measured on the NAS hardware encoder (hevc_vaapi, DS918+):
// 1080p H.264 at ~3 Mb/s keeps SSIM 0.975 at x0.8 and drops to 0.967 at x0.6, so a hardware encode needs more than x265.
const TABLE: [number, number][] = [
  [1080, 4500],
  [720, 2500],
  [0, 1200],
]
const EFFICIENCY: Record<string, number> = { h264: 0.8, mpeg4: 0.7, msmpeg4v3: 0.7, vc1: 0.8, mpeg2video: 0.6, hevc: 1 }

const height = (r?: string) => (r === '4k' ? 2160 : Number.parseInt(r ?? '', 10) || 480)

export function estimate(card: Estimable, r: Reduction = IDEAL): Estimate | null {
  const m = card.meta
  const codec = m.codec?.toLowerCase()
  const seconds = (m.duration_ms ?? 0) / 1000
  if (card.kind !== 'movie' && card.kind !== 'season' && card.kind !== 'episode') return null
  if (!codec || codec === 'av1' || card.size_bytes <= 0 || seconds <= 0) return null
  // The NAS iGPU (Apollo Lake) has no 10-bit HEVC encoder: 4K HDR would lose its HDR.
  if (height(m.resolution) >= 2160) return null

  const tracks = m.audio_tracks ?? []
  // Missing track bitrate: total minus video is exact when Plex has both, else a typical value per codec.
  const audioKbps =
    tracks.some((t) => !t.bitrate) && m.bitrate && m.video_bitrate && m.bitrate > m.video_bitrate
      ? m.bitrate - m.video_bitrate
      : tracks.reduce((a, t) => a + trackKbps(t), 0)
  const audioBefore = Math.min(audioKbps * BYTES_PER_KBPS_S * seconds, card.size_bytes * 0.5)
  const audioAfter = tracks.some((t) => trackKbps(t) > 640) ? tracks.reduce((a, t) => a + trackKbpsAfter(t), 0) * BYTES_PER_KBPS_S * seconds : audioBefore

  const videoKbpsBefore = (card.size_bytes - audioBefore) / BYTES_PER_KBPS_S / seconds
  const tableKbps = TABLE.find(([h]) => height(m.resolution) >= h)![1]
  const ideal = Math.min(tableKbps, videoKbpsBefore * (EFFICIENCY[codec] ?? 0.8))
  const videoKbpsAfter = r.video_kbps ?? Math.round(Math.min(ideal * LEVELS[r.level].factor, videoKbpsBefore * 0.95))

  const after = videoKbpsAfter * BYTES_PER_KBPS_S * seconds + audioAfter
  return {
    before: card.size_bytes,
    after,
    videoKbpsBefore,
    videoKbpsAfter,
    audioBefore,
    audioAfter,
    worthIt: after < card.size_bytes * 0.9, // under 10 % saved: not worth an encode
  }
}

export const estimateBytes = (card: Estimable, r?: Reduction) => estimate(card, r)?.after ?? null

/** What gets queued: the level and its resolved bitrate, so the encoder gets concrete numbers. */
export const resolve = (card: Estimable, level: number): Reduction => ({ level, video_kbps: estimate(card, { level })?.videoKbpsAfter ?? null })
