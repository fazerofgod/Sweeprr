import { expect, test } from 'vitest'
import { DEFAULTS, load } from './prefs'

test('defaults when nothing or garbage is saved', () => {
  expect(load(null)).toEqual(DEFAULTS)
  expect(load('{not json')).toEqual(DEFAULTS)
})

test('keeps valid values, repairs wrong ones', () => {
  const s = load(JSON.stringify({ nav: 'tabs', gauge: false, sort: 'nope', defaultLevel: 7, haptics: 'yes', extra: 1 }))
  expect(s.nav).toBe('tabs')
  expect(s.gauge).toBe(false)
  expect(s.sort).toBe('smart')
  expect(s.defaultLevel).toBe(2)
  expect(s.haptics).toBe(true)
  expect('extra' in s).toBe(false)
})

test('lefty and minimum size', () => {
  expect(load(JSON.stringify({ lefty: true, minSize: 5 }))).toMatchObject({ lefty: true, minSize: 5 })
  expect(load(JSON.stringify({ minSize: 3 })).minSize).toBe(0) // only the offered choices
})

test('swipe in the list: on by default, wrong values ignored', () => {
  expect(load(null).listSwipe).toBe(true)
  expect(load(JSON.stringify({ listSwipe: false })).listSwipe).toBe(false)
  expect(load(JSON.stringify({ listSwipe: 'no' })).listSwipe).toBe(true)
})
