import { useEffect, useState } from 'react'
import type { RfRankingRow } from '../types/session'

export const PAGE_SIZE = 20

export type SortMode = 'ml' | 'historical' | 'dqn'

export const SORT_LABELS: Record<SortMode, string> = {
  ml: 'Random Forest',
  historical: 'Historical Support',
  dqn: 'DQN',
}

const TITLES: Record<SortMode, string> = {
  ml: 'Random Forest pattern priority',
  historical: 'Historical pattern priority',
  dqn: 'DQN pattern priority',
}

export function pageForRank(rank: number): number {
  return Math.max(1, Math.ceil(rank / PAGE_SIZE))
}

/** Random Forest and historical ranks come from the backend. DQN ranks come from the loaded policy. */
export function viewRank(row: RfRankingRow, mode: SortMode, dqnRanks?: ReadonlyMap<number, number> | null): number {
  if (mode === 'historical') return row.historical_rank ?? row.rank
  if (mode === 'dqn') return dqnRanks?.get(row.pattern_id) ?? Number.MAX_SAFE_INTEGER
  return row.rank
}

function viewRankDisplay(row: RfRankingRow, mode: SortMode, dqnRanks?: ReadonlyMap<number, number> | null): string {
  if (mode === 'historical') return row.historical_rank_display || row.rank_display
  if (mode === 'dqn') {
    const rank = dqnRanks?.get(row.pattern_id)
    return rank == null ? '—' : `#${rank}`
  }
  return row.rank_display
}

export function sortRows(
  rows: RfRankingRow[],
  mode: SortMode,
  dqnRanks?: ReadonlyMap<number, number> | null,
): RfRankingRow[] {
  if (mode === 'dqn' && !dqnRanks) return [...rows]
  return [...rows].sort((a, b) => viewRank(a, mode, dqnRanks) - viewRank(b, mode, dqnRanks) || a.pattern_id - b.pattern_id)
}

function status(row: RfRankingRow, currentId: number | null): string {
  if (row.pattern_id === currentId) return 'NEXT'
  if (row.result) return row.result
  return 'READY'
}

function statusClass(label: string): string | undefined {
  if (label === 'PASS') return 'pass-text'
  if (label === 'FAIL') return 'fail-text'
  return undefined
}

function formatQ(value: number | null | undefined): string {
  if (value == null || Number.isNaN(value)) return '—'
  return value.toFixed(4)
}

function SupportCell({ row }: { row: RfRankingRow }) {
  return (
    <td>
      {row.frequency_display || '—'}
      {row.rate_display ? <span className="support-rate"> {row.rate_display}</span> : null}
    </td>
  )
}

