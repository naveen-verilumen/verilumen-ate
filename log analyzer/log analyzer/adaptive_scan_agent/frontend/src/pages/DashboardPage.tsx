import { useEffect, useMemo, useState } from 'react'
import { AgentStatePanel } from '../components/AgentStatePanel'
import { CumulativeChart } from '../components/CumulativeChart'
import { DieSelector, type DashboardMode } from '../components/DieSelector'
import { LotBreakdown } from '../components/LotBreakdown'
import { Header } from '../components/Header'
import { ModelJustification } from '../components/ModelJustification'
import { ObservationControls } from '../components/ObservationControls'
import { RecommendationCard } from '../components/RecommendationCard'
import { SessionBar } from '../components/SessionBar'
import { StatusCards } from '../components/StatusCards'
import { Timeline } from '../components/Timeline'
import { PatternQueue, sortRows, viewRankDisplay, type SortMode } from '../components/TopPatterns'
import {
  fetchCatalog,
  fetchModelJustification,
  fetchState,
  observe,
  resetSession,
  simulateSelected,
  startNewDie,
  startSession,
} from '../services/api'
import type { CatalogLot, ModelJustification as ModelJustificationType, SessionView } from '../types/session'

function supportText(frequency?: string | null, rate?: string | null): string {
  if (frequency && rate) return `${frequency} (${rate})`
  return frequency || '—'
}

