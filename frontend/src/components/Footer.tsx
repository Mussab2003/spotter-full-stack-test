/** Credits that the data licences require. The map shows its own. */
export function Footer() {
  return (
    <footer className="footer muted tiny">
      <p>
        Risk levels are adapted from weather data by <a href="https://open-meteo.com/">Open-Meteo</a> and{' '}
        <a href="https://www.met.no/en">MET Norway</a> (
        <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>), and the{' '}
        <a href="https://www.weather.gov/">US National Weather Service</a>.
      </p>
      <p>
        Routes © TomTom, or by Valhalla or OSRM. Places and roads ©{' '}
        <a href="https://www.openstreetmap.org/copyright">OpenStreetMap contributors</a> or TomTom.
      </p>
    </footer>
  )
}
