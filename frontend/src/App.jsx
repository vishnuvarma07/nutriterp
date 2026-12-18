import { useEffect, useState } from 'react'
import './App.css'

// Group foods as { [hall]: { [meal]: [food, ...] } }
function groupByHallAndMeal(foods) {
  const halls = {}
  for (const food of foods) {
    const meals = (halls[food.dining_hall] ??= {})
    const items = (meals[food.meal] ??= [])
    items.push(food)
  }
  return halls
}

function App() {
  const [menu, setMenu] = useState(null)
  const [error, setError] = useState(null)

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

  const halls = groupByHallAndMeal(menu.foods)
  const hallNames = Object.keys(halls).sort()

  return (
    <main className="app">
      <h1>Today&apos;s menu</h1>
      <p className="status">{menu.date}</p>

      {hallNames.length === 0 && (
        <p className="status">No menu items for today yet.</p>
      )}

      {hallNames.map((hall) => (
        <section key={hall} className="hall">
          <h2>{hall}</h2>
          {Object.entries(halls[hall]).map(([meal, foods]) => (
            <div key={meal} className="meal">
              <h3>{meal}</h3>
              <ul>
                {foods.map((food) => (
                  <li key={food.id}>
                    <span className="name">{food.name}</span>
                    <span className="details">
                      {food.serving_size && `${food.serving_size} · `}
                      {food.calories != null
                        ? `${food.calories} cal`
                        : 'no calorie data'}
                    </span>
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </section>
      ))}
    </main>
  )
}

export default App
