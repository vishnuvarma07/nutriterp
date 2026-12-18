import { useEffect, useState } from 'react'
import PhotoEstimate from './PhotoEstimate'
import './App.css'

const MEALS = ['breakfast', 'lunch', 'dinner']

// Hour (in Maryland time) when each meal takes over from the previous one
const MEAL_CUTOFFS = { lunch: 11, dinner: 16 }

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

// Group foods as { [hall]: [food, ...] }
function groupByHall(foods) {
  const halls = {}
  for (const food of foods) {
    const items = (halls[food.dining_hall] ??= [])
    items.push(food)
  }
  return halls
}

function App() {
  const [menu, setMenu] = useState(null)
  const [error, setError] = useState(null)
  const [meal, setMeal] = useState(mealForNow)

  useEffect(() => {
    fetch('/menu/')
      .then((res) => {
        if (!res.ok) throw new Error(`request failed with status ${res.status}`)
        return res.json()
      })
      .then(setMenu)
      .catch((err) => setError(err.message))
  }, [])

  if (error) {
    return (
      <main className="app">
        <p className="status">Could not load the menu: {error}</p>
      </main>
    )
  }

  if (!menu) {
    return (
      <main className="app">
        <p className="status">Loading…</p>
      </main>
    )
  }

  const foodsForMeal = menu.foods.filter((food) => food.meal === meal)
  const halls = groupByHall(foodsForMeal)
  const hallNames = Object.keys(halls).sort()

  return (
    <main className="app">
      <h1>Today&apos;s menu</h1>
      <p className="status">{menu.date}</p>

      <div className="meal-tabs" role="tablist">
        {MEALS.map((name) => (
          <button
            key={name}
            type="button"
            role="tab"
            aria-selected={name === meal}
            className={name === meal ? 'active' : ''}
            onClick={() => setMeal(name)}
          >
            {name}
          </button>
        ))}
      </div>

      <PhotoEstimate key={meal} meal={meal} halls={hallNames} />

      {hallNames.length === 0 && (
        <p className="status">No {meal} items for today yet.</p>
      )}

      {hallNames.map((hall) => (
        <section key={hall} className="hall">
          <h2>{hall}</h2>
          <ul>
            {halls[hall].map((food) => (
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
        </section>
      ))}
    </main>
  )
}

export default App
