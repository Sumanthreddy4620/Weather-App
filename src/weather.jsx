import React from "react"

const calendar = new Intl.DateTimeFormat("en", { weekday: "short", month: "short", day: "numeric", timeZone: "UTC" })
export const formatDate = date => calendar.format(new Date(date + "T12:00:00Z"))
export function degrees(celsius, unit) {
  if (celsius == null) return "—"
  const temperature = unit === "F" ? celsius * 9 / 5 + 32 : celsius
  return Math.round(temperature) + "°"
}
const codes = [
  [[0], "Clear", "☀"], [[1, 2], "Partly cloudy", "🌤"], [[3], "Overcast", "☁"],
  [[45, 48], "Fog", "🌫"], [[51, 53, 55, 56, 57], "Drizzle", "🌦"],
  [[61, 63, 65, 66, 67, 80, 81, 82], "Rain", "🌧"],
  [[71, 73, 75, 77, 85, 86], "Snow", "❄"], [[95, 96, 99], "Thunderstorms", "⛈"]
]
function condition(code, daytime = true) {
  if (code === 0 && !daytime) return ["Clear", "☾"]
  const entry = codes.find(([values]) => values.includes(code))
  return entry ? entry.slice(1) : ["Unavailable", "—"]
}

export function Weather({ location, report, unit }) {
  const { current, days, timezone } = report
  const [label, icon] = condition(current.weather_code, current.is_day !== 0)
  const map = "https://www.google.com/maps/search/?api=1&query=" +
    encodeURIComponent(location.latitude + "," + location.longitude)
  return <div className="weather-grid">
    <section className="current" aria-labelledby="current-title">
      <h2 id="current-title">{location.name}</h2>
      <p className="observed">Current conditions · {current.time?.slice(11)} local</p>
      <div className="temperature">
        <span>{degrees(current.temperature_2m, unit)}<small>{unit}</small></span>
        <span className="weather-icon" aria-hidden="true">{icon}</span>
      </div>
      <p className="condition">{label}</p>
      <dl className="metrics">
        <div><dt>Feels like</dt><dd>{degrees(current.apparent_temperature, unit)}</dd></div>
        <div><dt>Humidity</dt><dd>{current.relative_humidity_2m ?? "—"}%</dd></div>
        <div><dt>Wind</dt><dd>{current.wind_speed_10m ?? "—"} km/h</dd></div>
      </dl>
      <a className="map-link" href={map} rel="noreferrer" target="_blank">Open in Google Maps ↗</a>
    </section>
    <section className="panel forecast" aria-labelledby="forecast-title">
      <h2 id="forecast-title">5-day forecast</h2>
      <div className="table-scroll" tabIndex="0" role="region" aria-label="Five-day forecast table">
        <table>
          <thead><tr><th scope="col">Date</th><th scope="col">Conditions</th><th scope="col">High</th><th scope="col">Low</th><th scope="col">Rain</th></tr></thead>
          <tbody>{days.map(day => {
            const [text, symbol] = condition(day.code)
            return <tr key={day.date}>
              <th scope="row">{formatDate(day.date)}</th>
              <td><span className="day-icon" aria-hidden="true">{symbol}</span>{text}</td>
              <td>{degrees(day.high, unit)}</td><td>{degrees(day.low, unit)}</td><td>{day.rain == null ? "—" : day.rain + "%"}</td>
            </tr>
          })}</tbody>
        </table>
      </div>
      <p className="table-note">Temperatures in °{unit} · {timezone?.replaceAll("_", " ")} · <a href="https://open-meteo.com/">Open-Meteo</a></p>
    </section>
  </div>
}
