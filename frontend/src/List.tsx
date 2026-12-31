import { ChevronLeft, Copy as CopyIcon, Info, Search, X } from 'lucide-react'
import { useEffect, useLayoutEffect, useRef, useState } from 'react'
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
  onBack?: () => void // season folder: a long pull from the top leaves it
  haptics: boolean
} & RowProps

const FIELD = 52 // px: the search field (44) and the gap under it, scrolled out of sight at rest
const NEAR = FIELD + 120 // px from the top (a block): a pull started there can still leave the folder
const ARMED = 40 // px pulled past the field: letting go leaves the folder

export function List({ cards, current, leaving, onMore, query, onQuery, done, onBack, haptics, ...row }: ListProps) {
  const box = useRef<HTMLDivElement>(null)
  const input = useRef<HTMLInputElement>(null)
  const touching = useRef(false)
  const timer = useRef(0)
  const [armed, setArmed] = useState(false)
  // Only on opening: later changes of the current card must not move the list under the finger.
  useLayoutEffect(() => {
    const el = box.current!
    el.querySelector('[data-current]')?.scrollIntoView({ block: 'center' })
    if (!query) el.scrollTop = Math.max(el.scrollTop, FIELD)
  }, [])
  // At rest the field is either fully shown or fully tucked away.
  const settle = () => {
    window.clearTimeout(timer.current)
    timer.current = window.setTimeout(() => {
      const el = box.current
      if (!el || touching.current || el.scrollTop <= 0 || el.scrollTop >= FIELD || input.current?.value || document.activeElement === input.current) return
      const calm = matchMedia('(prefers-reduced-motion: reduce)').matches
      el.scrollTo({ top: el.scrollTop < FIELD / 2 ? 0 : FIELD, behavior: calm ? 'auto' : 'smooth' })
    }, 100)
  }
  const back = useRef(onBack)
  back.current = onBack
  const folder = !!onBack
  useEffect(() => {
    const el = box.current!
    let from: { x: number; y: number; top: number } | null = null
    let pulling = false
    let ready = false
    const pull = (px: number) => {
      el.style.setProperty('--pull', String(px))
      if (ready !== px >= ARMED) {
        ready = !ready
        setArmed(ready)
        if (ready && haptics) navigator.vibrate?.(12)
      }
    }
    const start = (e: TouchEvent) => {
      touching.current = true
      const t = e.touches[0]
      from = folder && e.touches.length === 1 && el.scrollTop <= NEAR ? { x: t.clientX, y: t.clientY, top: el.scrollTop } : null
    }
    // The browser cannot hand a scroll over to us halfway: in a folder, a pull from the top is ours from its first move.
    const move = (e: TouchEvent) => {
      if (!from) return
      const dy = e.touches[0].clientY - from.y
      if (!pulling) {
        if (dy <= 0 || dy < Math.abs(e.touches[0].clientX - from.x)) return void (from = null)
        pulling = true
        el.dataset.pulling = ''
      }
      if (e.cancelable) e.preventDefault()
      el.scrollTop = Math.max(from.top - dy, 0)
      pull(Math.min(Math.max(dy - from.top, 0) / 2, 2 * ARMED))
    }
    const end = (e: TouchEvent) => {
      touching.current = e.touches.length > 0
      const leave = ready && e.type === 'touchend'
      from = null
      pulling = false
      // Leaving: the list slides away from where the finger let it go.
      if (leave) back.current?.()
      window.setTimeout(() => {
        delete el.dataset.pulling
        pull(0)
      }, leave ? 400 : 0)
      settle()
    }
    el.addEventListener('touchstart', start, { passive: true })
    el.addEventListener('touchmove', move, { passive: false })
    el.addEventListener('touchend', end)
    el.addEventListener('touchcancel', end)
    return () => {
      window.clearTimeout(timer.current)
      el.removeEventListener('touchstart', start)
      el.removeEventListener('touchmove', move)
      el.removeEventListener('touchend', end)
      el.removeEventListener('touchcancel', end)
    }
  }, [folder, haptics])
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
        settle()
        if (el.scrollHeight - el.scrollTop - el.clientHeight < 2 * el.clientHeight) onMore()
      }}
      className="group relative h-full w-full overflow-x-hidden overflow-y-auto overscroll-contain no-scrollbar"
    >
      {folder && (
        <p
          aria-hidden
          className={`absolute inset-x-0 top-0 mx-auto w-fit h-7 px-3 rounded-full flex items-center gap-1 text-[11px] font-semibold pointer-events-none transition-colors duration-150 ${
            armed ? 'bg-white text-zinc-900' : 'bg-zinc-800 text-zinc-300'
          }`}
          style={{ opacity: 'calc((var(--pull, 0) - 12) / 20)', transform: 'translateY(calc((var(--pull, 0) - 32) * 0.5px))' }}
        >
          <ChevronLeft className="size-3.5" />
          {armed ? 'Relâche pour revenir à la saison' : 'Tire pour revenir à la saison'}
        </p>
      )}
      <div
        className="min-h-[calc(100%+52px)] group-data-pulling:transition-none transition-transform duration-[240ms] ease-[cubic-bezier(0.22,1,0.36,1)] motion-reduce:transition-none"
        style={{ transform: folder ? 'translateY(calc(var(--pull, 0) * 1px))' : undefined }}
      >
        {/* First item of the list, above its resting position: a small pull shows it. It stays in view during a search. */}
        <div className={`h-13 pb-2 ${query ? 'sticky top-0 z-10' : ''}`}>
          <div className="flex items-center gap-2 h-11 pl-3 pr-1 rounded-xl border border-zinc-700 bg-zinc-900/95 backdrop-blur shadow-lg">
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
              onBlur={settle}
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
        {!found.length && <p className="py-8 text-center text-sm text-zinc-500">{done ? 'Aucun résultat' : 'Chargement…'}</p>}
        {found.map((c) => (
          <Row key={c.id} card={c} current={c.id === current} leaving={c.id === current ? leaving : null} {...row} />
        ))}
      </div>
    </div>
  )
}

function Row({ card, current, leaving, swipe, side, onOpen, onInfo, onAct }: { card: CardData; current: boolean; leaving: Action | null } & RowProps) {
  // Taps are the buttons' own clicks, and a vertical drag is the list scrolling.
  const { offset, dragging, handlers } = useSwipe((g) => g !== 'tap' && g !== 'list' && onAct(card, side(g)))
  const x = Math.abs(offset.x) > Math.abs(offset.y) ? offset.x : 0 // a pull of the whole list is not a swipe
  const drag = preview(x, 0)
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
        transform: leaving ? `translateX(${side(leaving) === 'delete' ? '-' : ''}130%)` : `translateX(${x}px)`,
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
