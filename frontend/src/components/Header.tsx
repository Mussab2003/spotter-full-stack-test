export function Header({ usingSampleData }: { usingSampleData: boolean }) {
  return (
    <header className="header">
      <div className="brand">
        <img src="/favicon.svg" width="36" height="36" alt="" />
        <div>
          <div className="brand-name">Haulcast</div>
          <div className="muted small">Weather-aware truck routing</div>
        </div>
      </div>
      {usingSampleData && <span className="pill">Sample forecast data</span>}
    </header>
  )
}
