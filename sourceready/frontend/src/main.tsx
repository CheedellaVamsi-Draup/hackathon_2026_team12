import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter } from 'react-router-dom'
import App from './App.tsx'
import './index.css'
import { ApiError } from './lib/api'
import { JourneyProvider } from './lib/journey'

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      // Retry once on network or server errors; a 4xx won't change on retry.
      retry: (failureCount, error) =>
        failureCount < 1 && !(error instanceof ApiError && error.status < 500),
      refetchOnWindowFocus: false,
    },
  },
})

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <JourneyProvider>
          <App />
        </JourneyProvider>
      </BrowserRouter>
    </QueryClientProvider>
  </StrictMode>,
)
