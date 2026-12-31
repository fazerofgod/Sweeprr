import { expect, test } from 'vitest'
import { searchTitle, shortTitle, type CardData } from './Card'
import { folderCount, inPile, insertByIndex } from './folder'

const ep = (index: number, season = 's1'): CardData => ({
  id: `e${index}`,
  kind: 'episode',
  library: 'series',
  title: `Série — Le retour — S05E0${index} · Titre — bis`,
  year: null,
  size_bytes: 1,
  meta: { season_id: season, index },
})
const film: CardData = { id: 'f', kind: 'movie', library: 'films', title: 'Film — 2', year: 2000, size_bytes: 1, meta: {} }

test('short title and search title', () => {
  expect(shortTitle(ep(1))).toBe('S05E01 · Titre — bis')
  expect(shortTitle(film)).toBe('Film — 2')
  expect(searchTitle(ep(1))).toBe('Série — Le retour')
  expect(searchTitle(film)).toBe('Film — 2')
})

test('an episode returns to its original place', () => {
  const ids = (cards: CardData[]) => cards.map((c) => c.id)
  expect(ids(insertByIndex([ep(1), ep(3)], ep(2)))).toEqual(['e1', 'e2', 'e3'])
  expect(ids(insertByIndex([ep(1)], ep(3)))).toEqual(['e1', 'e3'])
  expect(ids(insertByIndex([ep(1), ep(2)], ep(1)))).toEqual(['e1', 'e2'])
})

test('pile membership', () => {
  expect(inPile(ep(1), 'series', 's1')).toBe(true)
  expect(inPile(ep(1, 's2'), 'series', 's1')).toBe(false)
  expect(inPile(film, 'all', 's1')).toBe(false)
  expect(inPile(ep(1), 'all')).toBe(false)
  expect(inPile(ep(1), 'series')).toBe(false)
  expect(inPile(film, 'films')).toBe(true)
  expect(inPile(film, 'duplicates')).toBe(false)
})

test('folder counter', () => {
  expect(folderCount(12, 11)).toBe('2 / 12')
  expect(folderCount(12, 0)).toBe('Fini')
})