export function DashboardPage() {
  const [lots, setLots] = useState<CatalogLot[]>([])
  const [mode] = useState<DashboardMode>('production')
  const [lotId, setLotId] = useState('')
  const [dieId, setDieId] = useState('')
  const [session, setSession] = useState<SessionView | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [systemReady, setSystemReady] = useState(false)
  const [selectedPatternId, setSelectedPatternId] = useState<number | null>(null)
  const [sortMode, setSortMode] = useState<SortMode>('ml')
  const [viewEpoch, setViewEpoch] = useState(0)
  const [justification, setJustification] = useState<ModelJustificationType | null>(null)
  const [justificationLoading, setJustificationLoading] = useState(false)
  useEffect(() => {
    let cancelled = false
    fetchCatalog()
      .then((catalog) => {
        if (cancelled) return
        setLots(catalog.lots)
        setSystemReady(true)
      })
      .catch((reason: unknown) => {
        if (cancelled) return
        setSystemReady(false)
        setError(reason instanceof Error ? reason.message : 'Backend unavailable. Start the Python API and try again.')
      })
    return () => {
      cancelled = true
    }
  }, [])

  // selectedPatternId is an explicit choice only. While it is null the selection is the first row of the
  // current sort order, so the table highlight, the chart and the summary can never disagree.
  //   fresh:   new die or reset - clear the choice and start from the first-ranked pattern.
  //   advance: a result was recorded - follow the new recommendation.
  //   keep:    a state refresh - leave the user's selection alone.
  async function run(
    action: () => Promise<SessionView>,
    selection: 'fresh' | 'advance' | 'keep' = 'advance',
  ) {
    const freshView = selection === 'fresh'
    setBusy(true)
    setError(null)
    try {
      const next = await action()
      setSession(next)
      if (selection === 'fresh') setSelectedPatternId(null)
      if (selection === 'advance') setSelectedPatternId(next.recommendation?.pattern_id ?? null)
      if (freshView) {
        setSortMode('ml')
        setViewEpoch((epoch) => epoch + 1)
      }
    } catch (reason: unknown) {
      setError(reason instanceof Error ? reason.message : 'The request failed.')
    } finally {
      setBusy(false)
    }
  }

  // A new sort order starts from its own first-ranked pattern; a pattern picked under the old order is dropped.
  function onSortChange(next: SortMode) {
    setSortMode(next)
    setSelectedPatternId(null)
  }

  function onLotChange(nextLot: string) {
    setLotId(nextLot)
    const dies = lots.find((lot) => lot.lot_id === nextLot)?.dies ?? []
    if (!dies.includes(dieId)) setDieId('')
  }

  function onStart() {
    if (!lotId) {
      setError('Select a lot.')
      return
    }
    if (mode === 'replay' && !dieId) {
      setError('Select a lot and a die.')
      return
    }
    if (mode === 'production') {
      void run(() => startNewDie(lotId), 'fresh')
      return
    }
    void run(() => startSession(lotId, dieId), 'fresh')
  }

  function onReset() {
    if (!session) {
      setError('Start a die before resetting.')
      return
    }
    void run(() => resetSession(session.session_id), 'fresh')
  }

  function onObserve(result: 'PASS' | 'FAIL') {
    if (!session) {
      setError('Start a die before recording an observation.')
      return
    }
    if (!session.recommendation) {
      setError('No patterns remain.')
      return
    }
    void run(() => observe(session.session_id, session.recommendation!.pattern_id, result))
  }

  function onSimulate() {
    if (!session) {
      setError('Start a die before simulating a result.')
      return
    }
    if (!session.recommendation) {
      setError('No patterns remain.')
      return
    }
    void run(() => simulateSelected(session.session_id))
  }

  function onRefresh() {
    if (!session) {
      setError('Start a die before requesting session state.')
      return
    }
    void run(() => fetchState(session.session_id), 'keep')
  }

  const ranking = session?.rf_ranking ?? []
  const currentId = session?.recommendation?.pattern_id ?? null
  const sortedRanking = useMemo(() => sortRows(ranking, sortMode), [ranking, sortMode])
  // One selected pattern drives the table highlight, the chart header, the summary values and the donut.
  // The default is the first-ranked eligible pattern: executed patterns are skipped once a test is running.
  const firstEligible = sortedRanking.find((row) => !row.result) ?? sortedRanking[0] ?? null
  const selectedRow = ranking.find((row) => row.pattern_id === selectedPatternId) ?? firstEligible
  const activePatternId = selectedRow?.pattern_id ?? currentId ?? selectedPatternId ?? 18

  // Every value shown in the distribution card comes from this one object, never mixed with the recommendation.
  const distribution = selectedRow
    ? {
        label: selectedRow.label,
        score: selectedRow.rf_score_display || '—',
        rank: viewRankDisplay(selectedRow, sortMode) || '—',
        support: supportText(selectedRow.frequency_display, selectedRow.rate_display),
        lots: selectedRow.lot_breakdown ?? [],
      }
    : session?.recommendation
      ? {
          label: session.recommendation.label,
          score:
            session.recommendation.rf_score_display ||
            session.recommendation.static_score_display ||
            session.recommendation.adaptive_score_display ||
            '—',
          rank: session.recommendation.rank_display || '—',
          support: supportText(session.recommendation.frequency_display, session.recommendation.rate_display),
          lots: session.recommendation.lot_breakdown ?? [],
        }
      : { label: '—', score: '—', rank: '—', support: '—', lots: [] }

  // Before anything is executed the top card follows the selected pattern, so the card, the table and the chart
  // agree. Once a test is running the card keeps showing the live next-to-execute recommendation, which is also
  // the pattern PASS/FAIL is recorded against.
  const executedCount = session?.number_executed ?? 0
  const previewLabel =
    session?.recommendation && selectedRow && executedCount === 0 && selectedRow.pattern_id !== currentId
      ? distribution.label
      : null

  useEffect(() => {
    if (activePatternId === session?.recommendation?.pattern_id && session?.model_justification) {
      setJustification(session.model_justification)
      return
    }

    let cancelled = false
    setJustificationLoading(true)
    fetchModelJustification(session?.session_id ?? null, activePatternId, lotId || undefined)
      .then((data) => {
        if (!cancelled) {
          setJustification(data)
        }
      })
      .catch(() => {
        if (!cancelled) {
          // Keep existing or fallback
        }
      })
      .finally(() => {
        if (!cancelled) {
          setJustificationLoading(false)
        }
      })

    return () => {
      cancelled = true
    }
  }, [session?.session_id, activePatternId, session?.model_justification, lotId])

  return (
    <div className="app">
      <Header
        systemReady={systemReady}
        agentActive={Boolean(session?.session_active)}
        sessionActive={session !== null}
      />
      <SessionBar mode={mode} lotId={lotId} session={session} />
      {error ? (
        <p className="banner" role="alert">
          {error}
        </p>
      ) : null}
      <DieSelector
        mode={mode}
        lots={lots}
        lotId={lotId}
        dieId={dieId}
        busy={busy}
        onLotChange={onLotChange}
        onDieChange={setDieId}
        onStart={onStart}
        onReset={onReset}
      />
      <div className="band band-summary">
        <RecommendationCard recommendation={session?.recommendation ?? null} previewLabel={previewLabel} />
        <StatusCards session={session} />
        <AgentStatePanel session={session} busy={busy} onRefresh={onRefresh} />
      </div>
      <div className="band band-detail">
        <PatternQueue
          rows={ranking}
          currentId={currentId}
          sessionId={session?.session_id ?? null}
          viewEpoch={viewEpoch}
          sortMode={sortMode}
          onSortChange={onSortChange}
          selectedId={selectedRow?.pattern_id ?? null}
          onSelect={setSelectedPatternId}
        />
        <LotBreakdown
          key={`${selectedRow?.pattern_id ?? 'none'}-${sortMode}`}
          label={distribution.label}
          score={distribution.score}
          rank={distribution.rank}
          support={distribution.support}
          lots={distribution.lots}
        />
      </div>
      <ModelJustification
        justification={justification}
        loading={justificationLoading}
        isCurrentRecommendation={activePatternId === currentId}
        currentRecommendedId={currentId}
        onSelectPattern={setSelectedPatternId}
      />
      <ObservationControls
        disabled={busy}
        session={session}
        showSimulation={mode === 'replay'}
        onObserve={onObserve}
        onSimulate={onSimulate}
      />
      <Timeline rows={session?.timeline ?? []} />
      <CumulativeChart session={session} />
    </div>
  )
}
