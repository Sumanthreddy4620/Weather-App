import React, { useCallback, useEffect, useRef, useState } from "react"
import { createRoot } from "react-dom/client"
import { api, RequestMessage, useRequest } from "./requests.jsx"
import { Weather } from "./weather.jsx"
import { SavedRequests } from "./saved.jsx"
import "./styles.css"

const newYork = { name: "New York, United States", latitude: 40.7128, longitude: -74.006 }

function App() {
  const [menuOpen, setMenuOpen] = useState(false)
  const [unit, setUnit] = useState("C")
  const menuButton = useRef(null)
  const [query, setQuery] = useState("")
  const [matches, setMatches] = useState([])
  const [weather, setWeather] = useState({})
  const { location, report } = weather
  const { status, run } = useRequest()
  const { busy } = status

  const showWeather = useCallback(async place => {
    const params = new URLSearchParams({ lat: place.latitude, lon: place.longitude })
    const report = await api("/weather?" + params)
    setWeather({ location: place, report })
  }, [])

  function lookup(task) {
    setMatches([])
    run(task)
  }

  useEffect(() => {
    run(() => showWeather(newYork))
  }, [run, showWeather])

  function search(event) {
    event.preventDefault()
    lookup(async () => {
      const input = query.trim()
      const point = input.match(/^([+-]?(?:\d+(?:\.\d+)?|\.\d+))\s*,\s*([+-]?(?:\d+(?:\.\d+)?|\.\d+))$/)
      if (point) {
        const latitude = Number(point[1])
        const longitude = Number(point[2])
        await showWeather({ name: latitude + ", " + longitude, latitude, longitude })
        return
      }
      const results = await api("/locations?" + new URLSearchParams({ q: input }))
      if (results.length === 0) throw new Error("No matching location. Try a nearby city or latitude and longitude.")
      if (results.length === 1) await showWeather(results[0])
      else setMatches(results)
    })
  }

  function locate() {
    lookup(async () => {
      if (!navigator.geolocation) throw new Error("Location access is unavailable in this browser. Search for a city instead.")
      const position = await new Promise((resolve, reject) => navigator.geolocation.getCurrentPosition(
        resolve,
        ({ code }) => reject(new Error(code === 1
          ? "Location permission was denied. Search for a city or enter coordinates."
          : "Your location could not be determined. Try searching for a city.")),
        { timeout: 8000, maximumAge: 60_000 }
      ))
      const latitude = Number(position.coords.latitude.toFixed(3))
      const longitude = Number(position.coords.longitude.toFixed(3))
      setQuery(latitude + ", " + longitude)
      await showWeather({ name: "Current location (" + latitude + ", " + longitude + ")", latitude, longitude })
    })
  }

  const closeMenu = () => setMenuOpen(false)

  return <>
    <header className="site-header shell" onKeyDown={event => {
      if (menuOpen && event.key === "Escape") {
        closeMenu()
        menuButton.current.focus()
      }
    }}>
      <a className="brand" href="#weather" onClick={closeMenu}><span aria-hidden="true">☼</span> Field Weather</a>
      <button type="button" className="menu-toggle" ref={menuButton}
        aria-controls="main-navigation" aria-expanded={menuOpen}
        aria-label={menuOpen ? "Close navigation" : "Open navigation"}
        onClick={() => setMenuOpen(open => !open)}>
        <span aria-hidden="true">{menuOpen ? "×" : "☰"}</span>
      </button>
      <nav id="main-navigation" aria-label="Main navigation">
        <a href="#weather" onClick={closeMenu}>Weather</a>
        <a href="#saved" onClick={closeMenu}>Saved requests</a>
      </nav>
    </header>
    <main className="shell">
      <section id="weather" aria-labelledby="weather-title">
        <div className="section-heading weather-heading">
          <h1 id="weather-title">Weather by location</h1>
          <div className="unit-picker" role="group" aria-label="Temperature unit">
            {[["C", "Celsius"], ["F", "Fahrenheit"]].map(([value, label]) =>
              <button key={value} type="button" className={unit === value ? "primary" : undefined}
                aria-label={label} aria-pressed={unit === value} onClick={() => setUnit(value)}>°{value}</button>
            )}
          </div>
        </div>
        <form className="search-bar" onSubmit={search}>
          <label className="sr-only" htmlFor="location">City, postal code, or coordinates</label>
          <input id="location" value={query} onChange={event => setQuery(event.target.value)} maxLength="100"
            placeholder="Enter a city, postal code, or coordinates" required />
          <button className="primary" disabled={busy}>Search</button>
          <button type="button" disabled={busy} onClick={locate}>Use my location</button>
        </form>
        <RequestMessage status={status} pending="Looking up weather…" />
        {matches.length > 0 && <div className="matches panel">
          <p>Choose a location</p>
          <ul>{matches.map(place => <li key={place.id}>
            <button type="button" onClick={() => lookup(() => showWeather(place))}>{place.name}</button>
          </li>)}</ul>
        </div>}
        {report && <Weather location={location} report={report} unit={unit} />}
        {!report && !busy && <p className="panel empty-weather">Search for a location to see current conditions and its five-day forecast.</p>}
      </section>
      <SavedRequests location={location} forecastStart={report?.days[0].date} unit={unit} />
    </main>
    <footer className="shell site-footer">
      <p>
        <a href="https://www.pmaccelerator.io/">Product Manager Accelerator</a>
        <span>Product management training and career coaching</span>
      </p>
      <p className="footer-credit">
        <strong>Sumanth Reddy Kasireddy</strong>
        <span>Assessment project</span>
      </p>
    </footer>
  </>
}

createRoot(document.getElementById("root")).render(<App />)
