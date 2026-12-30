import { expect, test } from 'vitest'
import { decide, preview } from './useSwipe'

test('tap vs drag', () => {
  expect(decide(3, 4, 0, 0)).toBe('tap')
  expect(decide(20, 0, 0, 0)).toBeNull() // small drag snaps back
})

test('direction past threshold', () => {
  expect(decide(-150, 10, 0, 0)).toBe('delete')
  expect(decide(150, -10, 0, 0)).toBe('keep')
  expect(decide(10, 150, 0, 0)).toBe('list')
  expect(decide(10, -150, 0, 0)).toBe('list') // up too
})

test('fling below threshold', () => {
  expect(decide(-40, 0, -1, 0)).toBe('delete')
  expect(decide(0, 40, 0, 1)).toBe('list')
  expect(decide(0, -40, 0, -1)).toBe('list')
  expect(decide(0, -40, 0, 1)).toBeNull() // finger coming back: cancelled
})

test('preview', () => {
  expect(preview(-95, 0)).toEqual({ action: 'delete', progress: 1 })
  expect(preview(0, 20).action).toBeNull()
  expect(preview(20, 200).action).toBeNull() // up or down opens the list: never a stamp
  expect(preview(20, -200).action).toBeNull()
  expect(preview(2, 2).action).toBeNull()
})

