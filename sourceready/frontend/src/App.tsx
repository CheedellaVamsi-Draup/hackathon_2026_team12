import { useEffect } from 'react'
import { Route, Routes, useLocation } from 'react-router-dom'
import Navbar from './components/Navbar'
import { StateMessage } from './components/ui'
import AgentPage from './pages/AgentPage'
import CompaniesPage from './pages/CompaniesPage'
import CompanyDetailPage from './pages/CompanyDetailPage'
import DecisionPage from './pages/DecisionPage'
import HarvestPage from './pages/HarvestPage'
import MappingPage from './pages/MappingPage'
import RecommendPage from './pages/RecommendPage'
import ValuePage from './pages/ValuePage'

export default function App() {
  const { pathname } = useLocation()
  useEffect(() => {
    window.scrollTo(0, 0)
  }, [pathname])
  return (
    <div className="min-h-screen bg-page">
      <Navbar />
      <main className="mx-auto max-w-[1440px] px-4 py-6 md:px-6">
        <Routes>
          <Route path="/" element={<RecommendPage />} />
          <Route path="/harvest" element={<HarvestPage />} />
          <Route path="/mapping" element={<MappingPage />} />
          <Route path="/value" element={<ValuePage />} />
          <Route path="/decision" element={<DecisionPage />} />
          <Route path="/companies" element={<CompaniesPage />} />
          <Route path="/companies/:id" element={<CompanyDetailPage />} />
          <Route path="/agent" element={<AgentPage />} />
          <Route path="*" element={<StateMessage>Page not found.</StateMessage>} />
        </Routes>
      </main>
    </div>
  )
}
