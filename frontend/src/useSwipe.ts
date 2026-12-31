import { useRef, useState, type PointerEvent } from 'react'

export type Action = 'delete' | 'keep' | 'compress'
export type Gesture = Action | 'list' | 'tap' | null

const TAP_PX = 8
const FLING = 0.5 // px/ms

/** Pure decision on release: left = delete, right = keep, up or down = list view. */
export function decide(dx: number, dy: number, vx: number, vy: number): Gesture {
  if (Math.hypot(dx, dy) < TAP_PX) return 'tap'
  if (Math.abs(dy) > Math.abs(dx)) return Math.abs(dy) > 110 || vy * Math.sign(dy) > FLING ? 'list' : null
  if (Math.abs(dx) > 90 || Math.abs(vx) > FLING) return dx < 0 ? 'delete' : 'keep'
  return null
}

/** Live preview of the action the drag currently points to (for the stamps). */
export function preview(dx: number, dy: number): { action: Action | null; progress: number } {
  // Up or down opens the list: no choice, so no stamp.
  if (Math.abs(dx) > TAP_PX && !(Math.abs(dy) > 28 && Math.abs(dy) > Math.abs(dx))) return { action: dx < 0 ? 'delete' : 'keep', progress: Math.min(Math.abs(dx) / 95, 1) }
  return { action: null, progress: 0 }
}

/** onGesture also gets how far the finger went. */
export function useSwipe(onGesture: (g: Exclude<Gesture, null>, dx: number, dy: number) => void) {
  const [offset, setOffset] = useState({ x: 0, y: 0 })
  const [dragging, setDragging] = useState(false)
  // null = no pointer down; onButton = started on a button: becomes a drag only once it moves.
  const press = useRef<{ x: number; y: number; id: number; onButton: boolean } | null>(null)
  const last = useRef({ x: 0, y: 0, t: 0, vx: 0, vy: 0 })

  const reset = () => {
    press.current = null
    setDragging(false)
    setOffset({ x: 0, y: 0 })
  }

  const handlers = {
    onPointerDown(e: PointerEvent) {
      const target = e.target as Element
      // Links and the Moins/Plus slider keep their own gestures.
      if (target.closest('a, input, select')) return
      // A thumb often lands on a button (Passer, the action row): a tap stays a click, a drag swipes.
      const onButton = !!target.closest('button, label')
      press.current = { x: e.clientX, y: e.clientY, id: e.pointerId, onButton }
      last.current = { x: e.clientX, y: e.clientY, t: e.timeStamp, vx: 0, vy: 0 }
      if (!onButton) {
        e.currentTarget.setPointerCapture(e.pointerId)
        setDragging(true)
      }
    },
    onPointerMove(e: PointerEvent) {
      const p = press.current
      if (!p || p.id !== e.pointerId) return
      const dx = e.clientX - p.x
      const dy = e.clientY - p.y
      if (p.onButton) {
        if (Math.hypot(dx, dy) < TAP_PX) return
        // Captured by the card: the pointerup no longer lands on the button, so it does not click.
        e.currentTarget.setPointerCapture(e.pointerId)
        p.onButton = false
        setDragging(true)
      }
      const dt = Math.max(e.timeStamp - last.current.t, 1)
      last.current = {
        x: e.clientX,
        y: e.clientY,
        t: e.timeStamp,
        vx: (e.clientX - last.current.x) / dt,
        vy: (e.clientY - last.current.y) / dt,
      }
      setOffset({ x: dx, y: dy })
    },
    onPointerUp(e: PointerEvent) {
      const p = press.current
      if (!p || p.id !== e.pointerId) return
      reset()
      if (p.onButton) return // plain tap on a button: its own onClick handles it
      // Fling speed only counts if the finger was still moving at release.
      const recent = e.timeStamp - last.current.t < 80
      const dx = e.clientX - p.x
      const dy = e.clientY - p.y
      const g = decide(dx, dy, recent ? last.current.vx : 0, recent ? last.current.vy : 0)
      if (g) onGesture(g, dx, dy)
    },
    onPointerCancel: reset,
  }
  return { offset, dragging, handlers }
}
