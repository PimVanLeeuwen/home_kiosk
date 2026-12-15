import { useId } from "react";

export interface Series {
  name: string;
  values: number[];
  /** A CSS colour (a theme variable). */
  color: string;
  /** A wash under the line, fading down. */
  fill?: boolean;
}

const W = 320;

/** A smooth path through the points (Catmull-Rom as cubic Béziers). */
function smooth(points: [number, number][]): string {
  if (points.length < 2) return "";
  const f = (n: number) => n.toFixed(1);
  let d = `M${f(points[0][0])},${f(points[0][1])}`;
  for (let i = 0; i < points.length - 1; i++) {
    const [p0, p1, p2, p3] = [
      points[i - 1] ?? points[i],
      points[i],
      points[i + 1],
      points[i + 2] ?? points[i + 1],
    ];
    const c1 = [p1[0] + (p2[0] - p0[0]) / 6, p1[1] + (p2[1] - p0[1]) / 6];
    const c2 = [p2[0] - (p3[0] - p1[0]) / 6, p2[1] - (p3[1] - p1[1]) / 6];
    d += ` C${f(c1[0])},${f(c1[1])} ${f(c2[0])},${f(c2[1])} ${f(p2[0])},${f(p2[1])}`;
  }
  return d;
}

/**
 * One or more series as smooth glowing curves on one scale (plan.md M28, as in the COROS
 * mockup): an optional caption over the chart, top left, in text that keeps its size; with `gap`, the stretch where the
 * second series runs above the first glows in its colour.
 */
export function TrendChart({
  series,
  label,
  caption,
  height = 110,
  gap = false,
}: {
  series: Series[];
  label: string;
  caption?: string;
  height?: number;
  gap?: boolean;
}) {
  const id = useId();
  const drawn = series.filter((s) => s.values.length > 1);
  if (drawn.length === 0) return null;
  const all = drawn.flatMap((s) => s.values);
  const lo = Math.min(...all);
  const hi = Math.max(...all);
  const span = hi - lo || 1;
  const top = caption ? 30 : 10;
  const bottom = height - 8;
  const at = (values: number[]): [number, number][] =>
    values.map((v, i) => [
      6 + (i / (values.length - 1)) * (W - 12),
      bottom - ((v - lo) / span) * (bottom - top),
    ]);
  const paths = drawn.map((s) => ({
    ...s,
    points: at(s.values),
    d: smooth(at(s.values)),
  }));
  const [first, second] = paths;
  return (
    <div className="relative">
      {caption && (
        <p className="pointer-events-none absolute top-0 left-1.5 text-small text-muted">
          {caption}
        </p>
      )}
      <svg
        role="img"
        aria-label={label}
        viewBox={`0 0 ${W} ${height}`}
        className="block h-auto w-full motion-safe:animate-reveal"
      >
        <defs>
          <filter
            id={`${id}-glow`}
            x="-10%"
            y="-50%"
            width="120%"
            height="200%"
          >
            <feGaussianBlur stdDeviation="3" />
          </filter>
          {paths.map((s, i) => (
            <linearGradient
              key={i}
              id={`${id}-fill-${i}`}
              x1="0"
              y1="0"
              x2="0"
              y2="1"
            >
              <stop offset="0" stopColor={s.color} stopOpacity="0.25" />
              <stop offset="1" stopColor={s.color} stopOpacity="0" />
            </linearGradient>
          ))}
          {gap && second && (
            // Above the first series only: the gap shows where the second runs higher.
            <clipPath id={`${id}-above`}>
              <path d={`${first.d} L${W - 6},0 L6,0 Z`} />
            </clipPath>
          )}
        </defs>
        {[1 / 3, 2 / 3].map((f) => (
          <line
            key={f}
            x1="0"
            x2={W}
            y1={top + (bottom - top) * f}
            y2={top + (bottom - top) * f}
            stroke="var(--color-grid)"
          />
        ))}
        {gap && second && (
          <path
            d={`${second.d} L${first.points.at(-1)![0]},${first.points.at(-1)![1]} ${smooth([...first.points].reverse()).replace(/^M/, "L")} Z`}
            fill={second.color}
            fillOpacity="0.16"
            clipPath={`url(#${id}-above)`}
          />
        )}
        {paths.map((s, i) => (
          <g key={s.name}>
            {s.fill && (
              <path
                d={`${s.d} L${W - 6},${height} L6,${height} Z`}
                fill={`url(#${id}-fill-${i})`}
                className="motion-safe:animate-fill-in"
              />
            )}
            <path
              d={s.d}
              fill="none"
              stroke={s.color}
              strokeWidth="6"
              strokeOpacity="0.45"
              strokeLinecap="round"
              filter={`url(#${id}-glow)`}
            />
            <path
              d={s.d}
              fill="none"
              stroke={s.color}
              strokeWidth="2"
              strokeLinecap="round"
              strokeLinejoin="round"
            />
          </g>
        ))}
      </svg>
    </div>
  );
}
