import { useState } from 'react'
import SearchPage from './features/search/SearchPage'
import ComparePage from './features/compare/ComparePage'
import AskPage from './features/ask/AskPage'
import { apiCompare } from './api'

function App() {
  // Açık sekmenin adı: 'search', 'compare' ya da 'ask'
  const [tab, setTab] = useState('search')

  return (
    <>
      <nav>
        <button type="button" onClick={() => setTab('search')}>
          Arama
        </button>
        <button type="button" onClick={() => setTab('compare')}>
          Karşılaştırma
        </button>
        <button type="button" onClick={() => setTab('ask')}>
          Soru-Cevap
        </button>
      </nav>

      {tab === 'search' && <SearchPage />}
      {tab === 'compare' && <ComparePage loadComparison={apiCompare} />}
      {tab === 'ask' && <AskPage />}
    </>
  )
}

export default App
