import { RISK_STYLE } from '../lib/risk'
import type { Risk } from '../types'

export function RiskChip({ risk }: { risk: Risk }) {
  const style = RISK_STYLE[risk]
  return (
    <span className="risk-chip" style={{ background: style.chipBackground, color: style.chipText }}>
      <span className="risk-dot" style={{ background: style.color }} aria-hidden="true" />
      {style.label}
    </span>
  )
}
