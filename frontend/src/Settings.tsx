import { ArrowLeft, ChevronRight, Clock, Download, ExternalLink, Feather, Hand, Link2, Loader2, Monitor, Plus, RefreshCw, Trash2, Tv, X } from 'lucide-react'
import { useEffect, useRef, useState, type ReactNode } from 'react'
import { formatSize } from './Card'
import { formatDuration } from './duration'
import { LEVELS } from './estimate'
import { Modal } from './Modal'
import { gain, type Item } from './Review'
import type { Settings as S } from './prefs'
import { useSwipe } from './useSwipe'

type Props = {
  settings: S
  update: <K extends keyof S>(key: K, value: S[K]) => void
  items: Item[]
  version: string
  standalone: boolean
  canEncode: boolean
  onClose: () => void
  onCancel: (item: Item) => void
  onInstall: () => void
  onRescan: () => Promise<void>
  onPlex: () => void
}

type Page = 'main' | 'conversions' | 'encoder' | 'display' | 'sorting' | 'services'
const TITLES: Record<Page, string> = {
  main: 'Menu',
  conversions: 'Conversions',
  encoder: 'Quand et comment réduire',
  display: 'Affichage',
  sorting: 'Tri et gestes',
  services: 'Sonarr et Radarr',
}

/** Hamburger menu: a short list in a drawer; every group of settings has its own page. */
export function Settings({ settings, update, items, version, standalone, canEncode, onClose, onCancel, onInstall, onRescan, onPlex }: Props) {
  const [page, setPage] = useState<Page>('main')
  const [moved, setMoved] = useState(false) // the first page comes in with the drawer, not on its own
  const go = (p: Page) => {
    setMoved(true)
    setPage(p)
  }
  const [closing, setClosing] = useState(false) // sliding out: onClose runs at the end of the animation
  // Swipe right: the drawer follows the finger, then leaves from where it was let go.
  const [pulled, setPulled] = useState(0)
  const { offset, dragging, handlers } = useSwipe((g, dx) => {
    if (g !== 'keep') return
    setPulled(dx)
    setClosing(true)
  })
  const pull = closing ? pulled : Math.max(0, offset.x)
  const [scanning, setScanning] = useState(false)
  const encoder = useEncoder()
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && (page === 'main' ? setClosing(true) : go('main'))
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [page])

  const conversions = items.filter((i) => i.action === 'compress')
  const running = conversions.filter((i) => i.status === 'encoding').length
  const planned = conversions.filter((i) => i.status === 'queued').length
  const notify = (on: boolean) => {
    update('notifyEncoded', on)
    // System notifications need HTTPS; over plain http the in-app alert is used instead.
    if (on && 'Notification' in window && window.isSecureContext && Notification.permission === 'default') Notification.requestPermission()
  }

  return (
    <div className={`fixed inset-0 z-50 bg-black/60 ${closing ? 'animate-fade-out' : 'animate-fade-in'}`} onClick={() => setClosing(true)}>
      <aside
        role="dialog"
        aria-label={TITLES[page]}
        onClick={(e) => e.stopPropagation()}
        onAnimationEnd={(e) => closing && e.target === e.currentTarget && onClose()}
        {...handlers}
        // A dialog opened from the menu lives in here too: its own gestures are not the drawer's.
        onPointerDown={(e) => (e.target as Element).closest('.fixed') === e.currentTarget.parentElement && handlers.onPointerDown(e)}
        // No transform at rest: it would trap those dialogs in the drawer.
        style={pull ? { transform: `translateX(${pull}px)` } : undefined}
        className={`absolute inset-y-0 right-0 w-[min(24rem,84vw)] touch-pan-y ${dragging ? 'select-none' : 'transition-transform duration-200 ease-out'} bg-zinc-950 border-l border-zinc-800 flex flex-col pt-[max(0.75rem,env(safe-area-inset-top))] pb-[max(0.75rem,env(safe-area-inset-bottom))] pr-[env(safe-area-inset-right)] ${closing ? 'animate-drawer-out' : 'animate-drawer-in'}`}
      >
        <div className="flex items-center gap-1 px-3 pb-2">
          {page !== 'main' && (
            <button type="button" aria-label="Retour au menu" onClick={() => go('main')} className="size-10 rounded-lg flex items-center justify-center text-zinc-300">
              <ArrowLeft className="size-5" />
            </button>
          )}
          <h2 className={`text-base font-semibold text-white flex-1 ${page === 'main' ? 'pl-2' : ''}`}>{TITLES[page]}</h2>
          <button type="button" aria-label="Fermer" onClick={() => setClosing(true)} className="size-10 rounded-lg flex items-center justify-center text-zinc-400">
            <X className="size-5" />
          </button>
        </div>

        {/* key: each page slides in, and starts at its top. */}
        <div key={page} className={`flex-1 min-h-0 flex flex-col ${page !== 'main' ? 'animate-page-in' : moved ? 'animate-page-back' : ''}`}>
          {page === 'conversions' ? (
            <Conversions items={conversions} onCancel={onCancel} hold={encoder.options?.hold} />
          ) : (
            <div className="flex-1 min-h-0 overflow-y-auto overscroll-contain touch-pan-y no-scrollbar px-4 py-2 flex flex-col gap-5">
              {page === 'main' && (
                <>
                  <Section title="Réduction">
                    <Row
                      icon={<Feather className="size-4 text-amber-300" />}
                      label="Conversions"
                      hint={running || planned ? `${running} en cours · ${planned} prévue(s)` : conversions.length ? `${conversions.length} au total` : 'Aucune pour le moment'}
                      onClick={() => go('conversions')}
                      more
                    />
                    {canEncode && (
                      <Row
                        icon={<Clock className="size-4 text-amber-300" />}
                        label={TITLES.encoder}
                        hint={encoder.options?.hold ? `En pause : ${encoder.options.hold}` : 'Horaires, pauses, qualité'}
                        onClick={() => go('encoder')}
                        more
                      />
                    )}
                  </Section>

                  <Section title="Médiathèque">
                    <Row
                      icon={<RefreshCw className={`size-4 text-emerald-300 ${scanning ? 'animate-spin' : ''}`} />}
                      label={scanning ? 'Lecture en cours…' : 'Relire la médiathèque Plex'}
                      hint="Après des ajouts ou des renommages"
                      disabled={scanning}
                      onClick={() => {
                        setScanning(true)
                        onRescan().finally(() => setScanning(false))
                      }}
                    />
                    <PurgeRow />
                    <PurgeRow bin />
                  </Section>

                  <Section title="Réglages">
                    <Row icon={<Monitor className="size-4 text-sky-300" />} label={TITLES.display} hint="Navigation, jauge, boutons" onClick={() => go('display')} more />
                    <Row icon={<Hand className="size-4 text-sky-300" />} label={TITLES.sorting} hint="Ordre des cartes, confirmation, gaucher" onClick={() => go('sorting')} more />
                  </Section>

                  <Section title="Connexions">
                    <Row icon={<Link2 className="size-4 text-violet-300" />} label="Compte et serveur Plex" onClick={onPlex} more />
                    <Row icon={<Tv className="size-4 text-violet-300" />} label={TITLES.services} hint="Clés API, anciennes versions" onClick={() => go('services')} more />
                  </Section>

                  <Section title="Application">
                    {!standalone && <Row icon={<Download className="size-4 text-zinc-300" />} label="Installer sur l'écran d'accueil" onClick={onInstall} />}
                    <Row
                      icon={<ExternalLink className="size-4 text-zinc-300" />}
                      label="Guide d'utilisation"
                      href="https://github.com/fazerofgod/Sweeprr/blob/main/docs/FONCTIONNEMENT.md"
                    />
                  </Section>
                  <p className="text-[11px] text-zinc-600 text-center">Sweeprr {version}</p>
                </>
              )}

              {page === 'encoder' && (
                <>
                  <EncoderSection {...encoder} />
                  <Section title="Résultat">
                    <Choice
                      label="Niveau de réduction proposé"
                      hint={LEVELS[settings.defaultLevel].note}
                      value={String(settings.defaultLevel)}
                      options={[-2, -1, 0, 1, 2].map((l) => [String(l), LEVELS[l].label.replace('Qualité max', 'Max').replace('Haute qualité', 'Haute')])}
                      onChange={(v) => update('defaultLevel', Number(v))}
                    />
                    <Toggle
                      label="Alerte en fin de conversion"
                      hint="Quand un film ou une saison a fini d'être réduit, app ouverte"
                      on={settings.notifyEncoded}
                      onChange={notify}
                    />
                  </Section>
                </>
              )}

              {page === 'display' && (
                <Section>
                  <Choice
                    label="Navigation"
                    value={settings.nav}
                    options={[
                      ['dropdown', 'Menu déroulant'],
                      ['tabs', 'Onglets'],
                    ]}
                    onChange={(v) => update('nav', v)}
                  />
                  <Toggle label="Jauge de stockage" hint="Espace occupé, libéré et estimé" on={settings.gauge} onChange={(v) => update('gauge', v)} />
                  <Toggle
                    label="Boutons toujours visibles"
                    hint="Sinon, ils apparaissent d'un tap sur l'affiche"
                    on={settings.alwaysControls}
                    onChange={(v) => update('alwaysControls', v)}
                  />
                </Section>
              )}

              {page === 'sorting' && (
                <>
                  <Section title="Cartes proposées">
                    <Choice
                      label="Ordre des cartes"
                      hint={{ smart: 'Jamais vus, puis les plus lourds, puis les moins bien notés', size: 'Les plus lourds d’abord', rating: 'Les moins bien notés d’abord' }[settings.sort]}
                      value={settings.sort}
                      options={[
                        ['smart', 'Intelligent'],
                        ['size', 'Poids'],
                        ['rating', 'Note'],
                      ]}
                      onChange={(v) => update('sort', v)}
                    />
                    <Choice
                      label="Ignorer les petits fichiers"
                      hint={settings.minSize ? `Les films et saisons de moins de ${settings.minSize} Go ne sont pas proposés` : 'Tout est proposé'}
                      value={String(settings.minSize)}
                      options={[
                        ['0', 'Tout'],
                        ['1', '> 1 Go'],
                        ['5', '> 5 Go'],
                      ]}
                      onChange={(v) => update('minSize', Number(v))}
                    />
                  </Section>
                  <Section title="Gestes">
                    <Toggle
                      label="Confirmer avant de supprimer"
                      hint="Une question avant chaque suppression"
                      on={settings.confirmDelete}
                      onChange={(v) => update('confirmDelete', v)}
                    />
                    <Toggle
                      label="Mode gaucher"
                      hint="Glisser à droite pour supprimer, à gauche pour garder"
                      on={settings.lefty}
                      onChange={(v) => update('lefty', v)}
                    />
                    <Toggle
                      label="Glisser dans la liste"
                      hint="Supprimer ou garder directement sur un bloc"
                      on={settings.listSwipe}
                      onChange={(v) => update('listSwipe', v)}
                    />
                    <Toggle label="Vibrations" hint="À chaque choix (Android)" on={settings.haptics} onChange={(v) => update('haptics', v)} />
                  </Section>
                </>
              )}

              {page === 'services' && (
                <>
                  <ArrSection app="sonarr" />
                  <ArrSection app="radarr" />
                  <SyncSection />
                </>
              )}
            </div>
          )}
        </div>
      </aside>
    </div>
  )
}

