/** "vadodara_alkapuri" -> "Alkapuri"; "vadodara_new_zone" -> "New Zone". */
export function formatZone(zoneId) {
  if (!zoneId) return '—'
  return String(zoneId)
    .replace(/^vadodara_/i, '')
    .replace(/_/g, ' ')
    .replace(/\b\w/g, (c) => c.toUpperCase())
}

/** "vadodara_alkapuri" -> "Vadodara" (city part of a zone id), or '' if unknown. */
export function cityOfZone(zoneId) {
  const city = String(zoneId || '').split('_')[0]
  return city ? city.charAt(0).toUpperCase() + city.slice(1) : ''
}
