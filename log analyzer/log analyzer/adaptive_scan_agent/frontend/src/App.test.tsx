import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import App from './App'
import { observedFailureCurve } from './components/CumulativeChart'
import type { RfRankingRow, SessionView, TimelineRow, TopPattern } from './types/session'

function rfRanking(
  leading: number[],
  results: Record<number, 'PASS' | 'FAIL'> = {},
  total = 200,
): RfRankingRow[] {
  const order = [...leading, ...Array.from({ length: total }, (_, index) => index + 1).filter((id) => !leading.includes(id))]
  const failures = (patternId: number) => (patternId % 11) + 1
  // Stands in for the backend historical order: count desc, then RF order (the fixture rate follows the count).
  const historical = [...order].sort((a, b) => failures(b) - failures(a) || order.indexOf(a) - order.indexOf(b))
  return order.map((patternId, index) => {
    const score = 0.9 - index * 0.004
    const historicalRank = historical.indexOf(patternId) + 1
    return {
      rank: index + 1,
      rank_display: `#${index + 1}`,
      historical_rank: historicalRank,
      historical_rank_display: `#${historicalRank}`,
      pattern_id: patternId,
      label: `P${patternId}`,
      rf_score: score,
      rf_score_display: score.toFixed(3),
      historical_structured_failure_count: failures(patternId),
      historical_structured_failure_rate: failures(patternId) / 54,
      history_die_count: 54,
      frequency_display: `${failures(patternId)} / 54 dies`,
      rate_display: `${((failures(patternId) / 54) * 100).toFixed(2)}%`,
      result: results[patternId] ?? null,
    }
  })
}

function session(overrides: Partial<SessionView> = {}): SessionView {
  return {
    session_id: 'session-1',
    session_active: true,
    lot_id: 'LOT_1',
    die_id: 'DIE_04',
    pattern_count: 200,
    number_executed: 0,
    number_remaining: 200,
    observed_passes: 0,
    observed_failures: 0,
    observations_available: 0,
    hidden_future_results: 'NOT AVAILABLE TO AGENT',
    simulation_available: true,
    complete: false,
    recommendation: {
      pattern_id: 141,
      label: 'P141',
      adaptive_score: 0.64,
      adaptive_score_display: '0.640',
      rank: 1,
      rank_display: '#1',
      execution_step: 1,
      source: 'static_prior',
      source_label: 'STATIC PRIOR',
    },
    explanation: {
      pattern_id: 141,
      label: 'P141',
      static_probability: 0.64,
      likelihood_ratio_log_odds: 0,
      adaptive_probability: 0.64,
      evidence: 'no current-die observations; score is the static prior',
      summary: 'EXPLANATION_FROM_PYTHON',
      fields: [
        { label: 'Static prior', value: '0.640' },
        { label: 'Likelihood ratio (log-odds)', value: '+0.000' },
        { label: 'Adaptive score', value: '0.640' },
      ],
    },
    top_patterns: queued([141, 45, 38, 81, 12]),
    static_ranking: [],
    adaptive_ranking: [],
    ranking_changes: 0,
    patterns_moved: 0,
    average_rank_movement: 0,
    rank_chart: [],
    timeline: [],
    rf_ranking: rfRanking([141, 45, 38, 81, 12]),
    ...overrides,
  }
}

function queued(patternIds: number[]): TopPattern[] {
  return patternIds.map((patternId, index) => ({
    rank: index + 1,
    rank_display: `#${index + 1}`,
    pattern_id: patternId,
    label: `P${patternId}`,
    adaptive_score: 0.5,
    adaptive_score_display: '0.500',
    static_score: 0.5,
    static_score_display: '0.500',
    score_change: 0,
    score_change_display: '+0.000',
    likelihood_ratio_log_odds: 0,
    evidence: 'do-not-render',
    changed: false,
  }))
}

function trace(step: number, result: 'PASS' | 'FAIL'): TimelineRow {
  return {
    step,
    pattern_id: step,
    label: `P${step}`,
    result,
    score_before: 0.5,
    score_before_display: '0.500',
    new_rank: null,
    new_rank_display: '—',
  }
}

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  })
}

function installFetch(handler: (url: string, init?: RequestInit) => Response | Promise<Response>) {
  vi.stubGlobal(
    'fetch',
    vi.fn((input: RequestInfo | URL, init?: RequestInit) => Promise.resolve(handler(String(input), init))),
  )
}

