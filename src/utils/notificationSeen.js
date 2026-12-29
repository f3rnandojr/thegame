function storageKey(teamId) {
  return `notif_seen_${teamId}`
}

export function getSeenIds(teamId) {
  if (!teamId) return new Set()
  try {
    const raw = localStorage.getItem(storageKey(teamId))
    return new Set(raw ? JSON.parse(raw) : [])
  } catch {
    return new Set()
  }
}

export function markSeen(teamId, notificationId) {
  if (!teamId || !notificationId) return
  const seen = getSeenIds(teamId)
  if (seen.has(notificationId)) return
  seen.add(notificationId)
  try {
    localStorage.setItem(storageKey(teamId), JSON.stringify([...seen]))
  } catch {
    // ignore
  }
}

export function countUnseen(teamId, notifications) {
  const seen = getSeenIds(teamId)
  return (notifications || []).filter(n => !seen.has(n.id)).length
}
