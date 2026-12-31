import { expect, test } from 'vitest'
import type { CardData } from './Card'
import { matches } from './filter'

const card: CardData = {
  id: '1',
  kind: 'movie',
  library: 'films',
  title: 'Amélie Poulain',
  year: 2001,
  size_bytes: 1,
  path: '/volume2/Films/Amelie.mkv',
  meta: { saga: 'Été', studio: 'UGC', codec: 'hevc', resolution: '1080', audio_langs: ['fra'], subtitle_langs: ['eng'] },
}

test('case and accents are ignored', () => {
  expect(matches(card, 'AMELIE')).toBe(true)
  expect(matches(card, 'ete')).toBe(true)
})

test('every word must match, on any field', () => {
  expect(matches(card, '  poulain 2001 hevc ')).toBe(true)
  expect(matches(card, '1080p ugc vf eng')).toBe(true)
  expect(matches(card, '1080 films mkv')).toBe(true)
  expect(matches(card, 'poulain 2002')).toBe(false)
})

test('an empty query keeps everything', () => {
  expect(matches(card, '')).toBe(true)
})
