/** Presentation-only. Hides the production model name from text the dashboard renders. */
export function clientText(text: string): string {
  return text
    .replace(/Random Forest/gi, 'ranking model')
    .replace(/\bRF score\b/gi, 'score')
    .replace(/\bRF rank\b/gi, 'rank')
    .replace(/\bRF priority\b/gi, 'priority')
    .replace(/\bRF Model\b/gi, 'recommendation')
    .replace(/\bRF\b/g, '')
    .replace(/[ ]{2,}/g, ' ')
    .replace(/\s+([.,])/g, '$1')
}
