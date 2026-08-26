/** Contesto di autenticazione condiviso da tutta l'applicazione. */

import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react'
import type { ReactNode } from 'react'

import { ApiError, api } from '@/lib/api'
import type { DataClass, Permission, SessionInfo } from '@/types'

interface AuthContextValue {
  session: SessionInfo | null
  loading: boolean
  login: (email: string, password: string, totpCode?: string) => Promise<void>
  loginWithPin: (pin: string) => Promise<void>
  logout: () => Promise<void>
  refresh: () => Promise<void>
  can: (permission: Permission) => boolean
  canSee: (dataClass: DataClass) => boolean
  isAdmin: boolean
}

const AuthContext = createContext<AuthContextValue | null>(null)

export function AuthProvider({ children }: { children: ReactNode }) {
  const [session, setSession] = useState<SessionInfo | null>(null)
  const [loading, setLoading] = useState(true)

  const refresh = useCallback(async () => {
    try {
      setSession(await api.auth.me())
    } catch (error) {
      // Un 401 all'avvio e' normale: significa semplicemente "non collegato".
      if (!(error instanceof ApiError && error.isUnauthorized)) {
        console.error('Verifica della sessione non riuscita', error)
      }
      setSession(null)
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    void refresh()
  }, [refresh])

  const login = useCallback(async (email: string, password: string, totpCode?: string) => {
    setSession(await api.auth.login(email, password, totpCode))
  }, [])

  const loginWithPin = useCallback(async (pin: string) => {
    setSession(await api.auth.pinLogin(pin))
  }, [])

  const logout = useCallback(async () => {
    try {
      await api.auth.logout()
    } finally {
      setSession(null)
    }
  }, [])

  const value = useMemo<AuthContextValue>(
    () => ({
      session,
      loading,
      login,
      loginWithPin,
      logout,
      refresh,
      can: (permission) => session?.permissions.includes(permission) ?? false,
      canSee: (dataClass) => session?.data_classes.includes(dataClass) ?? false,
      isAdmin: session?.user.role === 'admin',
    }),
    [session, loading, login, loginWithPin, logout, refresh],
  )

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

// eslint-disable-next-line react-refresh/only-export-components
export function useAuth(): AuthContextValue {
  const context = useContext(AuthContext)
  if (!context) throw new Error('useAuth deve essere usato dentro AuthProvider')
  return context
}
