import { useEffect, useState } from 'react'
import MealBuilder from './MealBuilder'
import './App.css'

// Must match the hall names in backend/menus/management/commands/scrape_all.py
const HALLS = ['Yahentamitsi', 'South', '251 North']
const MEALS = ['breakfast', 'lunch', 'dinner']

// Hour (in Maryland time) when each meal takes over from the previous one
const MEAL_CUTOFFS = { lunch: 11, dinner: 16 }

const HALL_STORAGE_KEY = 'nutriterp.hall'

// Pick the meal to show by time of day, in Eastern time
function mealForNow(now = new Date()) {
  const hour = Number(
    new Intl.DateTimeFormat('en-US', {
      hour: 'numeric',
      hourCycle: 'h23',
      timeZone: 'America/New_York',
    }).format(now),
  )
  if (hour < MEAL_CUTOFFS.lunch) return 'breakfast'
  if (hour < MEAL_CUTOFFS.dinner) return 'lunch'
  return 'dinner'
}

// Start on the hall the user picked last time, if any
function initialHall() {
  try {
    const saved = window.localStorage.getItem(HALL_STORAGE_KEY)
    return HALLS.includes(saved) ? saved : HALLS[0]
  } catch {
    return HALLS[0]
  }
}

// Group foods by station, keeping stations in the order the site lists them
function groupByStation(foods) {
  const stations = new Map()
  for (const food of foods) {
    const station = food.station || 'Other'
    if (!stations.has(station)) stations.set(station, [])
    stations.get(station).push(food)
  }
  return [...stations]
}

// "2026-12-17" -> "Thursday, December 17"
function formatDate(isoDate) {
  return new Date(`${isoDate}T12:00:00`).toLocaleDateString('en-US', {
    weekday: 'long',
    month: 'long',
    day: 'numeric',
  })
}

function Tabs({ label, options, value, onChange, badge }) {
  return (
    <div className="picker">
      <span className="picker-label">{label}</span>
      <div className="tabs" role="tablist" aria-label={label}>
        {options.map((option) => (
          <button
            key={option}
            type="button"
            role="tab"
            aria-selected={option === value}
            className={option === value ? 'active' : ''}
            onClick={() => onChange(option)}
          >
            {option}
            {badge?.(option) && <span className="badge">{badge(option)}</span>}
          </button>
        ))}
      </div>
    </div>
  )
}

function App() {
  const [dark, setDark] = useState(() => {
    try {
      return localStorage.getItem('nutriterp.theme') === 'dark'
    } catch {
      return false
    }
  })
  const modeLabel = dark ? 'Switch to light mode' : 'Switch to dark mode'

  function toggleTheme() {
    setDark(!dark)
    try {
      localStorage.setItem('nutriterp.theme', dark ? 'light' : 'dark')
    } catch {
      // The toggle still works when browser storage is disabled.
    }
  }

  const [menu, setMenu] = useState(null)
  const [error, setError] = useState(null)
  const [hall, setHall] = useState(initialHall)
  const [meal, setMeal] = useState(mealForNow)
  const currentMeal = mealForNow()

  useEffect(() => {
    fetch('/menu/')
      .then((res) => {
        if (!res.ok) throw new Error(`request failed with status ${res.status}`)
        return res.json()
      })
      .then(setMenu)
      .catch((err) => setError(err.message))
  }, [])

  function chooseHall(name) {
    setHall(name)
    try {
      window.localStorage.setItem(HALL_STORAGE_KEY, name)
    } catch {
      // Storage can be unavailable (e.g. private browsing); the choice just won't persist
    }
  }

  const header = (
    <header>
      <div className="brand">
        <img src="/favicon.svg" alt="" width="70" height="49" />
        <span>NutriTerp</span>
      </div>
      {menu && <p className="status">{formatDate(menu.date)}</p>}
      <button className="theme-toggle" type="button" onClick={toggleTheme}
        aria-label={modeLabel} title={modeLabel}>
        <svg width="21" height="21" viewBox="0 0 24 24" fill="none"
          stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
          {dark ? (
            <>
              <circle cx="12" cy="12" r="4" />
              <path d="M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.4 1.4m11.2 11.2L19 19M5 19l1.4-1.4M17.6 6.4 19 5" />
            </>
          ) : <path d="M21 13A9 9 0 0 1 11 3a9 9 0 1 0 10 10Z" />}
        </svg>
      </button>
    </header>
  )

  if (error) {
    return (
      <main className="app" data-theme={dark ? 'dark' : 'light'}>
        {header}
        <p className="status">Could not load the menu: {error}</p>
      </main>
    )
  }

  if (!menu) {
    return (
      <main className="app" data-theme={dark ? 'dark' : 'light'}>
        {header}
        <p className="status">Loading…</p>
      </main>
    )
  }

  const foods = menu.foods.filter(
    (food) => food.dining_hall === hall && food.meal === meal,
  )
  const stations = groupByStation(foods)

  return (
    <main className="app" data-theme={dark ? 'dark' : 'light'}>
      {header}

      <div className="layout">
        <div className="filters">
          <h1>Today’s menu</h1>
          <Tabs label="Dining hall" options={HALLS} value={hall} onChange={chooseHall} />
          <Tabs
            label="Meal"
            options={MEALS}
            value={meal}
            onChange={setMeal}
            badge={(option) => (option === currentMeal ? 'now' : null)}
          />

        </div>
        <MealBuilder key={`${hall}-${meal}`} hall={hall} meal={meal} foods={foods} />

        <section className="hall">
          <h2>
            {hall} <span className="meal-name">{meal}</span>
          </h2>
          {foods.length === 0 ? (
            <p className="status">
              No {meal} items at {hall} today yet.
            </p>
          ) : (
            <>
              <p className="status">
                {foods.length} items across {stations.length} stations
              </p>
              {stations.map(([station, items]) => (
                <div key={station} className="station">
                  <h3>{station}</h3>
                  <ul>
                    {items.map((food) => (
                      <li key={food.id}>
                        <span className="name">{food.name}</span>
                        <span className="details">
                          {food.serving_size && `${food.serving_size} · `}
                          {food.calories != null
                            ? `${Math.round(food.calories)} cal`
                            : 'no calorie data'}
                        </span>
                      </li>
                    ))}
                  </ul>
                </div>
              ))}
            </>
          )}
        </section>
      </div>
    </main>
  )
}

export default App