function Conversions({ items, onCancel, hold }: { items: Item[]; onCancel: (item: Item) => void; hold?: string | null }) {
  const groups: [string, Item[]][] = [
    ['En cours', items.filter((i) => i.status === 'encoding')],
    ['Prévues', items.filter((i) => i.status === 'queued')],
    ['À confirmer dans la Revue', items.filter((i) => !i.status || i.status === 'pending')],
    ['Erreurs', items.filter((i) => i.status === 'error')],
    ['Terminées', items.filter((i) => i.status === 'encoded')],
  ]
  if (!items.length) return <p className="px-4 py-6 text-xs text-zinc-500">Aucune conversion. Touche « Réduire » sur une carte pour en prévoir une.</p>
  return (
    <div className="flex-1 min-h-0 overflow-y-auto overscroll-contain touch-pan-y no-scrollbar px-4 py-3 flex flex-col gap-4">
      {hold && <p className="text-[10.5px] text-amber-300">En pause : {hold}</p>}
      {groups
        .filter(([, list]) => list.length)
        .map(([title, list]) => (
          <Section key={title} title={`${title} · ${list.length}`}>
            {list.map((i) => (
              <div key={i.card.id} className="flex items-center gap-2.5 py-2 border-b border-zinc-900 last:border-0">
                <img src={`/api/thumb/${i.card.id}?v=clean`} alt="" loading="lazy" className="w-8 aspect-[2/3] rounded object-cover bg-zinc-800 shrink-0" />
                <div className="min-w-0 flex-1">
                  <p className="text-xs text-zinc-100 truncate">{i.card.title}</p>
                  {i.status === 'encoding' ? (
                    <div className="mt-1 flex items-center gap-2">
                      <div className="flex-1 h-1.5 rounded-full bg-zinc-800 overflow-hidden">
                        <div className="h-full bg-amber-400 transition-all" style={{ width: `${(i.progress ?? 0) * 100}%` }} />
                      </div>
                      <span className="text-[10px] tabular-nums text-amber-300">{Math.round((i.progress ?? 0) * 100)} %</span>
                    </div>
                  ) : i.status === 'encoded' ? (
                    <p className="text-[10.5px] text-emerald-400 tabular-nums">
                      {formatSize(i.card.size_bytes)} → {formatSize(i.after_bytes ?? 0)} (−{formatSize(gain(i))})
                    </p>
                  ) : i.status === 'error' ? (
                    <p className="text-[10.5px] text-rose-400 break-words">{i.error}</p>
                  ) : (
                    <p className="text-[10.5px] text-zinc-500 tabular-nums">
                      {formatSize(i.card.size_bytes)} · gain estimé ~ {formatSize(gain(i))}
                    </p>
                  )}
                </div>
                {(!i.status || ['pending', 'queued', 'error'].includes(i.status)) && (
                  <button
                    type="button"
                    onClick={() => onCancel(i)}
                    className="px-2.5 py-1.5 rounded-lg bg-zinc-900 border border-zinc-800 text-[10.5px] font-medium text-zinc-300 active:scale-95"
                  >
                    Annuler
                  </button>
                )}
              </div>
            ))}
          </Section>
        ))}
      <p className="text-[10.5px] text-zinc-600">
        Une conversion en cours ne s'annule pas, mais se met en pause (Menu → Quand et comment réduire). Une conversion terminée se défait depuis la Revue (« Restaurer l'original »).
      </p>
    </div>
  )
}

