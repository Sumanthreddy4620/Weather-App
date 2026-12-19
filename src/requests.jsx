import React, { useCallback, useState } from "react"

export async function api(path, options) {
  const response = await fetch("/api" + path, options)
  if (response.status === 204) return
  const data = await response.json()
  if (!response.ok) throw new Error(data.error || "Something went wrong. Please try again.")
  return data
}

export function useRequest() {
  const [status, setStatus] = useState({ busy: true })
  const run = useCallback(async task => {
    setStatus({ busy: true })
    try {
      const message = await task()
      setStatus({ busy: false, message })
    } catch (error) {
      setStatus({ busy: false, error: error.message })
    }
  }, [])

  return { status, run }
}

export function RequestMessage({ status, pending }) {
  if (status.error) return <p className="message error" role="alert">{status.error}</p>
  const message = status.busy ? pending : status.message
  return message ? <p className="message" role="status">{message}</p> : null
}
