import { Check, CheckCircle2, ChevronDown, ChevronLeft, Feather, Layers, Menu, RotateCcw, SkipForward, Trash2, X } from 'lucide-react'
import { useCallback, useEffect, useRef, useState } from 'react'
import { flushSync } from 'react-dom'
import { Card, LIBRARIES, Poster, copyCount, delta, formatSize, searchTitle, seasonLabel, shortTitle, type CardData } from './Card'
import { Dedupe } from './Dedupe'
import { estimate, resolve, type Reduction } from './estimate'
import { folderCount, inPile, insertByIndex } from './folder'
import { List } from './List'
import { Lighter, type LighterResults, type Release } from './Lighter'
import { Modal } from './Modal'
import { Saga } from './Saga'
import { Review, gain, isReplacing, weight, type Item } from './Review'
import { InstallBanner, InstallGuide, useInstall } from './Install'
import { Settings } from './Settings'
import { Onboarding, type Setup } from './Onboarding'
import { isStandalone, useSettings } from './prefs'
import { preview, useSwipe, type Action } from './useSwipe'

type Stats = { counts: Record<string, number>; sagas?: number; duplicates?: number; disk: { total: number; used: number } | null; encoder?: string }
// A season opened like a sub-folder: its episodes take the place of the pile, kept aside until we leave.
type Folder = {
  season: CardData
  total: number // episodes, sorted ones included
  saved: { cards: CardData[]; done: boolean; focusId: string | null; want: number; query: string }
}
type Toast = { msg: string; tone: 'neutral' | 'amber' }

type Exit = Action | 'skip'
const EXIT: Record<Exit, string> = {
  delete: 'translate(-130%, 20px) rotate(-18deg)',
  keep: 'translate(130%, 20px) rotate(18deg)',
  compress: 'translate(0, 125%) scale(0.92)',
  skip: 'translate(0, 110%) scale(0.85)',
}
const PAGE = 20
// The list block grows into the poster (and back) where the browser can; instant change elsewhere.
const morph = (f: () => void) => (document.startViewTransition ? document.startViewTransition(() => flushSync(f)) : void f())
// Season <-> episodes: the list rises over the season page, and slides back down when leaving (see index.css).
let trip = 0
const travel = (way: 'in' | 'out', f: () => void) => {
  const root = document.documentElement
  const mine = ++trip
  root.dataset.nav = way
  const end = () => void (mine === trip && delete root.dataset.nav)
  const t = morph(f)
  if (t) t.finished.then(end, end)
  else end()
}