function Section({ title, children }: { title?: string; children: ReactNode }) {
  return (
    <section>
      {title && <h3 className="text-xs font-semibold text-zinc-400 mb-1.5 px-1">{title}</h3>}
      <div className="flex flex-col rounded-2xl bg-zinc-900/70 px-3 py-1">{children}</div>
    </section>
  )
}

function Toggle({ label, hint, on, onChange }: { label: string; hint?: string; on: boolean; onChange: (v: boolean) => void }) {
  return (
    <button type="button" role="switch" aria-checked={on} onClick={() => onChange(!on)} className="flex items-center gap-3 min-h-11 py-2 text-left">
      <span className="flex-1 min-w-0">
        <span className="block text-sm text-zinc-100">{label}</span>
        {hint && <span className="block text-[11px] text-zinc-400">{hint}</span>}
      </span>
      <span className={`w-9 h-5 rounded-full p-0.5 transition-colors shrink-0 ${on ? 'bg-emerald-500' : 'bg-zinc-700'}`}>
        <span className={`block size-4 rounded-full bg-white transition-transform ${on ? 'translate-x-4' : ''}`} />
      </span>
    </button>
  )
}

function Choice<T extends string>({
  label,
  hint,
  value,
  options,
  onChange,
}: {
  label: string
  hint?: string
  value: T
  options: [T, string][]
  onChange: (v: T) => void
}) {
  return (
    <div className="py-2">
      <span className="block text-sm text-zinc-100 mb-1.5">{label}</span>
      <div className="flex p-0.5 rounded-lg bg-zinc-950 border border-zinc-800">
        {options.map(([v, l]) => (
          <button
            key={v}
            type="button"
            onClick={() => onChange(v)}
            className={`flex-1 px-1 py-2 rounded-md text-[11px] font-medium transition-colors ${value === v ? 'bg-zinc-700 text-white' : 'text-zinc-400'}`}
          >
            {l}
          </button>
        ))}
      </div>
      {hint && <span className="block text-[11px] text-zinc-400 mt-1">{hint}</span>}
    </div>
  )
}