describe('dashboard', () => {
  it('renders the review header', async () => {
    installFetch((url) => {
      if (url.endsWith('/api/catalog')) return json({ lots: [] })
      return json({ label: 'Evaluation / Simulation', note: 'Saved curve.', series: [] })
    })
    render(<App />)
    expect(screen.getByRole('heading', { name: 'Log Analyzer - Engineering' })).toBeInTheDocument()
    expect(screen.getByText('AI-assisted scan pattern prioritization')).toBeInTheDocument()
    expect(screen.queryByText(/Naive Bayes/i)).not.toBeInTheDocument()
    expect(screen.queryByText('Review / demo')).not.toBeInTheDocument()
    expect(screen.queryByText('LODO validated')).not.toBeInTheDocument()
    expect(screen.queryByText('Synthetic dataset')).not.toBeInTheDocument()
    expect(screen.queryByText('RF + Naive Bayes')).not.toBeInTheDocument()
    expect(screen.queryByRole('heading', { name: 'How it works' })).not.toBeInTheDocument()
    expect(screen.queryByText('Historical data → Initial ranking')).not.toBeInTheDocument()
    expect(screen.queryByText(/1\. Random Forest/)).not.toBeInTheDocument()
    expect(screen.queryByRole('group', { name: 'Policy' })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Frequency Adaptive/ })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /ML Adaptive/ })).not.toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'NEW DIE TEST' })).toBeInTheDocument()
    expect(screen.queryByLabelText('Die')).not.toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Start New Die Test' })).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Cumulative observed failures' })).toBeInTheDocument()
    expect(screen.queryByText(/Structured Failures/i)).not.toBeInTheDocument()
    await waitFor(() => expect(screen.queryByText('System offline')).not.toBeInTheDocument())
    expect(screen.getByTestId('live-failure-line')).toHaveAttribute('data-points', '0,0')
    expect(screen.getByTestId('patterns-executed')).toHaveTextContent('0')
    expect(screen.getByTestId('failures-discovered')).toHaveTextContent('0')
    expect(screen.queryByText('Saved curve.')).not.toBeInTheDocument()
    expect(screen.queryByText(/Phase 7/i)).not.toBeInTheDocument()
    expect(screen.queryByText('Sequential')).not.toBeInTheDocument()
    expect(screen.queryByText('Static RF')).not.toBeInTheDocument()
    expect(screen.queryByText('Adaptive RF + NB')).not.toBeInTheDocument()
    expect(screen.queryByText('Evaluation / Simulation')).not.toBeInTheDocument()
  })

  it('asks for a lot before starting a new die test', async () => {
    installFetch((url) => {
      if (url.endsWith('/api/catalog')) return json({ lots: [{ lot_id: 'LOT_1', dies: ['DIE_04'] }] })
      return json({ label: 'Evaluation / Simulation', note: 'Saved curve.', series: [] })
    })
    const user = userEvent.setup()
    render(<App />)
    await user.click(screen.getByRole('button', { name: 'Start New Die Test' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Select a lot.')
    expect(screen.queryByLabelText('Die')).not.toBeInTheDocument()
  })

  it('starts a session and shows the python recommendation', async () => {
    const initial = session({ die_id: 'TEST_abc', simulation_available: false })
    installFetch((url) => {
      if (url.endsWith('/api/catalog')) return json({ lots: [{ lot_id: 'LOT_1', dies: ['DIE_04'] }] })
      if (url.endsWith('/api/evaluation/cumulative')) {
        return json({ label: 'Evaluation / Simulation', note: 'Saved curve.', series: [] })
      }
      return json(initial)
    })
    const user = userEvent.setup()
    render(<App />)
    expect(screen.queryByLabelText('Die')).not.toBeInTheDocument()
    await screen.findByRole('option', { name: 'LOT_1' })
    await user.selectOptions(screen.getByLabelText('Lot'), 'LOT_1')
    await user.click(screen.getByRole('button', { name: 'Start New Die Test' }))
    expect(await screen.findByTestId('recommended-pattern')).toHaveTextContent('P141')
    expect(screen.getByTestId('die-test-id')).toHaveTextContent('TEST_abc')
    expect(screen.queryByRole('button', { name: 'Simulate selected pattern' })).not.toBeInTheDocument()
    expect(screen.queryByText('Simulation mode')).not.toBeInTheDocument()
    expect(screen.queryByTestId('recommendation-source')).not.toBeInTheDocument()
    expect(screen.queryByText('Random Forest')).not.toBeInTheDocument()
    expect(screen.queryByText('RF Model')).not.toBeInTheDocument()
    expect(screen.queryByText('Execution step')).not.toBeInTheDocument()
    expect(screen.queryByText('Table view')).not.toBeInTheDocument()
    expect(screen.queryByText('Ready to execute')).not.toBeInTheDocument()
    expect(screen.getByTestId('pattern-queue')).toHaveTextContent('#1')
    expect(screen.getByTestId('pattern-queue')).toHaveTextContent('P45')
    expect(screen.getByTestId('pattern-queue')).toHaveTextContent('NEXT')
    expect(screen.getByTestId('pattern-queue')).not.toHaveTextContent('do-not-render')
    expect(screen.queryByTestId('agent-decision')).not.toBeInTheDocument()
    expect(screen.queryByRole('heading', { name: /agent decision/i })).not.toBeInTheDocument()
    expect(screen.queryByTestId('decision-note')).not.toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Historical Failure Distribution' })).toBeInTheDocument()
    expect(screen.getByTestId('progress-percent')).toHaveTextContent('0%')
    expect(screen.getByTestId('session-mode')).toHaveTextContent('New die test')
    expect(screen.getByTestId('session-state')).toHaveTextContent('Active')
    expect(screen.getByText('Agent active')).toBeInTheDocument()
    expect(screen.getByText('Session active')).toBeInTheDocument()
    const startCall = vi.mocked(fetch).mock.calls.find((call) => String(call[0]).endsWith('/api/session/start-new-die'))
    const startBody = JSON.parse(String(startCall?.[1]?.body)) as { lot_id: string; policy: string }
    expect(startBody).toEqual({ lot_id: 'LOT_1', policy: 'ml_adaptive' })
    expect(startBody).not.toHaveProperty('die_id')
    expect(startBody.policy).toBe('ml_adaptive')
    expect(startBody).not.toHaveProperty('selected_policy')
    expect(screen.queryByRole('heading', { name: 'How it works' })).not.toBeInTheDocument()
    expect(screen.queryByRole('heading', { name: 'Why this pattern?' })).not.toBeInTheDocument()
    expect(screen.queryByText('EXPLANATION_FROM_PYTHON')).not.toBeInTheDocument()
    expect(screen.queryByText(/log-odds/i)).not.toBeInTheDocument()
    expect(screen.queryByText(/Likelihood ratio/i)).not.toBeInTheDocument()
    expect(screen.queryByText('Evidence')).not.toBeInTheDocument()
    expect(screen.queryByText('no current-die observations; score is the static prior')).not.toBeInTheDocument()
    expect(screen.getAllByText('Historical structured-failure support').length).toBeGreaterThan(0)
    expect(screen.queryByText('Random Forest probability')).not.toBeInTheDocument()
    expect(screen.queryByText('failure probability')).not.toBeInTheDocument()
    expect(screen.getByTestId('executed-count')).toHaveTextContent('0')
    expect(screen.getByTestId('remaining-count')).toHaveTextContent('200')
    expect(screen.getByTestId('live-failure-line')).toHaveAttribute('data-points', '0,0')
    expect(screen.getByTestId('patterns-executed')).toHaveTextContent('0')
    expect(screen.getByTestId('failures-discovered')).toHaveTextContent('0')
    expect(vi.mocked(fetch).mock.calls.some((call) => String(call[0]).includes('/api/evaluation/cumulative'))).toBe(false)
    expect(screen.queryByText('Hidden future results')).not.toBeInTheDocument()
    expect(screen.queryByText('NOT AVAILABLE TO AGENT')).not.toBeInTheDocument()
    expect(screen.getAllByText('Die / Test ID').length).toBeGreaterThan(0)
    expect(screen.getAllByText('Executed').length).toBeGreaterThan(0)
    expect(screen.getAllByText('Observed PASS').length).toBeGreaterThan(0)
    expect(screen.getAllByText('Observed FAIL').length).toBeGreaterThan(0)
    expect(screen.getByText('Observations available')).toBeInTheDocument()
  })

  it('records pass and fail, refreshes state, and resets to the static prior', async () => {
    const initial = session()
    const afterPass = session({
      number_executed: 1,
      number_remaining: 199,
      observed_passes: 1,
      observations_available: 1,
      recommendation: {
        pattern_id: 142,
        label: 'P142',
        adaptive_score: 0.81,
        adaptive_score_display: '0.810',
        rank: 1,
        rank_display: '#1',
        execution_step: 2,
        source: 'naive_bayes_update',
        source_label: 'ADAPTIVE UPDATE',
      },
      top_patterns: queued([142, 11, 38, 81, 12]),
      timeline: [
        {
          step: 1,
          pattern_id: 141,
          label: 'P141',
          result: 'PASS',
          score_before: 0.64,
          score_before_display: '0.640',
          new_rank: null,
          new_rank_display: '—',
        },
      ],
    })
    const afterFail = session({
      ...afterPass,
      number_executed: 2,
      number_remaining: 198,
      observed_failures: 1,
      observations_available: 2,
      recommendation: {
        pattern_id: 11,
        label: 'P11',
        adaptive_score: 0.61,
        adaptive_score_display: '0.610',
        rank: 1,
        rank_display: '#1',
        execution_step: 3,
        source: 'naive_bayes_update',
        source_label: 'ADAPTIVE UPDATE',
      },
      top_patterns: queued([11, 20, 38, 81, 12]),
      timeline: [
        {
          step: 2,
          pattern_id: 142,
          label: 'P142',
          result: 'FAIL',
          score_before: 0.81,
          score_before_display: '0.810',
          new_rank: null,
          new_rank_display: '—',
        },
        afterPass.timeline[0],
      ],
    })
    const refreshed = session({ ...afterFail, number_executed: 7, observations_available: 7 })
    installFetch((url, init) => {
      if (url.endsWith('/api/catalog')) return json({ lots: [{ lot_id: 'LOT_1', dies: ['DIE_04'] }] })
      if (url.endsWith('/api/evaluation/cumulative')) {
        return json({ label: 'Evaluation / Simulation', note: 'Saved curve.', series: [] })
      }
      if (url.endsWith('/api/session/start-new-die') || url.endsWith('/api/session/reset')) return json(initial)
      if (url.includes('/api/session/state')) return json(refreshed)
      const body = JSON.parse(String(init?.body)) as { result: string }
      return json(body.result === 'PASS' ? afterPass : afterFail)
    })
    const user = userEvent.setup()
    render(<App />)
    await screen.findByRole('option', { name: 'LOT_1' })
    await user.selectOptions(screen.getByLabelText('Lot'), 'LOT_1')
    await user.click(screen.getByRole('button', { name: 'Start New Die Test' }))
    expect(await screen.findByTestId('recommended-pattern')).toHaveTextContent('P141')

    await user.click(screen.getByRole('button', { name: 'PASS' }))
    expect(await screen.findByTestId('recommended-pattern')).toHaveTextContent('P142')
    expect(screen.queryByTestId('recommendation-source')).not.toBeInTheDocument()
    expect(screen.getByTestId('last-result')).toHaveTextContent('P141 → PASS')
    expect(screen.getByTestId('next-pattern')).toHaveTextContent('P142')
    expect(screen.getByTestId('pattern-queue')).toHaveTextContent('P142')
    expect(screen.getByTestId('pattern-queue')).toHaveTextContent('NEXT')
    expect(screen.queryByText(/Naive Bayes/i)).not.toBeInTheDocument()
    expect(screen.getByTestId('recent-execution')).toHaveTextContent('P141')
    expect(screen.getByTestId('progress-percent')).toHaveTextContent('1%')
    expect(screen.getByTestId('patterns-executed')).toHaveTextContent('1')
    expect(screen.getByTestId('failures-discovered')).toHaveTextContent('0')
    expect(screen.getByTestId('live-failure-line')).toHaveAttribute('data-points', '0,0 1,0')
    expect(screen.getByTestId('executed-count')).toHaveTextContent('1')
    expect(screen.getByTestId('pass-count')).toHaveTextContent('1')
    expect(screen.getByText('P141')).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'FAIL' }))
    expect(await screen.findByTestId('recommended-pattern')).toHaveTextContent('P11')
    expect(screen.getByTestId('patterns-executed')).toHaveTextContent('2')
    expect(screen.getByTestId('failures-discovered')).toHaveTextContent('1')
    expect(screen.getByTestId('live-failure-line')).toHaveAttribute('data-points', '0,0 1,0 2,1')
    expect(screen.getByTestId('fail-count')).toHaveTextContent('1')
    expect(screen.getByTestId('last-result')).toHaveTextContent('P142 → FAIL')
    expect(screen.getByTestId('next-pattern')).toHaveTextContent('P11')
    expect(screen.getByTestId('pattern-queue')).toHaveTextContent('P11')
    expect(screen.queryByText(/Naive Bayes/i)).not.toBeInTheDocument()
    expect(screen.getByTestId('recent-execution')).toHaveTextContent('P142')
    expect(screen.getByTestId('progress-percent')).toHaveTextContent('1%')
    expect(screen.getAllByText('FAIL').length).toBeGreaterThan(0)

    await user.click(screen.getByRole('button', { name: 'Refresh state' }))
    expect(await screen.findByTestId('executed-count')).toHaveTextContent('7')

    await user.click(screen.getByRole('button', { name: 'Reset' }))
    expect(await screen.findByTestId('recommended-pattern')).toHaveTextContent('P141')
    expect(screen.queryByTestId('recommendation-source')).not.toBeInTheDocument()
    expect(screen.getByTestId('last-result')).toHaveTextContent('No result recorded yet.')
    expect(screen.getByTestId('recent-execution')).toHaveTextContent('No patterns executed yet.')
    expect(screen.getByTestId('progress-percent')).toHaveTextContent('0%')
    expect(screen.queryByTestId('agent-decision')).not.toBeInTheDocument()
    expect(screen.queryByRole('heading', { name: 'Why this pattern?' })).not.toBeInTheDocument()
    expect(screen.getByTestId('executed-count')).toHaveTextContent('0')
    expect(screen.getByTestId('remaining-count')).toHaveTextContent('200')
    expect(screen.getByTestId('live-failure-line')).toHaveAttribute('data-points', '0,0')
    expect(screen.getByTestId('patterns-executed')).toHaveTextContent('0')
    expect(screen.getByTestId('failures-discovered')).toHaveTextContent('0')
  })

  it('counts only observed fails and clears the curve for a new die', async () => {
    expect(observedFailureCurve([trace(4, 'FAIL'), trace(1, 'PASS'), trace(3, 'PASS'), trace(2, 'FAIL')])).toEqual([
      { executed: 0, failures: 0 },
      { executed: 1, failures: 0 },
      { executed: 2, failures: 1 },
      { executed: 3, failures: 1 },
      { executed: 4, failures: 2 },
    ])
    const walked = session({
      number_executed: 4,
      number_remaining: 196,
      observed_passes: 2,
      observed_failures: 2,
      observations_available: 4,
      timeline: [trace(4, 'FAIL'), trace(3, 'PASS'), trace(2, 'FAIL'), trace(1, 'PASS')],
    })
    const fresh = session({ lot_id: 'LOT_2', die_id: 'DIE_02' })
    let starts = 0
    installFetch((url) => {
      if (url.endsWith('/api/catalog')) {
        return json({
          lots: [
            { lot_id: 'LOT_1', dies: ['DIE_04'] },
            { lot_id: 'LOT_2', dies: ['DIE_02'] },
          ],
        })
      }
      if (url.endsWith('/api/session/start-new-die')) {
        starts += 1
        return json(starts === 1 ? walked : fresh)
      }
      return json({ label: 'Evaluation / Simulation', note: 'Saved Phase 7 curve.', series: [{ name: 'Static RF', points: [{ step: 1, value: 9 }] }] })
    })
    const user = userEvent.setup()
    render(<App />)
    await screen.findByRole('option', { name: 'LOT_1' })
    await user.selectOptions(screen.getByLabelText('Lot'), 'LOT_1')
    await user.click(screen.getByRole('button', { name: 'Start New Die Test' }))
    expect(await screen.findByTestId('live-failure-line')).toHaveAttribute('data-points', '0,0 1,0 2,1 3,1 4,2')
    expect(screen.getByTestId('patterns-executed')).toHaveTextContent('4')
    expect(screen.getByTestId('failures-discovered')).toHaveTextContent('2')
    expect(screen.queryByText(/Phase 7/i)).not.toBeInTheDocument()
    expect(screen.queryByText('Sequential')).not.toBeInTheDocument()
    expect(screen.queryByText('Static RF')).not.toBeInTheDocument()
    expect(screen.queryByText('Adaptive RF + NB')).not.toBeInTheDocument()
    expect(screen.queryByText('Saved Phase 7 curve.')).not.toBeInTheDocument()

    await user.selectOptions(screen.getByLabelText('Lot'), 'LOT_2')
    await user.click(screen.getByRole('button', { name: 'Start New Die Test' }))
    expect(await screen.findByTestId('patterns-executed')).toHaveTextContent('0')
    expect(screen.getByTestId('failures-discovered')).toHaveTextContent('0')
    expect(screen.getByTestId('live-failure-line')).toHaveAttribute('data-points', '0,0')
  })

  it('shows backend recommendation fields and does not offer another policy', async () => {
    const viewed = session({
      // The ranking leads with the recommended pattern, as the backend returns it.
      rf_ranking: rfRanking([108]),
      recommendation: {
        pattern_id: 108,
        label: 'P108',
        adaptive_score: 0.586,
        adaptive_score_display: '0.586',
        rank: 1,
        rank_display: '#1',
        execution_step: 1,
        source: 'static_prior',
        source_label: 'STATIC PRIOR',
        frequency_display: '4 / 53',
        rate_display: '7.55%',
        observations_applied: false,
      },
      explanation: {
        pattern_id: 108,
        label: 'P108',
        static_probability: 0.586,
        likelihood_ratio_log_odds: 0.42,
        adaptive_probability: 0.586,
        evidence: 'no current-die observations; score is the static prior',
        summary: 'BACKEND_SUMMARY',
        observations_applied: false,
        fields: [
          { label: 'Model Prior', value: '0.586' },
          { label: 'Adaptive Score', value: '0.586' },
          { label: 'Historical Structured-Failure Rate', value: '4 / 53 (7.55%)' },
          { label: 'Current-die evidence (log-odds)', value: '+0.420' },
        ],
      },
    })
    installFetch((url) => {
      if (url.endsWith('/api/catalog')) return json({ lots: [{ lot_id: 'LOT_2', dies: ['DIE_02'] }] })
      if (url.endsWith('/api/evaluation/cumulative')) {
        return json({ label: 'Evaluation / Simulation', note: 'Saved curve.', series: [] })
      }
      return json(viewed)
    })
    const user = userEvent.setup()
    render(<App />)
    expect(screen.queryByRole('group', { name: 'Policy' })).not.toBeInTheDocument()
    expect(screen.queryByText('Frequency Adaptive')).not.toBeInTheDocument()
    await screen.findByRole('option', { name: 'LOT_2' })
    await user.selectOptions(screen.getByLabelText('Lot'), 'LOT_2')
    await user.click(screen.getByRole('button', { name: 'Start New Die Test' }))
    expect(await screen.findByTestId('recommended-pattern')).toHaveTextContent('P108')
    expect(screen.queryByRole('heading', { name: 'Why this pattern?' })).not.toBeInTheDocument()
    const recommendationCard = screen.getByTestId('recommended-pattern').closest('section')
    expect(recommendationCard).toHaveTextContent('Next recommended pattern')
    expect(recommendationCard).not.toHaveTextContent('Score')
    expect(recommendationCard).not.toHaveTextContent('Current rank')
    expect(recommendationCard).not.toHaveTextContent('Historical support')
    expect(screen.getAllByText('Historical structured-failure support').length).toBeGreaterThan(0)
    expect(screen.queryByText('BACKEND_SUMMARY')).not.toBeInTheDocument()
    expect(screen.queryByText('Model Prior')).not.toBeInTheDocument()
    expect(screen.queryByText(/log-odds/i)).not.toBeInTheDocument()
    expect(screen.queryByText(/Likelihood ratio/i)).not.toBeInTheDocument()
    expect(screen.queryByText('Evidence')).not.toBeInTheDocument()
    expect(screen.queryByText('+0.420')).not.toBeInTheDocument()
    const startCall = vi.mocked(fetch).mock.calls.find((call) => String(call[0]).endsWith('/api/session/start-new-die'))
    const startBody = JSON.parse(String(startCall?.[1]?.body)) as { lot_id: string; policy: string }
    expect(startBody).toEqual({ lot_id: 'LOT_2', policy: 'ml_adaptive' })
  })

  it.skip('keeps catalog die selection for synthetic replay', async () => {
    const replay = session({ simulation_available: true })
    installFetch((url) => {
      if (url.endsWith('/api/catalog')) return json({ lots: [{ lot_id: 'LOT_1', dies: ['DIE_04'] }] })
      if (url.endsWith('/api/session/start')) return json(replay)
      return json({ label: 'Evaluation / Simulation', note: 'Saved curve.', series: [] })
    })
    const user = userEvent.setup()
    render(<App />)
    await user.click(screen.getByRole('button', { name: 'Synthetic replay' }))
    expect(screen.getByLabelText('Die')).toBeInTheDocument()
    await screen.findByRole('option', { name: 'LOT_1' })
    await user.selectOptions(screen.getByLabelText('Lot'), 'LOT_1')
    await user.selectOptions(screen.getByLabelText('Die'), 'DIE_04')
    await user.click(screen.getByRole('button', { name: 'Start Synthetic Replay' }))
    expect(await screen.findByTestId('recommended-pattern')).toHaveTextContent('P141')
    expect(screen.getByRole('button', { name: 'Simulate selected pattern' })).toBeInTheDocument()
    expect(screen.getByTestId('session-mode')).toHaveTextContent('Synthetic replay')
    expect(screen.getByTestId('session-state')).toHaveTextContent('Replay')
    expect(screen.getByText('Catalog die')).toBeInTheDocument()
    expect(screen.getAllByText('Simulation mode').length).toBeGreaterThan(0)
    expect(screen.getByText(/Synthetic replay uses catalog-die results/)).toBeInTheDocument()
    const startCall = vi.mocked(fetch).mock.calls.find((call) => String(call[0]).endsWith('/api/session/start'))
    const startBody = JSON.parse(String(startCall?.[1]?.body)) as { lot_id: string; die_id: string; policy: string }
    expect(startBody).toEqual({ lot_id: 'LOT_1', die_id: 'DIE_04', policy: 'ml_adaptive' })
  })

  it('explains that a session is required before recording a result', async () => {
    installFetch((url) => {
      if (url.endsWith('/api/catalog')) return json({ lots: [] })
      return json({ label: 'Evaluation / Simulation', note: 'Saved curve.', series: [] })
    })
    const user = userEvent.setup()
    render(<App />)
    await user.click(screen.getByRole('button', { name: 'PASS' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Start a die before recording an observation.')
  })

  it('shows a message when the backend is unavailable', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(() => Promise.reject(new Error('offline'))),
    )
    render(<App />)
    expect(await screen.findByRole('alert')).toHaveTextContent('Backend unavailable')
  })
})

