import { Loader2, RefreshCw, Search } from 'lucide-react'
import { useEffect, useState } from 'react'
import { formatSize, langs, type CardData } from './Card'
import type { Item } from './Review'
import type { Action } from './useSwipe'

type Film = { card: CardData; action: Action | null; status: NonNullable<Item['status']> | null }

// Files already moved or being re-encoded: nothing left to choose.
const LOCKED: Partial<Record<NonNullable<Film['status']>, string>> = { quarantined: 'Déplacé', queued: 'En conversion', encoding: 'En conversion', encoded: 'Réduit' }
const CHOSEN: Record<Action, string> = { keep: 'Gardé', delete: 'À supprimer', compress: 'À réduire' }

const details = ({ year, size_bytes, meta: m }: CardData) =>
  [year, formatSize(size_bytes), m.resolution && `${m.resolution}${/^\d+$/.test(m.resolution) ? 'p' : ''}`, m.codec?.toUpperCase(), langs(m)].filter(Boolean).join(' · ')

/** Every film of a saga, already sorted ones included: open one, or look for a lighter release. */
export function Saga({ cardId, onOpen }: { cardId: string; onOpen: (card: CardData, search: boolean) => void }) {
  const [films, setFilms] = useState<Film[] | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [attempt, setAttempt] = useState(0)
  useEffect(() => {
    setError(null)
    fetch(`/api/saga/${encodeURIComponent(cardId)}`)
      .then((r) => (r.ok ? r.json() : r.json().then((e) => Promise.reject(e.detail))))
      .then(setFilms)
      .catch((e) => setError(typeof e === 'string' ? e : 'Saga indisponible (serveur injoignable)'))
  }, [cardId, attempt])

  if (error)
    return (
      <div className="flex flex-col gap-3">
        <p role="alert" className="text-xs text-rose-300 break-words">
          {error}
        </p>
        <button type="button" onClick={() => setAttempt((n) => n + 1)} className="w-full py-2.5 rounded-xl bg-zinc-800 text-sm font-medium text-zinc-100 flex items-center justify-center gap-2">
          <RefreshCw className="size-4" />
          Réessayer
        </button>
      </div>
    )
  if (!films)
    return (
      <p role="status" className="flex items-center gap-2 text-xs text-zinc-400">
        <Loader2 className="size-4 animate-spin" /> Chargement…
      </p>
    )

  return (
    <ul className="max-h-[50dvh] overflow-y-auto no-scrollbar flex flex-col gap-2">
      {films.map(({ card, action, status }) => {
        const locked = status ? LOCKED[status] : undefined
        const state = locked ?? (action && CHOSEN[action])
        return (
          <li key={card.id} className={`flex items-center gap-2 pr-2.5 rounded-xl border border-zinc-800 bg-zinc-950/70 ${locked ? 'opacity-50' : ''}`}>
            <button type="button" disabled={!!locked} onClick={() => onOpen(card, false)} className="min-w-0 flex-1 flex items-center gap-3 p-2.5 text-left rounded-xl active:opacity-60">
              <img src={`/api/thumb/${card.id}?v=clean`} alt="" loading="lazy" className="w-12 aspect-[2/3] rounded-md object-cover bg-zinc-800 shrink-0" />
              <span className="min-w-0 flex-1">
                <span className="block text-xs font-medium text-zinc-100 break-words">{card.title}</span>
                <span className="block mt-1 text-[11px] text-zinc-300 tabular-nums">{details(card)}</span>
                {state && <span className="block mt-1 text-[11px] text-zinc-400">{state}</span>}
              </span>
            </button>
            <button
              type="button"
              disabled={!!locked}
              aria-label={`Trouver plus léger : ${card.title}`}
              title="Trouver plus léger"
              onClick={() => onOpen(card, true)}
              className="size-9 shrink-0 rounded-full bg-zinc-800 border border-zinc-700 flex items-center justify-center text-emerald-300 active:scale-95"
            >
              <Search className="size-4" />
            </button>
          </li>
        )
      })}
    </ul>
  )
}