function Row({
  icon,
  label,
  hint,
  onClick,
  href,
  disabled,
  more, // opens another page
}: {
  icon: ReactNode
  label: string
  hint?: string
  onClick?: () => void
  href?: string
  disabled?: boolean
  more?: boolean
}) {
  const cls = 'flex items-center gap-3 min-h-11 py-2 text-left active:opacity-60 transition-opacity disabled:opacity-60'
  const content = (
    <>
      {icon}
      <span className="flex-1 min-w-0">
        <span className="block text-sm text-zinc-100">{label}</span>
        {hint && <span className="block text-[11px] text-zinc-400">{hint}</span>}
      </span>
      {more && <ChevronRight className="size-4 text-zinc-600" />}
    </>
  )
  return href ? (
    <a href={href} target="_blank" rel="noreferrer" className={cls}>
      {content}
    </a>
  ) : (
    <button type="button" onClick={onClick} disabled={disabled} className={cls}>
      {content}
    </button>
  )
}

type EncoderOptions = {
  paused: boolean
  windows_on: boolean
  windows: { start: string; end: string }[]
  pause_on_play: boolean
  idle_only: boolean
  hold: string | null // why encoding is waiting right now
}

/** Server-side (the NAS does the work), so shared by every device, unlike the other settings. */
function useEncoder() {
  const [options, setOptions] = useState<EncoderOptions | null>(null)
  const [error, setError] = useState(false)
  // Saves go out one after the other, so the last change always wins.
  const saving = useRef<Promise<void>>(Promise.resolve())
  // Later answers only refresh the status: they never overwrite a field being edited.
  const receive = (r: Response) =>
    r.ok
      ? r.json().then((o: EncoderOptions) => {
          setOptions((cur) => (cur ? { ...cur, hold: o.hold } : o))
          setError(false)
        })
      : Promise.reject()
  useEffect(() => {
    const load = () => fetch('/api/settings/encoder').then(receive).catch(() => setError(true))
    load()
    const t = window.setInterval(load, 5000)
    return () => clearInterval(t)
  }, [])
  const save = (change: Partial<EncoderOptions>) => {
    if (!options) return
    const next = { ...options, ...change }
    setOptions(next)
    saving.current = saving.current.then(() =>
      fetch('/api/settings/encoder', { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(next) })
        .then(receive)
        // Not saved: drop the local copy, the next poll shows what the NAS really has.
        .catch(() => (setOptions(null), setError(true))),
    )
  }
  return { options, save, error }
}

