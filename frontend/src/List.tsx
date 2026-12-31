import { Copy as CopyIcon, Info, Search, X } from 'lucide-react'
import { useLayoutEffect, useRef, useState } from 'react'
import { Overlay, copyCount, formatSize, seasonTag, shortTitle, type CardData } from './Card'
import { matches } from './filter'
import { preview, useSwipe, type Action } from './useSwipe'

type RowProps = {
  swipe: boolean // swipe a block to delete or keep (setting)
  side: <T extends Action | null>(a: T) => T
  onOpen: (id: string) => void
  onInfo: (id: string) => void
  onAct: (card: CardData, a: Action) => void
}

type ListProps = {
  cards: CardData[]
  current: string
  leaving: Action | null
  onMore: () => void
  query: string
  onQuery: (q: string) => void
  done: boolean // every page is loaded
} & RowProps

const TOP = 80 // scrolling down past this brings the search bar in

export function List({ cards, current, leaving, onMore, query, onQuery, done, ...row }: ListProps) {
  const box = useRef<HTMLDivElement>(null)
  const input = useRef<HTMLInputElement>(null)
  const last = useRef(0)
  const [revealed, setRevealed] = useState(false)
  // Only on opening: later changes of the current card must not move the list under the finger.
  useLayoutEffect(() => {
    box.current?.querySelector('[data-current]')?.scrollIntoView({ block: 'center' })
    last.current = box.current?.scrollTop ?? 0 // that jump is not the user scrolling down
  }, [])
  const visible = revealed || query !== ''
  const found = query.trim() ? cards.filter((c) => matches(c, query)) : cards
  const type = (q: string) => {
    onQuery(q)
    if (box.current) box.current.scrollTop = 0
  }
  return (
    <div
      ref={box}
      onScroll={(e) => {
        const el = e.currentTarget
        const y = el.scrollTop
        if (y > TOP && y > last.current) setRevealed(true)
        else if (y <= 0 && !query && document.activeElement !== input.current) setRevealed(false)
        last.current = y
        if (el.scrollHeight - y - el.clientHeight < 2 * el.clientHeight) onMore()
      }}
      className="h-full w-full flex flex-col overflow-x-hidden overflow-y-auto overscroll-contain no-scrollbar"
    >
      {/* No height: the bar floats over the blocks and never shifts them. */}
      <div className="sticky top-0 z-10 h-0 shrink-0">
        <div
          inert={!visible}
          className={`flex items-center gap-2 h-11 pl-3 pr-1 rounded-xl border border-zinc-700 bg-zinc-900/95 backdrop-blur shadow-lg transition duration-[240ms] ease-[cubic-bezier(0.22,1,0.36,1)] motion-reduce:transition-none ${
            visible ? 'opacity-100 translate-y-0' : 'opacity-0 -translate-y-3 pointer-events-none'
          }`}
        >
          <Search className="size-4 shrink-0 text-zinc-400" aria-hidden />
          <input
            ref={input}
            type="text"
            inputMode="search"
            enterKeyHint="search"
            autoComplete="off"
            autoCorrect="off"
            aria-label="Rechercher dans la liste"
            placeholder="Rechercher"
            value={query}
            onChange={(e) => type(e.target.value)}
            onBlur={() => !query && (box.current?.scrollTop ?? 0) <= 0 && setRevealed(false)}
            onKeyDown={(e) => {
              // An empty field lets Escape through, which closes the list.
              if (e.key === 'Escape' && !query) return
              e.stopPropagation()
              if (e.key === 'Escape') type('')
            }}
            className="min-w-0 flex-1 bg-transparent text-base text-zinc-100 placeholder:text-zinc-500 outline-none"
          />
          {query && (
            <button
              type="button"
              aria-label="Effacer la recherche"
              onMouseDown={(e) => e.preventDefault()} // the field keeps the focus, and the phone its keyboard
              onClick={() => {
                type('')
                input.current?.focus()
              }}
              className="size-9 shrink-0 rounded-lg flex items-center justify-center text-zinc-300"
            >
              <X className="size-4" />
            </button>
          )}
        </div>
      </div>
      {query !== '' && <div className="h-13 shrink-0" />}
      {!found.length && <p className="py-8 text-center text-sm text-zinc-500">{done ? 'Aucun résultat' : 'Chargement…'}</p>}
      {found.map((c) => (
        <Row key={c.id} card={c} current={c.id === current} leaving={c.id === current ? leaving : null} {...row} />
      ))}
    </div>
  )
}

