import { useEffect, useState } from 'react'

// Optional views load separately so a missing index or worker cannot block the fleet.
export function useResource(load, interval = 0) {
  const [result, setResult] = useState({})
  const [attempt, setAttempt] = useState(0)
  useEffect(() => {
    const controller = new AbortController()
    const { signal } = controller
    let timer
    async function fetchData() {
      try {
        const data = await load(signal)
        if (!signal.aborted) setResult({ load, data })
      } catch (error) {
        if (!signal.aborted) setResult({ load, error: error.message })
      } finally {
        if (!signal.aborted && interval) timer = setTimeout(fetchData, interval)
      }
    }
    fetchData()
    return () => { controller.abort(); clearTimeout(timer) }
  }, [load, interval, attempt])
  return { ...(result.load === load ? result : {}), retry: () => setAttempt(n => n + 1) }
}
