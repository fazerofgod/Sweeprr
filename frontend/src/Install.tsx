import { Download, MoreVertical, Share, SquarePlus, X } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Modal } from './Modal'

type PromptEvent = Event & { prompt: () => Promise<void>; userChoice: Promise<{ outcome: string }> }
const DISMISSED = 'sweeprr.installDismissed'
const WEEK = 7 * 24 * 3600 * 1000
const isIOS = () => /iPhone|iPad|iPod/.test(navigator.userAgent) || (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1)

/** Android/Chrome over HTTPS offers a native install prompt; elsewhere (iPhone, plain http) we show the steps. */
export function useInstall() {
  const [prompt, setPrompt] = useState<PromptEvent | null>(null)
  const [guide, setGuide] = useState(false)
  useEffect(() => {
    const onPrompt = (e: Event) => {
      e.preventDefault()
      setPrompt(e as PromptEvent)
    }
    window.addEventListener('beforeinstallprompt', onPrompt)
    return () => window.removeEventListener('beforeinstallprompt', onPrompt)
  }, [])
  const install = () => {
    if (prompt) prompt.prompt().then(() => setPrompt(null))
    else setGuide(true)
  }
  return { install, guide, closeGuide: () => setGuide(false) }
}

/** Shown in a browser tab only (never in the installed app); hidden for a week once closed. */
export function InstallBanner({ onInstall }: { onInstall: () => void }) {
  const [hidden, setHidden] = useState(() => Date.now() - Number(localStorage.getItem(DISMISSED) ?? 0) < WEEK)
  if (hidden) return null
  return (
    <div className="flex items-center gap-2.5 px-3 py-2 rounded-xl bg-gradient-to-r from-orange-500/15 to-pink-500/15 border border-orange-400/25">
      <img src="/icon-180.png" alt="" className="size-8 rounded-lg shrink-0" />
      <p className="flex-1 min-w-0 text-[11px] leading-snug text-zinc-200">
        <strong className="text-white">Installe Sweeprr</strong> sur ton écran d'accueil : plein écran, comme une app.
      </p>
      <button type="button" onClick={onInstall} className="px-2.5 py-1.5 rounded-lg bg-white text-zinc-950 text-[11px] font-semibold shrink-0 active:scale-95">
        Installer
      </button>
      <button
        type="button"
        aria-label="Plus tard"
        onClick={() => {
          localStorage.setItem(DISMISSED, String(Date.now()))
          setHidden(true)
        }}
        className="size-7 -mr-1 flex items-center justify-center text-zinc-400 shrink-0"
      >
        <X className="size-4" />
      </button>
    </div>
  )
}

export function InstallGuide({ onClose }: { onClose: () => void }) {
  const ios = isIOS()
  const steps = ios
    ? [
        { icon: Share, text: <>Touche <strong>Partager</strong>, en bas de Safari (le carré avec une flèche).</> },
        { icon: SquarePlus, text: <>Fais défiler et touche <strong>Sur l'écran d'accueil</strong>.</> },
        { icon: Download, text: <>Touche <strong>Ajouter</strong> : l'icône Sweeprr apparaît sur l'écran d'accueil.</> },
      ]
    : [
        { icon: MoreVertical, text: <>Touche <strong>⋮</strong>, en haut à droite de Chrome.</> },
        { icon: SquarePlus, text: <>Touche <strong>Ajouter à l'écran d'accueil</strong> (ou <strong>Installer l'application</strong>).</> },
        { icon: Download, text: <>Confirme avec <strong>Ajouter</strong>.</> },
      ]
  return (
    <Modal title="Installer sur l'écran d'accueil" onClose={onClose}>
      <ol className="flex flex-col gap-3">
        {steps.map(({ icon: Icon, text }, n) => (
          <li key={n} className="flex items-center gap-3">
            <span className="size-9 rounded-xl bg-zinc-800 border border-zinc-700 flex items-center justify-center shrink-0">
              <Icon className="size-4 text-white" />
            </span>
            <span className="text-xs text-zinc-200 leading-snug">
              <span className="text-zinc-500 mr-1">{n + 1}.</span>
              {text}
            </span>
          </li>
        ))}
      </ol>
      {ios && <p className="mt-3 text-[10.5px] text-zinc-500">Sur iPhone, l'installation ne marche que depuis Safari.</p>}
      <p className="mt-1 text-[10.5px] text-zinc-500">Ensuite, ouvre Sweeprr depuis son icône : il s'affiche en plein écran.</p>
    </Modal>
  )
}
