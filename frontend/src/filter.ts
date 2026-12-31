import { LIBRARIES, langs, type CardData } from './Card'

const plain = (s: string) => s.normalize('NFD').replace(/\p{M}/gu, '').toLowerCase()

/** List search: every word of the query must appear somewhere in what is known about the card. */
export function matches(card: CardData, query: string) {
  const m = card.meta
  const res = m.resolution
  const text = plain(
    [
      card.title,
      card.year,
      m.saga,
      m.studio,
      m.codec,
      res,
      res && /^\d+$/.test(res) && `${res}p`,
      langs(m),
      ...(m.audio_langs ?? []),
      ...(m.subtitle_langs ?? []),
      m.audio_langs?.includes('fra') && 'VF',
      LIBRARIES[card.library],
      card.path,
    ]
      .filter(Boolean)
      .join(' '),
  )
  return plain(query)
    .split(/\s+/)
    .every((word) => text.includes(word))
}