const LEADING = [18, 38, 123, 86]

function rfSession(
  currentId: number,
  results: Record<number, 'PASS' | 'FAIL'> = {},
  overrides: Partial<SessionView> = {},
): SessionView {
  const executed = Object.keys(results).length
  const ranking = rfRanking(LEADING, results)
  const row = ranking.find((item) => item.pattern_id === currentId)!
  return session({
    die_id: 'TEST_rf',
    number_executed: executed,
    number_remaining: 200 - executed,
    observed_passes: Object.values(results).filter((value) => value === 'PASS').length,
    observed_failures: Object.values(results).filter((value) => value === 'FAIL').length,
    observations_available: executed,
    simulation_available: false,
    recommendation: {
      pattern_id: currentId,
      label: `P${currentId}`,
      adaptive_score: row.rf_score,
      adaptive_score_display: row.rf_score_display,
      rank: 1,
      rank_display: '#1',
      execution_step: executed + 1,
      source: 'random_forest',
      source_label: 'RANDOM FOREST',
      rf_score: row.rf_score,
      rf_score_display: row.rf_score_display,
    },
    timeline: Object.entries(results)
      .map(([patternId, result], index) => ({ ...trace(index + 1, result), pattern_id: Number(patternId), label: `P${patternId}` }))
      .reverse(),
    rf_ranking: ranking,
    ...overrides,
  })
}