export default function App() {
  const [stats, setStats] = useState<Stats>({ counts: {}, disk: null })
  const [library, setLibrary] = useState('all')
  const [cards, setCards] = useState<CardData[]>([])
  const [done, setDone] = useState(false)
  // Current card by id (the list can pick any of them); unknown or null = first of the stack.
  const [focusId, setFocusId] = useState<string | null>(null)
  const [list, setList] = useState(false)
  // Cards the list view wants loaded: grows as it is scrolled.
  const [want, setWant] = useState(PAGE)
  const [query, setQuery] = useState('') // search of the list view
  // Cards put on the stack from outside the server's pages (a saga): they do not count in the offset.
  const injected = useRef(new Set<string>())
  const [saga, setSaga] = useState(false)
  // A lighter search to start once this card is on top.
  const [wantSearch, setWantSearch] = useState<string | null>(null)
  const [refetch, setRefetch] = useState(0)
  // Dry-run choices, persisted server-side in the queue table (survive reloads and devices).
  const [history, setHistory] = useState<Item[] | null>(null)
  const [review, setReview] = useState(false)
  // Action buttons are hidden until a tap on the poster.
  const [controls, setControls] = useState(false)
  const [trailer, setTrailer] = useState<{ title: string; url: string } | null>(null)
  const [flipped, setFlipped] = useState(false)
  // The Moins/Plus slider stays folded on the back until asked for (Réduire button or its own button).
  const [reduceOpen, setReduceOpen] = useState(false)
  useEffect(() => {
    if (!flipped) setReduceOpen(false)
  }, [flipped])
  const [exit, setExit] = useState<Exit | null>(null)
  const [toast, setToast] = useState<Toast | null>(null)
  const [error, setError] = useState<string | null>(null)
  const toastTimer = useRef<number>(undefined)
  const [settings, updateSetting] = useSettings()
  const [menu, setMenu] = useState(false)
  const [confirmDelete, setConfirmDelete] = useState(false)
  const [dedupe, setDedupe] = useState(false)
  // Lighter releases of the top card: searching, then a drawer with the results or the error.
  const [lighter, setLighter] = useState<{ busy?: boolean; data?: LighterResults; error?: string } | null>(null)
  const [version, setVersion] = useState('')
  const standalone = isStandalone()
  const { install, guide, closeGuide } = useInstall()
  // First run (no Plex account or empty library) shows the onboarding; Réglages can reopen it.
  const [setup, setSetup] = useState<Setup | null>(null)
  const [relink, setRelink] = useState(false)
  const [folder, setFolder] = useState<Folder | null>(null)
  const [opening, setOpening] = useState(false) // fetching a season's episodes
  const folderReq = useRef<AbortController>(undefined)
  // For answers that arrive later: what is on screen then, not what was when they were asked.
  const here = useRef({ library, folder, cards, done, focusId, want, query, history, exit })
  here.current = { library, folder, cards, done, focusId, want, query, history, exit }

  const showToast = useCallback((msg: string, tone: Toast['tone'] = 'neutral') => {
    setToast({ msg, tone })
    clearTimeout(toastTimer.current)
    toastTimer.current = window.setTimeout(() => setToast(null), 2800)
  }, [])

  const refreshStats = useCallback(() => {
    fetch('/api/stats')
      .then((r) => (r.ok ? r.json() : Promise.reject()))
      .then(setStats)
      .catch(() => {})
  }, [])
  useEffect(() => {
    const get = (url: string) => fetch(url).then((r) => (r.ok ? r.json() : Promise.reject(new Error(`HTTP ${r.status}`))))
    refreshStats()
    get('/api/health').then((h) => setVersion(h.version ?? '')).catch(() => {})
    get('/api/setup').then(setSetup).catch(() => {})
    get('/api/queue')
      .then(setHistory)
      .catch((e) => setError(String(e)))
  }, [refreshStats])

  // A search filters the whole pile, so every page is needed.
  const searching = list && query.trim() !== ''
  useEffect(() => {
    if (!history || done || cards.length >= (searching ? Infinity : list ? want : 5)) return
    const limit = searching ? 100 : PAGE
    const offset = cards.filter((c) => !injected.current.has(c.id)).length
    let cancelled = false
    // The server already skips queued cards, so the local stack size is the offset.
    fetch(`/api/cards?library=${library}&sort=${settings.sort}&min_size=${settings.minSize * 1e9}&limit=${limit}&offset=${offset}`)
      .then((r) => (r.ok ? r.json() : Promise.reject(new Error(`HTTP ${r.status}`))))
      .then((page: CardData[]) => {
        if (cancelled) return
        for (const p of page) injected.current.delete(p.id) // now part of the server's pages
        const fresh = page.filter((p) => !cards.some((x) => x.id === p.id) && !history.some((h) => h.card.id === p.id))
        setCards((c) => [...c, ...fresh])
        if (page.length < limit) setDone(true)
        // Only cards whose save is still in flight came back: ask again shortly.
        else if (!fresh.length) window.setTimeout(() => setRefetch((n) => n + 1), 300)
      })
      .catch((e) => !cancelled && setError(String(e)))
    return () => {
      cancelled = true
    }
  }, [cards, done, library, history, refetch, settings.sort, settings.minSize, list, want, searching])

  // New library or new order: the stack is rebuilt from the server.
  const reload = useCallback(() => {
    if (here.current.folder) setQuery('') // the folder's search stays in the folder
    setFolder(null)
    injected.current.clear()
    setCards([])
    setDone(false)
    setFlipped(false)
    setFocusId(null)
    setWant(PAGE)
  }, [])
  const selectLibrary = (lib: string) => {
    setLibrary(lib)
    setQuery('')
    reload()
  }
  const firstSort = useRef(true)
  useEffect(() => {
    if (firstSort.current) firstSort.current = false
    else reload()
  }, [settings.sort, settings.minSize, reload])

  const openTrailer = useCallback(
    (card: CardData) =>
      fetch(`/api/trailer/${card.id}`)
        .then((r) => (r.ok ? r.json() : Promise.reject()))
        .then(({ url }) => setTrailer({ title: card.title, url }))
        .catch(() => showToast('Bande-annonce indisponible', 'amber')),
    [showToast],
  )

  const top = cards.find((c) => c.id === focusId) ?? cards[0]
  // Next in line once the current card leaves: its neighbour, so a pick in the middle of the list keeps its place.
  const nextId = (card: CardData) => cards[cards.findIndex((c) => c.id === card.id) + 1]?.id ?? null
  // No VAAPI HEVC encoder on this NAS (AMD/Atom/old Intel): "Réduire" is off everywhere.
  const noEncoder = stats.encoder === 'unavailable'
  // A card with no choice any more goes back where it belongs: the open season, the pile (set aside or not), or nowhere.
  const putBack = useCallback((card: CardData) => {
    const { library, folder } = here.current
    if (inPile(card, library, folder?.season.id)) {
      setCards((c) => (folder ? insertByIndex(c, card) : [card, ...c.filter((x) => x.id !== card.id)]))
      setFocusId(card.id)
    } else if (folder && inPile(card, library))
      setFolder((f) => f && { ...f, saved: { ...f.saved, cards: [card, ...f.saved.cards.filter((x) => x.id !== card.id)] } })
  }, [])
  // The server takes an episode's choice out of its season: read the season's weight again for the Revue and the gauge.
  const syncSeason = useCallback((card: CardData) => {
    const { history } = here.current
    const id = card.kind === 'season' ? card.id : card.meta.season_id
    // Nothing to subtract unless both the season and one of its episodes have a choice.
    if (!id || !history?.some((i) => i.card.id === id) || (card.kind === 'season' && !history.some((i) => i.card.meta.season_id === id))) return
    fetch('/api/queue')
      .then((r) => (r.ok ? r.json() : Promise.reject()))
      .then((next: Item[]) => {
        const season = next.find((i) => i.card.id === id)
        if (season) setHistory((h) => h && h.map((i) => (i.card.id === id ? season : i)))
      })
      .catch(() => {})
  }, [])
  const act = useCallback(
    (action: Action, reduction?: Reduction, confirmed = false, card = top, replacement?: Item['replacement']) => {
      if (!card || exit || !history) return
      // In this pile a delete means "one of the copies", never the whole film.
      if (action === 'delete' && !folder && library === 'duplicates') return setDedupe(true)
      if (action === 'delete' && settings.confirmDelete && !confirmed) return setConfirmDelete(true)
      if (action === 'compress' && noEncoder) return showToast("Ce NAS n'a pas d'encodeur vidéo : réduction impossible", 'amber')
      if (action === 'compress' && !estimate(card)?.worthIt) return showToast('Pas de gain intéressant à ré-encoder ce fichier', 'amber')
      const options = action === 'compress' ? (reduction ?? null) : null
      if (settings.haptics) navigator.vibrate?.(12)
      setExit(action)
      setControls(false)
      const previous = history.find((i) => i.card.id === card.id)
      let refused = false
      let applied = false
      fetch(`/api/queue/${card.id}`, { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ action, options }) })
        .then(async (r) => {
          if (r.ok) {
            if (copyCount(card) > 0) refreshStats()
            window.setTimeout(() => syncSeason(card), 300) // once the choice is in the history (240 ms below)
            return
          }
          const detail = await r.json().then((e) => e.detail, () => null)
          if (typeof detail !== 'string') throw new Error()
          // Refused with a reason: the choice is not taken, so neither is it here.
          refused = true
          showToast(detail, 'amber')
          if (!applied) return
          setHistory((h) => [...(h ?? []).filter((i) => i.card.id !== card.id), ...(previous ? [previous] : [])])
          putBack(card)
        })
        .catch(() => showToast('Choix non sauvegardé (serveur injoignable)', 'amber'))
      window.setTimeout(() => {
        if (!refused) {
          applied = true
          // A card opened from a saga may already have a choice: the new one takes its place.
          setHistory((h) => [...(h ?? []).filter((i) => i.card.id !== card.id), { card, action, options, replacement }])
          setCards((c) => c.filter((x) => x.id !== card.id))
          setFocusId(nextId(card))
        }
        setFlipped(false)
        setExit(null)
      }, 240)
    },
    [cards, top, exit, history, library, folder, showToast, refreshStats, putBack, syncSeason, noEncoder, settings.confirmDelete, settings.haptics],
  )
  // The chosen copies may live on several cards: the server says which ones are now in the Revue.
  const dedupeTop = (files: string[]) =>
    fetch(`/api/dedupe/${top.id}`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ files }) })
      .then((r) => (r.ok ? r.json() : r.json().then((e) => Promise.reject(e.detail))))
      .then((items: Item[]) => {
        const ids = new Set(items.map((i) => i.card.id))
        setHistory((h) => [...(h ?? []).filter((i) => !ids.has(i.card.id)), ...items])
        const left = (top.meta.copies ?? []).filter((c) => !files.includes(c.files[0]))
        setCards((cs) =>
          cs
            .filter((c) => !ids.has(c.id))
            .map((c) => (c.id === top.id ? { ...c, meta: { ...c.meta, copies: left.length > 1 ? left : [] } } : c))
            .filter((c) => here.current.folder || library !== 'duplicates' || copyCount(c) > 0),
        )
        setDedupe(false)
        setFlipped(false)
        refreshStats()
        syncSeason(top)
        showToast(`Ajouté à la Revue : ${formatSize(items.reduce((s, i) => s + weight(i), 0))} à libérer`)
      })
      .catch((e) => showToast(typeof e === 'string' ? e : 'Choix non sauvegardé (serveur injoignable)', 'amber'))
  const results = !!lighter && !lighter.busy // its drawer is open
  const topId = top?.id
  const topNow = useRef(topId)
  topNow.current = topId
  const search = useRef<AbortController>(undefined)
  useEffect(() => {
    // Another card is on top: an answer for the previous one is no longer wanted.
    setLighter(null)
    setOpening(false)
    return () => {
      search.current?.abort()
      folderReq.current?.abort()
    }
  }, [topId])
  const findLighter = () => {
    search.current?.abort()
    const ctl = new AbortController()
    search.current = ctl
    setLighter({ busy: true })
    fetch(`/api/c411/lighter?card_id=${encodeURIComponent(top.id)}`, { signal: ctl.signal })
      .then((r) => (r.ok ? r.json() : r.json().then((e) => Promise.reject(e.detail))))
      .then((data) => setLighter({ data }))
      .catch((e) => !ctl.signal.aborted && setLighter({ error: typeof e === 'string' ? e : 'Recherche impossible (serveur injoignable)' }))
  }
  // Declared after the reset above: on a new top card, the search starts once the old one is cleared.
  useEffect(() => {
    if (!wantSearch || wantSearch !== topId) return
    setWantSearch(null)
    findLighter()
  }, [wantSearch, topId])
  // A film picked in the saga list: its card, on the Films pile, showing its back.
  const openFilm = (card: CardData, look: boolean) => {
    setSaga(false)
    if (library !== 'films') {
      selectLibrary('films')
      injected.current.add(card.id)
      setCards([card])
    } else if (!cards.some((c) => c.id === card.id)) {
      injected.current.add(card.id)
      setCards((cs) => [card, ...cs])
    }
    setList(false)
    setFocusId(card.id)
    setControls(false)
    setFlipped(true)
    if (look) setWantSearch(card.id)
  }
  const openEpisodes = () => {
    const season = top
    folderReq.current?.abort()
    const ctl = new AbortController()
    folderReq.current = ctl
    setOpening(true)
    fetch(`/api/episodes/${encodeURIComponent(season.id)}`, { signal: ctl.signal })
      .then((r) => (r.ok ? r.json() : r.json().then((e) => Promise.reject(e.detail))))
      .then((rows: { card: CardData; action: Action | null }[]) => {
        const now = here.current
        setOpening(false)
        if (ctl.signal.aborted || now.exit) return // the season is leaving the pile
        const decided = new Set(now.history?.map((i) => i.card.id))
        travel('in', () => {
          setFolder({ season, total: rows.length, saved: { cards: now.cards, done: now.done, focusId: now.focusId, want: now.want, query: now.query } })
          setCards(rows.filter((r) => !r.action && !decided.has(r.card.id)).map((r) => r.card))
          setDone(true) // the whole season is here: no paging in a folder
          setFocusId(null)
          setQuery('')
          setFlipped(false)
          setControls(false)
          setList(true)
        })
      })
      .catch((e) => {
        if (ctl.signal.aborted) return
        setOpening(false)
        showToast(typeof e === 'string' ? e : 'Épisodes indisponibles (serveur injoignable)', 'amber')
      })
  }
  // Back to the "season page": the pile as it was, the season on top showing its back.
  const leaveFolder = useCallback(() => {
    const { folder, exit } = here.current
    if (!folder || exit) return // the leaving card would take the focus away from the season
    const { season, saved } = folder
    travel('out', () => {
      setFolder(null)
      setCards(saved.cards.some((c) => c.id === season.id) ? saved.cards : [season, ...saved.cards])
      setDone(saved.done)
      setFocusId(season.id)
      setWant(saved.want)
      setQuery(saved.query)
      setList(false)
      setControls(false)
      setFlipped(true)
    })
  }, [])
  const replaceTop = (r: Release) =>
    fetch('/api/sonarr/replace', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ card_id: top.id, guid: r.guid, indexerId: r.indexerId }),
    })
      .then((res) => (res.ok ? undefined : res.json().then((e) => Promise.reject(e.detail))))
      .then(() => {
        showToast(`Remplacement lancé : ${delta(r.savingsBytes)}. Suivi dans la Revue`)
        const data = lighter!.data!
        // Known right away, so that the queue is followed: that is how the server's changes arrive (old file to delete).
        const replacement: Item['replacement'] = { app: data.app, state: 'queued', title: r.title, size: r.sizeBytes, old_size: data.current.sizeBytes }
        // The title stays, in a new version: filed under "Garder", unless it was swiped away meanwhile.
        if (topNow.current === top.id) act('keep', undefined, false, top, replacement)
        else setHistory((h) => (h ?? []).map((i) => (i.card.id === top.id ? { ...i, replacement } : i)))
      })
      .catch((e) => {
        showToast(typeof e === 'string' ? e : 'Remplacement non lancé (serveur injoignable)', 'amber')
        throw e
      })
  // Passer: no choice saved, the card slides down and goes to the back of the loaded stack.
  const skip = useCallback(() => {
    if (!top || exit || cards.length < 2) return
    setExit('skip')
    setControls(false)
    window.setTimeout(() => {
      setCards((c) => [...c.filter((x) => x.id !== top.id), ...c.filter((x) => x.id === top.id)])
      setFocusId(nextId(top))
      setFlipped(false)
      setExit(null)
    }, 240)
  }, [top, exit, cards])

  // Drop a choice: the card goes back on top of the stack.
  const forget = useCallback(
    (card: CardData) => {
      setHistory((h) => (h ?? []).filter((i) => i.card.id !== card.id))
      putBack(card)
      setFlipped(false)
      refreshStats()
      syncSeason(card)
    },
    [putBack, syncSeason, refreshStats],
  )
  const remove = useCallback(
    (item: Item) => {
      fetch(`/api/queue/${item.card.id}`, { method: 'DELETE' })
        .then((r) => (r.ok ? forget(item.card) : Promise.reject()))
        .catch(() => showToast('Annulation non sauvegardée', 'amber'))
    },
    [forget, showToast],
  )
  const undo = useCallback(() => {
    const last = history?.at(-1)
    if (!last || exit) return
    if (last.status && !['pending', 'error', 'queued'].includes(last.status)) return showToast('Fichiers déjà déplacés : restaure depuis la Revue', 'amber')
    remove(last)
    showToast(`Annulé : ${last.card.title}`)
  }, [history, exit, remove, showToast])

  // Re-encode targets are recomputed at confirmation: saved ones may come from an older estimator.
  const refreshTargets = (ids: string[]) =>
    Promise.all(
      (history ?? [])
        .filter((i) => i.action === 'compress' && ids.includes(i.card.id))
        .map((i) =>
          fetch(`/api/queue/${i.card.id}`, {
            method: 'PUT',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ action: 'compress', options: resolve(i.card, i.options?.level ?? 0) }),
          }),
        ),
    )
  const apply = (ids: string[]) =>
    refreshTargets(ids).then(() => fetch('/api/apply', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ card_ids: ids }) }))
      .then((r) => (r.ok ? r.json() : Promise.reject()))
      .then((res: Item[]) => {
        const byId = new Map(res.map((i) => [i.card.id, i]))
        setHistory((h) => (h ?? []).map((i) => byId.get(i.card.id) ?? i))
        const failed = res.filter((i) => i.status === 'error').length
        showToast(failed ? `${failed} élément(s) en erreur, voir la Revue` : `${res.length} élément(s) appliqué(s)`, failed ? 'amber' : 'neutral')
      })
      .catch(() => showToast('Quarantaine impossible (serveur injoignable)', 'amber'))
  // While the NAS is encoding: refresh progress (fast when it is on screen) and announce finished conversions.
  const encoding = !!history?.some((i) => i.status === 'queued' || i.status === 'encoding')
  const replacing = !!history?.some((i) => isReplacing(i))
  const watching = review || menu
  const poll = (encoding || replacing) && (watching || settings.notifyEncoded)
  const notifyRef = useRef(settings.notifyEncoded)
  notifyRef.current = settings.notifyEncoded
  useEffect(() => {
    if (!poll) return
    const t = window.setInterval(
      () =>
        fetch('/api/queue')
          .then((r) => (r.ok ? r.json() : Promise.reject()))
          .then((next: Item[]) =>
            setHistory((prev) => {
              const was = new Map((prev ?? []).map((i) => [i.card.id, i.status]))
              const finished = next.filter((i) => i.status === 'encoded' && was.get(i.card.id) !== 'encoded' && was.has(i.card.id))
              const swapping = new Set((prev ?? []).filter(isReplacing).map((i) => i.card.id))
              for (const { card, replacement: r } of next)
                if (notifyRef.current && r && swapping.has(card.id) && (r.state === 'done' || r.state === 'error'))
                  showToast(r.state === 'done' ? `✓ ${card.title} remplacé : ${delta(r.old_size - r.size)}` : `${card.title} : remplacement en erreur, voir la Revue`, r.state === 'done' ? 'neutral' : 'amber')
              if (notifyRef.current)
                for (const i of finished) {
                  const msg = `${i.card.title} réduit : −${formatSize(gain(i))}`
                  showToast(`✓ ${msg}`)
                  navigator.vibrate?.([30, 60, 30])
                  // System notification only where the browser allows it (HTTPS); the toast always shows.
                  if ('Notification' in window && Notification.permission === 'granted') new Notification('Sweeprr', { body: msg, icon: '/icon-192.png' })
                }
              return next
            }),
          )
          .catch(() => {}),
      watching ? 5000 : 30000,
    )
    return () => clearInterval(t)
  }, [poll, watching, showToast])

  const rescan = () =>
    fetch('/api/scan', { method: 'POST' })
      .then((r) => (r.ok ? r.json() : Promise.reject()))
      .then(({ scanned }) => {
        showToast(`Médiathèque relue : ${scanned} éléments`)
        refreshStats()
        reload()
      })
      .catch(() => showToast('Lecture de Plex impossible', 'amber'))
  const restore = (item: Item) =>
    fetch(`/api/restore/${item.card.id}`, { method: 'POST' })
      .then((r) => (r.ok ? forget(item.card) : r.json().then((e) => Promise.reject(e.detail))))
      .then(() => showToast(`Restauré : ${item.card.title}`))
      .catch((e) => showToast(typeof e === 'string' ? e : 'Restauration impossible', 'amber'))

  // Tap: front shows/hides the actions, back returns to the poster. Double tap: flips the card.
  // The first tap acts at once (no delay); a second one within 300 ms undoes it and flips instead.
  const lastTap = useRef({ t: 0, flipped: false })
  const onTap = () => {
    const now = performance.now()
    const prev = lastTap.current
    if (now - prev.t < 300) {
      lastTap.current = { t: 0, flipped: false }
      setControls(false)
      setFlipped(!prev.flipped)
      return
    }
    lastTap.current = { t: now, flipped }
    if (flipped) setFlipped(false)
    else setControls((c) => !c)
  }
  // Left-handed mode mirrors the two sides: swipe right = delete, left = keep (gestures, arrows, buttons, animation).
  const side = useCallback(
    <T extends Action | 'skip' | null>(a: T): T => (settings.lefty && (a === 'delete' || a === 'keep') ? ((a === 'delete' ? 'keep' : 'delete') as T) : a),
    [settings.lefty],
  )
  const openList = useCallback(() => {
    if (!top || exit) return
    morph(() => {
      setList(true)
      setFlipped(false)
      setControls(false)
    })
  }, [top, exit])
  const closeList = useCallback(
    (id: string, details = false) => {
      if (exit) return // the leaving card must stay the current one
      flushSync(() => setFocusId(id)) // named before the snapshot: the right block grows
      const opening = morph(() => {
        setList(false)
        setFlipped(false)
        setControls(false)
      })
      // Details: the block grows into the poster, which turns over on the way. The front must be drawn once before that.
      const turn = () => setFlipped(true)
      if (details && opening) opening.ready.then(turn, turn)
      else if (details) requestAnimationFrame(() => requestAnimationFrame(turn))
    },
    [exit],
  )
  const actOn = (card: CardData, action: Action) => {
    if (exit) return
    setFocusId(card.id) // the confirmation and duplicates dialogs read the current card
    act(action, undefined, false, card)
  }
  const { offset, dragging, handlers } = useSwipe((g, _dx, dy) => {
    if (g === 'tap') onTap()
    else if (g !== 'list') !flipped && act(side(g)) // the back is for reading: no choice by swiping there
    else if (!flipped || dy > 0) openList() // on the back, up belongs to its content
  })
  const drag = flipped ? { x: 0, y: offset.y } : offset

  useEffect(() => {
    const keys: Record<string, () => void> = {
      ArrowLeft: () => act(side('delete')),
      ArrowRight: () => act(side('keep')),
      ArrowDown: openList,
      ArrowUp: skip,
      ' ': () => setFlipped((f) => !f),
      z: undo,
      Escape: leaveFolder,
    }
    const onKey = (e: KeyboardEvent) => {
      if (trailer || review || menu || confirmDelete || dedupe || saga || results || guide) return
      // In the list, keys keep their native role (scrolling, Enter on a block).
      if (list && top) {
        if (e.key === 'Escape') closeList(top.id)
        return
      }
      const f = keys[e.key]
      if (f) {
        e.preventDefault()
        f()
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [act, side, undo, skip, openList, closeList, leaveFolder, list, top, trailer, review, menu, confirmDelete, dedupe, saga, results, guide])

  // Gauge: confirmed (quarantine) and estimated (re-encode) gains.
  const done_ = history ?? []
  const deleted = done_.filter((h) => h.action === 'delete').reduce((s, h) => s + weight(h), 0)
  const compressed = done_.filter((h) => h.action === 'compress').reduce((s, h) => s + gain(h), 0)
  const pending = done_.filter((h) => h.action !== 'keep' && (!h.status || h.status === 'pending' || h.status === 'error')).length
  // The server's duplicates count already leaves out the films dealt with.
  const decidedIn = (lib: string) => (lib === 'duplicates' ? [] : done_).filter((h) => inPile(h.card, lib)).length
  const total = (lib: string) =>
    lib === 'all' ? Object.values(stats.counts).reduce((a, b) => a + b, 0) : lib === 'sagas' ? (stats.sagas ?? 0) : lib === 'duplicates' ? (stats.duplicates ?? 0) : (stats.counts[lib] ?? 0)
  const disk = stats.disk
  const pct = (b: number) => (disk ? (b / disk.total) * 100 : 0)
  const currentPct = disk ? pct(disk.used) : 0
  const savedPct = Math.min(currentPct, pct(deleted + compressed))

  // Buttons: after a tap on the poster, or always (setting); never over the back of the card.
  const shownControls = (controls || settings.alwaysControls) && !flipped
  const dragged = preview(drag.x, drag.y)
  const stamp = exit === 'skip' ? { action: null, progress: 0 } : exit ? { action: exit, progress: 1 } : { ...dragged, action: side(dragged.action) }

  return (
    <div className="h-dvh overflow-hidden flex flex-col select-none bg-[#090a0d] text-zinc-100">
      <header className="shrink-0 w-full max-w-xl mx-auto pt-[max(0.5rem,env(safe-area-inset-top))] pb-1.5 pl-[max(0.75rem,env(safe-area-inset-left))] pr-[max(0.75rem,env(safe-area-inset-right))] flex flex-col gap-2">
        {!standalone && (
          <div className="short:hidden">
            <InstallBanner onInstall={install} />
          </div>
        )}
        <div className="flex items-center gap-2">
          {folder ? (
            <button
              type="button"
              aria-label="Retour à la saison"
              title="Retour à la saison (Échap)"
              onClick={leaveFolder}
              className="size-9 shrink-0 rounded-lg bg-zinc-900 border border-zinc-800 flex items-center justify-center text-zinc-200 active:scale-95"
            >
              <ChevronLeft className="size-5" aria-hidden />
            </button>
          ) : (
            <img src="/logo.svg" alt="" className="size-9 shrink-0" />
          )}
          <div className="min-w-0 flex-1">
            <h1 className={`text-sm font-semibold tracking-tight text-white ${folder ? 'leading-tight truncate' : 'leading-none'}`}>{folder ? searchTitle(folder.season) : 'Sweeprr'}</h1>
            <span className="text-[10px] text-zinc-500 tabular-nums leading-none">
              {folder ? `${seasonLabel(folder.season)} · ${folderCount(folder.total, cards.length)}` : top ? `${decidedIn(library) + 1} / ${total(library)}` : 'Fini'}
            </span>
          </div>
          {settings.nav === 'dropdown' && (
            <label className="relative inline-flex items-center gap-1.5 h-9 px-2.5 rounded-lg bg-zinc-900 border border-zinc-800 text-[11px] font-semibold text-white shrink-0">
              {LIBRARIES[library]}
              <span className="text-[10px] font-medium text-zinc-500 tabular-nums">{total(library) - decidedIn(library)}</span>
              <ChevronDown className="size-3.5 text-zinc-400" />
              {/* Native select: the phone's own picker. 16px so iOS does not zoom on focus. */}
              <select
                aria-label="Bibliothèque"
                value={library}
                onChange={(e) => selectLibrary(e.target.value)}
                className="absolute inset-0 opacity-0 text-base cursor-pointer"
              >
                {Object.keys(LIBRARIES)
                  .filter((lib) => total(lib) > 0 || lib === library)
                  .map((lib) => (
                    <option key={lib} value={lib}>
                      {LIBRARIES[lib]} ({total(lib) - decidedIn(lib)})
                    </option>
                  ))}
              </select>
            </label>
          )}
          <button
            type="button"
            aria-label={`Revue, ${pending} en attente`}
            title="Revue"
            onClick={() => setReview(true)}
            className={`relative inline-flex items-center gap-1 h-9 px-2.5 rounded-lg text-[11px] font-bold border shrink-0 ${
              pending ? 'bg-white text-zinc-950 border-white' : 'bg-zinc-900 text-zinc-400 border-zinc-800'
            }`}
          >
            <Layers className="size-4" />
            {pending > 0 && <span className="tabular-nums">{pending}</span>}
          </button>
          <button
            type="button"
            aria-label="Réglages"
            onClick={() => setMenu(true)}
            className="relative size-9 rounded-lg bg-zinc-900 border border-zinc-800 flex items-center justify-center text-zinc-200 shrink-0"
          >
            <Menu className="size-4" />
            {encoding && <span className="absolute -top-0.5 -right-0.5 size-2.5 rounded-full bg-amber-400 border-2 border-[#090a0d]" />}
          </button>
        </div>

        {settings.gauge && (
        <div className="short:hidden bg-zinc-900/75 border border-zinc-800/90 rounded-xl px-3 py-2 flex flex-col gap-1.5">
          {disk && (
            <>
              <div className="flex items-center justify-between gap-2 text-[10px] leading-none tabular-nums">
                <div className="flex items-center gap-2">
                  <span className="text-zinc-400">
                    Actuel <strong className="text-zinc-200">{formatSize(disk.used)}</strong>
                  </span>
                  <span className="text-zinc-600">→</span>
                  <span className="text-zinc-200 font-medium">
                    Projeté <strong className="text-white">{formatSize(disk.used - deleted - compressed)}</strong>
                  </span>
                </div>
                <span className="text-zinc-400 font-medium">
                  {(currentPct - savedPct).toFixed(1).replace('.', ',')} % / {formatSize(disk.total)}
                </span>
              </div>
              <div className="relative w-full h-3 rounded-full bg-zinc-800/90 overflow-hidden border border-zinc-700/40">
                <div className="absolute inset-y-0 left-0 bg-gradient-to-r from-slate-500 via-slate-400 to-zinc-300/90" style={{ width: `${currentPct}%` }} />
                <div
                  hidden={savedPct === 0}
                  className="absolute inset-y-0 flex flex-row-reverse transition-all duration-500 ease-out"
                  style={{ right: `${100 - currentPct}%`, width: `${savedPct}%` }}
                >
                  <div className="h-full striped-emerald border-l border-emerald-300/70" style={{ width: `${(pct(deleted) / (savedPct || 1)) * 100}%` }} />
                  <div className="h-full striped-amber border-l border-amber-300/70" style={{ width: `${(pct(compressed) / (savedPct || 1)) * 100}%` }} />
                </div>
              </div>
            </>
          )}
          <div className="flex items-center justify-between text-[9.5px] text-zinc-400 leading-none">
            <div className="flex items-center gap-3">
              <span className="inline-flex items-center gap-1">
                <span className="w-2 h-1.5 rounded-[2px] striped-emerald border border-emerald-400/60" />
                Libéré : <strong className="text-emerald-300 tabular-nums">-{formatSize(deleted)}</strong>
              </span>
              <span className="inline-flex items-center gap-1">
                <span className="w-2 h-1.5 rounded-[2px] striped-amber border border-amber-400/60" />
                Estimé : <strong className="text-amber-300 tabular-nums">~ -{formatSize(compressed)}</strong>
              </span>
            </div>
            {!disk && <span className="text-zinc-500">Capacité NAS non montée</span>}
          </div>
        </div>
        )}

        {settings.nav === 'tabs' && (
        <nav className="flex items-center gap-1.5 overflow-x-auto no-scrollbar">
          {Object.keys(LIBRARIES)
            .filter((lib) => total(lib) > 0 || lib === library)
            .map((lib) => (
              <button
                key={lib}
                type="button"
                onClick={() => selectLibrary(lib)}
                className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full text-xs font-medium whitespace-nowrap border ${
                  library === lib ? 'bg-zinc-800 text-white border-zinc-700' : 'text-zinc-400 border-transparent'
                }`}
              >
                {LIBRARIES[lib]}
                <span className={`text-[10px] tabular-nums ${library === lib ? 'text-zinc-300' : 'text-zinc-600'}`}>{total(lib) - decidedIn(lib)}</span>
              </button>
            ))}
        </nav>
        )}
      </header>

      <main className="flex-1 min-h-0 w-full max-w-xl mx-auto pl-[max(0.75rem,env(safe-area-inset-left))] pr-[max(0.75rem,env(safe-area-inset-right))] pt-1 pb-[max(0.75rem,calc(env(safe-area-inset-bottom)_-_0.75rem))] flex flex-col items-center justify-center overflow-hidden">
        {list && top && !error ? (
          <List
            key={folder?.season.id ?? 'pile'} // a folder's list starts at the top
            cards={cards}
            current={top.id}
            query={query}
            onQuery={setQuery}
            done={done}
            leaving={exit === 'delete' || exit === 'keep' ? exit : null}
            swipe={settings.listSwipe}
            side={side}
            onOpen={closeList}
            onInfo={(id) => closeList(id, true)}
            onAct={actOn}
            onMore={() => setWant(cards.length + 1)}
            onBack={folder ? leaveFolder : undefined}
            haptics={settings.haptics}
          />
        ) : (
        <div className="relative h-full aspect-[2/3] max-w-full perspective-[1200px]">
          {error ? (
            <p className="absolute inset-0 flex items-center justify-center text-rose-400 text-sm">{error}</p>
          ) : top ? (
            <>
              {cards
                .filter((c) => c !== top)
                .slice(0, 2)
                .reverse()
                .map((c, i, bg) => {
                  const depth = bg.length - i
                  return (
                    <div
                      key={c.id}
                      className="absolute inset-0 rounded-[1.25rem] overflow-hidden border border-zinc-800 pointer-events-none"
                      style={{ transform: `translateY(${depth * 10}px) scale(${1 - depth * 0.04})`, opacity: depth === 1 ? 0.65 : 0.3 }}
                    >
                      <Poster card={c} />
                    </div>
                  )
                })}
              <div
                key={top.id}
                {...handlers}
                className={`absolute inset-0 z-30 touch-none cursor-grab active:cursor-grabbing ${
                  dragging ? '' : 'transition-[transform,opacity] duration-[250ms] ease-[cubic-bezier(0.22,1,0.36,1)]'
                }`}
                style={{
                  viewTransitionName: 'poster',
                  transform: exit ? EXIT[side(exit)] : `translate3d(${drag.x}px, ${drag.y}px, 0) rotate(${drag.x * 0.045}deg)`,
                  opacity: exit ? 0 : 1,
                }}
              >
                <Card
                  card={top}
                  flipped={flipped}
                  stamp={stamp}
                  raised={shownControls}
                  onTrailer={() => openTrailer(top)}
                  onDedupe={() => setDedupe(true)}
                  onLighter={findLighter}
                  onSaga={() => setSaga(true)}
                  onEpisodes={openEpisodes}
                  loadingEpisodes={opening}
                  sorted={history?.filter((i) => i.card.meta.season_id === top.id).length ?? 0}
                  searching={!!lighter?.busy}
                  onReduce={(r) => act('compress', r)}
                  level={settings.defaultLevel}
                  reduceOpen={reduceOpen}
                  onOpenReduce={() => setReduceOpen(true)}
                  onDetails={() => {
                    setControls(false)
                    setFlipped(true)
                  }}
                  controls={
                    <div className="grid grid-cols-5 items-end justify-items-center">
                      {(
                        [
                          { label: 'Annuler', key: 'Z', icon: RotateCcw, onClick: undo, disabled: !history?.length, cls: 'border-white/15 bg-black/60 text-zinc-200' },
                          { label: 'Supprimer', key: '←', icon: Trash2, onClick: () => act('delete'), disabled: false, cls: 'border-rose-500/50 bg-rose-950/70 text-rose-300' },
                          // Always visible: bigger and alone at rest, joins the row once the poster is tapped.
                          { label: 'Passer', key: '↑', icon: SkipForward, onClick: skip, disabled: cards.length < 2, cls: 'border-violet-400/50 bg-violet-950/70 text-violet-200', always: true },
                          {
                            label: 'Réduire',
                            key: '', // no shortcut: the down arrow opens the list
                            icon: Feather,
                            // Opens the back, where the Moins/Plus control lives.
                            onClick: () => {
                              setControls(false)
                              setFlipped(true)
                              setReduceOpen(true)
                            },
                            disabled: noEncoder || !estimate(top)?.worthIt,
                            cls: 'border-amber-400/50 bg-amber-950/70 text-amber-300',
                          },
                          { label: 'Garder', key: '→', icon: Check, onClick: () => act('keep'), disabled: false, cls: 'border-emerald-500/50 bg-emerald-950/70 text-emerald-300' },
                        ] as { label: string; key: string; icon: typeof Check; onClick: () => void; disabled: boolean; cls: string; always?: boolean }[]
                      )
                        // Left-handed: Supprimer and Garder trade places; each position keeps its arrow key.
                        .map((b, i, all) => (settings.lefty && (i === 1 || i === 4) ? { ...all[5 - i], key: b.key } : b))
                        .map(({ label, key, icon: Icon, onClick, disabled, cls, always }) => {
                        const shown = always || shownControls
                        const big = always && !shownControls
                        return (
                          <button
                            key={label}
                            type="button"
                            title={key ? `${label} (${key})` : label}
                            onClick={onClick}
                            disabled={disabled || !shown}
                            aria-hidden={!shown}
                            className={`flex flex-col items-center gap-1 text-[10px] font-semibold text-white drop-shadow active:scale-95 transition-all duration-300 ease-out ${
                              shown ? 'opacity-100 translate-y-0' : 'opacity-0 translate-y-3 pointer-events-none'
                            } ${shown && disabled ? 'opacity-35' : ''}`}
                          >
                            <span
                              className={`rounded-full border backdrop-blur flex items-center justify-center transition-all duration-300 ease-out ${cls} ${
                                big ? 'size-16' : 'size-12'
                              }`}
                            >
                              <Icon className={big ? 'size-7' : 'size-5'} />
                            </span>
                            {label}
                          </button>
                        )
                      })}
                    </div>
                  }
                />
              </div>
            </>
          ) : (
            <div className="absolute inset-0 rounded-2xl border border-zinc-800 bg-zinc-900/40 flex flex-col items-center justify-center text-center p-6 gap-4">
              {done ? (
                <>
                  <div className="size-12 rounded-2xl bg-zinc-800 border border-zinc-700 flex items-center justify-center">
                    <CheckCircle2 className="size-6 text-emerald-400" />
                  </div>
                  <div>
                    <h2 className="text-base font-semibold text-white">{folder ? 'Saison triée' : `Catégorie « ${LIBRARIES[library]} » triée`}</h2>
                    <p className="text-xs text-zinc-400 mt-1 max-w-60 leading-relaxed">
                      {pending > 0 ? `${pending} action(s) en attente pour un gain estimé de ${formatSize(deleted + compressed)}.` : 'Aucun élément restant.'}
                    </p>
                  </div>
                  {folder && (
                    <button type="button" onClick={leaveFolder} className="py-2.5 px-4 rounded-xl border border-zinc-700 bg-zinc-800 text-xs font-medium text-zinc-100 active:scale-[0.98]">
                      Retour à la saison
                    </button>
                  )}
                </>
              ) : (
                <p className="text-zinc-500 text-sm">Chargement…</p>
              )}
            </div>
          )}
        </div>
        )}
      </main>

      {trailer && (
        // Centered, full screen; in landscape the video fills the height (object-contain keeps 16:9).
        <div
          role="dialog"
          aria-label={trailer.title}
          onClick={() => setTrailer(null)}
          className="fixed inset-0 z-50 bg-black flex flex-col items-center justify-center gap-3 pt-[max(0.75rem,env(safe-area-inset-top))] pb-[max(0.75rem,env(safe-area-inset-bottom))] pl-[max(0.75rem,env(safe-area-inset-left))] pr-[max(0.75rem,env(safe-area-inset-right))]"
        >
          <h2 className="w-full max-w-5xl pr-12 text-sm font-semibold text-white truncate landscape:hidden">{trailer.title}</h2>
          <video
            src={trailer.url}
            controls
            autoPlay
            playsInline
            onClick={(e) => e.stopPropagation()}
            className="w-full max-w-5xl max-h-full min-h-0 aspect-video object-contain"
          />
          <button
            type="button"
            aria-label="Fermer"
            onClick={() => setTrailer(null)}
            className="absolute top-[max(0.75rem,env(safe-area-inset-top))] right-[max(0.75rem,env(safe-area-inset-right))] size-10 rounded-full bg-zinc-800/90 flex items-center justify-center text-zinc-100"
          >
            <X className="size-5" />
          </button>
        </div>
      )}

      {review && history && (
        <Modal title="Revue" onClose={() => setReview(false)}>
          <Review items={history} onApply={apply} onRemove={remove} onRestore={restore} />
        </Modal>
      )}

      {menu && (
        <Settings
          settings={settings}
          update={updateSetting}
          items={history ?? []}
          version={version}
          standalone={standalone}
          canEncode={!noEncoder}
          onClose={() => setMenu(false)}
          onCancel={remove}
          onInstall={() => {
            setMenu(false)
            install()
          }}
          onRescan={rescan}
          onPlex={() => {
            setMenu(false)
            setRelink(true)
          }}
        />
      )}

      {guide && <InstallGuide onClose={closeGuide} />}

      {setup && (relink || !setup.configured || !setup.cards) && (
        <Onboarding
          setup={setup}
          onClose={relink ? () => setRelink(false) : undefined}
          onDone={() => {
            setRelink(false)
            setSetup((s) => s && { ...s, configured: true, cards: 1 })
            refreshStats()
            reload()
          }}
        />
      )}

      {dedupe && top && (
        <Modal title={`Doublons : ${shortTitle(top)}`} onClose={() => setDedupe(false)}>
          <Dedupe card={top} onConfirm={dedupeTop} />
        </Modal>
      )}

      {saga && top && (
        <Modal title={`Saga : ${top.meta.saga}`} onClose={() => setSaga(false)}>
          <Saga cardId={top.id} onOpen={openFilm} />
        </Modal>
      )}

      {lighter && !lighter.busy && top && (
        <Modal title={`Plus léger : ${shortTitle(top)}`} onClose={() => setLighter(null)}>
          <Lighter episode={top.kind === 'episode'} data={lighter.data} error={lighter.error} onRetry={findLighter} onReplace={replaceTop} />
        </Modal>
      )}

      {confirmDelete && top && (
        <Modal title={`Supprimer « ${shortTitle(top)} » ?`} onClose={() => setConfirmDelete(false)}>
          <p className="text-xs text-zinc-400 leading-relaxed">
            {formatSize(top.size_bytes)} à libérer. Rien n'est effacé maintenant : la suppression se confirme dans la Revue, et le fichier reste restaurable
            depuis la quarantaine.
          </p>
          <div className="grid grid-cols-2 gap-2 mt-4">
            <button type="button" onClick={() => setConfirmDelete(false)} className="py-2.5 rounded-xl bg-zinc-800 text-sm font-medium text-zinc-200">
              Annuler
            </button>
            <button
              type="button"
              onClick={() => {
                setConfirmDelete(false)
                act('delete', undefined, true)
              }}
              className="py-2.5 rounded-xl bg-rose-600 text-sm font-semibold text-white"
            >
              Supprimer
            </button>
          </div>
        </Modal>
      )}

      {toast && (
        <div className="fixed bottom-32 inset-x-0 flex justify-center pointer-events-none z-50" role="status">
          <div
            className={`px-4 py-2.5 rounded-xl border text-xs font-medium shadow-2xl backdrop-blur-md ${
              toast.tone === 'amber' ? 'bg-amber-950/95 border-amber-500/40 text-amber-200' : 'bg-zinc-900/95 border-zinc-700 text-zinc-200'
            }`}
          >
            {toast.msg}
          </div>
        </div>
      )}
    </div>
  )
}

