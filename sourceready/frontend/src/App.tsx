import { useEffect } from 'react'
import { Route, Routes, useLocation } from 'react-router-dom'
import { FlowBar, FlowRail } from './components/Flow'
import { StateMessage } from './components/ui'
import AgentPage from './pages/AgentPage'
import CompaniesPage from './pages/CompaniesPage'
import CompanyDetailPage from './pages/CompanyDetailPage'
import DecisionPage from './pages/DecisionPage'
import HarvestPage from './pages/HarvestPage'
import MappingPage from './pages/MappingPage'
import RecommendPage from './pages/RecommendPage'
import ValuePage from './pages/ValuePage'

/** No top bar: the steps run down the left (or across the top on phones), and the page sits beside them. */
export default function App() {
  const { pathname } = useLocation()
  useEffect(() => {
    window.scrollTo(0, 0)
  }, [pathname])
  return (
    <div className="min-h-screen">
      <div className="mx-auto flex max-w-[1440px] gap-8 px-4 py-6 sm:px-6 lg:px-10 lg:py-8">
        <FlowRail />
        <main className="min-w-0 flex-1">
          <FlowBar />
          <div key={pathname} className="animate-rise">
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
          </div>
        </main>
      </div>
    </div>
  )
}
