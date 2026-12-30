import { Trash2 } from 'lucide-react'
import { useState } from 'react'
import { formatSize, relPath, type CardData } from './Card'

export type Copy = {
  id: string // card holding this copy
  path: string | null
  files: string[]
  size: number
  resolution?: string | null
  codec?: string | null
  duration_ms?: number | null
}

const details = (c: Copy) =>
  [
    c.resolution && `${c.resolution}${/^\d+$/.test(c.resolution) ? 'p' : ''}`,
    c.codec?.toUpperCase(),
    c.duration_ms && `${Math.round(c.duration_ms / 60_000)} min`,
    c.files.length > 1 && `${c.files.length} fichiers`,
  ]
    .filter(Boolean)
    .join(' · ')

/** Every copy of one film: tick the ones to delete. Nothing is ticked for you, and one copy always stays. */
export function Dedupe({ card, onConfirm }: { card: CardData; onConfirm: (files: string[]) => Promise<void> }) {
  const copies = card.meta.copies ?? []
  const [picked, setPicked] = useState<Set<number>>(new Set())
  const [busy, setBusy] = useState(false)
  const chosen = copies.filter((_, i) => picked.has(i))
  const all = chosen.length === copies.length
  const toggle = (i: number) =>
    setPicked((p) => {
      const next = new Set(p)
      if (!next.delete(i)) next.add(i)
      return next
    })

  return (
    <div className="flex flex-col gap-3">
      <p className="text-xs text-zinc-400">Coche les fichiers à supprimer.</p>
      <ul className="max-h-[50dvh] overflow-y-auto no-scrollbar flex flex-col gap-2">
        {copies.map((c, i) => {
          const path = relPath(c.path)
          const cut = path.lastIndexOf('/') + 1
          return (
            <li key={c.files[0]}>
              <label
                className={`flex items-center gap-3 p-2.5 rounded-xl border cursor-pointer ${picked.has(i) ? 'bg-rose-500/10 border-rose-500/50' : 'bg-zinc-950/70 border-zinc-800'}`}
              >
                <img src={`/api/thumb/${c.id}?v=clean`} alt="" className="w-12 aspect-[2/3] rounded-md object-cover bg-zinc-800 shrink-0" />
                <span className="min-w-0 flex-1">
                  <span className="block text-xs font-medium text-zinc-100 break-words">{path.slice(cut)}</span>
                  {cut > 0 && <span className="block text-[10px] text-zinc-500 break-words">{path.slice(0, cut)}</span>}
                  <span className="block mt-1 text-[11px] text-zinc-300 tabular-nums">
                    <strong className="text-white">{formatSize(c.size)}</strong>
                    {details(c) && ` · ${details(c)}`}
                  </span>
                </span>
                <input type="checkbox" checked={picked.has(i)} onChange={() => toggle(i)} className="size-5 shrink-0 accent-rose-500" />
              </label>
            </li>
          )
        })}
      </ul>
      <button
        type="button"
        disabled={busy || !chosen.length || all}
        onClick={() => {
          setBusy(true)
          onConfirm(chosen.flatMap((c) => c.files)).finally(() => setBusy(false))
        }}
        className="w-full py-3 rounded-xl bg-rose-600 text-sm font-semibold text-white flex items-center justify-center gap-2 disabled:bg-zinc-800 disabled:text-zinc-500"
      >
        <Trash2 className="size-4" />
        {all
          ? 'Garde au moins un fichier'
          : chosen.length
            ? `Supprimer ${chosen.length} fichier${chosen.length > 1 ? 's' : ''} · ${formatSize(chosen.reduce((s, c) => s + c.size, 0))}`
            : 'Choisis les fichiers à supprimer'}
      </button>
      <p className="text-[10px] text-zinc-500 text-center">Rien n'est déplacé maintenant : tu confirmes dans la Revue, et tout reste restaurable.</p>
    </div>
  )
}
