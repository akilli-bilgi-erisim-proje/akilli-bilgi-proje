import { useState } from 'react'
import SearchPage from './features/search/SearchPage'
import ComparePage from './features/compare/ComparePage'
import AskPage from './features/ask/AskPage'
import { apiCompare } from './api'

const TABS = [
  { id: 'search', label: 'Arama', page: <SearchPage /> },
  { id: 'compare', label: 'Karşılaştırma', page: <ComparePage loadComparison={apiCompare} /> },
  { id: 'ask', label: 'Soru-Cevap', page: <AskPage /> },
]

function App() {
  const [active, setActive] = useState('search')

  return (
    <>
      <header className="brand">
        <strong>TenderAI</strong>
        <span>İzmir Büyükşehir Belediyesi ihalelerinde arama ve soru-cevap</span>
      </header>

      <nav className="tabs" aria-label="Sayfalar">
        {TABS.map((tab) => (
          <button
            key={tab.id}
            type="button"
            aria-current={tab.id === active ? 'page' : undefined}
            onClick={() => setActive(tab.id)}
          >
            {tab.label}
          </button>
        ))}
      </nav>

      {/* Sayfalar kapatılmaz, yalnızca gizlenir. Böylece sekme değişince sonuçlar korunur. */}
      {TABS.map((tab) => (
        <div key={tab.id} hidden={tab.id !== active}>
          {tab.page}
        </div>
      ))}
    </>
  )
}

export default App
