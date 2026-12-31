/** 16440 -> "4h34min". */
export function formatDuration(seconds: number) {
  if (seconds < 60) return "moins d'une minute"
  const min = Math.floor(seconds / 60)
  return min < 60 ? `${min}min` : `${Math.floor(min / 60)}h${String(min % 60).padStart(2, '0')}min`
}
