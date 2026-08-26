import { Suspense, lazy } from 'react'
import { Navigate, Route, Routes, useLocation } from 'react-router-dom'

import { Layout } from '@/components/Layout'
import { Spinner } from '@/components/ui'
import { useAuth } from '@/hooks/useAuth'
import { LoginPage } from '@/pages/LoginPage'

// Le pagine secondarie sono caricate su richiesta: la Home deve aprirsi
// entro due secondi anche su rete domestica lenta.
const HomePage = lazy(() => import('@/pages/HomePage'))
const PropertiesPage = lazy(() => import('@/pages/PropertiesPage'))
const PropertyDetailPage = lazy(() => import('@/pages/PropertyDetailPage'))
const FamilyPage = lazy(() => import('@/pages/FamilyPage'))
const DocumentsPage = lazy(() => import('@/pages/DocumentsPage'))
const DeadlinesPage = lazy(() => import('@/pages/DeadlinesPage'))
const TaxPage = lazy(() => import('@/pages/TaxPage'))
const TaxCollectionPage = lazy(() => import('@/pages/TaxCollectionPage'))
const DashboardPage = lazy(() => import('@/pages/DashboardPage'))
const SettingsPage = lazy(() => import('@/pages/SettingsPage'))
const NotificationsPage = lazy(() => import('@/pages/NotificationsPage'))

export function App() {
  const { session, loading } = useAuth()
  const location = useLocation()

  if (loading) {
    return (
      <div className="flex min-h-dvh items-center justify-center">
        <Spinner label="Apertura di CiCasa…" />
      </div>
    )
  }

  if (!session) {
    return (
      <Routes>
        <Route path="/accedi" element={<LoginPage />} />
        <Route
          path="*"
          element={<Navigate to="/accedi" replace state={{ from: location.pathname }} />}
        />
      </Routes>
    )
  }

  return (
    <Routes>
      <Route path="/accedi" element={<Navigate to="/" replace />} />
      <Route element={<Layout />}>
        <Route
          path="/"
          element={
            <Suspense fallback={<Spinner />}>
              <HomePage />
            </Suspense>
          }
        />
        <Route
          path="/case"
          element={
            <Suspense fallback={<Spinner />}>
              <PropertiesPage />
            </Suspense>
          }
        />
        <Route
          path="/case/:propertyId"
          element={
            <Suspense fallback={<Spinner />}>
              <PropertyDetailPage />
            </Suspense>
          }
        />
        <Route
          path="/famiglia"
          element={
            <Suspense fallback={<Spinner />}>
              <FamilyPage />
            </Suspense>
          }
        />
        <Route
          path="/documenti"
          element={
            <Suspense fallback={<Spinner />}>
              <DocumentsPage />
            </Suspense>
          }
        />
        <Route
          path="/scadenze"
          element={
            <Suspense fallback={<Spinner />}>
              <DeadlinesPage />
            </Suspense>
          }
        />
        <Route
          path="/scadenze/:deadlineId"
          element={
            <Suspense fallback={<Spinner />}>
              <DeadlinesPage />
            </Suspense>
          }
        />
        <Route
          path="/fiscale"
          element={
            <Suspense fallback={<Spinner />}>
              <TaxPage />
            </Suspense>
          }
        />
        <Route
          path="/fiscale/:memberId/:year"
          element={
            <Suspense fallback={<Spinner />}>
              <TaxCollectionPage />
            </Suspense>
          }
        />
        <Route
          path="/dashboard"
          element={
            <Suspense fallback={<Spinner />}>
              <DashboardPage />
            </Suspense>
          }
        />
        <Route
          path="/notifiche"
          element={
            <Suspense fallback={<Spinner />}>
              <NotificationsPage />
            </Suspense>
          }
        />
        <Route
          path="/impostazioni"
          element={
            <Suspense fallback={<Spinner />}>
              <SettingsPage />
            </Suspense>
          }
        />
        <Route
          path="/impostazioni/:section"
          element={
            <Suspense fallback={<Spinner />}>
              <SettingsPage />
            </Suspense>
          }
        />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  )
}
