import { Copy as CopyIcon, Info } from 'lucide-react'
import { useLayoutEffect, useRef } from 'react'
import { Overlay, copyCount, formatSize, type CardData } from './Card'
import { preview, useSwipe, type Action } from './useSwipe'

type RowProps = {
  swipe: boolean // swipe a block to delete or keep (setting)
  side: <T extends Action | null>(a: T) => T
  onOpen: (id: string) => void
  onInfo: (id: string) => void
  onAct: (card: CardData, a: Action) => void
}

export function List({ cards, current, leaving, onMore, ...row }: { cards: CardData[]; current: string; leaving: Action | null; onMore: () => void } & RowProps) {
  const box = useRef<HTMLDivElement>(null)
  // Only on opening: later changes of the current card must not move the list under the finger.
  useLayoutEffect(() => {
    box.current?.querySelector('[data-current]')?.scrollIntoView({ block: 'center' })
  }, [])
  return (
    <div
      ref={box}
      onScroll={(e) => {
        const el = e.currentTarget
        if (el.scrollHeight - el.scrollTop - el.clientHeight < 2 * el.clientHeight) onMore()
      }}
      className="h-full w-full flex flex-col overflow-x-hidden overflow-y-auto overscroll-contain no-scrollbar"
    >
      {cards.map((c) => (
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
          className="absolute inset-0 size-full object-cover object-[50%_20%]"
        />
        <span className="absolute inset-0 bg-gradient-to-t from-black/90 via-black/40 to-black/10" />
        <span className="absolute inset-x-0 bottom-0 p-3 pr-16 flex flex-col gap-1">
          <span className="truncate text-sm font-semibold text-white">{card.title}</span>
          <span className="flex items-center gap-2">
            <span className="text-xs font-bold tabular-nums text-zinc-200">{formatSize(card.size_bytes)}</span>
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
        aria-label={`Détails de ${card.title}`}
        className="absolute right-3 top-1/2 -translate-y-1/2 size-11 rounded-full bg-black/60 border border-white/15 backdrop-blur flex items-center justify-center text-white"
      >
        <Info className="size-4" />
      </button>
      {stamp && <Overlay card={card} action={stamp} opacity={leaving ? 1 : drag.progress} />}
    </div>
  )
}