function EncoderSection({ options: o, save, error }: ReturnType<typeof useEncoder>) {
  const time = (i: number, key: 'start' | 'end', label: string) => (
    <input
      type="time"
      aria-label={`${label}, plage ${i + 1}`}
      value={o!.windows[i][key]}
      // An emptied field is ignored: a window always has two times.
      onChange={(e) => e.target.value && save({ windows: o!.windows.map((w, j) => (j === i ? { ...w, [key]: e.target.value } : w)) })}
      className="flex-1 min-w-0 h-9 px-2 rounded-lg bg-zinc-900 border border-zinc-700 text-base text-zinc-100 tabular-nums"
    />
  )
  return (
    <Section title="Conversions (sur le NAS)">
      {error && <p role="alert" className="text-[10.5px] text-rose-300">Réglages des conversions indisponibles (serveur injoignable).</p>}
      {o && (
        <>
          {o.hold && <p className="text-[10.5px] text-amber-300">En pause : {o.hold}</p>}
          <Toggle
            label="Mettre en pause"
            hint="La conversion en cours est figée et reprend là où elle en était"
            on={o.paused}
            onChange={(v) => save({ paused: v })}
          />
          <Toggle
            label="Limiter à des plages horaires"
            hint="En dehors, les conversions attendent"
            on={o.windows_on}
            onChange={(v) => save({ windows_on: v })}
          />
          {o.windows_on && (
            <div className="flex flex-col gap-2 pb-2">
              {o.windows.map((_, i) => (
                <div key={i} className="flex items-center gap-2 text-xs text-zinc-400">
                  {time(i, 'start', 'Début')}
                  à
                  {time(i, 'end', 'Fin')}
                  <button
                    type="button"
                    aria-label={`Retirer la plage ${i + 1}`}
                    disabled={o.windows.length === 1}
                    onClick={() => save({ windows: o.windows.filter((_, j) => j !== i) })}
                    className="size-9 shrink-0 rounded-lg flex items-center justify-center text-zinc-400 disabled:opacity-25"
                  >
                    <X className="size-4" />
                  </button>
                </div>
              ))}
              {o.windows.length < 12 && (
                <button
                  type="button"
                  onClick={() => save({ windows: [...o.windows, { start: '13:00', end: '17:00' }] })}
                  className="flex items-center gap-1.5 py-1.5 text-xs font-medium text-zinc-300"
                >
                  <Plus className="size-4" /> Ajouter une plage
                </button>
              )}
            </div>
          )}
          <Toggle
            label="Pause pendant une lecture Plex"
            hint="Reprend quand plus personne ne regarde de vidéo"
            on={o.pause_on_play}
            onChange={(v) => save({ pause_on_play: v })}
          />
          <Toggle
            label="Seulement quand le NAS est au repos"
            hint="Détecte les creux : pause dès que le NAS travaille à autre chose"
            on={o.idle_only}
            onChange={(v) => save({ idle_only: v })}
          />
        </>
      )}
    </Section>
  )
}

