import { useRef, useState, type MouseEvent } from 'react'
import type { LotFailure } from '../types/session'

// One colour per lot position, so a lot keeps its colour while the pattern changes.
const LOT_COLORS = [
  '#79c0ff',
  '#3dd6c6',
  '#e8b15a',
  '#f07178',
  '#b392f0',
  '#3dd68c',
  '#f08ccf',
  '#ffa657',
  '#9ecbff',
]

const GAP = 1.1 // visual gap between segments, in percent of the ring

function percent(failing: number, total: number): string {
  return total > 0 ? `${((failing / total) * 100).toFixed(2)}%` : '0.00%'
}

function colorFor(index: number): string {
  return LOT_COLORS[index % LOT_COLORS.length]
}

interface Tip {
  lot: LotFailure
  x: number
  y: number
}

export function LotBreakdown({
  label,
  score,
  rank,
  support,
  lots,
}: {
  label: string
  score: string
  rank: string
  support: string
  lots: LotFailure[]
}) {
  const [hovered, setHovered] = useState<string | null>(null)
  const [tip, setTip] = useState<Tip | null>(null)
  const chartRef = useRef<HTMLDivElement>(null)

  const totalFailing = lots.reduce((sum, lot) => sum + lot.failure_count, 0)
  const totalDies = lots.reduce((sum, lot) => sum + lot.history_dies, 0)
  const nonFailing = totalDies - totalFailing

  // Only lots with failures get a segment; zero-failure lots stay in the legend.
  const failingLots = lots.filter((lot) => lot.failure_count > 0)
  let cursor = 0
  const segments = failingLots.map((lot) => {
    const share = (lot.failure_count / totalFailing) * 100
    const start = cursor
    cursor += share
    const gap = failingLots.length > 1 ? Math.min(GAP, share / 3) : 0
    return { lot, start, length: share - gap }
  })

  function showTip(event: MouseEvent, lot: LotFailure) {
    const box = chartRef.current?.getBoundingClientRect()
    setHovered(lot.lot_id)
    setTip({ lot, x: event.clientX - (box?.left ?? 0), y: event.clientY - (box?.top ?? 0) })
  }

  function hideTip() {
    setHovered(null)
    setTip(null)
  }

  const chartWidth = chartRef.current?.clientWidth ?? 0
  const flip = tip !== null && chartWidth > 0 && tip.x > chartWidth * 0.55

  return (
    <section className="card" data-testid="lot-breakdown">
      <h2>Historical Failure Distribution</h2>
      <p className="pattern-name">{label}</p>
      <dl className="explanation-fields">
        <div>
          <dt>Priority score</dt>
          <dd>{score}</dd>
        </div>
        <div>
          <dt>Rank</dt>
          <dd>{rank}</dd>
        </div>
        <div>
          <dt>Historical structured-failure support</dt>
          <dd>{support}</dd>
        </div>
      </dl>
      {lots.length === 0 ? (
        <p className="hint">Historical lot counts appear after a session starts from the catalog.</p>
      ) : (
        <div className="donut-chart" data-testid="lot-donut" ref={chartRef}>
          <div className="donut-figure">
            <svg
              viewBox="0 0 100 100"
              role="img"
              aria-label={`${totalFailing} of ${totalDies} historical dies failed, ${percent(totalFailing, totalDies)}`}
            >
              <circle className="donut-track" cx="50" cy="50" r="38" />
              <g transform="rotate(-90 50 50)">
                {segments.map(({ lot, start, length }) => {
                  const index = lots.indexOf(lot)
                  return (
                    <circle
                      key={lot.lot_id}
                      className={hovered === lot.lot_id ? 'donut-segment active' : 'donut-segment'}
                      data-testid={`donut-segment-${lot.lot_id}`}
                      data-failing={lot.failure_count}
                      cx="50"
                      cy="50"
                      r="38"
                      pathLength={100}
                      stroke={colorFor(index)}
                      strokeDasharray={`${length} ${100 - length}`}
                      strokeDashoffset={-start}
                      tabIndex={0}
                      aria-label={`${lot.lot_id}: ${lot.failure_count} of ${lot.history_dies} dies failed, ${percent(lot.failure_count, lot.history_dies)}`}
                      onMouseEnter={(event) => showTip(event, lot)}
                      onMouseMove={(event) => showTip(event, lot)}
                      onMouseLeave={hideTip}
                      onFocus={() => setHovered(lot.lot_id)}
                      onBlur={hideTip}
                    />
                  )
                })}
              </g>
            </svg>
            <div className="donut-center" data-testid="donut-center">
              <strong>
                {totalFailing}/{totalDies}
              </strong>
              <span>failing dies</span>
            </div>
          </div>

          <ul className="donut-legend" aria-label="Failing dies by lot">
            {lots.map((lot, index) => (
              <li
                key={lot.lot_id}
                data-testid={`donut-legend-${lot.lot_id}`}
                className={[lot.failure_count === 0 ? 'zero' : '', hovered === lot.lot_id ? 'active' : '']
                  .filter(Boolean)
                  .join(' ')}
                title={`${lot.lot_id}: ${lot.failure_count} failing of ${lot.history_dies} dies (${percent(lot.failure_count, lot.history_dies)})`}
                onMouseEnter={() => setHovered(lot.lot_id)}
                onMouseLeave={() => setHovered(null)}
              >
                <span
                  className="swatch"
                  style={
                    lot.failure_count > 0
                      ? { background: colorFor(index), borderColor: colorFor(index) }
                      : { borderColor: colorFor(index) }
                  }
                  aria-hidden="true"
                />
                <span className="mono lot-name">{lot.lot_id}</span>
                <span className="lot-count">
                  {lot.failure_count} / {lot.history_dies}
                </span>
              </li>
            ))}
          </ul>

          <p className="donut-summary" data-testid="donut-summary">
            {totalFailing} failing · {nonFailing} non-failing · {percent(totalFailing, totalDies)} overall support
          </p>

          {tip ? (
            <div
              className="donut-tooltip"
              data-testid="donut-tooltip"
              role="tooltip"
              style={{
                left: tip.x,
                top: tip.y,
                transform: `translate(${flip ? 'calc(-100% - 12px)' : '12px'}, -110%)`,
              }}
            >
              <strong>{tip.lot.lot_id}</strong>
              <span>Failing dies: {tip.lot.failure_count}</span>
              <span>Total dies: {tip.lot.history_dies}</span>
              <span>Failure rate: {percent(tip.lot.failure_count, tip.lot.history_dies)}</span>
            </div>
          ) : null}
        </div>
      )}
    </section>
  )
}
