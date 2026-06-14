import { Routes, Route } from 'react-router-dom'
import Dashboard from './pages/Dashboard'
import AppDetail from './pages/AppDetail'
import ErrorBoundary from './components/ErrorBoundary'

export default function App() {
  return (
    <ErrorBoundary>
      <Routes>
        <Route path="/" element={<Dashboard />} />
        <Route path="/apps/:id" element={<AppDetail />} />
      </Routes>
    </ErrorBoundary>
  )
}
