import { useId } from 'react'
import { ON_TARGET_S, pace, type Lap } from '../../lib/running'

const W = 520
const H = 150
const TOP = 10
const BASE = H - 14 // where the capsules stand, and the rests' dots

const ON = 'var(--color-up)'
const SLOW = 'var(--color-warn)'
const FAST = 'var(--color-data-blue)'

/** A rep's colour: green on target, blue faster than its band, amber slower. */
function colour(rep: Lap): string {
  const off = rep.pace_s_per_km! - rep.target_s_per_km!
  return off > ON_TARGET_S ? SLOW : off < -ON_TARGET_S ? FAST : ON
}

/**
 * The reps of an interval session as glowing capsules against Runna's target band (plan.md M28,
 * the mockup's L1): faster stands taller; the rests between them are small dots. Only for laps
 * that matched Runna's steps, with two reps or more at a target pace.
 */
export function RepCapsules({ laps }: { laps: Lap[] }) {
  const id = useId()
  const reps = laps.filter((l) => l.step === 'work' && l.pace_s_per_km != null && l.target_s_per_km != null)
  if (reps.length < 2) return null
  const paces = reps.flatMap((r) => [r.pace_s_per_km!, r.target_s_per_km! - ON_TARGET_S, r.target_s_per_km! + ON_TARGET_S])
  const fast = Math.min(...paces) - 8
  const slow = Math.max(...paces) + 12
  const y = (p: number) => TOP + ((p - fast) / (slow - fast)) * (BASE - TOP - 20) // faster is higher
  const slot = W / reps.length
  const bar = Math.min(26, slot * 0.4)
  const on = reps.filter((r) => colour(r) !== SLOW).length
  return (
    <figure className="mb-4">
      <svg role="img" aria-label={`${on} of ${reps.length} reps on target or faster`} viewBox={`0 0 ${W} ${H}`} className="block h-auto w-full motion-safe:animate-reveal">
        <defs>
          <filter id={`${id}-glow`} x="-100%" y="-50%" width="300%" height="200%">
            <feGaussianBlur stdDeviation="8" />
          </filter>
          {reps.map((r, i) => (
            <linearGradient key={i} id={`${id}-fill-${i}`} x1="0" y1="0" x2="0" y2="1">
              <stop offset="0" stopColor={colour(r)} />
              <stop offset="1" stopColor={colour(r)} stopOpacity="0.05" />
            </linearGradient>
          ))}
        </defs>
        {reps.map((r, i) => {
          const cx = slot * (i + 0.5)
          const top = y(r.pace_s_per_km!)
          const c = colour(r)
          const bandTop = y(r.target_s_per_km! - ON_TARGET_S)
          const bandBottom = y(r.target_s_per_km! + ON_TARGET_S)
          return (
            <g key={r.start_s}>
              {/* Runna's target for this rep, a faint lane across its slot. */}
              <rect x={slot * i} y={bandTop} width={slot} height={bandBottom - bandTop} fill="white" fillOpacity="0.06" />
              <line x1={slot * i} x2={slot * (i + 1)} y1={bandTop} y2={bandTop} stroke="white" strokeOpacity="0.12" />
              <line x1={slot * i} x2={slot * (i + 1)} y1={bandBottom} y2={bandBottom} stroke="white" strokeOpacity="0.12" />
              <rect x={cx - bar / 2 - 6} y={top - 6} width={bar + 12} height={BASE - top + 6} rx={bar / 2 + 6} fill={c} opacity="0.35" filter={`url(#${id}-glow)`} />
              <rect x={cx - bar / 2} y={top} width={bar} height={BASE - top} rx={bar / 2} fill={`url(#${id}-fill-${i})`} />
              <circle cx={cx} cy={top + bar / 2} r="2.4" fill="white" />
              {i < reps.length - 1 &&
                [1, 2, 3].map((d) => <circle key={d} cx={cx + (slot * d) / 4} cy={BASE - 4} r="1.6" fill="white" fillOpacity="0.3" />)}
            </g>
          )
        })}
      </svg>
      <figcaption className="mt-1 text-small text-muted">
        {on} of {reps.length} reps on target or faster · target {pace(reps[0].target_s_per_km!)} /km
      </figcaption>
    </figure>
  )
}
