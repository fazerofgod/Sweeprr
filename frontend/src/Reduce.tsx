import { Feather, Minus, Plus } from 'lucide-react'
import { useState } from 'react'
import { formatSize, type CardData } from './Card'
import { LEVELS, estimate, resolve, type Reduction } from './estimate'

const TONE = { ok: 'text-emerald-300', warn: 'text-amber-300', bad: 'text-rose-300' }

/** Back of the card: one Moins/Plus control around the ideal encode, with the resulting weight and quality. */
export function ReducePanel({
  card,
  onConfirm,
  initial = 0,
  open,
  onOpen,
}: {
  card: CardData
  onConfirm: (r: Reduction) => void
  initial?: number
  open: boolean
  onOpen: () => void
}) {
  const [level, setLevel] = useState(initial)
  const e = estimate(card, { level })
  if (!e) return <p className="mt-3 text-[10.5px] text-zinc-500">Réduction impossible pour ce fichier (déjà en AV1 ou infos manquantes).</p>
  const l = LEVELS[level]
  const gain = e.before - e.after
  // Folded by default: the slider only shows once asked for.
  if (!open)
    return e.worthIt ? (
      <button
        type="button"
        onClick={onOpen}
        className="w-full mt-3 py-2 px-3 rounded-xl border border-amber-500/30 bg-amber-500/10 text-amber-200 text-xs font-medium flex items-center justify-center gap-2"
      >
        <Feather className="size-3.5" />
        Diminuer la taille du fichier
      </button>
    ) : (
      <p className="mt-3 text-[10.5px] text-zinc-500">Déjà bien optimisé : un ré-encodage ne ferait presque rien gagner.</p>
    )

  return (
    <div className="mt-3 p-3 rounded-xl bg-amber-500/10 border border-amber-500/30">
      <div className="flex items-baseline justify-between gap-2">
        <span className="text-[10px] uppercase tracking-wider text-amber-300/90 font-semibold">Réduire la taille</span>
        <span className="text-[11px] text-zinc-300 tabular-nums">
          {formatSize(e.before)} → <strong className="text-white">~ {formatSize(e.after)}</strong>
        </span>
      </div>

      <div className="flex items-center gap-2 mt-2">
        <Step label="Moins lourd" onClick={() => setLevel(Math.max(-2, level - 1))} disabled={level === -2} icon={Minus} />
        <input
          type="range"
          min={-2}
          max={2}
          step={1}
          value={level}
          aria-label="Poids visé"
          onChange={(ev) => setLevel(Number(ev.target.value))}
          className="flex-1 accent-amber-400"
        />
        <Step label="Plus de qualité" onClick={() => setLevel(Math.min(2, level + 1))} disabled={level === 2} icon={Plus} />
      </div>

      <p className="mt-1.5 text-[11px] leading-snug">
        <strong className={TONE[l.tone]}>{l.label}</strong> <span className="text-zinc-300">· {l.note}</span>
      </p>

      {e.worthIt ? (
        <button
          type="button"
          onClick={() => onConfirm(resolve(card, level))}
          className="w-full mt-2.5 py-2 rounded-lg bg-amber-400 text-zinc-950 text-xs font-bold flex items-center justify-center gap-1.5"
        >
          <Feather className="size-3.5" />
          Gagner {formatSize(gain)} ({Math.round((gain / e.before) * 100)} %)
        </button>
      ) : (
        <p className="mt-2.5 text-[10.5px] text-zinc-400">Déjà bien optimisé : gain trop faible pour valoir un ré-encodage.</p>
      )}
    </div>
  )
}

function Step({ label, onClick, disabled, icon: Icon }: { label: string; onClick: () => void; disabled: boolean; icon: typeof Plus }) {
  return (
    <button
      type="button"
      aria-label={label}
      title={label}
      onClick={onClick}
      disabled={disabled}
      className="size-8 shrink-0 rounded-full bg-zinc-950 border border-zinc-700 flex items-center justify-center text-zinc-200 disabled:opacity-30"
    >
      <Icon className="size-4" />
    </button>
  )
}
