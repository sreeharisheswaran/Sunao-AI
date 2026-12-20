import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { AuthProvider, useAuth } from './lib/auth'
import { Layout } from './components/Layout'
import { LoadingState } from './components/LoadingState'
import { LandingPage } from './pages/LandingPage'
import { LoginPage } from './pages/LoginPage'
import { RegisterPage } from './pages/RegisterPage'
import { ExecutiveDashboardPage } from './pages/ExecutiveDashboardPage'
import { RecordVisitPage } from './pages/RecordVisitPage'
import { VisitDetailPage } from './pages/VisitDetailPage'
import { VisitsListPage } from './pages/VisitsListPage'
import { CustomersPage } from './pages/CustomersPage'
import { CustomerDetailPage } from './pages/CustomerDetailPage'
import { TasksPage } from './pages/TasksPage'
import { ManagerDashboardPage } from './pages/ManagerDashboardPage'
import { ManagerAssistantPage } from './pages/ManagerAssistantPage'
import { DailySummaryPage } from './pages/DailySummaryPage'
import { EmployeePerformancePage } from './pages/EmployeePerformancePage'
import { NotificationsPage } from './pages/NotificationsPage'
import { AuditLogsPage } from './pages/AuditLogsPage'
import { SettingsPage } from './pages/SettingsPage'

function ProtectedRoute({
  children,
  roles,
}: {
  children: React.ReactNode
  roles?: Array<'admin' | 'manager' | 'field_executive'>
}) {
  const { user, loading } = useAuth()
  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-[#f7f3ec]">
        <LoadingState label="Initializing Sunao..." />
      </div>
    )
  }
  if (!user) return <Navigate to="/login" replace />
  if (roles && !roles.includes(user.role)) return <Navigate to="/" replace />
  return <>{children}</>
}

function HomeRoute() {
  const { user, loading } = useAuth()
  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-[#f7f3ec]">
        <LoadingState label="Loading Sunao..." />
      </div>
    )
  }
  if (!user) return <LandingPage />
  return <Layout />
}

export default function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
        <Routes>
          <Route path="/welcome" element={<LandingPage />} />
          <Route path="/login" element={<LoginPage />} />
          <Route path="/register" element={<RegisterPage />} />

          {/* Root renders Kaho-style Sunao landing page when signed out, Executive Dashboard inside app shell when signed in */}
          <Route path="/" element={<HomeRoute />}>
            <Route index element={<ExecutiveDashboardPage />} />
          </Route>

          <Route
            element={
              <ProtectedRoute>
                <Layout />
              </ProtectedRoute>
            }
          >
            <Route path="/record" element={<RecordVisitPage />} />
            <Route path="/visits" element={<VisitsListPage />} />
            <Route path="/visits/:id" element={<VisitDetailPage />} />
            <Route path="/customers" element={<CustomersPage />} />
            <Route path="/customers/:id" element={<CustomerDetailPage />} />
            <Route path="/tasks" element={<TasksPage />} />
            <Route path="/notifications" element={<NotificationsPage />} />
            <Route path="/settings" element={<SettingsPage />} />
            <Route
              path="/manager"
              element={
                <ProtectedRoute roles={['admin', 'manager']}>
                  <ManagerDashboardPage />
                </ProtectedRoute>
              }
            />
            <Route
              path="/assistant"
              element={
                <ProtectedRoute roles={['admin', 'manager']}>
                  <ManagerAssistantPage />
                </ProtectedRoute>
              }
            />
            <Route
              path="/summary"
              element={
                <ProtectedRoute roles={['admin', 'manager']}>
                  <DailySummaryPage />
                </ProtectedRoute>
              }
            />
            <Route
              path="/performance"
              element={
                <ProtectedRoute roles={['admin', 'manager']}>
                  <EmployeePerformancePage />
                </ProtectedRoute>
              }
            />
            <Route
              path="/audit"
              element={
                <ProtectedRoute roles={['admin', 'manager']}>
                  <AuditLogsPage />
                </ProtectedRoute>
              }
            />
          </Route>

          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </BrowserRouter>
    </AuthProvider>
  )
}