type Usage = { files: number; bytes: number; deleted: number; encoded: number }

type SonarrOptions = { recycle_bin: string; days: number; suggested: string }
const JSON_HEADERS = { 'Content-Type': 'application/json' }
const reply = (r: Response) => (r.ok ? r.json() : r.json().then((e) => Promise.reject(e.detail)))

/** Key of Sonarr or Radarr, and what it does with the version it replaces. The recycle bin itself is a setting of that app. */
function ArrSection({ app }: { app: 'sonarr' | 'radarr' }) {
  const name = app === 'sonarr' ? 'Sonarr' : 'Radarr'
  const url = `/api/settings/sonarr?app=${app}`
  const [options, setOptions] = useState<SonarrOptions | null>(null)
  const [folder, setFolder] = useState('')
  const [error, setError] = useState<string | null>(null)
  const show = (o: SonarrOptions) => {
    setOptions(o)
    setFolder(o.recycle_bin || o.suggested)
    setError(null)
  }
  const fail = (e: unknown) => setError(typeof e === 'string' ? e : 'Réglage impossible (serveur injoignable)')
  const load = () => fetch(url).then(reply).then(show).catch(fail)
  useEffect(() => {
    load()
  }, [])
  const save = (recycle_bin: string, days: number) =>
    fetch(url, { method: 'PUT', headers: JSON_HEADERS, body: JSON.stringify({ recycle_bin, days: days || 7 }) })
      .then(reply)
      .then(show)
      .catch(fail)

  const kept = options?.recycle_bin ? String(options.days) : '0'
  return (
      <Section title={name}>
      <ApiKeyField name={app === 'sonarr' ? 'SONARR_API_KEY' : 'RADARR_API_KEY'} label={`Clé API ${name}`} onSaved={load} />
      {options && (
        <>
          <Choice
            label="Garder l'ancienne version"
            hint={
              options.recycle_bin
                ? `Corbeille de ${name} : ${options.recycle_bin}. Vaut pour tout ce que ${name} supprime`
                : `Un fichier remplacé par ${name} est effacé définitivement`
            }
            value={kept}
            options={[
              ['0', 'Non'],
              ['7', '7 jours'],
              ['30', '30 jours'],
              ...(['0', '7', '30'].includes(kept) ? [] : [[kept, `${kept} jours`] as [string, string]]),
            ]}
            onChange={(v) => (v !== '0' && !folder.trim() ? setError('Indique d’abord un dossier pour la corbeille') : save(v === '0' ? '' : folder.trim(), Number(v)))}
          />
          <label className="flex flex-col gap-1.5 py-2">
            <span className="text-[10.5px] text-zinc-500">Dossier de la corbeille, hors des dossiers de {app === 'sonarr' ? 'séries' : 'films'}</span>
            <input
              type="text"
              value={folder}
              onChange={(e) => setFolder(e.target.value)}
              onBlur={() => options.recycle_bin && folder.trim() && folder.trim() !== options.recycle_bin && save(folder.trim(), options.days)}
              placeholder="/volume2/data/corbeille"
              className="bg-zinc-900 border border-zinc-700 rounded-lg px-2 py-1.5 text-base text-white"
            />
          </label>
        </>
      )}
      {error && (
        <p role="alert" className="text-[10.5px] text-amber-300 break-words">
          {error}
        </p>
      )}
      </Section>
  )
}

