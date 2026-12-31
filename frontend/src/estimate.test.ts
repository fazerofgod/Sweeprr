import { expect, test } from 'vitest'
import { estimate, estimateBytes, resolve, trackKbps, trackKbpsAfter } from './estimate'

// 1000 s film
const film = (codec: string, size: number, resolution = '1080', meta = {}) => ({
  kind: 'movie',
  size_bytes: size,
  meta: { codec, resolution, duration_ms: 1e6, audio_tracks: [{ codec: 'ac3', channels: 6, bitrate: 640 }], ...meta },
})

test('heavy 1080p H.264 is capped at the ideal HEVC bitrate', () => {
  const e = estimate(film('h264', 4e9))! // ~31 Mb/s video
  expect(e.videoKbpsAfter).toBe(4500)
  expect(e.audioAfter).toBe(e.audioBefore) // 640 kb/s AC3 is copied
  expect(e.worthIt).toBe(true)
})

test('light SD H.264 loses 20 %, HEVC only above the cap, 4K skipped', () => {
  const sd = estimate(film('h264', 0.2e9, 'sd'))!
  expect(sd.videoKbpsAfter / sd.videoKbpsBefore).toBeCloseTo(0.8)
  expect(estimate(film('hevc', 0.6e9, '1080'))!.worthIt).toBe(false) // ~4.2 Mb/s HEVC: already under the cap
  expect(estimate(film('hevc', 1.5e9, '1080'))!.videoKbpsAfter).toBe(4500)
  expect(estimate(film('h264', 30e9, '4k'))).toBeNull() // no 10-bit hardware encoder
})

test('levels: Moins is lighter, Plus heavier, never above the source', () => {
  const c = film('h264', 4e9)
  const sizes = [-2, -1, 0, 1, 2].map((level) => estimateBytes(c, { level })!)
  expect([...sizes].sort((a, b) => a - b)).toEqual(sizes)
  const small = film('h264', 0.2e9, 'sd')
  const e = estimate(small, { level: 2 })!
  expect(e.videoKbpsAfter).toBeLessThanOrEqual(e.videoKbpsBefore * 0.95)
})

test('lossless audio becomes AAC, the rest is kept', () => {
  expect(trackKbpsAfter({ codec: 'truehd', channels: 8 })).toBe(384)
  expect(trackKbpsAfter({ codec: 'flac', channels: 2 })).toBe(160)
  expect(trackKbpsAfter({ codec: 'aac', channels: 2, bitrate: 128 })).toBe(128)
  const e = estimate(film('h264', 4e9, '1080', { audio_tracks: [{ codec: 'truehd', channels: 8 }] }))!
  expect(e.audioAfter).toBeLessThan(e.audioBefore)
})

test('fallbacks and refusals', () => {
  expect(trackKbps({ codec: 'aac', channels: 6 })).toBe(384)
  expect(estimate(film('av1', 1e9))).toBeNull() // already AV1
  expect(estimate({ kind: 'movie', size_bytes: 1e9, meta: { codec: 'h264' } })).toBeNull() // no duration
  expect(resolve(film('h264', 4e9), 0)).toEqual({ level: 0, video_kbps: 4500 })
})

test('an episode is estimated like a film', () => {
  const c = film('h264', 4e9)
  expect(estimate({ ...c, kind: 'episode' })).toEqual(estimate(c))
})
