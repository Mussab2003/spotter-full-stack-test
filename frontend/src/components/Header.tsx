export function Header({ usingSampleData }: { usingSampleData: boolean }) {
  return (
    <header className="header">
      <div className="brand">
        <img src="/favicon.svg" width="36" height="36" alt="" />
        <div className="brand-name">Weather-aware truck routing</div>
      </div>
      {usingSampleData && <span className="pill">Sample forecast data</span>}
    </header>
  )
}
