import { ArchiveRestore, CheckCircle2, Feather, Loader2, RefreshCw, RotateCcw, ShieldAlert, Trash2, X } from 'lucide-react'
import { useState, type ReactNode } from 'react'
import { formatSize, relPath, type CardData } from './Card'
import { estimateBytes, type Reduction } from './estimate'
import type { Action } from './useSwipe'

export type Item = {
  card: CardData
  action: Action
  options?: (Partial<Reduction> & { files?: string[] }) | null // files: only these copies are deleted
  status?: 'pending' | 'quarantined' | 'queued' | 'encoding' | 'encoded' | 'error'
  error?: string | null
  after_bytes?: number | null
  progress?: number | null
  restorable?: boolean // false once the quarantine has been emptied
  replacement?: {
    app: 'sonarr' | 'radarr'
    state: 'queued' | 'downloading' | 'importing' | 'done' | 'error'
    title: string
    size: number
    old_size: number
    error?: string | null
    progress?: number | null
  } | null
}

export const isReplacing = ({ replacement: r }: Item) => !!r && r.state !== 'done' && r.state !== 'error'
const SWAP = { queued: 'En attente du téléchargement', downloading: 'Téléchargement', importing: 'Mise en place par', done: 'Remplacé' }

function SwapNote({ r }: { r: NonNullable<Item['replacement']> }) {
  if (r.state === 'error') return <p className="text-[10px] text-rose-400 break-words">{r.error}</p>
  return (
    <p className={`text-[10px] tabular-nums ${r.state === 'done' ? 'text-emerald-400/90' : 'text-amber-300'}`}>
      {SWAP[r.state]}
      {r.state === 'importing' && (r.app === 'radarr' ? ' Radarr' : ' Sonarr')}
      {r.state === 'downloading' && r.progress != null && ` ${Math.round(r.progress * 100)} %`} · {formatSize(r.old_size)} → {formatSize(r.size)}
    </p>
  )
}

/** What a delete frees: the whole card, or only the copies chosen when deduplicating. */
export const weight = ({ card, options }: Item) =>
  options?.files ? (card.meta.files ?? []).filter((f) => options.files!.includes(f.path)).reduce((s, f) => s + f.size, 0) : card.size_bytes
const sum = (items: Item[]) => items.reduce((s, i) => s + weight(i), 0)
// Re-encode gain: real once encoded, estimated before.
export const gain = (i: Item) => i.card.size_bytes - (i.after_bytes ?? estimateBytes(i.card, i.options ? { level: 0, ...i.options } : undefined) ?? i.card.size_bytes)
const open_ = (i: Item) => !i.status || i.status === 'pending' || i.status === 'error'

function Row({ item, note, children }: { item: Item; note?: ReactNode; children: ReactNode }) {
  return (
    <li className="flex items-center gap-2 py-2 border-b border-zinc-800/70 last:border-0">
      <img src={`/api/thumb/${item.card.id}?v=clean`} alt="" loading="lazy" className="w-8 aspect-[2/3] rounded object-cover bg-zinc-800 shrink-0" />
      <div className="min-w-0 flex-1">
        <p className="text-xs font-medium text-zinc-100 truncate">
          {item.card.title} {item.card.year && <span className="text-zinc-500">({item.card.year})</span>}
        </p>
        {item.options?.files && item.card.kind === 'season' && !item.replacement ? (
          // A season partly deleted: one line per episode would drown the Revue.
          <p className="text-[10px] text-sky-300/90">
            {item.options.files.length} fichiers sur {item.card.meta.episode_count} épisodes
          </p>
        ) : item.options?.files ? (
          item.options.files.map((f) => (
            <p key={f} className="text-[10px] text-sky-300/90 break-words">
              {item.replacement ? 'Ancienne version' : 'Doublon'} : {relPath(f)}
            </p>
          ))
        ) : (
          <p className="text-[10px] text-zinc-500 truncate">{item.card.path ? relPath(item.card.path) : '—'}</p>
        )}
        {note}
      </div>
      <span className="text-[10px] tabular-nums text-zinc-400 shrink-0">{formatSize(weight(item))}</span>
      {children}
    </li>
  )
}