function visibleRows() {
  return within(screen.getByTestId('pattern-queue')).getAllByTestId(/^rf-row-/)
}

function cells(patternId: number) {
  const row = screen.getByTestId(`rf-row-${patternId}`)
  const [rank, pattern, score, support, status] = within(row)
    .getAllByRole('cell')
    .map((cell) => cell.textContent)
  return { row, rank, pattern, score, support, status }
}

async function startRfTest(handler: (url: string, init?: RequestInit) => Response) {
  installFetch((url, init) => {
    if (url.endsWith('/api/catalog')) return json({ lots: [{ lot_id: 'LOT_1', dies: ['DIE_04'] }] })
    return handler(url, init)
  })
  const user = userEvent.setup()
  render(<App />)
  await screen.findByRole('option', { name: 'LOT_1' })
  await user.selectOptions(screen.getByLabelText('Lot'), 'LOT_1')
  await user.click(screen.getByRole('button', { name: 'Start New Die Test' }))
  await screen.findByTestId('rf-row-18')
  return user
}

describe('RF pattern priority table', () => {
  it('pages through all 200 RF-ranked patterns, 20 per page', async () => {
    const user = await startRfTest(() => json(rfSession(18)))
    const ranks = () => visibleRows().map((row) => within(row).getAllByRole('cell')[0].textContent)

    expect(visibleRows()).toHaveLength(20)
    expect(ranks()[0]).toBe('#1')
    expect(ranks()[19]).toBe('#20')
    expect(screen.getByTestId('page-summary')).toHaveTextContent('Showing 1–20 of 200 patterns')
    expect(screen.getByRole('button', { name: '← Previous' })).toBeDisabled()
    expect(screen.getByRole('button', { name: 'Page 1' })).toHaveAttribute('aria-current', 'page')

    await user.click(screen.getByRole('button', { name: 'Next →' }))
    expect(ranks()[0]).toBe('#21')
    expect(ranks()[19]).toBe('#40')
    expect(screen.getByTestId('page-summary')).toHaveTextContent('Showing 21–40 of 200 patterns')

    await user.click(screen.getByRole('button', { name: 'Page 10' }))
    expect(ranks()[0]).toBe('#181')
    expect(ranks()[19]).toBe('#200')
    expect(screen.getByTestId('page-summary')).toHaveTextContent('Showing 181–200 of 200 patterns')
    expect(screen.getByRole('button', { name: 'Next →' })).toBeDisabled()

    const seen = new Set<string>()
    for (let page = 1; page <= 10; page += 1) {
      await user.click(screen.getByRole('button', { name: `Page ${page}` }))
      visibleRows().forEach((row) => seen.add(row.getAttribute('data-testid') ?? ''))
    }
    expect(seen.size).toBe(200)
    expect(screen.queryByRole('button', { name: 'Page 11' })).not.toBeInTheDocument()
  })

  it('moves the cyan highlight on PASS and FAIL while RF ranks and scores stay fixed', async () => {
    const start = rfSession(18)
    const afterPass = rfSession(38, { 18: 'PASS' })
    const afterFail = rfSession(123, { 18: 'PASS', 38: 'FAIL' })
    const observed: Array<{ pattern_id: number; result: string }> = []
    const user = await startRfTest((url, init) => {
      if (url.endsWith('/api/session/observe')) {
        const body = JSON.parse(String(init?.body)) as { pattern_id: number; result: string }
        observed.push(body)
        return json(body.result === 'PASS' ? afterPass : afterFail)
      }
      return json(start)
    })
    const scoresBefore = visibleRows().map((row) => within(row).getAllByRole('cell').map((cell) => cell.textContent).slice(0, 4))

    expect(cells(18).row).toHaveClass('queue-current')
    expect(cells(18).row).toHaveAttribute('data-current', 'true')
    expect(cells(18).status).toBe('NEXT')
    expect(cells(38).status).toBe('READY')
    expect(screen.getAllByText('Current pattern').length).toBeGreaterThan(0)
    expect(screen.getByTestId('pattern-queue')).not.toHaveTextContent(/Naive Bayes/i)

    await user.click(screen.getByRole('button', { name: 'PASS' }))
    expect(await screen.findByText('PASS', { selector: '[data-testid="rf-row-18"] td' })).toBeInTheDocument()
    expect(observed[0]).toEqual(expect.objectContaining({ pattern_id: 18, result: 'PASS' }))
    expect(cells(18)).toEqual(expect.objectContaining({ rank: '#1', status: 'PASS' }))
    expect(cells(18).row).not.toHaveClass('queue-current')
    expect(cells(38)).toEqual(expect.objectContaining({ rank: '#2', status: 'NEXT' }))
    expect(cells(38).row).toHaveClass('queue-current')
    expect(cells(123)).toEqual(expect.objectContaining({ rank: '#3', status: 'READY' }))
    expect(visibleRows()).toHaveLength(20)
    expect(visibleRows().map((row) => within(row).getAllByRole('cell').map((cell) => cell.textContent).slice(0, 4))).toEqual(
      scoresBefore,
    )

    await user.click(screen.getByRole('button', { name: 'FAIL' }))
    expect(await screen.findByText('FAIL', { selector: '[data-testid="rf-row-38"] td' })).toBeInTheDocument()
    expect(observed[1]).toEqual(expect.objectContaining({ pattern_id: 38, result: 'FAIL' }))
    expect(cells(18)).toEqual(expect.objectContaining({ rank: '#1', status: 'PASS' }))
    expect(cells(38)).toEqual(expect.objectContaining({ rank: '#2', status: 'FAIL' }))
    expect(cells(38).row).not.toHaveClass('queue-current')
    expect(cells(123)).toEqual(expect.objectContaining({ rank: '#3', status: 'NEXT' }))
    expect(cells(123).row).toHaveClass('queue-current')
    expect(visibleRows().map((row) => within(row).getAllByRole('cell').map((cell) => cell.textContent).slice(0, 4))).toEqual(
      scoresBefore,
    )

    await user.click(screen.getByRole('button', { name: 'Reset' }))
    expect(await screen.findByText('NEXT', { selector: '[data-testid="rf-row-18"] td' })).toBeInTheDocument()
    expect(cells(18).row).toHaveClass('queue-current')
    expect(cells(38).status).toBe('READY')
    expect(cells(123).status).toBe('READY')
    expect(screen.getByTestId('page-summary')).toHaveTextContent('Showing 1–20 of 200 patterns')
  })

  it('jumps to the current pattern page only when the current pattern changes', async () => {
    const start = rfSession(18)
    const ranking = rfRanking(LEADING)
    const farId = ranking[144].pattern_id
    const far = rfSession(farId, { 18: 'PASS' })
    const user = await startRfTest((url) => {
      if (url.endsWith('/api/session/observe')) return json(far)
      return json(start)
    })

    await user.click(screen.getByRole('button', { name: 'Page 3' }))
    expect(screen.getByTestId('page-summary')).toHaveTextContent('Showing 41–60 of 200 patterns')
    await user.click(screen.getByRole('button', { name: 'Refresh state' }))
    expect(await screen.findByTestId('page-summary')).toHaveTextContent('Showing 41–60 of 200 patterns')

    await user.click(screen.getByRole('button', { name: 'PASS' }))
    expect(await screen.findByText('Showing 141–160 of 200 patterns')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Page 8' })).toHaveAttribute('aria-current', 'page')
    expect(cells(farId)).toEqual(expect.objectContaining({ rank: '#145', status: 'NEXT' }))
    expect(cells(farId).row).toHaveClass('queue-current')

    await user.click(screen.getByRole('button', { name: 'Page 1' }))
    expect(cells(18)).toEqual(expect.objectContaining({ rank: '#1', status: 'PASS' }))
    expect(screen.queryByTestId(`rf-row-${farId}`)).not.toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Page 8' }))
    expect(cells(farId).row).toHaveClass('queue-current')
  })
})

// Historical order of the fixture: failure count descending, then RF order.
const HISTORICAL_PAGE_ONE = [...Array.from({ length: 18 }, (_, index) => 10 + index * 11), 86, 9]

type User = ReturnType<typeof userEvent.setup>

function rowId(row: HTMLElement): number {
  return Number(row.getAttribute('data-testid')!.replace('rf-row-', ''))
}

function headers(): string[] {
  return within(screen.getByTestId('pattern-queue'))
    .getAllByRole('columnheader')
    .map((cell) => cell.textContent ?? '')
}

function rowCells(patternId: number) {
  const row = screen.getByTestId(`rf-row-${patternId}`)
  const texts = within(row)
    .getAllByRole('cell')
    .map((cell) => cell.textContent ?? '')
  const historical = (screen.getByTestId('sort-select') as HTMLSelectElement).value === 'historical'
  return {
    row,
    rank: texts[0],
    score: historical ? texts[3] : texts[2],
    support: historical ? texts[2] : texts[3],
    status: texts[4],
  }
}

async function collectPages(user: User) {
  const order: number[] = []
  const ranks: string[] = []
  const facts = new Map<number, { rank: string; score: string; support: string; status: string }>()
  for (let page = 1; page <= 10; page += 1) {
    await user.click(screen.getByRole('button', { name: `Page ${page}` }))
    for (const row of visibleRows()) {
      const id = rowId(row)
      const { rank, score, support, status } = rowCells(id)
      order.push(id)
      ranks.push(rank)
      facts.set(id, { rank, score, support, status })
    }
  }
  return { order, ranks, facts }
}

async function sortBy(user: User, mode: 'ml' | 'historical') {
  await user.selectOptions(screen.getByTestId('sort-select'), mode)
}

describe('Ranking sort view', () => {
  it('defaults to the recommended order and offers only recommended and historical sorts', async () => {
    await startRfTest(() => json(rfSession(18)))
    const select = screen.getByTestId('sort-select')

    expect(select).toHaveValue('ml')
    expect(within(select).getAllByRole('option').map((option) => option.textContent)).toEqual([
      'Recommended',
      'Historical Support',
    ])
    expect(screen.getByLabelText('Sort ranking by')).toBe(select)
    expect(screen.getByTestId('queue-title')).toHaveTextContent('Recommended pattern priority')
    expect(screen.getByTestId('sort-label')).toHaveTextContent('Ranked by Recommended')
    expect(headers()).toEqual(['Rank', 'Pattern', 'Score', 'Historical support', 'Status'])
    expect(visibleRows().slice(0, 4).map(rowId)).toEqual([18, 38, 123, 86])
    expect(screen.getByTestId('sort-label')).toHaveTextContent('Ranked by Recommended')
    expect(screen.getByTestId('pattern-queue')).not.toHaveTextContent('RL Model')
    expect(screen.queryByTestId('active-recommendation')).not.toBeInTheDocument()
    expect(screen.queryByText(/Random Forest|\bRF\b/)).not.toBeInTheDocument()
    expect(screen.getByTestId('pattern-queue')).not.toHaveTextContent(/Naive Bayes|Frequency Adaptive|Historical Model/i)
  })

  it('shows no DQN content and never requests the DQN ranking', async () => {
    const urls: string[] = []
    const user = await startRfTest((url) => {
      urls.push(url)
      return json(rfSession(18))
    })
    expect(document.body).not.toHaveTextContent(/DQN|Q-value|Deep Q/i)
    expect(screen.queryByRole('region', { name: 'DQN' })).not.toBeInTheDocument()
    expect(screen.queryByRole('option', { name: 'DQN' })).not.toBeInTheDocument()
    expect(screen.getByTestId('recommended-pattern')).toHaveTextContent('P18')
    expect(rowId(visibleRows()[0])).toBe(18)
    await sortBy(user, 'historical')
    expect(document.body).not.toHaveTextContent(/DQN|Q-value|Deep Q/i)
    expect(urls.some((url) => url.includes('rl-output'))).toBe(false)
  })

  it('sorts all 200 patterns by historical support before paging and keeps every RF score', async () => {
    const user = await startRfTest(() => json(rfSession(18)))
    const ml = await collectPages(user)
    expect(ml.ranks).toEqual(Array.from({ length: 200 }, (_, index) => `#${index + 1}`))

    await sortBy(user, 'historical')
    expect(screen.getByTestId('queue-title')).toHaveTextContent('Historical pattern priority')
    expect(screen.getByTestId('sort-label')).toHaveTextContent('Ranked by Historical Support')
    expect(headers()).toEqual(['Rank', 'Pattern', 'Historical support', 'Score', 'Status'])
    expect(visibleRows().map(rowId)).toEqual(HISTORICAL_PAGE_ONE)
    expect(rowCells(10)).toEqual(expect.objectContaining({ rank: '#1', support: '11 / 54 dies 20.37%' }))

    const historical = await collectPages(user)
    expect(historical.ranks).toEqual(Array.from({ length: 200 }, (_, index) => `#${index + 1}`))
    expect(new Set(historical.order).size).toBe(200)
    expect(historical.order).not.toEqual(ml.order)
    // P197 is near the end of the ML order but on page 1 here, so the sort ran over all 200 rows.
    expect(ml.order.indexOf(197)).toBeGreaterThan(180)
    expect(historical.order.indexOf(197)).toBeLessThan(20)
    for (const [id, facts] of ml.facts) {
      expect(historical.facts.get(id)).toEqual(expect.objectContaining({ score: facts.score, support: facts.support }))
    }

    await sortBy(user, 'ml')
    expect((await collectPages(user)).order).toEqual(ml.order)
  }, 30000)

  it('returns to page 1 whenever the sort changes', async () => {
    const user = await startRfTest(() => json(rfSession(18)))
    await user.click(screen.getByRole('button', { name: 'Page 6' }))
    expect(screen.getByTestId('page-summary')).toHaveTextContent('Showing 101–120 of 200 patterns')

    await sortBy(user, 'historical')
    expect(screen.getByTestId('page-summary')).toHaveTextContent('Showing 1–20 of 200 patterns')
    expect(screen.getByRole('button', { name: 'Page 1' })).toHaveAttribute('aria-current', 'page')
    expect(screen.getByRole('button', { name: '← Previous' })).toBeDisabled()

    await user.click(screen.getByRole('button', { name: 'Page 10' }))
    expect(screen.getByRole('button', { name: 'Next →' })).toBeDisabled()
    await sortBy(user, 'ml')
    expect(screen.getByTestId('page-summary')).toHaveTextContent('Showing 1–20 of 200 patterns')
    expect(visibleRows()[0]).toHaveAttribute('data-testid', 'rf-row-18')
  })

  it('keeps the RF recommendation, session and cyan highlight when the view changes', async () => {
    const user = await startRfTest(() => json(rfSession(18)))
    // The justification panel follows the selected pattern, so changing the sort may fetch it for the new
    // first-ranked pattern. No session request may be made.
    const sessionCalls = () =>
      vi.mocked(fetch).mock.calls.filter((call) => !String(call[0]).includes('/api/session/model-justification')).length
    const calls = sessionCalls()

    await sortBy(user, 'historical')
    expect(sessionCalls()).toBe(calls)
    // Nothing is executed yet, so the top card previews the first historical pattern (P10) and says so.
    // The live recommendation is unchanged and is still what PASS/FAIL applies to.
    expect(screen.getByTestId('recommended-pattern')).toHaveTextContent('P10')
    expect(screen.getByTestId('next-pattern')).toHaveTextContent('P18')
    expect(screen.queryByTestId('recommendation-source')).not.toBeInTheDocument()
    expect(screen.queryByTestId('active-recommendation')).not.toBeInTheDocument()
    expect(screen.getByTestId('sort-select')).toHaveValue('historical')
    expect(screen.getByTestId('executed-count')).toHaveTextContent('0')

    expect(screen.queryByTestId('rf-row-18')).not.toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Page 3' }))
    expect(rowCells(18)).toEqual(expect.objectContaining({ rank: '#55', status: 'NEXT', score: '0.900' }))
    expect(rowCells(18).row).toHaveClass('queue-current')
    expect(rowCells(18).row).toHaveAttribute('aria-current', 'true')
    const others = visibleRows().filter((row) => rowId(row) !== 18)
    expect(others.every((row) => !row.classList.contains('queue-current'))).toBe(true)
  })

  it('PASS and FAIL keep scores and support in the historical view, and reset restores ML Model', async () => {
    const start = rfSession(18)
    const afterPass = rfSession(38, { 18: 'PASS' })
    const afterFail = rfSession(123, { 18: 'PASS', 38: 'FAIL' })
    const user = await startRfTest((url, init) => {
      if (url.endsWith('/api/session/observe')) {
        const body = JSON.parse(String(init?.body)) as { result: string }
        return json(body.result === 'PASS' ? afterPass : afterFail)
      }
      return json(start)
    })
    await sortBy(user, 'historical')
    const before = await collectPages(user)

    await user.click(screen.getByRole('button', { name: 'PASS' }))
    expect(await screen.findByText('Showing 81–100 of 200 patterns')).toBeInTheDocument()
    expect(screen.getByTestId('sort-select')).toHaveValue('historical')
    expect(rowCells(38)).toEqual(expect.objectContaining({ rank: '#91', status: 'NEXT' }))
    expect(rowCells(38).row).toHaveClass('queue-current')
    expect(screen.getByTestId('recommended-pattern')).toHaveTextContent('P38')
    const afterPassPages = await collectPages(user)
    expect(afterPassPages.order).toEqual(before.order)
    for (const [id, facts] of before.facts) {
      const now = afterPassPages.facts.get(id)!
      expect([now.rank, now.score, now.support]).toEqual([facts.rank, facts.score, facts.support])
    }
    expect(afterPassPages.facts.get(18)?.status).toBe('PASS')

    await user.click(screen.getByRole('button', { name: 'FAIL' }))
    expect(await screen.findByText('Showing 141–160 of 200 patterns')).toBeInTheDocument()
    expect(rowCells(123)).toEqual(expect.objectContaining({ rank: '#145', status: 'NEXT' }))
    const afterFailPages = await collectPages(user)
    expect(afterFailPages.order).toEqual(before.order)
    for (const [id, facts] of before.facts) {
      const now = afterFailPages.facts.get(id)!
      expect([now.rank, now.score, now.support]).toEqual([facts.rank, facts.score, facts.support])
    }
    expect(afterFailPages.facts.get(18)?.status).toBe('PASS')
    expect(afterFailPages.facts.get(38)?.status).toBe('FAIL')

    await user.click(screen.getByRole('button', { name: 'Reset' }))
    expect(await screen.findByText('Ranked by Recommended')).toBeInTheDocument()
    expect(screen.getByTestId('sort-select')).toHaveValue('ml')
    expect(screen.getByTestId('queue-title')).toHaveTextContent('Recommended pattern priority')
    expect(screen.getByTestId('page-summary')).toHaveTextContent('Showing 1–20 of 200 patterns')
    expect(rowCells(18)).toEqual(expect.objectContaining({ rank: '#1', status: 'NEXT' }))
    expect(rowCells(18).row).toHaveClass('queue-current')
  }, 30000)

  it.skip('sorts the synthetic replay table without changing its RF recommendation', async () => {
    installFetch((url) => {
      if (url.endsWith('/api/catalog')) return json({ lots: [{ lot_id: 'LOT_1', dies: ['DIE_04'] }] })
      return json(rfSession(18, {}, { die_id: 'DIE_04', simulation_available: true }))
    })
    const user = userEvent.setup()
    render(<App />)
    await user.click(screen.getByRole('button', { name: 'Synthetic replay' }))
    await screen.findByRole('option', { name: 'LOT_1' })
    await user.selectOptions(screen.getByLabelText('Lot'), 'LOT_1')
    await user.selectOptions(screen.getByLabelText('Die'), 'DIE_04')
    await user.click(screen.getByRole('button', { name: 'Start Synthetic Replay' }))
    await screen.findByTestId('rf-row-18')

    await sortBy(user, 'historical')
    expect(visibleRows().map(rowId)).toEqual(HISTORICAL_PAGE_ONE)
    expect(screen.getByTestId('recommended-pattern')).toHaveTextContent('P18')
    expect(screen.getByTestId('session-mode')).toHaveTextContent('Synthetic replay')
    expect(screen.getByRole('button', { name: 'Simulate selected pattern' })).toBeInTheDocument()
  })
})

describe('Pattern search and ML Model Justification', () => {
  it('searches pattern ID with normalization (P110, p110, 110), navigates pagination and highlights row', async () => {
    const user = await startRfTest(() => json(rfSession(18)))
    const searchInput = screen.getByTestId('pattern-search-input')
    const searchBtn = screen.getByTestId('pattern-search-btn')

    // Search P110
    await user.type(searchInput, 'P110')
    await user.click(searchBtn)
    expect(screen.getByTestId('page-summary')).toHaveTextContent('Showing 101–120 of 200 patterns')
    const targetRow = screen.getByTestId('rf-row-110')
    expect(targetRow).toBeInTheDocument()
    expect(targetRow).toHaveClass('search-highlight')

    // Search lowercase p25
    await user.clear(searchInput)
    await user.type(searchInput, 'p25')
    await user.click(searchBtn)
    expect(screen.getByTestId('page-summary')).toHaveTextContent('Showing 21–40 of 200 patterns')
    expect(screen.getByTestId('rf-row-25')).toHaveClass('search-highlight')

    // Search plain number 18 (page 1)
    await user.clear(searchInput)
    await user.type(searchInput, '18')
    await user.click(searchBtn)
    expect(screen.getByTestId('page-summary')).toHaveTextContent('Showing 1–20 of 200 patterns')
    const row18 = screen.getByTestId('rf-row-18')
    expect(row18).toHaveClass('search-highlight')
    expect(row18).toHaveClass('queue-current') // Cyan current recommendation highlight preserved

    // Clear search
    await user.click(screen.getByTestId('pattern-search-clear-btn'))
    expect(searchInput).toHaveValue('')
    expect(row18).not.toHaveClass('search-highlight')
  })

  it('shows error message for invalid pattern and clears it on reset', async () => {
    const user = await startRfTest(() => json(rfSession(18)))
    const searchInput = screen.getByTestId('pattern-search-input')
    const searchBtn = screen.getByTestId('pattern-search-btn')

    await user.type(searchInput, 'P999')
    await user.click(searchBtn)
    expect(screen.getByTestId('pattern-search-error')).toHaveTextContent('Pattern not found')

    await user.click(screen.getByTestId('pattern-search-clear-btn'))
    expect(screen.queryByTestId('pattern-search-error')).not.toBeInTheDocument()
  })

  it('expands ML MODEL JUSTIFICATION and displays full model audit breakdown', async () => {
    const sess = rfSession(18)
    const just: any = {
      pattern_id: 18,
      label: 'P18',
      rf_score: 0.9,
      rf_score_display: '0.900',
      original_rank: 1,
      original_rank_display: '#1',
      historical_structured_failure_count: 5,
      historical_structured_failure_rate: 0.0926,
      history_die_count: 54,
      frequency_display: '5 / 54 dies',
      rate_display: '9.26%',
      narrative: 'The Random Forest assigned this pattern a class-1 score of 0.900 by averaging 100 trees.',
      model_overview: {
        model_name: 'Random Forest Classifier',
        n_estimators: 100,
        max_depth: 8,
        min_samples_leaf: 5,
        class_weight: 'balanced_subsample',
        random_state: 42,
        target: 'structured_pattern_failure',
        prediction_output: 'class-1 score used by the current ranking',
        active_feature_count: 30,
        ranking_rule: 'patterns are ranked by RF score in descending order',
      },
      decision_trees_flow: {
        explanation: 'The Random Forest contains multiple decision trees.',
        flow_steps: ['Step 1', 'Step 2', 'Step 3', 'Step 4', 'Step 5', 'Step 6', 'Step 7'],
        tree_count: 100,
      },
      feature_inputs: [
        { name: 'pattern_id', value: 18, formatted_value: '18', definition: 'Pattern identifier (1–200).' },
        { name: 'historical_structured_failure_count', value: 5, formatted_value: '5', definition: 'Number of historical dies.' },
      ],
      tree_breakdown: {
        tree_count: 100,
        sum_tree_scores: 90.0,
        sum_tree_scores_display: '90.0000',
        mean_tree_score: 0.9,
        mean_tree_score_display: '0.9000',
        rf_score: 0.9,
        rf_score_display: '0.9000',
        verification: 'MATCH',
        tolerance: '1e-4',
        trees: Array.from({ length: 100 }, (_, i) => ({
          tree: i + 1,
          class_1_score: 0.9,
          class_1_score_display: '0.9000',
          contribution: 0.009,
          contribution_display: '0.0090',
        })),
      },
      global_feature_importances: [
        { feature: 'hist_vector_5', importance: 0.15, importance_display: '0.1500', definition: 'Binary indicator.' },
      ],
    }
    sess.model_justification = just

    const user = await startRfTest((url) => {
      if (url.includes('/api/session/model-justification')) {
        return json(just)
      }
      return json(sess)
    })

    const toggle = screen.getByTestId('justification-toggle')
    expect(toggle).toHaveTextContent('ML MODEL JUSTIFICATION')
    expect(toggle).toHaveAttribute('aria-expanded', 'false')

    // Expand
    await user.click(toggle)
    expect(toggle).toHaveAttribute('aria-expanded', 'true')
    expect(screen.getByTestId('justification-body')).toBeInTheDocument()

    // Model Overview
    expect(screen.queryByText('Random Forest Classifier')).not.toBeInTheDocument()
    expect(screen.queryByText(/Random Forest|\bRF score\b|\bRF rank\b/)).not.toBeInTheDocument()
    expect(screen.getByText('structured_pattern_failure')).toBeInTheDocument()
    expect(screen.getByTestId('overview-n-estimators')).toHaveTextContent('100')
    expect(screen.getByTestId('overview-features-count')).toHaveTextContent('30')

    // Features table
    expect(screen.getByTestId('feature-inputs-section')).toBeInTheDocument()
    expect(screen.getByText('Pattern identifier (1–200).')).toBeInTheDocument()

    // Decision tree scores & verification
    expect(screen.getByTestId('tree-verification-val')).toHaveTextContent('MATCH')
    expect(screen.getByTestId('tree-mean-val')).toHaveTextContent('0.9000')

    // Expand tree breakdown
    const treeToggle = screen.getByTestId('tree-breakdown-toggle')
    await user.click(treeToggle)
    expect(screen.getByTestId('tree-scores-table')).toBeInTheDocument()
    expect(screen.getByText('Tree #100')).toBeInTheDocument()

    // Rank narrative & Global feature importances
    expect(screen.getByTestId('justification-narrative')).toHaveTextContent('The ranking model assigned this pattern a class-1 score of 0.900')
    expect(screen.getByTestId('global-importance-block')).toHaveTextContent('hist_vector_5')

    // Collapse
    await user.click(toggle)
    expect(screen.queryByTestId('justification-body')).not.toBeInTheDocument()
  })
})



describe('Historical failure distribution donut', () => {
  const FAILING = [1, 0, 1, 0, 2, 3, 1, 2, 0]
  const lotBreakdown = FAILING.map((count, index) => ({
    lot_id: `LOT_${index + 1}`,
    failure_count: count,
    history_dies: 6,
    failure_rate: count / 6,
    display: `${((count / 6) * 100).toFixed(2)}%`,
  }))

  async function startWithLots() {
    return startRfTest(() => {
      const base = rfSession(18)
      return json({
        ...base,
        rf_ranking: base.rf_ranking!.map((row) =>
          row.pattern_id === 18
            ? { ...row, frequency_display: '10 / 54 dies', rate_display: '18.52%', lot_breakdown: lotBreakdown }
            : row,
        ),
      })
    })
  }

  it('replaces the lot table with a donut built from the lot counts', async () => {
    const user = await startWithLots()
    const card = screen.getByTestId('lot-breakdown')

    expect(within(card).getByRole('heading', { name: 'Historical Failure Distribution' })).toBeInTheDocument()
    expect(within(card).queryByRole('table')).not.toBeInTheDocument()
    expect(within(card).queryByText('Historical lot breakdown')).not.toBeInTheDocument()

    // Existing pattern information is kept.
    expect(within(card).getByText('P18')).toBeInTheDocument()
    expect(card).toHaveTextContent('Priority score')
    expect(card).toHaveTextContent('Rank')
    expect(card).toHaveTextContent('10 / 54 dies (18.52%)')

    // Totals come from the lot data.
    expect(screen.getByTestId('donut-center')).toHaveTextContent('10/54')
    expect(screen.getByTestId('donut-summary')).toHaveTextContent('10 failing · 44 non-failing · 18.52% overall support')

    // One segment per failing lot, none for zero-failure lots, and the counts sum to 10.
    const segments = within(card).getAllByTestId(/^donut-segment-/)
    expect(segments.map((segment) => segment.getAttribute('data-testid'))).toEqual([
      'donut-segment-LOT_1',
      'donut-segment-LOT_3',
      'donut-segment-LOT_5',
      'donut-segment-LOT_6',
      'donut-segment-LOT_7',
      'donut-segment-LOT_8',
    ])
    expect(segments.reduce((sum, segment) => sum + Number(segment.getAttribute('data-failing')), 0)).toBe(10)
    for (const lot of ['LOT_2', 'LOT_4', 'LOT_9']) {
      expect(screen.queryByTestId(`donut-segment-${lot}`)).not.toBeInTheDocument()
      expect(screen.getByTestId(`donut-legend-${lot}`)).toHaveTextContent(`${lot}0 / 6`)
    }

    // Legend lists every lot with its failing die count.
    FAILING.forEach((count, index) => {
      expect(screen.getByTestId(`donut-legend-LOT_${index + 1}`)).toHaveTextContent(`LOT_${index + 1}${count} / 6`)
    })

    // Hover shows lot, failing dies, total dies and failure percentage.
    await user.hover(screen.getByTestId('donut-segment-LOT_6'))
    const tip = await screen.findByTestId('donut-tooltip')
    expect(tip).toHaveTextContent('LOT_6')
    expect(tip).toHaveTextContent('Failing dies: 3')
    expect(tip).toHaveTextContent('Total dies: 6')
    expect(tip).toHaveTextContent('Failure rate: 50.00%')
    await user.unhover(screen.getByTestId('donut-segment-LOT_6'))
    expect(screen.queryByTestId('donut-tooltip')).not.toBeInTheDocument()
  })
})

describe('Selected pattern drives the distribution card', () => {
  const failuresFor = (patternId: number) => (patternId % 11) + 1

  function lotsFor(patternId: number) {
    const total = failuresFor(patternId)
    return Array.from({ length: 9 }, (_, index) => {
      const count = Math.floor(total / 9) + (index < total % 9 ? 1 : 0)
      return {
        lot_id: `LOT_${index + 1}`,
        failure_count: count,
        history_dies: 6,
        failure_rate: count / 6,
        display: `${((count / 6) * 100).toFixed(2)}%`,
      }
    })
  }

  function sessionWithLots() {
    const base = rfSession(18)
    return {
      ...base,
      // The live recommendation carries its own support figures, as the backend sends them.
      recommendation: {
        ...base.recommendation!,
        frequency_display: `${failuresFor(18)} / 54 dies`,
        rate_display: `${((failuresFor(18) / 54) * 100).toFixed(2)}%`,
      },
      rf_ranking: base.rf_ranking!.map((row) => ({ ...row, lot_breakdown: lotsFor(row.pattern_id) })),
    }
  }

  // Everything the card shows, read from the page.
  function card() {
    const el = screen.getByTestId('lot-breakdown')
    const segments = within(el).queryAllByTestId(/^donut-segment-/)
    return {
      text: el.textContent ?? '',
      title: el.querySelector('.pattern-name')?.textContent ?? '',
      center: screen.getByTestId('donut-center').textContent ?? '',
      segmentSum: segments.reduce((sum, segment) => sum + Number(segment.getAttribute('data-failing')), 0),
    }
  }

  function selectedRowId(): number | null {
    const row = visibleRows().find((item) => item.classList.contains('queue-selected') || item.classList.contains('queue-current'))
    return row ? rowId(row) : null
  }

  function expectCardMatches(patternId: number) {
    const info = card()
    const row = screen.getByTestId(`rf-row-${patternId}`)
    const cellText = within(row)
      .getAllByRole('cell')
      .map((cell) => cell.textContent ?? '')
    const failing = failuresFor(patternId)
    expect(info.title).toBe(`P${patternId}`)
    expect(info.center).toContain(`${failing}/54`)
    expect(info.segmentSum).toBe(failing)
    expect(info.text).toContain(`${failing} / 54 dies`)
    expect(info.text).toContain(`${failing} failing`)
    expect(info.text).toContain(`${54 - failing} non-failing`)
    // The same rank and score the table row shows.
    expect(info.text).toContain(`Rank${cellText[0]}`)
    const historical = (screen.getByTestId('sort-select') as HTMLSelectElement).value === 'historical'
    expect(info.text).toContain(`Priority score${historical ? cellText[3] : cellText[2]}`)

    // The top card shows the same pattern ID and nothing else.
    const recommendationCard = screen.getByTestId('recommended-pattern').closest('section')
    expect(screen.getByTestId('recommended-pattern').textContent).toBe(`P${patternId}`)
    expect(recommendationCard).not.toHaveTextContent('Score')
    expect(recommendationCard).not.toHaveTextContent('Current rank')
  }

  it('follows the first-ranked pattern of each sort order and any pattern the user selects', async () => {
    const user = await startRfTest(() => json(sessionWithLots()))

    // Default order: first-ranked pattern.
    expectCardMatches(18)

    // Historical Support: first-ranked pattern of that order, not the recommendation (P18).
    await sortBy(user, 'historical')
    expect(rowId(visibleRows()[0])).toBe(10)
    expectCardMatches(10)
    expect(screen.getByTestId('rf-row-10')).toHaveClass('queue-selected')

    // Selecting another pattern updates every value.
    await user.click(screen.getByTestId('rf-row-21'))
    expectCardMatches(21)
    expect(selectedRowId()).toBe(21)

    // Changing the sort drops the old selection and uses the new first-ranked pattern.
    await sortBy(user, 'ml')
    expect(rowId(visibleRows()[0])).toBe(18)
    expectCardMatches(18)

    // Going back to Historical Support does not bring P21 back.
    await sortBy(user, 'historical')
    expectCardMatches(10)

    // Select, then reselect a different one, then fall back to the first-ranked pattern.
    await user.click(screen.getByTestId('rf-row-32'))
    expectCardMatches(32)
    await user.click(screen.getByTestId('rf-row-43'))
    expectCardMatches(43)
    await sortBy(user, 'ml')
    expectCardMatches(18)

    // Search selects the pattern for the card, the table and the chart together.
    await user.type(screen.getByTestId('pattern-search-input'), 'P57')
    await user.click(screen.getByTestId('pattern-search-btn'))
    expectCardMatches(57)

    // While the card shows the selected pattern, PASS/FAIL still names the live recommendation.
    expect(screen.getByTestId('next-pattern')).toHaveTextContent('P18')

    // A search match from the old order does not pull the table away from the new selection.
    await sortBy(user, 'historical')
    expect(rowId(visibleRows()[0])).toBe(10)
    expect(screen.getByTestId('rf-row-10')).toHaveClass('queue-selected')
    expect(screen.queryByTestId('rf-row-57')).not.toBeInTheDocument()
    expectCardMatches(10)
  })

  it('keeps the live recommendation once execution starts and records against it', async () => {
    const start = sessionWithLots()
    const afterPass = rfSession(38, { 18: 'PASS' })
    const afterFail = rfSession(123, { 18: 'PASS', 38: 'FAIL' })
    const observed: Array<{ pattern_id: number; result: string }> = []
    const user = await startRfTest((url, init) => {
      if (url.endsWith('/api/session/observe')) {
        const body = JSON.parse(String(init?.body)) as { pattern_id: number; result: string }
        observed.push(body)
        return json(body.result === 'PASS' ? afterPass : afterFail)
      }
      return json(start)
    })

    // Before execution: previewing a historical pattern must not change what PASS records.
    await sortBy(user, 'historical')
    expect(screen.getByTestId('recommended-pattern').textContent).toBe('P10')
    await user.click(screen.getByRole('button', { name: 'PASS' }))
    await screen.findByText('1', { selector: '[data-testid="executed-count"]' })
    expect(observed).toEqual([{ session_id: 'session-1', pattern_id: 18, result: 'PASS' }])

    // After PASS the card is the live recommendation again and the chart and table agree with it.
    expect(screen.getByTestId('recommended-pattern').textContent).toBe('P38')
    expect(screen.getByTestId('next-pattern')).toHaveTextContent('P38')
    expect(screen.getByTestId('rf-row-38')).toHaveAttribute('data-current', 'true')

    // With a test running, changing the sort does not replace the live recommendation in the card.
    await sortBy(user, 'ml')
    expect(screen.getByTestId('recommended-pattern').textContent).toBe('P38')
    await sortBy(user, 'historical')
    expect(screen.getByTestId('recommended-pattern').textContent).toBe('P38')

    await user.click(screen.getByRole('button', { name: 'FAIL' }))
    await screen.findByText('2', { selector: '[data-testid="executed-count"]' })
    expect(observed[1]).toEqual({ session_id: 'session-1', pattern_id: 38, result: 'FAIL' })
    expect(screen.getByTestId('recommended-pattern').textContent).toBe('P123')
    expect(screen.getByTestId('next-pattern')).toHaveTextContent('P123')
  })
})
