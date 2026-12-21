import { CloudRain, Thermometer, Wind, AlertTriangle, Waves } from 'lucide-react'

/**
 * SINGLE SOURCE OF TRUTH for parametric triggers shown in the UI
 * (landing page, policy page, dashboard). Mirrors docs/parametric-triggers.md.
 */
export const TRIGGERS = [
  { id: 'heavy_rainfall',   Icon: CloudRain,     title: 'Heavy Rainfall',       threshold: '> 15mm in 3 hours',            level: 'Red',    color: '#60a5fa', pct: 100,
    desc: 'Waterlogged roads and platform order suppression across the affected zone.' },
  { id: 'extreme_heat',     Icon: Thermometer,   title: 'Extreme Heat',         threshold: '> 43°C + Humidity > 40%',      level: 'Orange', color: '#f59e0b', pct: 50,
    desc: 'Heat index makes sustained outdoor riding unsafe. Platforms see significant activity drops.' },
  { id: 'severe_aqi',       Icon: Wind,          title: 'Severe Air Quality',   threshold: 'AQI > 300 for 3+ hours',       level: 'Orange', color: '#a78bfa', pct: 50,
    desc: 'Hazardous air quality. Outdoor work advisories issued across the delivery zone.' },
  { id: 'traffic_lockdown', Icon: AlertTriangle, title: 'Traffic Lockdown',     threshold: 'Congestion > 90% or Curfew',   level: 'Red',    color: '#ef4444', pct: 100,
    desc: 'Government curfew, protest blockades, or arterial road closures in the zone.' },
  { id: 'flood',            Icon: Waves,         title: 'Flood / Waterlogging', threshold: '> 50mm in 6hrs + IMD Alert',   level: 'Red',    color: '#22c55e', pct: 100,
    desc: 'Composite trigger — sustained rainfall AND an official waterlogging alert. Highest payout tier.' },
]

/** What the backend really calls (see backend/app/services/api_clients). */
export const DATA_SOURCES = 'OpenWeatherMap · WAQI (aqicn.org) · TomTom Traffic'

/** Share of the eligible payout per disruption level. */
export const PAYOUT_RATE = { Red: 100, Orange: 50, Yellow: 25 }

// Instantaneous thresholds the live table can check against ONE snapshot.
// (Sustained-duration rules, e.g. "for 3+ hours", need history and are
// evaluated by the claims engine, not by this indicator.)
const T = { rainMm: 15, tempC: 43, humidityPct: 40, aqi: 300, congestion: 0.9 }

/** Which live thresholds a trigger_data row currently exceeds. */
export function snapshotAlerts(row) {
  const rain = row.rainfall_mm  != null && row.rainfall_mm  > T.rainMm
  const heat = row.temperature_c != null && row.temperature_c > T.tempC &&
               row.humidity_pct  != null && row.humidity_pct  > T.humidityPct
  const aqi  = row.aqi_index    != null && row.aqi_index    > T.aqi
  const road = row.roadclosure === true
  // Congestion = how far current speed has fallen below free-flow speed (0.9 = 90 % slower).
  const jam  = row.currentspeed != null && row.freeflowspeed != null && row.freeflowspeed > 0 &&
               (1 - row.currentspeed / row.freeflowspeed) > T.congestion
  return { rain, heat, aqi, road, jam, any: rain || heat || aqi || road || jam }
}
