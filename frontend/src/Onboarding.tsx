import { ArrowLeft, ArrowRight, ArrowUpDown, Check, Loader2, MousePointerClick, ShieldCheck, SkipForward, X } from 'lucide-react'
import { useEffect, useRef, useState, type ReactNode } from 'react'

export type Setup = { configured: boolean; url: string; cards: number }
type Step = 'welcome' | 'plex' | 'scan'

const post = (url: string, body?: unknown) =>
  fetch(url, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: body ? JSON.stringify(body) : undefined }).then(async (r) => {
    const data = await r.json().catch(() => ({}))
    if (!r.ok) throw new Error(typeof data.detail === 'string' ? data.detail : `Erreur ${r.status}`)
    return data
  })

/** First run: what Sweeprr does, link a Plex account, read the library. Also reopened from Réglages to change account. */
export function Onboarding({ setup, onDone, onClose }: { setup: Setup; onDone: () => void; onClose?: () => void }) {
  const [step, setStep] = useState<Step>(onClose ? 'plex' : setup.configured ? 'scan' : 'welcome')
  return (
    <div className="fixed inset-0 z-[60] bg-[#090a0d] text-zinc-100 flex flex-col overflow-y-auto pt-[max(1rem,env(safe-area-inset-top))] pb-[max(1rem,env(safe-area-inset-bottom))] pl-[max(1.25rem,env(safe-area-inset-left))] pr-[max(1.25rem,env(safe-area-inset-right))]">
      <div className="w-full max-w-md mx-auto flex-1 flex flex-col">
        {onClose && (
          <button type="button" aria-label="Fermer" onClick={onClose} className="self-end size-9 rounded-lg bg-zinc-800 flex items-center justify-center text-zinc-300">
            <X className="size-4" />
          </button>
        )}
        {step === 'welcome' && <Welcome onNext={() => setStep('plex')} />}
        {step === 'plex' && <Plex defaultUrl={setup.url} onBack={onClose ? undefined : () => setStep('welcome')} onLinked={() => setStep('scan')} />}
        {step === 'scan' && <Scan onDone={onDone} />}
      </div>
    </div>
  )
}

function Welcome({ onNext }: { onNext: () => void }) {
  const rows: [ReactNode, string, string][] = [
    [<ArrowLeft className="size-4 text-rose-300" />, 'Glisse à gauche', 'pour supprimer'],
    [<ArrowRight className="size-4 text-emerald-300" />, 'Glisse à droite', 'pour garder'],
    [<ArrowUpDown className="size-4 text-amber-300" />, 'Glisse vers le haut ou le bas', 'pour voir la liste'],
    [<SkipForward className="size-4 text-violet-300" />, 'Passer', 'remet la carte en fin de pile'],
    [<MousePointerClick className="size-4 text-zinc-300" />, 'Double tap', 'retourne la carte : poids, qualité, réduction'],
  ]
  return (
    <div className="flex-1 flex flex-col justify-center gap-6">
      <div className="flex flex-col items-center text-center gap-3">
        <img src="/icon-192.png" alt="" className="size-20 rounded-2xl" />
        <h1 className="text-2xl font-bold">Bienvenue dans Sweeprr</h1>
        <p className="text-sm text-zinc-400">Fais le ménage dans ta médiathèque Plex, une carte à la fois.</p>
      </div>
      <ul className="flex flex-col gap-2.5">
        {rows.map(([icon, title, text]) => (
          <li key={title} className="flex items-center gap-3 rounded-xl bg-zinc-900 border border-zinc-800 px-3 py-2.5">
            <span className="size-8 rounded-lg bg-zinc-800 flex items-center justify-center shrink-0">{icon}</span>
            <span className="text-xs">
              <strong className="text-white">{title}</strong> <span className="text-zinc-400">{text}</span>
            </span>
          </li>
        ))}
      </ul>
      <p className="flex items-start gap-2 text-[11px] text-zinc-400">
        <ShieldCheck className="size-4 text-emerald-300 shrink-0" />
        Rien n'est effacé tout de suite : tes choix se confirment dans la Revue, et tout reste restaurable depuis la quarantaine.
      </p>
      <Primary onClick={onNext}>Commencer</Primary>
    </div>
  )
}

