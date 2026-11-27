import { useEffect, useMemo, useState } from 'react'
import { AgentDecision } from '../components/AgentDecision'
import { AgentStatePanel } from '../components/AgentStatePanel'
import { CumulativeChart } from '../components/CumulativeChart'
import { DieSelector, type DashboardMode } from '../components/DieSelector'
import { ExplanationPanel } from '../components/ExplanationPanel'
import { LotBreakdown } from '../components/LotBreakdown'
import { Header } from '../components/Header'
import { ModelJustification } from '../components/ModelJustification'
import { ObservationControls } from '../components/ObservationControls'
import { RecommendationCard } from '../components/RecommendationCard'
import { RlOutputPanel } from '../components/RlOutputPanel'
import { SessionBar } from '../components/SessionBar'
import { StatusCards } from '../components/StatusCards'
import { Timeline } from '../components/Timeline'
import { PatternQueue, type SortMode } from '../components/TopPatterns'
import {
  fetchCatalog,
  fetchModelJustification,
  fetchRlOutput,
  fetchState,
  observe,
  resetSession,
  simulateSelected,
  startNewDie,
  startSession,
  type RlOutput,
} from '../services/api'
import type { CatalogLot, ModelJustification as ModelJustificationType, SessionView } from '../types/session'

export function DashboardPage() {
  const [lots, setLots] = useState<CatalogLot[]>([])
  const [mode, setMode] = useState<DashboardMode>('production')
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
  const [rlOutput, setRlOutput] = useState<RlOutput | null>(null)
  const [rlError, setRlError] = useState<string | null>(null)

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

  async function run(action: () => Promise<SessionView>, freshView = false) {
    setBusy(true)
    setError(null)
    try {
      const next = await action()
      setSession(next)
      setSelectedPatternId(next.recommendation?.pattern_id ?? null)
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
      void run(() => startNewDie(lotId), true)
      return
    }
    void run(() => startSession(lotId, dieId), true)
  }

  function onReset() {
    if (!session) {
      setError('Start a die before resetting.')
      return
    }
    void run(() => resetSession(session.session_id), true)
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
    void run(() => fetchState(session.session_id))
  }

  useEffect(() => {
    if (!session?.session_id) {
      setRlOutput(null)
      setRlError(null)
      return
    }
    let cancelled = false
    fetchRlOutput(session.session_id)
      .then((body) => {
        if (!cancelled) {
          setRlOutput(body)
          setRlError(null)
        }
      })
      .catch((reason: unknown) => {
        if (!cancelled) {
          setRlOutput(null)
          setRlError(reason instanceof Error ? reason.message : 'Reinforcement learning output is unavailable.')
        }
      })
    return () => {
      cancelled = true
    }
  }, [session?.session_id, session?.number_executed])

  const dqnRanks = useMemo(() => {
    const patterns = rlOutput?.dqn.status === 'ready' ? rlOutput.dqn.patterns : null
    if (!patterns?.length) return null
    return new Map(patterns.map((row) => [row.pattern_id, row.rank]))
  }, [rlOutput])

  const dqnScores = useMemo(() => {
    const patterns = rlOutput?.dqn.status === 'ready' ? rlOutput.dqn.patterns : null
    if (!patterns?.length) return null
    return new Map(patterns.map((row) => [row.pattern_id, row.q_value ?? row.score]))
  }, [rlOutput])

  const ranking = session?.rf_ranking ?? []
  const currentId = session?.recommendation?.pattern_id ?? null
  const selectedRow =
    ranking.find((row) => row.pattern_id === selectedPatternId) ??
    ranking.find((row) => row.pattern_id === currentId) ??
    null
  const activePatternId = selectedRow?.pattern_id ?? currentId ?? selectedPatternId ?? 18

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
        onModeChange={setMode}
        onLotChange={onLotChange}
        onDieChange={setDieId}
        onStart={onStart}
        onReset={onReset}
      />
      <div className="band">
        <RecommendationCard
          recommendation={session?.recommendation ?? null}
          patternCount={session?.pattern_count ?? null}
          complete={Boolean(session?.complete)}
          tableView={sortMode}
        />
        <div className="stack">
          <StatusCards session={session} />
          <AgentStatePanel session={session} busy={busy} onRefresh={onRefresh} />
        </div>
      </div>
      <div className="band">
        <PatternQueue
          rows={ranking}
          currentId={currentId}
          sessionId={session?.session_id ?? null}
          viewEpoch={viewEpoch}
          sortMode={sortMode}
          onSortChange={setSortMode}
          selectedId={selectedRow?.pattern_id ?? null}
          onSelect={setSelectedPatternId}
          dqnRanks={dqnRanks}
          dqnScores={dqnScores}
          dqnUnavailable={rlOutput?.dqn.message ?? rlError}
        />
        <div className="stack">
          <AgentDecision session={session} />
          <LotBreakdown
            label={selectedRow?.label ?? session?.recommendation?.label ?? '—'}
            score={
              selectedRow?.rf_score_display ||
              session?.recommendation?.rf_score_display ||
              session?.recommendation?.static_score_display ||
              session?.recommendation?.adaptive_score_display ||
              '—'
            }
            rank={selectedRow?.rank_display || session?.recommendation?.rank_display || '—'}
            support={
              selectedRow?.frequency_display && selectedRow.rate_display
                ? `${selectedRow.frequency_display} (${selectedRow.rate_display})`
                : selectedRow?.frequency_display ||
                  (session?.recommendation?.frequency_display && session.recommendation.rate_display
                    ? `${session.recommendation.frequency_display} (${session.recommendation.rate_display})`
                    : session?.recommendation?.frequency_display || '—')
            }
            lots={selectedRow?.lot_breakdown ?? session?.recommendation?.lot_breakdown ?? []}
          />
        </div>
      </div>
      <RlOutputPanel sessionId={session?.session_id ?? null} output={rlOutput} error={rlError} />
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
      <div className="band">
        <Timeline rows={session?.timeline ?? []} />
        <ExplanationPanel session={session} />
      </div>
      <CumulativeChart session={session} />
    </div>
  )
}