function Row({ card, current, leaving, swipe, side, onOpen, onInfo, onAct }: { card: CardData; current: boolean; leaving: Action | null } & RowProps) {
  // Taps are the buttons' own clicks, and a vertical drag is the list scrolling.
  const { offset, dragging, handlers } = useSwipe((g) => g !== 'tap' && g !== 'list' && onAct(card, side(g)))
  const drag = preview(offset.x, 0)
  const stamp = leaving ?? (swipe ? side(drag.action) : null)
  return (
    <div
      {...(swipe ? handlers : {})}
      data-current={current || undefined}
      className={`relative h-28 shrink-0 mb-2 rounded-[1.25rem] overflow-hidden touch-pan-y bg-zinc-900 border border-zinc-800 ${
        dragging ? '' : 'transition-[transform,opacity,margin] duration-[240ms] ease-[cubic-bezier(0.22,1,0.36,1)]'
      }`}
      style={{
        viewTransitionName: current ? 'poster' : undefined,
        transform: leaving ? `translateX(${side(leaving) === 'delete' ? '-' : ''}130%)` : `translateX(${offset.x}px)`,
        opacity: leaving ? 0 : 1,
        marginBottom: leaving ? '-7rem' : undefined, // the next blocks slide up instead of jumping
      }}
    >
      <button type="button" onClick={() => onOpen(card.id)} className="absolute inset-0 w-full text-left rounded-[1.25rem] -outline-offset-2">
        <img
          src={`/api/thumb/${card.id}?v=clean`}
          alt=""
          loading="lazy"
          draggable={false}
          onError={(e) => (e.currentTarget.hidden = true)}
          className={`absolute inset-0 size-full object-cover ${card.kind === 'episode' ? 'object-center' : 'object-[50%_20%]'}`}
        />
        <span className="absolute inset-0 bg-gradient-to-t from-black/90 via-black/40 to-black/10" />
        <span className="absolute inset-x-0 bottom-0 p-3 pr-16 flex flex-col gap-1">
          <span className="truncate text-sm font-semibold text-white">{shortTitle(card)}</span>
          <span className="flex flex-wrap items-center gap-x-2 gap-y-1 whitespace-nowrap">
            <span className="text-xs font-bold tabular-nums text-zinc-200">{formatSize(card.size_bytes)}</span>
            {card.kind === 'season' && (
              <span className="px-1.5 py-px rounded-full bg-black/60 border border-white/15 text-[10px] font-semibold tabular-nums text-white">{seasonTag(card)}</span>
            )}
            {copyCount(card) > 0 && (
              <span className="px-1.5 py-px rounded-full bg-sky-600/90 flex items-center gap-1 text-[10px] font-semibold text-white">
                <CopyIcon className="size-3" aria-hidden />
                Doublon
              </span>
            )}
          </span>
        </span>
      </button>
      <button
        type="button"
        onClick={() => onInfo(card.id)}
        aria-label={`Détails de ${shortTitle(card)}`}
        className="absolute right-3 top-1/2 -translate-y-1/2 size-11 rounded-full bg-black/60 border border-white/15 backdrop-blur flex items-center justify-center text-white"
      >
        <Info className="size-4" />
      </button>
      {stamp && <Overlay card={card} action={stamp} opacity={leaving ? 1 : drag.progress} />}
    </div>
  )
}
