import { expect, test } from 'vitest'
import { formatDuration } from './duration'

test('remaining time', () => {
  expect(formatDuration(0)).toBe("moins d'une minute")
  expect(formatDuration(59)).toBe("moins d'une minute")
  expect(formatDuration(34 * 60 + 20)).toBe('34min')
  expect(formatDuration(3600 + 5 * 60)).toBe('1h05min')
  expect(formatDuration(4 * 3600 + 34 * 60)).toBe('4h34min')
})