export function PatternQueue({
  rows,
  currentId,
  sessionId,
  viewEpoch,
  sortMode,
  onSortChange,
  selectedId,
  onSelect,
  dqnRanks = null,
  dqnScores = null,
  dqnUnavailable = null,
}: {
  rows: RfRankingRow[]
  currentId: number | null
  sessionId: string | null
  viewEpoch: number
  sortMode: SortMode
  onSortChange: (mode: SortMode) => void
  selectedId: number | null
  onSelect: (patternId: number) => void
  dqnRanks?: ReadonlyMap<number, number> | null
  dqnScores?: ReadonlyMap<number, number | null> | null
  dqnUnavailable?: string | null
}) {
  const [page, setPage] = useState(1)
  const [searchQuery, setSearchQuery] = useState('')
  const [searchError, setSearchError] = useState<string | null>(null)
  const [searchMatchId, setSearchMatchId] = useState<number | null>(null)

  const sorted = sortRows(rows, sortMode, dqnRanks)
  const pageCount = Math.max(1, Math.ceil(sorted.length / PAGE_SIZE))
  const currentRow = sorted.find((row) => row.pattern_id === currentId) ?? null

  useEffect(() => {
    setPage(currentRow === null ? 1 : pageForRank(viewRank(currentRow, sortMode, dqnRanks)))
    // Sort changes are left out: changing the view goes to page 1 instead of following the current pattern.
  }, [currentId, sessionId, viewEpoch])

  function changeSort(next: SortMode) {
    onSortChange(next)
    setPage(1)
    if (searchMatchId !== null) {
      // Re-find target page in new sort order
      const idx = sortRows(rows, next, dqnRanks).findIndex((r) => r.pattern_id === searchMatchId)
      if (idx !== -1) {
        setPage(Math.floor(idx / PAGE_SIZE) + 1)
      }
    }
  }

  function handleSearch() {
    const trimmed = searchQuery.trim()
    if (!trimmed) {
      setSearchError('Pattern not found')
      setSearchMatchId(null)
      return
    }
    const match = trimmed.match(/^p?(\d+)$/i)
    if (!match) {
      setSearchError('Pattern not found')
      setSearchMatchId(null)
      return
    }
    const id = parseInt(match[1], 10)
    const targetRow = rows.find((r) => r.pattern_id === id)
    if (!targetRow) {
      setSearchError('Pattern not found')
      setSearchMatchId(null)
      return
    }

    setSearchError(null)
    setSearchMatchId(id)
    onSelect(id)

    const indexInSorted = sorted.findIndex((r) => r.pattern_id === id)
    if (indexInSorted !== -1) {
      const targetPage = Math.floor(indexInSorted / PAGE_SIZE) + 1
      setPage(targetPage)
    }
  }

  function handleClearSearch() {
    setSearchQuery('')
    setSearchError(null)
    setSearchMatchId(null)
  }

  const shownPage = Math.min(page, pageCount)
  const start = (shownPage - 1) * PAGE_SIZE
  const visible = sorted.slice(start, start + PAGE_SIZE)
  const historical = sortMode === 'historical'
  const showDqn = sortMode === 'dqn' && dqnRanks != null

  return (
    <section className="card" data-testid="pattern-queue">
      <div className="section-heading">
        <div>
          <h2 data-testid="queue-title">{TITLES[sortMode]}</h2>
          <p className="sort-label" data-testid="sort-label">
            {sortMode === 'dqn' && !dqnRanks
              ? `${dqnUnavailable ? `${dqnUnavailable} ` : ''}This list was not reordered.`
              : `Ranked by ${SORT_LABELS[sortMode]}`}
          </p>
        </div>
        <span className="current-legend">
          <span className="current-dot" aria-hidden="true" />
          Current pattern
        </span>
      </div>

      <div className="table-toolbar">
        <div className="search-control" data-testid="pattern-search">
          <label htmlFor="pattern-search-input">SEARCH PATTERN</label>
          <div className="search-input-group">
            <input
              id="pattern-search-input"
              data-testid="pattern-search-input"
              type="text"
              placeholder="Enter pattern ID, e.g. P110"
              value={searchQuery}
              onChange={(event) => {
                setSearchQuery(event.target.value)
                setSearchError(null)
              }}
              onKeyDown={(event) => {
                if (event.key === 'Enter') {
                  event.preventDefault()
                  handleSearch()
                }
              }}
            />
            <button
              type="button"
              data-testid="pattern-search-btn"
              onClick={handleSearch}
            >
              SEARCH
            </button>
            {searchQuery || searchMatchId !== null || searchError ? (
              <button
                type="button"
                className="secondary"
                data-testid="pattern-search-clear-btn"
                onClick={handleClearSearch}
              >
                Clear
              </button>
            ) : null}
          </div>
          {searchError ? (
            <p className="search-error" data-testid="pattern-search-error" role="alert">
              {searchError}
            </p>
          ) : null}
        </div>

        <div className="sort-control">
          <label htmlFor="ranking-sort">Sort ranking by</label>
          <select
            id="ranking-sort"
            data-testid="sort-select"
            value={sortMode}
            onChange={(event) => changeSort(event.target.value as SortMode)}
          >
            <option value="ml">{SORT_LABELS.ml}</option>
            <option value="historical">{SORT_LABELS.historical}</option>
            <option value="dqn">{SORT_LABELS.dqn}</option>
          </select>
        </div>
      </div>

      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Rank</th>
              <th>Pattern</th>
              {historical || showDqn ? <th>Historical support</th> : <th>RF score</th>}
              {showDqn ? <th>DQN score</th> : historical ? <th>RF score</th> : <th>Historical support</th>}
              <th>Status</th>
            </tr>
          </thead>
          <tbody>
            {visible.length === 0 ? (
              <tr>
                <td colSpan={5} className="empty">
                  Start a test to see the pattern priority.
                </td>
              </tr>
            ) : (
              visible.map((row) => {
                const label = status(row, currentId)
                const current = row.pattern_id === currentId
                const isSearchMatch = row.pattern_id === searchMatchId
                const isSelected = !current && row.pattern_id === selectedId
                const classes = [
                  current ? 'queue-current' : '',
                  isSearchMatch ? 'search-highlight' : '',
                  isSelected ? 'queue-selected' : '',
                ]
                  .filter(Boolean)
                  .join(' ')
                const score = <td>{row.rf_score_display}</td>
                return (
                  <tr
                    key={row.pattern_id}
                    className={classes || undefined}
                    data-testid={`rf-row-${row.pattern_id}`}
                    data-current={current ? 'true' : 'false'}
                    data-search-match={isSearchMatch ? 'true' : undefined}
                    aria-current={current ? 'true' : undefined}
                    onClick={() => onSelect(row.pattern_id)}
                  >
                    <td className="mono">{viewRankDisplay(row, sortMode, dqnRanks)}</td>
                    <td className="mono pattern-cell">{row.label}</td>
                    {historical || showDqn ? <SupportCell row={row} /> : score}
                    {showDqn ? (
                      <td data-testid={`dqn-score-${row.pattern_id}`}>{formatQ(dqnScores?.get(row.pattern_id))}</td>
                    ) : historical ? (
                      score
                    ) : (
                      <SupportCell row={row} />
                    )}
                    <td className={statusClass(label)}>{label}</td>
                  </tr>
                )
              })
            )}
          </tbody>
        </table>
      </div>
      {sorted.length > 0 ? (
        <div className="pager">
          <p className="stat-label" data-testid="page-summary">
            Showing {start + 1}–{start + visible.length} of {sorted.length} patterns
          </p>
          <nav className="pager-controls" aria-label="Pattern ranking pages">
            <button
              type="button"
              className="secondary"
              onClick={() => setPage(shownPage - 1)}
              disabled={shownPage <= 1}
            >
              ← Previous
            </button>
            {Array.from({ length: pageCount }, (_, index) => index + 1).map((number) => (
              <button
                key={number}
                type="button"
                className={number === shownPage ? 'page-number active' : 'page-number secondary'}
                aria-label={`Page ${number}`}
                aria-current={number === shownPage ? 'page' : undefined}
                onClick={() => setPage(number)}
              >
                {number}
              </button>
            ))}
            <button
              type="button"
              className="secondary"
              onClick={() => setPage(shownPage + 1)}
              disabled={shownPage >= pageCount}
            >
              Next →
            </button>
          </nav>
        </div>
      ) : null}
    </section>
  )
}
