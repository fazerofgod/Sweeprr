import { Check, Loader2, RefreshCw } from 'lucide-react'
import { useState } from 'react'
import { formatSize } from './Card'

export type Release = {
  guid: string
  indexerId: number
  title: string
  language: string | null
  sizeBytes: number
  savingsBytes: number
  savingsPercent: number
  seeders: number
  quality: string
  codec: string | null
}
export type LighterResults = {
  current: { sizeBytes: number; quality: string; language: string | null }
  results: Release[]
  recycleBin: boolean
}

const readable = (title: string) => title.replace(/[._]+/g, ' ').trim()

const Badge = ({ children }: { children: string }) => <span className="px-1.5 py-px rounded bg-zinc-800 text-[9.5px] text-zinc-300">{children}</span>

/** Drawer: releases found on C411, all lighter than the current season. */
export function Lighter({
  data,
  error,
  onRetry,
  onReplace,
}: {
  data?: LighterResults
  error?: string
  onRetry: () => void
  onReplace: (r: Release) => Promise<void>
}) {
  const [sent, setSent] = useState<{ guid: string; done: boolean } | null>(null)

  if (!data)
    return (
      <div className="flex flex-col gap-3">
        <p role="alert" className="text-xs text-rose-300 break-words">
          {error}
        </p>
        <button type="button" onClick={onRetry} className="w-full py-2.5 rounded-xl bg-zinc-800 text-sm font-medium text-zinc-100 flex items-center justify-center gap-2">
          <RefreshCw className="size-4" />
          Réessayer
        </button>
      </div>
    )

  const { current, results, recycleBin } = data
  return (
    <div className="flex flex-col gap-3">
      <p className="text-xs text-zinc-400 tabular-nums">
        Actuellement : <strong className="text-white">{formatSize(current.sizeBytes)}</strong>
        {[current.quality, current.language].filter(Boolean).map((t) => ` · ${t}`)}
      </p>
      {!results.length && <p className="text-xs text-zinc-300">Aucune release plus légère trouvée sur C411</p>}
      <ul className="max-h-[55dvh] overflow-y-auto no-scrollbar flex flex-col gap-2">
        {results.map((r) => {
          const mine = sent?.guid === r.guid
          return (
            <li key={`${r.indexerId}:${r.guid}`} className="p-3 rounded-xl border border-zinc-800 bg-zinc-950/70">
              <p className="text-xs font-medium text-zinc-100 break-words">{readable(r.title)}</p>
              <div className="flex flex-wrap items-center gap-1.5 mt-1.5">
                {[r.language, r.quality, r.codec].filter((t): t is string => !!t).map((t) => (
                  <Badge key={t}>{t}</Badge>
                ))}
                <span className={`text-[10px] tabular-nums ${r.seeders ? 'text-zinc-400' : 'text-rose-300'}`}>
                  {r.seeders ? `${r.seeders} seeder${r.seeders > 1 ? 's' : ''}` : 'Aucun seeder'}
                </span>
              </div>
              <div className="flex items-center justify-between gap-2 mt-2">
                <span className="text-[11px] tabular-nums text-zinc-300">
                  <strong className="text-white text-sm">{formatSize(r.sizeBytes)}</strong>
                  <span className="block text-emerald-300">
                    -{formatSize(r.savingsBytes)} · -{r.savingsPercent}%
                  </span>
                </span>
                <button
                  type="button"
                  disabled={!!sent}
                  onClick={() => {
                    setSent({ guid: r.guid, done: false })
                    onReplace(r).then(
                      () => setSent({ guid: r.guid, done: true }),
                      () => setSent(null),
                    )
                  }}
                  className="py-2 px-3 rounded-lg bg-white text-zinc-950 text-xs font-semibold flex items-center gap-1.5 disabled:bg-zinc-800 disabled:text-zinc-400"
                >
                  {mine && (sent.done ? <Check className="size-3.5" /> : <Loader2 className="size-3.5 animate-spin" />)}
                  {mine ? 'Remplacement lancé…' : 'Remplacer'}
                </button>
              </div>
            </li>
          )
        })}
      </ul>
      {results.length > 0 && (
        <p className={`text-[10.5px] ${recycleBin ? 'text-zinc-500' : 'text-amber-300'}`}>
          {recycleBin
            ? "L'ancienne version reste en place jusqu'à la fin du téléchargement, puis va dans la corbeille de Sonarr."
            : "L'ancienne version reste en place jusqu'à la fin du téléchargement, puis est effacée définitivement. Pour la garder quelques jours : menu, Sonarr et Radarr."}
        </p>
      )}
    </div>
  )
}
