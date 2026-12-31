import { Copy as CopyIcon, Info, Layers, ListVideo, Loader2, Play, Search } from 'lucide-react'
import { useEffect, useRef, type ReactNode } from 'react'
import type { Copy } from './Dedupe'
import { estimateBytes, type Reduction, type Track } from './estimate'
import { ReducePanel } from './Reduce'
import type { Action } from './useSwipe'

export type CardData = {
  id: string
  kind: string
  library: string
  title: string
  year: number | null
  size_bytes: number
  path?: string | null
  meta: {
    last_viewed_at?: number | null
    view_count?: number
    episode_count?: number
    imdb_rating?: number
    codec?: string
    resolution?: string
    audio_langs?: string[]
    subtitle_langs?: string[]
    vostfr?: boolean
    trailer_key?: string | null
    files?: { path: string; size: number }[]
    copies?: Copy[] // every copy of this film (two at least), empty when there is only one
    duration_ms?: number | null
    video_bitrate?: number | null
    bitrate?: number | null
    audio_tracks?: Track[]
    studio?: string | null
    saga?: string | null
    saga_count?: number
    saga_size?: number
    season_id?: string // episodes only: the season card
    index?: number // episodes only: rank in the season
  }
}

/** Saga tab: films of a saga with at least two entries in the library. */
export const inSaga = (c: CardData) => (c.meta.saga_count ?? 0) >= 2

/** Copies of the same film or season (0 when there is only one). */
export const copyCount = (c: CardData) => c.meta.copies?.length ?? 0

/** Episodes are read inside their season's folder: "S05E01 · Titre" is enough there. */
export const shortTitle = (c: CardData) => (c.kind === 'episode' ? c.title.replace(/^.*— (?=S\d+E\d+)/, '') : c.title)

/** "Saison 5", whatever Plex's language ("Season 5"); other names ("Specials") stay as they are. */
export const seasonLabel = (c: CardData) => c.title.split(' — ').pop()!.replace(/^Season (?=\d+$)/, 'Saison ')

/** "Saison 5 · 12 épisodes", for the tag on season cards. */
export const seasonTag = (c: CardData) => {
  const n = c.meta.episode_count
  return seasonLabel(c) + (n ? ` · ${n} épisode${n > 1 ? 's' : ''}` : '')
}

/** What to type in a film site's search: the series for a season or an episode. */
export const searchTitle = (c: CardData) =>
  c.kind === 'season' ? c.title.split(' — ')[0] : c.kind === 'episode' ? c.title.replace(/ — S\d+E\d+.*$/, '') : c.title

export const LIBRARIES: Record<string, string> = { all: 'Tous', films: 'Films', sagas: 'Sagas', series: 'Séries', duplicates: 'Doublons', audio: 'Audio', photos: 'Photos' }

export function formatSize(bytes: number) {
  const gb = bytes / 1e9
  return Math.abs(gb) >= 1000 ? `${(gb / 1000).toFixed(2).replace('.', ',')} To` : `${gb.toFixed(1).replace('.', ',')} Go`
}

/** Weight change of a replacement: "-4,0 Go" saved, "+1,0 Go" when the new file is heavier. */
export const delta = (savings: number) => `${savings < 0 ? '+' : '-'}${formatSize(Math.abs(savings))}`

/** The three actions on the back of a card: each brings its own accent icon. */
export const BACK_BTN =
  'w-full flex items-center gap-2 py-2.5 px-3 rounded-xl border border-zinc-700 bg-zinc-800 text-left text-xs font-medium text-zinc-100 transition duration-200 ease-[cubic-bezier(0.22,1,0.36,1)] motion-reduce:transition-none hover:bg-zinc-700 hover:border-zinc-600 active:scale-[0.98] active:bg-zinc-700 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-zinc-300 disabled:pointer-events-none disabled:text-zinc-400'

const lastViewed = (m: CardData['meta']) =>
  m.last_viewed_at
    ? `${new Date(m.last_viewed_at * 1000).toLocaleDateString('fr-FR', { day: 'numeric', month: 'short', year: 'numeric' })} · ${m.view_count}×`
    : 'Jamais vu'

