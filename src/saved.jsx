import React, { useCallback, useEffect, useState } from "react"
import { api, RequestMessage, useRequest } from "./requests.jsx"
import { degrees, formatDate } from "./weather.jsx"

function DateFields({ start, end }) {
  return <>
    <label>Start date<input type="date" name="start" defaultValue={start} required /></label>
    <label>End date<input type="date" name="end" defaultValue={end} required /></label>
  </>
}

function DailyTemperatures({ record, unit }) {
  return <div className="table-scroll" tabIndex="0" role="region" aria-label="Saved daily temperatures">
    <table>
      <caption>Daily temperatures for {record.name} (°{unit})</caption>
      <thead><tr><th scope="col">Date</th><th scope="col">Low</th><th scope="col">High</th></tr></thead>
      <tbody>{record.days.map(day => <tr key={day.date}>
        <th scope="row">{formatDate(day.date)}</th><td>{degrees(day.low, unit)}</td><td>{degrees(day.high, unit)}</td>
      </tr>)}</tbody>
    </table>
  </div>
}

export function SavedRequests({ location, forecastStart, unit }) {
  const [rows, setRows] = useState(null)
  const [record, setRecord] = useState(null)
  const [editing, setEditing] = useState(false)
  const [confirmDelete, setConfirmDelete] = useState(null)
  const { status, run } = useRequest()
  const { busy } = status

  const refresh = useCallback(() => run(async () => {
    setRows(await api("/requests"))
  }), [run])
  useEffect(() => { refresh() }, [refresh])

  function open(id, edit) {
    run(async () => {
      setRecord(await api("/requests/" + id))
      setEditing(edit)
      setConfirmDelete(null)
    })
  }

  function save(event, previous) {
    event.preventDefault()
    const fields = new FormData(event.currentTarget)
    const point = !previous || fields.has("useLookup") ? location : previous
    if (!point) return
    run(async () => {
      const saved = await api(previous ? "/requests/" + previous.id : "/requests", {
        method: previous ? "PUT" : "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          name: point.name, latitude: point.latitude, longitude: point.longitude,
          start: fields.get("start"), end: fields.get("end")
        })
      })
      setRows(current => [saved, ...(current ?? []).filter(row => row.id !== saved.id)])
      setRecord(saved)
      setEditing(false)
      setConfirmDelete(null)
      return previous ? "Request updated." : "Request saved."
    })
  }

  function remove(id) {
    run(async () => {
      await api("/requests/" + id, { method: "DELETE" })
      setRows(current => current.filter(row => row.id !== id))
      if (record?.id === id) {
        setRecord(null)
        setEditing(false)
      }
      setConfirmDelete(null)
      return "Request deleted."
    })
  }

  return <>
    <section className="save-section" aria-labelledby="save-title">
      <h2 id="save-title">Save a date range</h2>
      {location ? <>
        <p className="section-note">Save daily temperatures for <strong>{location.name}</strong>. Choose up to 31 days within the last 90 days and next 14 days.</p>
        <form className="panel date-form" key={forecastStart} onSubmit={event => save(event)}>
          <DateFields start={forecastStart} end={forecastStart} />
          <button className="primary" disabled={busy}>Save request</button>
        </form>
      </> : <p className="section-note">Look up a location first.</p>}
    </section>
    <section id="saved" aria-labelledby="saved-title">
      <div className="section-heading">
        <h2 id="saved-title">Saved requests</h2>
        {!!rows?.length && <a className="button" href="/api/requests/export.csv">Export CSV</a>}
      </div>
      <RequestMessage status={status} pending="Working on saved requests…" />
      {!rows && !busy && <button onClick={refresh}>Retry loading saved requests</button>}
      {rows?.length === 0 && <p className="panel empty-weather">Saved date ranges will appear here.</p>}
      {!!rows?.length && <div className="panel table-scroll" tabIndex="0" role="region" aria-label="Saved requests table">
        <table className="records">
          <thead><tr><th scope="col">Location</th><th scope="col">Date range</th><th scope="col">Actions</th></tr></thead>
          <tbody>{rows.map(row => <tr key={row.id}>
            <th scope="row">{row.name}</th>
            <td>{row.start} to {row.end}</td>
            <td><div className="row-actions">
              <button disabled={busy} onClick={() => open(row.id, false)} aria-label={"View " + row.name}>View</button>
              <button disabled={busy} onClick={() => open(row.id, true)} aria-label={"Edit " + row.name}>Edit</button>
              <button disabled={busy} onClick={() => setConfirmDelete(row)} aria-label={"Delete " + row.name}>Delete</button>
            </div></td>
          </tr>)}</tbody>
        </table>
      </div>}
      {confirmDelete && <div className="panel record-detail">
        <p>Delete the saved request for <strong>{confirmDelete.name}</strong> ({confirmDelete.start} to {confirmDelete.end})?</p>
        <div className="row-actions">
          <button className="danger" disabled={busy} onClick={() => remove(confirmDelete.id)}>Delete request</button>
          <button disabled={busy} onClick={() => setConfirmDelete(null)}>Cancel</button>
        </div>
      </div>}
      {record && <div className="panel record-detail">
        {editing ? <>
          <h3>Edit {record.name}</h3>
          <form key={record.id} onSubmit={event => save(event, record)}>
            {location && (location.latitude !== record.latitude || location.longitude !== record.longitude) &&
              <label className="checkbox"><input type="checkbox" name="useLookup" /> Switch location to {location.name}</label>}
            <div className="date-form">
              <DateFields start={record.start} end={record.end} />
              <button className="primary" disabled={busy}>Save changes</button>
              <button type="button" disabled={busy} onClick={() => setEditing(false)}>Cancel</button>
            </div>
          </form>
        </> : <>
          <div className="section-heading"><h3>{record.name}</h3><button onClick={() => setRecord(null)}>Close details</button></div>
          <p className="section-note">Snapshot saved {new Date(record.fetchedAt).toLocaleString()}.</p>
          <DailyTemperatures record={record} unit={unit} />
        </>}
      </div>}
    </section>
  </>
}
