import { Route, Routes } from 'react-router-dom'

import { Layout } from './components/Layout'
import { ProtectedRoute } from './components/ProtectedRoute'
import { DashboardPage } from './pages/DashboardPage'
import { LoginPage } from './pages/LoginPage'
import { MigrationDetailPage } from './pages/MigrationDetailPage'
import { MigrationHistoryPage } from './pages/MigrationHistoryPage'

export function App() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route element={<ProtectedRoute />}>
        <Route element={<Layout />}>
          <Route index element={<DashboardPage />} />
          <Route path="/migrations" element={<MigrationHistoryPage />} />
          <Route path="/migrations/:id" element={<MigrationDetailPage />} />
        </Route>
      </Route>
    </Routes>
  )
}