export const langs = (m: CardData['meta']) =>
  m.vostfr ? 'VOSTFR' : [m.audio_langs?.join('/'), m.subtitle_langs?.length && `ST ${m.subtitle_langs.join('/')}`].filter(Boolean).join(' · ')

type Extra = {
  onTrailer: () => void
  onReduce: (r: Reduction) => void
  onDetails: () => void
  onDedupe: () => void
  onLighter: () => void
  onSaga: () => void
  onEpisodes: () => void
  loadingEpisodes: boolean
  sorted: number // episodes of this season that already have a choice
  searching: boolean // looking for lighter releases (~30 s)
  controls: ReactNode
  raised: boolean
  level?: number
  reduceOpen: boolean
  onOpenReduce: () => void
}

// "/volume2/Films/x.avi" -> "Films/x.avi": share-relative, as seen in File Station / SMB.
export const relPath = (p?: string | null) => (p ?? '').replace(/^\/volume\d+\//, '')

function Files({ card }: { card: CardData }) {
  const files = card.meta.files ?? []
  if (!files.length) return null
  const shown = card.kind === 'season' ? [] : files.slice(0, 3)
  return (
    <div className="mt-3 space-y-1.5">
      {card.kind === 'season' ? (
        <FileRow path={`${relPath(card.path)}/`} size={`${files.length} fichiers`} />
      ) : (
        <>
          {shown.map((f) => (
            <FileRow key={f.path} path={relPath(f.path)} size={formatSize(f.size)} />
          ))}
          {files.length > shown.length && <p className="text-[10px] text-zinc-500">+ {files.length - shown.length} autre(s)</p>}
        </>
      )}
    </div>
  )
}

const FileRow = ({ path, size }: { path: string; size: string }) => (
  <div className="p-2 rounded-lg bg-zinc-950/70 border border-zinc-800 text-[10px] leading-snug">
    <span className="break-all font-mono text-zinc-200">{path}</span>
    <span className="text-zinc-500 tabular-nums"> · {size}</span>
  </div>
)

function Back({ card, onTrailer, onReduce, onDedupe, onLighter, onSaga, onEpisodes, loadingEpisodes, sorted, searching, level, reduceOpen, onOpenReduce }: { card: CardData } & Omit<Extra, 'onDetails' | 'controls' | 'raised'>) {
  const m = card.meta
  const q = encodeURIComponent(searchTitle(card))
  // Sliding down closes the card, but only from the top of the content; further down it scrolls. The browser would take
  // that drag for a scroll and cancel the swipe: refused by hand, as Safari has no touch-action for one direction.
  const box = useRef<HTMLDivElement>(null)
  useEffect(() => {
    const el = box.current!
    let from: number | null = null
    const start = (e: TouchEvent) => {
      from = el.scrollTop <= 0 && e.touches.length === 1 && !(e.target as Element).closest('a, input, select') ? e.touches[0].clientY : null
    }
    const move = (e: TouchEvent) => {
      if (from === null) return
      const dy = e.touches[0].clientY - from
      if (dy < 0) from = null
      else if (dy > 0 && e.cancelable) e.preventDefault()
    }
    el.addEventListener('touchstart', start, { passive: true })
    el.addEventListener('touchmove', move, { passive: false })
    return () => {
      el.removeEventListener('touchstart', start)
      el.removeEventListener('touchmove', move)
    }
  }, [])
  return (
    <div
      ref={box}
      className="size-full bg-zinc-900 border border-zinc-700/90 rounded-[1.25rem] p-4 flex flex-col justify-between overflow-y-auto overscroll-none touch-pan-y"
    >
      <div>
        <div className="flex items-start justify-between gap-2">
          <div className="min-w-0 flex-1">
            <span className="text-[10px] uppercase tracking-wider text-zinc-400 font-semibold">
              {[LIBRARIES[card.library], card.year].filter(Boolean).join(' • ')}
            </span>
            <h2 className="text-lg font-bold text-white leading-tight mt-0.5 break-words">{card.title}</h2>
            {card.kind === 'season' && <p className="text-xs text-zinc-400 mt-0.5">{m.episode_count} épisodes</p>}
            {m.studio && <p className="text-[11px] text-zinc-500 mt-0.5">{m.studio}</p>}
          </div>
          <div className="flex flex-col items-end gap-1.5 shrink-0 max-w-[45%]">
            {m.imdb_rating != null && (
              <span className="px-1.5 py-0.5 rounded-md bg-amber-500/15 border border-amber-500/30 text-amber-300 text-[10px] font-bold tabular-nums">
                ★ {m.imdb_rating}
              </span>
            )}
            <div className="flex flex-wrap justify-end gap-1">
              {[m.resolution && `${m.resolution}${/^\d+$/.test(m.resolution) ? 'p' : ''}`, m.codec?.toUpperCase(), langs(m)]
                .filter(Boolean)
                .map((t) => (
                  <span key={t as string} className="px-1.5 py-px rounded bg-zinc-800 text-[9.5px] text-zinc-300 text-right wrap-anywhere">
                    {t}
                  </span>
                ))}
            </div>
          </div>
        </div>

        <div className="grid grid-cols-2 gap-2 mt-3">
          <div className="p-2.5 rounded-xl bg-zinc-950/70 border border-zinc-800">
            <span className="text-[10px] text-zinc-500 block">Poids actuel</span>
            <span className="text-sm font-bold text-white tabular-nums">{formatSize(card.size_bytes)}</span>
          </div>
          <div className="p-2.5 rounded-xl bg-zinc-950/70 border border-zinc-800">
            <span className="text-[10px] text-zinc-500 block">Dernier visionnage</span>
            <span className="text-[11px] font-medium text-zinc-200 leading-tight block mt-0.5">{lastViewed(m)}</span>
          </div>
        </div>

        <Files card={card} />

        {copyCount(card) > 0 && (
          <button
            type="button"
            onClick={onDedupe}
            className="w-full mt-3 py-2 px-3 rounded-xl border border-sky-500/40 bg-sky-500/10 text-sky-200 text-xs font-medium flex items-center justify-center gap-2"
          >
            <CopyIcon className="size-3.5" />
            Dédoublonner le fichier ({copyCount(card)})
          </button>
        )}

        <div className="flex flex-col gap-2 mt-3">
          {card.kind === 'season' && (
            <button type="button" disabled={loadingEpisodes} onClick={onEpisodes} className={BACK_BTN}>
              {loadingEpisodes ? <Loader2 className="size-4 shrink-0 animate-spin text-violet-300" aria-hidden /> : <ListVideo className="size-4 shrink-0 text-violet-300" aria-hidden />}
              Épisodes
              <span className="ml-auto shrink-0 text-[11px] text-zinc-400 tabular-nums">
                {m.episode_count} épisode{(m.episode_count ?? 0) > 1 && 's'}{sorted > 0 && ` · ${sorted} trié${sorted > 1 ? 's' : ''}`}
              </span>
            </button>
          )}
          {inSaga(card) && (
            <button type="button" onClick={onSaga} className={BACK_BTN}>
              <Layers className="size-4 shrink-0 text-indigo-300" aria-hidden />
              <span className="min-w-0 truncate">Saga {m.saga}</span>
              <span className="ml-auto shrink-0 text-[11px] text-zinc-400 tabular-nums">
                {m.saga_count} films · {formatSize(m.saga_size ?? 0)}
              </span>
            </button>
          )}
          {(card.kind === 'movie' || card.kind === 'season' || card.kind === 'episode') && (
            <button type="button" disabled={searching} onClick={onLighter} className={BACK_BTN}>
              {searching ? <Loader2 className="size-4 shrink-0 animate-spin text-emerald-300" aria-hidden /> : <Search className="size-4 shrink-0 text-emerald-300" aria-hidden />}
              {searching ? 'Recherche en cours…' : 'Trouver plus léger'}
            </button>
          )}
          <ReducePanel card={card} onConfirm={onReduce} initial={level} open={reduceOpen} onOpen={onOpenReduce} />
        </div>
      </div>

      <div className="space-y-2 mt-3">
        {m.trailer_key && (
          <button
            type="button"
            onClick={onTrailer}
            className="w-full py-2 px-3 rounded-xl bg-white text-zinc-950 text-xs font-semibold flex items-center justify-center gap-2"
          >
            <Play className="size-3.5 fill-current" />
            Voir le trailer
          </button>
        )}
        <div className="grid grid-cols-2 gap-2">
          <a
            href={`https://www.senscritique.com/search?query=${q}`}
            target="_blank"
            rel="noreferrer"
            className="py-2 px-2.5 rounded-xl text-[11px] font-medium border bg-zinc-950 border-zinc-800 text-zinc-300 text-center"
          >
            SensCritique ↗
          </a>
          <a
            href={`https://letterboxd.com/search/${q}/`}
            target="_blank"
            rel="noreferrer"
            className="py-2 px-2.5 rounded-xl text-[11px] font-medium border bg-zinc-950 border-zinc-800 text-zinc-300 text-center"
          >
            Letterboxd ↗
          </a>
        </div>
      </div>
    </div>
  )
}

const OVERLAY: Record<Action, string> = {
  delete: 'bg-rose-500/20 border-rose-500 justify-end items-start',
  keep: 'bg-emerald-500/20 border-emerald-500 justify-start items-start',
  compress: 'bg-amber-500/20 border-amber-400 justify-center items-start pt-16',
}

export function Overlay({ card, action, opacity }: { card: CardData; action: Action; opacity: number }) {
  const est = estimateBytes(card)
  const label = {
    delete: <Stamp cls="border-rose-500 text-rose-400 rotate-[8deg] text-right" title="SUPPRIMER" sub={`-${formatSize(card.size_bytes)}`} />,
    keep: <Stamp cls="border-emerald-500 text-emerald-400 -rotate-[8deg]" title="GARDER" sub="Conserver" />,
    compress:
      est != null ? (
        <Stamp cls="border-amber-400 text-amber-300 text-center" title="RÉDUIRE" sub={`~ -${formatSize(card.size_bytes - est)}`} />
      ) : (
        <div className="px-4 py-2 rounded-xl bg-zinc-950/90 border border-zinc-600 text-zinc-300 text-xs font-medium">Non compressible</div>
      ),
  }[action]
  return (
    <div style={{ opacity }} className={`pointer-events-none absolute inset-0 rounded-[1.25rem] border-2 flex p-5 z-40 ${OVERLAY[action]}`}>
      {label}
    </div>
  )
}

const Stamp = ({ cls, title, sub }: { cls: string; title: string; sub: string }) => (
  <div className={`px-3.5 py-2 rounded-xl bg-zinc-950/90 border shadow-lg ${cls}`}>
    <div className="text-sm font-bold tracking-wider">{title}</div>
    <div className="text-xs font-semibold tabular-nums">{sub}</div>
  </div>
)

const SHADOW = 'shadow-[0_24px_60px_rgba(0,0,0,0.65)]'

export function Poster({ card }: { card: CardData }) {
  // An episode's picture is a 16:9 still without any text: shown whole, its title written under it.
  const still = card.kind === 'episode'
  // ?v= busts browser caches when the server-side thumbnail changes (now: Kometa-free poster).
  return (
    // The title sits behind: seen while the poster loads, or when Plex has none.
    <div className="relative size-full overflow-hidden bg-zinc-900 pointer-events-none">
      {!still && (
        <p className="absolute inset-0 flex items-center justify-center p-8 text-center text-lg font-semibold text-zinc-400" aria-hidden>
          {card.title}
        </p>
      )}
      {/* Phones are taller than a poster: show it whole, over a blurred copy that fills the strip left for the buttons. */}
      {['absolute inset-0 size-full object-cover scale-110 blur-2xl brightness-75', still ? 'relative w-full aspect-video object-contain' : 'relative size-full object-contain object-top'].map((cls, i) => (
        <img
          key={cls}
          src={`/api/thumb/${card.id}?v=clean`}
          alt={i ? card.title : ''}
          draggable={false}
          onError={(e) => (e.currentTarget.hidden = true)}
          className={cls}
        />
      ))}
      {still && <p className="relative px-3 pt-3 text-center text-lg font-semibold leading-snug text-white line-clamp-3 drop-shadow">{shortTitle(card)}</p>}
    </div>
  )
}

/** Small tags on the cover: file weight first, then language and rating. */
function FrontTags({ card, raised }: { card: CardData; raised: boolean }) {
  const m = card.meta
  const lang = m.vostfr ? 'VOSTFR' : m.audio_langs?.includes('fra') ? 'VF' : m.audio_langs?.[0]?.toUpperCase()
  return (
    <div
      className={`absolute inset-x-0 p-2.5 flex items-end justify-between gap-2 pointer-events-none transition-[bottom] duration-300 ease-out ${raised ? 'bottom-[84px]' : 'bottom-0 @max-[17rem]:bottom-[84px]'}`}
    >
      <span className="px-2 py-1 rounded-lg bg-black/70 border border-white/15 text-white text-sm font-bold tabular-nums backdrop-blur">
        {formatSize(card.size_bytes)}
      </span>
      <span className="flex gap-1">
        {lang && <span className="px-1.5 py-px rounded bg-black/60 text-[9px] font-semibold text-zinc-200">{lang}</span>}
        {m.imdb_rating != null && <span className="px-1.5 py-px rounded bg-black/60 text-[9px] font-semibold text-amber-300">★ {m.imdb_rating}</span>}
      </span>
    </div>
  )
}

export function Card({
  card,
  flipped,
  stamp,
  controls,
  raised,
  onDetails,
  ...back
}: { card: CardData; flipped: boolean; stamp: { action: Action | null; progress: number } } & Extra) {
  return (
    <>
      <div
        className={`relative size-full transform-3d transition-transform duration-[550ms] ease-[cubic-bezier(0.22,1,0.36,1)] ${flipped ? 'rotate-y-180' : ''}`}
      >
        <div className={`@container absolute inset-0 backface-hidden rounded-[1.25rem] overflow-hidden bg-zinc-900 border border-zinc-700/80 ${SHADOW}`}>
          <Poster card={card} />
          <div
            className={`absolute inset-x-0 bottom-0 bg-gradient-to-t from-black/85 to-transparent pointer-events-none transition-[height] duration-300 ${raised ? 'h-44' : 'h-28'}`}
          />
          <FrontTags card={card} raised={raised} />
          {card.kind === 'season' && (
            <span className="absolute top-2.5 left-2.5 h-9 px-3 rounded-full bg-black/70 border border-white/15 backdrop-blur flex items-center text-white text-xs font-semibold tabular-nums pointer-events-none">
              {seasonTag(card)}
            </span>
          )}
          {copyCount(card) > 0 && (
            <span
              title={`${copyCount(card)} fichiers pour ce titre`}
              className={`absolute top-2.5 h-9 px-2.5 rounded-full bg-sky-600/90 border border-white/20 backdrop-blur flex items-center gap-1.5 text-white text-sm font-bold tabular-nums pointer-events-none transition-[right] duration-300 ${raised ? 'right-14' : 'right-2.5'}`}
            >
              <CopyIcon className="size-4" aria-hidden />
              {copyCount(card)}
              <span className="sr-only"> doublons</span>
            </span>
          )}
          {/* Actions: only "Passer" at rest; a tap on the poster reveals the others (each button handles its own visibility). */}
          <div className="absolute inset-x-0 bottom-0 p-3">{controls}</div>
          {raised && (
            <button
              type="button"
              onClick={onDetails}
              aria-label="Détails et réduction"
              className="absolute top-2.5 right-2.5 size-9 rounded-full bg-black/60 border border-white/15 backdrop-blur flex items-center justify-center text-white"
            >
              <Info className="size-4" />
            </button>
          )}
        </div>
        <div className={`absolute inset-0 backface-hidden rotate-y-180 rounded-[1.25rem] overflow-hidden ${SHADOW}`}>
          <Back card={card} {...back} />
        </div>
      </div>
      {stamp.action && <Overlay card={card} action={stamp.action} opacity={stamp.progress} />}
    </>
  )
}