type SyncStatus = {
  enabled: boolean
  running: boolean
  done: number
  total: number
  failed: number
  skipped: number
  eta_seconds: number | null
  error: string | null
}

/** Plex -> Radarr/Sonarr, run by the server: only its switch and its progress here. */
function SyncSection() {
  const [sync, setSync] = useState<SyncStatus | null>(null)
  const [unreachable, setUnreachable] = useState(false)
  // Saves go out one after the other; no poll is read while one is on its way, nor if sent before it.
  const saving = useRef<Promise<void>>(Promise.resolve())
  const pending = useRef(0)
  const saves = useRef(0)
  useEffect(() => {
    const load = () => {
      if (pending.current) return
      const at = saves.current
      fetch('/api/settings/sync')
        .then(reply)
        .then((s: SyncStatus) => {
          if (at !== saves.current) return
          setSync(s)
          setUnreachable(false)
        })
        .catch(() => setUnreachable(true))
    }
    load()
    const t = window.setInterval(load, 5000)
    return () => clearInterval(t)
  }, [])
  const toggle = (enabled: boolean) => {
    saves.current++
    pending.current++
    setSync((s) => s && { ...s, enabled })
    saving.current = saving.current.then(() =>
      fetch('/api/settings/sync', { method: 'PUT', headers: JSON_HEADERS, body: JSON.stringify({ enabled }) })
        .then(reply)
        .then((s: SyncStatus) => {
          if (pending.current === 1) setSync(s)
          setUnreachable(false)
        })
        // Not saved: drop the local copy, the next poll shows what the server really has.
        .catch(() => (setSync(null), setUnreachable(true)))
        .finally(() => void pending.current--),
    )
  }
  const s = sync
  return (
    <Section title="Synchronisation">
      {unreachable && <p role="alert" className="py-2 text-[10.5px] text-rose-300">Synchronisation indisponible (serveur injoignable).</p>}
      {s && (
        <>
          <Toggle label="Synchroniser Plex et Radarr" hint="Ajoute tes films à Radarr et tes séries à Sonarr, sans rien télécharger" on={s.enabled} onChange={toggle} />
          {(s.running || s.total > 0) && (
            <p className="pb-2 text-[11px] text-zinc-400 tabular-nums">
              {s.done}/{s.total} médias traités
              {s.running && ` (temps restant${s.eta_seconds == null ? ' : calcul…' : ` ${formatDuration(s.eta_seconds)}`})`}
              {s.failed > 0 && ` · ${s.failed} échec(s)`}
              {s.skipped > 0 && ` · ${s.skipped} sans identifiant IMDb`}
            </p>
          )}
          {s.error && <p className="pb-2 text-[11px] text-amber-300 break-words">{s.error}</p>}
        </>
      )}
    </Section>
  )
}