function Plex({ defaultUrl, onBack, onLinked }: { defaultUrl: string; onBack?: () => void; onLinked: () => void }) {
  const [url, setUrl] = useState(defaultUrl)
  const [token, setToken] = useState('')
  const [busy, setBusy] = useState(false)
  const [waiting, setWaiting] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const stop = useRef(false)
  useEffect(
    () => () => {
      stop.current = true
    },
    [],
  )

  const signIn = async () => {
    setError(null)
    // Opened during the tap, or Safari blocks the pop-up; filled in once the PIN exists.
    const tab = window.open('', '_blank')
    setBusy(true)
    try {
      const pin = await post('/api/setup/pin')
      if (tab) tab.location.href = pin.auth_url
      else window.location.href = pin.auth_url
      setWaiting(true)
      stop.current = false
      for (let i = 0; i < 150 && !stop.current; i++) {
        await new Promise((r) => setTimeout(r, 2000))
        const res = await post(`/api/setup/pin/${pin.id}`, { url })
        if (res.done) return onLinked()
      }
      if (!stop.current) setError('Délai dépassé : recommence la connexion.')
    } catch (e) {
      tab?.close()
      setError(String((e as Error).message))
    } finally {
      setBusy(false)
      setWaiting(false)
    }
  }

  const withToken = async () => {
    setError(null)
    setBusy(true)
    try {
      await post('/api/setup', { url, token: token.trim() || undefined })
      onLinked()
    } catch (e) {
      setError(String((e as Error).message))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="flex-1 flex flex-col justify-center gap-5">
      <div className="flex flex-col gap-1.5">
        <h1 className="text-xl font-bold">Connecte ton Plex</h1>
        <p className="text-xs text-zinc-400">Sweeprr lit ta médiathèque Plex. Ton identifiant reste sur ton NAS, il n'est jamais renvoyé au téléphone.</p>
      </div>
      <Primary onClick={signIn} disabled={busy}>
        {waiting ? (
          <>
            <Loader2 className="size-4 animate-spin" /> En attente de plex.tv…
          </>
        ) : (
          'Se connecter avec Plex'
        )}
      </Primary>
      {waiting && (
        <p className="text-[11px] text-zinc-400 -mt-2">
          Valide l'accès dans l'onglet Plex qui vient de s'ouvrir, puis reviens ici : la suite se fait toute seule.
        </p>
      )}
      <details className="rounded-xl bg-zinc-900 border border-zinc-800 px-3 py-2.5 text-xs">
        <summary className="cursor-pointer text-zinc-300">Options avancées</summary>
        <label className="block mt-3 text-zinc-400">
          Adresse du serveur Plex vue depuis le NAS
          <input
            value={url}
            onChange={(e) => setUrl(e.target.value)}
            inputMode="url"
            autoCapitalize="none"
            autoCorrect="off"
            className="mt-1 w-full rounded-lg bg-zinc-950 border border-zinc-700 px-2.5 py-2 text-base text-zinc-100"
          />
        </label>
        <span className="block mt-1 text-[10.5px] text-zinc-500">Plex sur le même NAS : laisse http://host.docker.internal:32400.</span>
        <label className="block mt-3 text-zinc-400">
          Ou colle un token Plex
          <input
            value={token}
            onChange={(e) => setToken(e.target.value)}
            type="password"
            autoCapitalize="none"
            autoCorrect="off"
            placeholder="vide = garder le compte déjà lié"
            className="mt-1 w-full rounded-lg bg-zinc-950 border border-zinc-700 px-2.5 py-2 text-base text-zinc-100"
          />
        </label>
        <button type="button" onClick={withToken} disabled={busy} className="mt-3 w-full rounded-lg bg-zinc-800 py-2 text-zinc-100 disabled:opacity-50">
          Tester et enregistrer
        </button>
      </details>
      {error && <p className="text-xs text-rose-300">{error}</p>}
      {onBack && (
        <button type="button" onClick={onBack} className="text-xs text-zinc-500 self-center">
          Retour
        </button>
      )}
    </div>
  )
}

function Scan({ onDone }: { onDone: () => void }) {
  const [state, setState] = useState<'running' | 'ok' | 'error'>('running')
  const [count, setCount] = useState(0)
  const [attempt, setAttempt] = useState(0)
  useEffect(() => {
    let cancelled = false
    setState('running')
    post('/api/scan')
      .then((r) => !cancelled && (setCount(r.scanned), setState('ok')))
      .catch(() => !cancelled && setState('error'))
    return () => {
      cancelled = true
    }
  }, [attempt])
  return (
    <div className="flex-1 flex flex-col justify-center items-center text-center gap-5">
      {state === 'running' && (
        <>
          <Loader2 className="size-10 text-orange-300 animate-spin" />
          <h1 className="text-xl font-bold">Lecture de ta médiathèque…</h1>
          <p className="text-xs text-zinc-400">1 à 10 minutes selon sa taille. Garde cette page ouverte.</p>
        </>
      )}
      {state === 'ok' && (
        <>
          <span className="size-14 rounded-full bg-emerald-500/15 flex items-center justify-center">
            <Check className="size-7 text-emerald-300" />
          </span>
          <h1 className="text-xl font-bold">{count} films et saisons trouvés</h1>
          <p className="text-xs text-zinc-400">Les plus lourds et les jamais vus arrivent en premier. Tout se règle ensuite dans le menu ☰.</p>
          <Primary onClick={onDone}>Trier ma médiathèque</Primary>
        </>
      )}
      {state === 'error' && (
        <>
          <h1 className="text-xl font-bold">La lecture a échoué</h1>
          <p className="text-xs text-zinc-400">Plex ne répond pas depuis le NAS. Vérifie qu'il tourne, puis réessaie.</p>
          <Primary onClick={() => setAttempt((n) => n + 1)}>Réessayer</Primary>
        </>
      )}
    </div>
  )
}

function Primary({ children, onClick, disabled }: { children: ReactNode; onClick: () => void; disabled?: boolean }) {
  return (
    <button
      type="button"
      onClick={onClick}
      disabled={disabled}
      className="w-full rounded-xl bg-gradient-to-r from-orange-500 to-pink-500 py-3 text-sm font-semibold text-white flex items-center justify-center gap-2 disabled:opacity-70 active:scale-[0.98]"
    >
      {children}
    </button>
  )
}
