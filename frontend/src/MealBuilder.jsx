import { useEffect, useMemo, useRef, useState } from 'react'

const NUTRIENTS = [
  ['calories', 'cal', ''],
  ['protein', 'protein', 'g'],
  ['carbs', 'carbs', 'g'],
  ['fat', 'fat', 'g'],
]

// Must match MAX_ITEMS in backend/menus/estimate.py
const MAX_ITEMS = 20
const MAX_RESULTS = 8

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

// The site lists a food under every station that serves it. Show each
// nutrition label once in search, with all the stations it's at.
function uniqueFoods(foods) {
  const byLabel = new Map()
  for (const food of foods) {
    const existing = byLabel.get(food.label_url)
    if (existing) {
      if (food.station && !existing.stations.includes(food.station)) {
        existing.stations.push(food.station)
      }
    } else {
      byLabel.set(food.label_url, {
        ...food,
        stations: food.station ? [food.station] : [],
      })
    }
  }
  return [...byLabel.values()]
}

function matches(food, words) {
  const name = food.name.toLowerCase()
  return words.every((word) => name.includes(word))
}

function formatAmount(value, unit) {
  return `${Math.round(value)}${unit}`
}

function MealBuilder({ hall, meal, foods }) {
  const options = useMemo(() => uniqueFoods(foods), [foods])
  const [query, setQuery] = useState('')
  const [picked, setPicked] = useState([]) // [{ food, servings, fromPhoto }]
  const [file, setFile] = useState(null)
  const [preview, setPreview] = useState(null)
  const [status, setStatus] = useState('idle')
  const [message, setMessage] = useState(null)
  const searchRef = useRef(null)

  // Release the previous preview image when it's replaced or the form unmounts
  useEffect(() => {
    if (!preview) return undefined
    return () => URL.revokeObjectURL(preview)
  }, [preview])

  const pickedIds = new Set(picked.map((item) => item.food.id))
  const words = query.trim().toLowerCase().split(/\s+/).filter(Boolean)
  const results = words.length
    ? options
        .filter((food) => !pickedIds.has(food.id) && matches(food, words))
        .slice(0, MAX_RESULTS)
    : []
  const full = picked.length >= MAX_ITEMS

  const totals = Object.fromEntries(NUTRIENTS.map(([key]) => [key, 0]))
  for (const { food, servings } of picked) {
    for (const [key] of NUTRIENTS) totals[key] += (food[key] ?? 0) * servings
  }

  function add(food) {
    if (full) return
    setPicked([...picked, { food, servings: 1, fromPhoto: false }])
    setQuery('')
    setMessage(null)
    searchRef.current?.focus()
  }

  function remove(id) {
    setPicked(picked.filter((item) => item.food.id !== id))
  }

  function setServings(id, servings) {
    setPicked(
      picked.map((item) =>
        item.food.id === id ? { ...item, servings, fromPhoto: false } : item,
      ),
    )
  }

  function choosePhoto(event) {
    const chosen = event.target.files?.[0] ?? null
    setFile(chosen)
    setPreview(chosen ? URL.createObjectURL(chosen) : null)
    setMessage(null)
  }

  async function estimateFromPhoto() {
    if (!file || picked.length === 0) return
    setStatus('loading')
    setMessage(null)
    try {
      const form = new FormData()
      form.append('photo', await shrinkImage(file))
      form.append('hall', hall)
      form.append('meal', meal)
      for (const { food } of picked) form.append('item_ids', food.id)
      const res = await fetch('/api/estimate/', { method: 'POST', body: form })
      const body = await res.json().catch(() => ({}))
      if (!res.ok) {
        throw new Error(body.error || `request failed with status ${res.status}`)
      }
      const estimated = new Map(body.items.map((item) => [item.menu_id, item]))
      setPicked((current) =>
        current.map((item) => {
          const result = estimated.get(item.food.id)
          return result
            ? { ...item, servings: result.portion, fromPhoto: result.from_photo }
            : item
        }),
      )
      setStatus('done')
      setMessage({
        kind: 'info',
        text: 'Servings estimated from your photo. Adjust any that look wrong.',
      })
    } catch (err) {
      setStatus('error')
      setMessage({
        kind: 'error',
        text: `Couldn't estimate from the photo (${err.message}). Your items are kept, so set the servings yourself.`,
      })
    }
  }

  if (foods.length === 0) {
    return (
      <section className="estimate">
        <h2>Log your meal</h2>
        <p className="status">
          There is no {meal} menu at {hall} today to pick from.
        </p>
      </section>
    )
  }

  return (
    <section className="estimate">
      <h2>Log your meal</h2>
      <p className="status">
        Search today&apos;s {meal} menu at {hall} and add what you got.
      </p>

      <div className="search">
        <input
          ref={searchRef}
          type="search"
          value={query}
          placeholder={full ? `Up to ${MAX_ITEMS} items` : 'Search, e.g. chicken'}
          disabled={full}
          aria-label="Search the menu"
          onChange={(event) => setQuery(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === 'Enter' && results[0]) {
              event.preventDefault()
              add(results[0])
            }
          }}
        />
        {words.length > 0 && (
          <ul className="results">
            {results.length === 0 && (
              <li className="empty">No matches on this menu.</li>
            )}
            {results.map((food) => (
              <li key={food.id}>
                <button type="button" onClick={() => add(food)}>
                  <span className="name">
                    {food.name}
                    {food.stations.length > 0 && (
                      <span className="serving"> · {food.stations.join(', ')}</span>
                    )}
                  </span>
                  <span className="details">
                    {food.serving_size && `${food.serving_size} · `}
                    {food.calories != null
                      ? `${Math.round(food.calories)} cal`
                      : 'no calorie data'}
                  </span>
                </button>
              </li>
            ))}
          </ul>
        )}
      </div>

      {picked.length > 0 && (
        <>
          <ul className="picked">
            {picked.map(({ food, servings, fromPhoto }) => (
              <li key={food.id}>
                <span className="name">
                  {food.name}
                  {food.serving_size && (
                    <span className="serving"> · 1 serving = {food.serving_size}</span>
                  )}
                  {fromPhoto && <span className="badge">from photo</span>}
                </span>
                <span className="details">
                  <input
                    type="number"
                    min="0"
                    max="10"
                    step="0.25"
                    value={servings}
                    aria-label={`Servings of ${food.name}`}
                    onChange={(event) =>
                      setServings(food.id, Math.max(0, Number(event.target.value) || 0))
                    }
                  />{' '}
                  servings
                  {food.calories != null &&
                    ` · ${Math.round(food.calories * servings)} cal`}
                  <button
                    type="button"
                    className="remove"
                    aria-label={`Remove ${food.name}`}
                    onClick={() => remove(food.id)}
                  >
                    ×
                  </button>
                </span>
              </li>
            ))}
          </ul>

          <p className="totals">
            {NUTRIENTS.map(([key, label, unit]) => (
              <span key={key}>
                <strong>{formatAmount(totals[key], '')}</strong>
                {unit} {label}
              </span>
            ))}
          </p>

          <div className="photo">
            <label>
              Optional: add a photo to estimate the servings
              <input
                type="file"
                accept="image/*"
                capture="environment"
                onChange={choosePhoto}
              />
            </label>
            {preview && <img className="preview" src={preview} alt="Your plate" />}
            {file && (
              <button
                type="button"
                className="primary"
                disabled={status === 'loading'}
                onClick={estimateFromPhoto}
              >
                {status === 'loading' ? 'Estimating…' : 'Estimate servings from photo'}
              </button>
            )}
          </div>
        </>
      )}

      {message && (
        <p className={`status ${message.kind === 'error' ? 'error' : ''}`}>
          {message.text}
        </p>
      )}
    </section>
  )
}

export default MealBuilder