/** Write-only: the server says whether a key is known, never which one. Saved when leaving the field. */
function ApiKeyField({ name, label, onSaved }: { name: string; label: string; onSaved?: () => void }) {
  const [val, setVal] = useState('')
  const [known, setKnown] = useState(false)
  const [error, setError] = useState(false)
  useEffect(() => {
    fetch('/api/settings/config')
      .then(reply)
      .then((keys) => setKnown(keys[name]))
      .catch(() => {})
  }, [name])

  const save = () => {
    if (!val.trim()) return
    fetch('/api/settings/config', { method: 'POST', headers: JSON_HEADERS, body: JSON.stringify({ key: name, value: val.trim() }) })
      .then(reply)
      .then((keys) => {
        setKnown(keys[name])
        setVal('')
        setError(false)
        onSaved?.()
      })
      .catch(() => setError(true))
  }
  return (
    <label className="flex flex-col gap-1.5 py-2">
      <span className="text-[10px] text-zinc-500 uppercase font-semibold">{label}</span>
      <input
        type="password"
        autoComplete="off"
        value={val}
        onChange={(e) => setVal(e.target.value)}
        onBlur={save}
        onKeyDown={(e) => e.key === 'Enter' && e.currentTarget.blur()}
        placeholder={known ? 'Enregistrée · saisir pour remplacer' : 'Non configurée'}
        className="bg-zinc-900 border border-zinc-700 rounded-lg px-2 py-1.5 text-base text-white"
      />
      {error && <span className="text-[10.5px] text-rose-300">Clé non enregistrée : vérifie qu'elle est complète</span>}
    </label>
  )
}

/** The only way Sweeprr deletes files for good: typed confirmation, and the API checks it too. */
/** Empties the quarantine, or (bin) the recycle bins of Sonarr and Radarr. */
function PurgeRow({ bin = false }: { bin?: boolean }) {
  const url = bin ? '/api/recycle-bin' : '/api/quarantine'
  const place = bin ? 'la corbeille' : 'la quarantaine'
  const [usage, setUsage] = useState<Usage | null>(null)
  const [open, setOpen] = useState(false)
  const [typed, setTyped] = useState('')
  const [busy, setBusy] = useState(false)
  const [result, setResult] = useState<string | null>(null)
  const load = () =>
    fetch(url)
      .then((r) => (r.ok ? r.json() : Promise.reject()))
      .then(setUsage)
      .catch(() => {})
  useEffect(() => {
    load()
  }, [])
  const purge = () => {
    setBusy(true)
    fetch(`${url}/purge`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ confirm: 'VIDER' }) })
      .then(async (r) => {
        const body = await r.json()
        if (!r.ok) throw new Error(body.detail ?? `Erreur ${r.status}`)
        setResult(`${formatSize(body.freed)} libérés`)
        setOpen(false)
        setTyped('')
        load()
      })
      .catch((e) => setResult(String(e.message)))
      .finally(() => setBusy(false))
  }
  const empty = !usage || usage.files === 0
  return (
    <>
      <Row
        icon={<Trash2 className="size-4 text-rose-300" />}
        label={bin ? 'Vider la corbeille Sonarr et Radarr' : 'Vider la quarantaine'}
        hint={result ?? (empty ? (bin ? 'Aucune ancienne version' : 'Rien en quarantaine') : `${formatSize(usage.bytes)} · ${usage.files} fichier(s)`)}
        disabled={empty}
        onClick={() => setOpen(true)}
      />
      {open && usage && (
        <Modal title={`Vider ${place} ?`} onClose={() => setOpen(false)}>
          <p className="text-xs text-zinc-300 leading-relaxed">
            <strong className="text-white">{formatSize(usage.bytes)}</strong> seront supprimés <strong className="text-rose-300">définitivement</strong> :
            {bin && ' les anciennes versions que Sonarr et Radarr ont remplacées ou supprimées'}
            {usage.deleted > 0 && ` ${usage.deleted} élément(s) supprimé(s)`}
            {usage.deleted > 0 && usage.encoded > 0 && ' et'}
            {usage.encoded > 0 && ` les originaux de ${usage.encoded} élément(s) réduit(s), qui ne pourront plus être restaurés`}.
          </p>
          <p className="text-xs text-zinc-400 mt-2">Impossible à annuler. Tape VIDER pour confirmer.</p>
          <input
            value={typed}
            onChange={(e) => setTyped(e.target.value)}
            autoCapitalize="characters"
            autoCorrect="off"
            placeholder="VIDER"
            className="mt-2 w-full rounded-lg bg-zinc-950 border border-zinc-700 px-2.5 py-2 text-base text-zinc-100"
          />
          <button
            type="button"
            disabled={typed.trim().toUpperCase() !== 'VIDER' || busy}
            onClick={purge}
            className="mt-3 w-full py-2.5 rounded-xl bg-rose-600 text-white text-sm font-semibold disabled:opacity-40 flex items-center justify-center gap-2"
          >
            {busy && <Loader2 className="size-4 animate-spin" />}
            Supprimer définitivement
          </button>
        </Modal>
      )}
    </>
  )
}