function Section({ icon, title, total, children }: { icon: ReactNode; title: string; total?: number; children: ReactNode }) {
  return (
    <section>
      <h3 className="flex items-center gap-1.5 text-[11px] font-semibold text-zinc-300 uppercase tracking-wide">
        {icon}
        {title}
        {total !== undefined && <span className="ml-auto normal-case tracking-normal tabular-nums text-zinc-400">{formatSize(total)}</span>}
      </h3>
      <ul>{children}</ul>
    </section>
  )
}

const iconBtn = 'size-8 rounded-lg bg-zinc-800 flex items-center justify-center text-zinc-300 shrink-0 active:scale-95 disabled:opacity-40'

export function Review({
  items,
  onApply,
  onRemove,
  onRestore,
}: {
  items: Item[]
  onApply: (ids: string[]) => Promise<void>
  onRemove: (item: Item) => void
  onRestore: (item: Item) => Promise<void>
}) {
  const [confirm, setConfirm] = useState(false)
  const [busy, setBusy] = useState(false)
  const toDelete = items.filter((i) => i.action === 'delete' && open_(i))
  const quarantined = items.filter((i) => i.status === 'quarantined')
  const toReduce = items.filter((i) => i.action === 'compress' && open_(i))
  const encoding = items.filter((i) => i.status === 'queued' || i.status === 'encoding')
  const encoded = items.filter((i) => i.status === 'encoded')
  const toApply = [...toDelete, ...toReduce]
  const errorNote = (i: Item) => i.status === 'error' && <p className="text-[10px] text-rose-400 break-words">{i.error}</p>
  const swaps = items.filter((i) => i.replacement)
  const kept = items.filter((i) => i.action === 'keep').length
  const run = (p: Promise<void>) => {
    setBusy(true)
    p.finally(() => setBusy(false))
  }

  return (
    <div className="max-h-[70dvh] overflow-y-auto no-scrollbar flex flex-col gap-4">
      {!toApply.length && !encoding.length && !quarantined.length && !encoded.length && !swaps.length && <p className="text-xs text-zinc-400">Rien en attente. {kept} élément(s) gardé(s).</p>}

      {toDelete.length > 0 && (
        <Section icon={<Trash2 className="size-3.5 text-rose-400" />} title="À supprimer" total={sum(toDelete)}>
          {toDelete.map((i) => (
            <Row key={i.card.id} item={i} note={errorNote(i)}>
              <button type="button" aria-label="Retirer de la Revue" className={iconBtn} disabled={busy} onClick={() => onRemove(i)}>
                <X className="size-4" />
              </button>
            </Row>
          ))}
        </Section>
      )}

      {toReduce.length > 0 && (
        <Section
          icon={<Feather className="size-3.5 text-amber-400" />}
          title="À réduire"
          total={toReduce.reduce((s, i) => s + gain(i), 0)}
        >
          {toReduce.map((i) => (
            <Row key={i.card.id} item={i} note={errorNote(i) || <p className="text-[10px] text-amber-400/80">Gain estimé ~ {formatSize(gain(i))}</p>}>
              <button type="button" aria-label="Retirer de la Revue" className={iconBtn} disabled={busy} onClick={() => onRemove(i)}>
                <X className="size-4" />
              </button>
            </Row>
          ))}
        </Section>
      )}

      {encoding.length > 0 && (
        <Section icon={<Loader2 className="size-3.5 text-amber-400 animate-spin" />} title="Encodage sur le NAS">
          {encoding.map((i) => (
            <Row
              key={i.card.id}
              item={i}
              note={
                i.status === 'encoding' ? (
                  <div className="mt-1 h-1.5 rounded-full bg-zinc-800 overflow-hidden">
                    <div className="h-full bg-amber-400 transition-all" style={{ width: `${(i.progress ?? 0) * 100}%` }} />
                  </div>
                ) : (
                  <p className="text-[10px] text-zinc-500">En file d'attente</p>
                )
              }
            >
              {i.status === 'encoding' ? (
                <span className="text-[10px] tabular-nums text-amber-300 w-8 text-right">{Math.round((i.progress ?? 0) * 100)} %</span>
              ) : (
                <button type="button" aria-label="Annuler" className={iconBtn} disabled={busy} onClick={() => onRemove(i)}>
                  <X className="size-4" />
                </button>
              )}
            </Row>
          ))}
        </Section>
      )}

      {swaps.length > 0 && (
        <Section icon={<RefreshCw className="size-3.5 text-sky-400" />} title="Remplacements">
          {swaps.map((i) => (
            <Row key={i.card.id} item={i} note={<SwapNote r={i.replacement!} />}>
              {!isReplacing(i) && (
                <button type="button" aria-label="Remettre dans la pile" title="Remettre dans la pile" className={iconBtn} disabled={busy} onClick={() => onRemove(i)}>
                  <RotateCcw className="size-4" />
                </button>
              )}
            </Row>
          ))}
        </Section>
      )}

      {encoded.length > 0 && (
        <Section icon={<CheckCircle2 className="size-3.5 text-emerald-400" />} title="Réduits" total={encoded.reduce((s, i) => s + gain(i), 0)}>
          {encoded.map((i) => (
            <Row
              key={i.card.id}
              item={i}
              note={
                <p className="text-[10px] text-emerald-400/90 tabular-nums">
                  {formatSize(i.card.size_bytes)} → {formatSize(i.after_bytes ?? 0)} · {i.restorable === false ? 'original supprimé' : 'original en quarantaine'}
                </p>
              }
            >
              {i.restorable !== false && (
                <button type="button" aria-label="Restaurer l'original" title="Restaurer l'original" className={iconBtn} disabled={busy} onClick={() => run(onRestore(i))}>
                  <ArchiveRestore className="size-4" />
                </button>
              )}
            </Row>
          ))}
        </Section>
      )}

      {quarantined.length > 0 && (
        <Section icon={<ShieldAlert className="size-3.5 text-emerald-400" />} title="En quarantaine" total={sum(quarantined)}>
          {quarantined.map((i) => (
            <Row key={i.card.id} item={i}>
              <button type="button" aria-label="Restaurer" title="Restaurer" className={iconBtn} disabled={busy} onClick={() => run(onRestore(i))}>
                <ArchiveRestore className="size-4" />
              </button>
            </Row>
          ))}
        </Section>
      )}

      {toApply.length > 0 && (
        <button
          type="button"
          disabled={busy}
          onClick={() => {
            if (!confirm) return setConfirm(true)
            setConfirm(false)
            run(onApply(toApply.map((i) => i.card.id)))
          }}
          className={`sticky bottom-0 w-full py-3 rounded-xl shadow-[0_-12px_24px_8px_rgb(24_24_27)] text-sm font-semibold border transition disabled:opacity-50 ${
            confirm ? 'bg-rose-600 border-rose-400 text-white' : 'bg-[#3b0d1c] border-rose-500/50 text-rose-200'
          }`}
        >
          {busy
            ? 'En cours…'
            : confirm
              ? `Confirmer : ${[toDelete.length && `supprimer ${toDelete.length}`, toReduce.length && `réduire ${toReduce.length}`].filter(Boolean).join(', ')}`
              : `Appliquer · ${formatSize(sum(toDelete) + toReduce.reduce((s, i) => s + gain(i), 0))} libérés`}
        </button>
      )}
      {toApply.length > 0 && (
        <p className="text-[10px] text-zinc-500 -mt-2 text-center">
          Les fichiers supprimés et les originaux ré-encodés vont dans un dossier .quarantine du même partage. Restaurables à tout moment.
        </p>
      )}
    </div>
  )
}
