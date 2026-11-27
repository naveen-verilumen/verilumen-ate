import { useState } from 'react'
import type { ModelJustification as ModelJustificationType } from '../types/session'

const DEFAULT_MODEL_OVERVIEW = {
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
}

const DEFAULT_FLOW = {
  explanation:
    'The Random Forest contains multiple decision trees. Each tree evaluates the pattern ' +
    'using learned splits on historical input features and produces a class score. ' +
    'The forest averages the individual tree scores to obtain the final RF score used for ranking.',
  flow_steps: [
    'Historical training data',
    'Feature values for the selected pattern',
    'Decision Tree 1, Decision Tree 2, ... Decision Tree 100',
    'Individual tree class-1 scores',
    'Average of tree scores',
    'Final RF score',
    'Pattern rank',
  ],
  tree_count: 100,
}

export function ModelJustification({
  justification,
  loading = false,
  isCurrentRecommendation = true,
  currentRecommendedId = null,
  onSelectPattern,
}: {
  justification: ModelJustificationType | null
  loading?: boolean
  isCurrentRecommendation?: boolean
  currentRecommendedId?: number | null
  onSelectPattern?: (patternId: number) => void
}) {
  const [expanded, setExpanded] = useState(false)
  const [treesExpanded, setTreesExpanded] = useState(false)

  const overview = justification?.model_overview || DEFAULT_MODEL_OVERVIEW
  const flow = justification?.decision_trees_flow || DEFAULT_FLOW
  const activeId = justification?.pattern_id ?? 18

  return (
    <section className="card justification-card" data-testid="model-justification">
      <div
        className="justification-header"
        data-testid="justification-toggle"
        onClick={() => setExpanded((prev) => !prev)}
        role="button"
        tabIndex={0}
        onKeyDown={(e) => {
          if (e.key === 'Enter' || e.key === ' ') {
            e.preventDefault()
            setExpanded((prev) => !prev)
          }
        }}
        aria-expanded={expanded}
      >
        <div className="justification-title-group">
          <h2>ML MODEL JUSTIFICATION</h2>
          {justification ? (
            <span
              className={`justification-pattern-tag ${isCurrentRecommendation ? 'tag-recommended' : 'tag-inspected'}`}
              data-testid="justification-pattern-tag"
            >
              {isCurrentRecommendation ? '🎯 Recommendation: ' : '🔍 Inspected: '}
              {justification.label} (RF Score: {justification.rf_score_display}, Rank: {justification.original_rank_display})
            </span>
          ) : (
            <span className="justification-pattern-tag default-tag" data-testid="justification-pattern-tag">
              Random Forest Architecture (100 Trees)
            </span>
          )}
        </div>
        <button
          type="button"
          className="secondary toggle-btn"
          aria-label={expanded ? 'Collapse ML Model Justification' : 'Expand ML Model Justification'}
        >
          {expanded ? '▲ Collapse' : '▼ Expand'}
        </button>
      </div>

      {loading ? (
        <p className="hint" data-testid="justification-loading">Loading model justification...</p>
      ) : null}

      {expanded ? (
        <div className="justification-body" data-testid="justification-body">
          {/* Pattern Selector Toolbar */}
          {onSelectPattern ? (
            <div className="justification-pattern-selector-bar">
              <label htmlFor="justification-pattern-select">
                Inspect Pattern:
              </label>
              <select
                id="justification-pattern-select"
                className="justification-pattern-select"
                value={activeId}
                onChange={(e) => onSelectPattern(parseInt(e.target.value, 10))}
              >
                {Array.from({ length: 200 }, (_, i) => i + 1).map((id) => (
                  <option key={id} value={id}>
                    P{id} {id === currentRecommendedId ? '★ (Current Recommendation)' : ''}
                  </option>
                ))}
              </select>

              <div className="quick-pattern-buttons">
                <span className="quick-label">Top Patterns:</span>
                {[18, 79, 108, 127, 38].map((id) => (
                  <button
                    key={id}
                    type="button"
                    className={`small-btn ${activeId === id ? 'active-quick-btn' : 'secondary'}`}
                    onClick={() => onSelectPattern(id)}
                  >
                    P{id}
                  </button>
                ))}
                {currentRecommendedId && activeId !== currentRecommendedId ? (
                  <button
                    type="button"
                    className="small-btn return-rec-btn"
                    onClick={() => onSelectPattern(currentRecommendedId)}
                  >
                    ↩ Back to Recommendation (P{currentRecommendedId})
                  </button>
                ) : null}
              </div>
            </div>
          ) : null}

          {/* 1. Model Overview */}
          <div className="justification-section" data-testid="model-overview-section">
            <h3>1. Model Overview</h3>
            <div className="overview-grid">
              <div>
                <span className="overview-label">Model:</span>
                <span className="overview-value mono" data-testid="overview-model-name">
                  {overview.model_name}
                </span>
              </div>
              <div>
                <span className="overview-label">Number of decision trees:</span>
                <span className="overview-value mono" data-testid="overview-n-estimators">
                  {overview.n_estimators}
                </span>
              </div>
              <div>
                <span className="overview-label">Target:</span>
                <span className="overview-value mono" data-testid="overview-target">
                  {overview.target}
                </span>
              </div>
              <div>
                <span className="overview-label">Prediction output:</span>
                <span className="overview-value" data-testid="overview-output">
                  {overview.prediction_output}
                </span>
              </div>
              <div>
                <span className="overview-label">Active feature count:</span>
                <span className="overview-value mono" data-testid="overview-features-count">
                  {overview.active_feature_count}
                </span>
              </div>
              <div>
                <span className="overview-label">Ranking rule:</span>
                <span className="overview-value" data-testid="overview-rule">
                  {overview.ranking_rule}
                </span>
              </div>
            </div>
          </div>

          {/* 2. What are the Decision Trees? */}
          <div className="justification-section" data-testid="decision-trees-flow-section">
            <h3>2. What are the {flow.tree_count} Decision Trees?</h3>
            <p className="summary" data-testid="decision-trees-explanation">
              {flow.explanation}
            </p>
            <div className="flow-container" data-testid="decision-trees-flow">
              {flow.flow_steps.map((step, idx) => (
                <div key={step} className="flow-step-wrapper">
                  <div className="flow-node">
                    <span className="flow-index">{idx + 1}</span>
                    <span className="flow-text">{step}</span>
                  </div>
                  {idx < flow.flow_steps.length - 1 ? (
                    <div className="flow-arrow" aria-hidden="true">
                      ↓
                    </div>
                  ) : null}
                </div>
              ))}
            </div>
          </div>

          {/* 3. Inputs Used by the Decision Trees */}
          <div className="justification-section" data-testid="feature-inputs-section">
            <h3>
              3. Inputs Used by the Decision Trees{' '}
              {justification
                ? `(${justification.label}${isCurrentRecommendation ? ' — Current Recommendation' : ''})`
                : ''}
            </h3>
            {justification ? (
              <div className="table-wrap">
                <table className="feature-inputs-table">
                  <thead>
                    <tr>
                      <th>Feature Name</th>
                      <th>Actual Value</th>
                      <th>Plain-English Definition</th>
                    </tr>
                  </thead>
                  <tbody>
                    {justification.feature_inputs.map((feature) => (
                      <tr key={feature.name} data-testid={`feature-row-${feature.name}`}>
                        <td className="mono feature-name-cell">{feature.name}</td>
                        <td className="mono feature-value-cell">{feature.formatted_value}</td>
                        <td className="feature-def-cell">{feature.definition}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <p className="hint">
                Loading feature values...
              </p>
            )}
          </div>

          {/* 4. Tree-level Score Breakdown */}
          <div className="justification-section" data-testid="tree-breakdown-section">
            <div
              className="tree-section-header"
              onClick={() => setTreesExpanded((prev) => !prev)}
              role="button"
              tabIndex={0}
              onKeyDown={(e) => {
                if (e.key === 'Enter' || e.key === ' ') {
                  e.preventDefault()
                  setTreesExpanded((prev) => !prev)
                }
              }}
              aria-expanded={treesExpanded}
              data-testid="tree-breakdown-toggle"
            >
              <h3>
                4. Individual Decision Tree Scores{' '}
                {justification ? `(${justification.label})` : ''}
              </h3>
              {justification ? (
                <button
                  type="button"
                  className="secondary small-btn"
                  aria-label={treesExpanded ? 'Collapse Tree Scores' : 'Expand Tree Scores'}
                >
                  {treesExpanded ? '▲ Hide Table' : '▼ Show Table'}
                </button>
              ) : null}
            </div>

            {justification ? (
              <>
                {/* Tree Summary Verification */}
                <div className="tree-summary-card" data-testid="tree-summary">
                  <div className="tree-metric">
                    <span className="metric-label">Trees Evaluated</span>
                    <span className="metric-val mono" data-testid="tree-count-val">
                      {justification.tree_breakdown.tree_count}
                    </span>
                  </div>
                  <div className="tree-metric">
                    <span className="metric-label">Sum of Tree Scores</span>
                    <span className="metric-val mono" data-testid="tree-sum-val">
                      {justification.tree_breakdown.sum_tree_scores_display}
                    </span>
                  </div>
                  <div className="tree-metric">
                    <span className="metric-label">Mean Tree Score</span>
                    <span className="metric-val mono" data-testid="tree-mean-val">
                      {justification.tree_breakdown.mean_tree_score_display}
                    </span>
                  </div>
                  <div className="tree-metric">
                    <span className="metric-label">Existing RF Score</span>
                    <span className="metric-val mono" data-testid="tree-rf-val">
                      {justification.tree_breakdown.rf_score_display}
                    </span>
                  </div>
                  <div className="tree-metric">
                    <span className="metric-label">Score Verification</span>
                    <span
                      className={`metric-val badge ${justification.tree_breakdown.verification === 'MATCH' ? 'badge-match' : 'badge-mismatch'}`}
                      data-testid="tree-verification-val"
                    >
                      {justification.tree_breakdown.verification}
                    </span>
                  </div>
                </div>

                {treesExpanded ? (
                  <div className="table-wrap tree-table-wrap">
                    <table className="tree-scores-table" data-testid="tree-scores-table">
                      <thead>
                        <tr>
                          <th>Tree</th>
                          <th>Class-1 Score</th>
                          <th>Contribution to Forest Average</th>
                        </tr>
                      </thead>
                      <tbody>
                        {justification.tree_breakdown.trees.map((t) => (
                          <tr key={t.tree} data-testid={`tree-row-${t.tree}`}>
                            <td className="mono">Tree #{t.tree}</td>
                            <td className="mono">{t.class_1_score_display}</td>
                            <td className="mono">{t.contribution_display}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                ) : null}
              </>
            ) : (
              <p className="hint">
                Loading tree score calculations...
              </p>
            )}
          </div>

          {/* 5. Why Did This Pattern Receive This Rank? */}
          <div className="justification-section" data-testid="why-rank-section">
            <h3>
              5. Why Was {justification ? justification.label : 'this Pattern'}{' '}
              {isCurrentRecommendation ? 'Recommended by the ML Model?' : 'Assigned This Rank?'}
            </h3>
            {justification ? (
              <>
                <div className="why-summary-grid">
                  <div>
                    <span className="overview-label">Pattern ID:</span>
                    <span className="overview-value mono">{justification.label}</span>
                  </div>
                  <div>
                    <span className="overview-label">RF Priority Score:</span>
                    <span className="overview-value mono" data-testid="why-rf-score">
                      {justification.rf_score_display}
                    </span>
                  </div>
                  <div>
                    <span className="overview-label">Original RF Rank:</span>
                    <span className="overview-value mono" data-testid="why-original-rank">
                      {justification.original_rank_display}
                    </span>
                  </div>
                  <div>
                    <span className="overview-label">Historical Support:</span>
                    <span className="overview-value mono" data-testid="why-support">
                      {justification.frequency_display || '—'} {justification.rate_display ? `(${justification.rate_display})` : ''}
                    </span>
                  </div>
                </div>

                <p className="summary justification-narrative" data-testid="justification-narrative">
                  {justification.narrative}
                </p>

                {justification.global_feature_importances.length > 0 ? (
                  <div className="global-importance-block" data-testid="global-importance-block">
                    <h4>Global Feature Importance (Model-Wide, Not Per-Instance Causal)</h4>
                    <div className="table-wrap">
                      <table className="importance-table">
                        <thead>
                          <tr>
                            <th>Feature</th>
                            <th>Importance Weight</th>
                            <th>Description</th>
                          </tr>
                        </thead>
                        <tbody>
                          {justification.global_feature_importances.slice(0, 10).map((item) => (
                            <tr key={item.feature} data-testid={`importance-row-${item.feature}`}>
                              <td className="mono">{item.feature}</td>
                              <td className="mono">{item.importance_display}</td>
                              <td>{item.definition}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </div>
                ) : null}
              </>
            ) : (
              <p className="hint">
                Loading explanation and importance weights...
              </p>
            )}
          </div>
        </div>
      ) : null}
    </section>
  )
}
