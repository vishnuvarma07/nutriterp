import { useEffect, useState } from 'react'

const NUTRIENTS = [
  ['calories', 'cal', ''],
  ['protein', 'protein', 'g'],
  ['carbs', 'carbs', 'g'],
  ['fat', 'fat', 'g'],
]

// Longest side of the photo we send, in pixels. Smaller uploads are faster
// and use less of the free tier.
const MAX_SIDE = 1600

// Shrink and re-encode the photo as JPEG. If the browser can't decode it
// (HEIC in some browsers), send the original and let the server handle it.
async function shrinkImage(file) {
  try {
    const bitmap = await createImageBitmap(file)
    const scale = Math.min(1, MAX_SIDE / Math.max(bitmap.width, bitmap.height))
    const canvas = document.createElement('canvas')
    canvas.width = Math.round(bitmap.width * scale)
    canvas.height = Math.round(bitmap.height * scale)
    canvas.getContext('2d').drawImage(bitmap, 0, 0, canvas.width, canvas.height)
    bitmap.close()
    const blob = await new Promise((resolve) =>
      canvas.toBlob(resolve, 'image/jpeg', 0.85),
    )
    return blob ? new File([blob], 'plate.jpg', { type: 'image/jpeg' }) : file
  } catch {
    return file
  }
}

function totalsFor(items, portions) {
  const totals = Object.fromEntries(NUTRIENTS.map(([key]) => [key, 0]))
  for (const item of items) {
    const portion = portions[item.menu_id] ?? 0
    for (const [key] of NUTRIENTS) {
      totals[key] += (item.per_serving[key] ?? 0) * portion
    }
  }
  return totals
}

function PhotoEstimate({ meal, halls }) {
  const [hall, setHall] = useState(halls[0] ?? '')
  const [file, setFile] = useState(null)
  const [preview, setPreview] = useState(null)
  const [status, setStatus] = useState('idle')
  const [error, setError] = useState(null)
  const [result, setResult] = useState(null)
  const [portions, setPortions] = useState({})

  const selectedHall = halls.includes(hall) ? hall : halls[0]

  // Release the previous preview image when it's replaced or the form unmounts
  useEffect(() => {
    if (!preview) return undefined
    return () => URL.revokeObjectURL(preview)
  }, [preview])

  function choosePhoto(event) {
    const chosen = event.target.files?.[0] ?? null
    setFile(chosen)
    setPreview(chosen ? URL.createObjectURL(chosen) : null)
    setResult(null)
    setError(null)
    setStatus('idle')
  }

  async function estimate(event) {
    event.preventDefault()
    if (!file || !selectedHall) return
    setStatus('loading')
    setError(null)
    setResult(null)
    try {
      const form = new FormData()
      form.append('photo', await shrinkImage(file))
      form.append('hall', selectedHall)
      form.append('meal', meal)
      const res = await fetch('/api/estimate/', { method: 'POST', body: form })
      const body = await res.json().catch(() => ({}))
      if (!res.ok) {
        throw new Error(body.error || `request failed with status ${res.status}`)
      }
      setResult(body)
      setPortions(
        Object.fromEntries(body.items.map((item) => [item.menu_id, item.portion])),
      )
      setStatus('done')
    } catch (err) {
      setError(err.message)
      setStatus('error')
    }
  }

  if (halls.length === 0) {
    return (
      <section className="estimate">
        <h2>Estimate a meal from a photo</h2>
        <p className="status">There is no {meal} menu today to compare against.</p>
      </section>
    )
  }

  const totals = result ? totalsFor(result.items, portions) : null

  return (
    <section className="estimate">
      <h2>Estimate a meal from a photo</h2>
      <form onSubmit={estimate}>
        <label>
          Dining hall
          <select
            value={selectedHall}
            onChange={(event) => {
              setHall(event.target.value)
              setResult(null)
            }}
          >
            {halls.map((name) => (
              <option key={name} value={name}>
                {name}
              </option>
            ))}
          </select>
        </label>
        <label>
          Photo of your {meal}
          <input
            type="file"
            accept="image/*"
            capture="environment"
            onChange={choosePhoto}
          />
        </label>
        {preview && <img className="preview" src={preview} alt="Your plate" />}
        <button type="submit" disabled={!file || status === 'loading'}>
          {status === 'loading' ? 'Estimating…' : 'Estimate nutrition'}
        </button>
      </form>

      {status === 'error' && (
        <p className="status error">Could not estimate: {error}</p>
      )}

      {result && result.items.length === 0 && (
        <p className="status">
          No items from today&apos;s {selectedHall} {meal} menu were recognized.
        </p>
      )}

      {result && result.items.length > 0 && (
        <div className="estimate-result">
          <p className="status">
            This is an estimate. Adjust the servings if they look wrong.
          </p>
          <ul>
            {result.items.map((item) => {
              const portion = portions[item.menu_id] ?? 0
              const calories = item.per_serving.calories
              return (
                <li key={item.menu_id}>
                  <span className="name">
                    {item.name}
                    {item.serving_size && (
                      <span className="serving"> · 1 serving = {item.serving_size}</span>
                    )}
                    {item.missing_nutrition && (
                      <span className="serving"> · some nutrition data missing</span>
                    )}
                  </span>
                  <span className="details">
                    <input
                      type="number"
                      min="0"
                      max="10"
                      step="0.25"
                      value={portion}
                      aria-label={`Servings of ${item.name}`}
                      onChange={(event) =>
                        setPortions({
                          ...portions,
                          [item.menu_id]: Math.max(0, Number(event.target.value) || 0),
                        })
                      }
                    />{' '}
                    servings
                    {calories != null && ` · ${Math.round(calories * portion)} cal`}
                  </span>
                </li>
              )
            })}
          </ul>
          <p className="totals">
            {NUTRIENTS.map(([key, label, unit]) => (
              <span key={key}>
                <strong>{Math.round(totals[key])}</strong>
                {unit} {label}
              </span>
            ))}
          </p>
        </div>
      )}
    </section>
  )
}

export default PhotoEstimate
