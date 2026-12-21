interface HeaderProps {
  systemReady: boolean
  agentActive: boolean
  sessionActive: boolean
}

function Lamp({ on, label, tone }: { on: boolean; label: string; tone: 'ready' | 'agent' | 'session' }) {
  return (
    <span className={on ? `lamp on ${tone}` : 'lamp'} data-state={on ? 'on' : 'off'}>
      <span className="lamp-dot" aria-hidden="true" />
      {label}
    </span>
  )
}

export function Header({ systemReady, agentActive, sessionActive }: HeaderProps) {
  return (
    <header className="topbar">
      <div>
        <h1>Log Analyzer - Engineering</h1>
        <p className="subtitle">AI-assisted scan pattern prioritization</p>
      </div>
      <div className="status-lamps" aria-label="System status">
        {!systemReady && <Lamp on={false} tone="ready" label="System offline" />}
        <Lamp on={agentActive} tone="agent" label={agentActive ? 'Agent active' : 'Agent idle'} />
        <Lamp on={sessionActive} tone="session" label={sessionActive ? 'Session active' : 'Session idle'} />
      </div>
    </header>
  )
}
