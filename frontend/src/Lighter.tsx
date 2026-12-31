import { Check, Loader2, RefreshCw } from 'lucide-react'
import { useState } from 'react'
import { delta, formatSize } from './Card'

export type Release = {
  guid: string
  indexerId: number
  title: string
  language: string | null
  sizeBytes: number
  savingsBytes: number
  savingsPercent: number
  seeders: number
  quality: string | null
  codec: string | null
  blocked: string | null // why this one cannot replace the card
}
export type LighterResults = {
  app: 'sonarr' | 'radarr'
  current: { sizeBytes: number; quality: string | null; language: string | null }
  results: Release[]
  recycleBin: boolean
  keepsOld: boolean // the old file stays, then waits in the Revue
}

const readable = (title: string) => title.replace(/[._]+/g, ' ').trim()

const Badge = ({ children }: { children: string }) => <span className="px-1.5 py-px rounded bg-zinc-800 text-[9.5px] text-zinc-300">{children}</span>

/** Drawer: every release found on C411, heavier ones included. */
export function Lighter({
  data,
  episode,
  error,
  onRetry,
  onReplace,
}: {
  data?: LighterResults
  episode?: boolean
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

  const { app, current, results, recycleBin, keepsOld } = data
  const name = app === 'radarr' ? 'Radarr' : 'Sonarr'
  return (
    <div className="flex flex-col gap-3">
      <p className="text-xs text-zinc-400 tabular-nums">
        Actuellement : <strong className="text-white">{formatSize(current.sizeBytes)}</strong>
        {[current.quality, current.language].filter(Boolean).map((t) => ` · ${t}`)}
      </p>
      {!results.length && (
        <p className="text-xs text-zinc-300">
          {episode ? 'Aucune release pour cet épisode seul. Les saisons entières se cherchent depuis la page de la saison.' : 'Aucune release trouvée'}
        </p>
      )}
      <ul className="max-h-[55dvh] overflow-y-auto no-scrollbar flex flex-col gap-2">
        {results.map((r) => {
          const mine = sent?.guid === r.guid
          return (
            <li key={`${r.indexerId}:${r.guid}`} className={`p-3 rounded-xl border border-zinc-800 bg-zinc-950/70 ${r.blocked ? 'opacity-60' : ''}`}>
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
                  <span className={`block ${r.savingsBytes < 0 ? 'text-amber-300' : 'text-emerald-300'}`}>
                    {delta(r.savingsBytes)} · {r.savingsBytes < 0 ? '+' : '-'}
                    {Math.abs(r.savingsPercent)}%
                  </span>
                </span>
                <button
                  type="button"
                  disabled={!!sent || !!r.blocked}
                  onClick={() => {
                    setSent({ guid: r.guid, done: false })
                    onReplace(r).then(
                      () => setSent({ guid: r.guid, done: true }),
                      () => setSent(null),
                    )
                  }}
                  className="max-w-[60%] py-2 px-3 rounded-lg bg-white text-zinc-950 text-xs font-semibold flex items-center gap-1.5 disabled:bg-zinc-800 disabled:text-zinc-400"
                >
                  {mine && (sent.done ? <Check className="size-3.5" /> : <Loader2 className="size-3.5 animate-spin" />)}
                  {r.blocked ?? (mine ? 'Remplacement lancé…' : 'Remplacer')}
                </button>
              </div>
            </li>
          )
        })}
      </ul>
      {results.length > 0 && (
        <p className={`text-[10.5px] ${keepsOld || recycleBin ? 'text-zinc-500' : 'text-amber-300'}`}>
          {keepsOld
            ? "L'ancienne version reste en place : après le téléchargement, tu confirmes sa suppression dans la Revue."
            : recycleBin
              ? `L'ancienne version reste en place jusqu'à la fin du téléchargement, puis va dans la corbeille de ${name}.`
              : `L'ancienne version reste en place jusqu'à la fin du téléchargement, puis est effacée définitivement. Pour la garder quelques jours : menu, Sonarr et Radarr.`}
        </p>
      )}
    </div>
  )
}
