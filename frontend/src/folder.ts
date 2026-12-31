import { copyCount, inSaga, type CardData } from './Card'

const inLibrary = (c: CardData, lib: string) => lib === 'all' || (lib === 'sagas' ? inSaga(c) : lib === 'duplicates' ? copyCount(c) > 0 : c.library === lib)

/** Does this card belong to the pile on screen? Inside a season folder only its episodes do; outside, episodes never do (library totals leave them out). */
export const inPile = (c: CardData, library: string, season?: string) => (season ? c.meta.season_id === season : c.kind !== 'episode' && inLibrary(c, library))

/** An episode coming back takes its original place in the season. */
export function insertByIndex(cards: CardData[], card: CardData) {
  const rest = cards.filter((c) => c.id !== card.id)
  const at = rest.findIndex((c) => (c.meta.index ?? 0) > (card.meta.index ?? 0))
  rest.splice(at < 0 ? rest.length : at, 0, card)
  return rest
}

/** Header counter inside a folder: episodes already sorted, plus the one on screen. */
export const folderCount = (total: number, left: number) => (left ? `${total - left + 1} / ${total}` : 'Fini')
