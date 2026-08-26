/**
 * Shell applicativa: tab bar in basso su mobile, sidebar su desktop.
 * Le etichette accompagnano sempre le icone, come richiesto dalle linee guida.
 */

import { clsx } from 'clsx'
import {
  Bell, Calendar, FileText, Home, Landmark, LogOut, type LucideIcon, Menu, PieChart,
  Search, Settings, Users, Wallet,
} from 'lucide-react'
import { useEffect, useState } from 'react'
import { NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'

import { api } from '@/lib/api'
import { useAuth } from '@/hooks/useAuth'
import { Avatar } from '@/components/ui'
import { colorFromName, userRoleLabels } from '@/lib/format'

interface NavItem {
  to: string
  label: string
  icon: LucideIcon
  /** Voci mostrate solo nella tab bar mobile (le prime cinque). */
  primary?: boolean
  adminOnly?: boolean
}

const NAV_ITEMS: NavItem[] = [
  { to: '/', label: 'Home', icon: Home, primary: true },
  { to: '/case', label: 'Case', icon: Landmark, primary: true },
  { to: '/documenti', label: 'Documenti', icon: FileText, primary: true },
  { to: '/scadenze', label: 'Scadenze', icon: Calendar, primary: true },
  { to: '/fiscale', label: 'Fiscale', icon: Wallet, primary: true },
  { to: '/famiglia', label: 'Famiglia', icon: Users },
  { to: '/dashboard', label: 'Dashboard', icon: PieChart },
  { to: '/impostazioni', label: 'Impostazioni', icon: Settings },
]

export function Layout() {
  const { session, logout } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  const [menuOpen, setMenuOpen] = useState(false)

  // Il menu "Altro" si chiude a ogni cambio di pagina.
  useEffect(() => setMenuOpen(false), [location.pathname])

  const { data: unread } = useQuery({
    queryKey: ['notifications', 'unread'],
    queryFn: () => api.notifications.unreadCount(),
    refetchInterval: 120_000,
    initialData: { unread: session?.unread_notifications ?? 0 },
  })

  const primaryItems = NAV_ITEMS.filter((item) => item.primary)
  const secondaryItems = NAV_ITEMS.filter((item) => !item.primary)

  const handleLogout = async () => {
    await logout()
    navigate('/accedi', { replace: true })
  }

  return (
    <div className="flex min-h-dvh bg-ink-50 dark:bg-ink-950">
      {/* ----------------------------------------------------- sidebar desktop */}
      <aside className="sticky top-0 hidden h-dvh w-64 shrink-0 flex-col border-r border-ink-200 bg-white lg:flex dark:border-ink-800 dark:bg-ink-900">
        <div className="flex items-center gap-2.5 px-5 py-5">
          <img src="/icons/icon.svg" alt="" className="h-9 w-9 rounded-lg" />
          <div className="min-w-0">
            <p className="truncate font-semibold text-ink-900 dark:text-ink-50">CiCasa</p>
            <p className="truncate text-xs text-ink-500 dark:text-ink-400">Casa e famiglia</p>
          </div>
        </div>

        <nav className="flex-1 space-y-1 overflow-y-auto px-3" aria-label="Navigazione principale">
          {NAV_ITEMS.map((item) => (
            <SidebarLink key={item.to} item={item} />
          ))}
        </nav>

        <div className="border-t border-ink-200 p-3 dark:border-ink-800">
          <div className="flex items-center gap-2.5 px-2 py-2">
            <Avatar
              name={session?.user.full_name ?? '?'}
              color={colorFromName(session?.user.full_name ?? '')}
              size="sm"
            />
            <div className="min-w-0 flex-1">
              <p className="truncate text-sm font-medium text-ink-900 dark:text-ink-100">
                {session?.user.full_name}
              </p>
              <p className="truncate text-xs text-ink-500 dark:text-ink-400">
                {session ? userRoleLabels[session.user.role] : ''}
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={handleLogout}
            className="mt-1 flex min-h-touch w-full items-center gap-2 rounded-xl px-3 py-2 text-sm font-medium text-ink-700 hover:bg-ink-100 dark:text-ink-300 dark:hover:bg-ink-800"
          >
            <LogOut className="h-4 w-4" aria-hidden />
            Esci
          </button>
        </div>
      </aside>

      {/* --------------------------------------------------------- contenuto */}
      <div className="flex min-w-0 flex-1 flex-col">
        <header
          className="sticky top-0 z-30 border-b border-ink-200 bg-white/95 backdrop-blur lg:hidden dark:border-ink-800 dark:bg-ink-900/95"
          style={{ paddingTop: 'env(safe-area-inset-top)' }}
        >
          <div className="flex items-center gap-2 px-4 py-2.5">
            <img src="/icons/icon.svg" alt="" className="h-8 w-8 rounded-lg" />
            <span className="flex-1 font-semibold text-ink-900 dark:text-ink-50">CiCasa</span>

            <NavLink
              to="/documenti"
              className="min-h-touch min-w-touch inline-flex items-center justify-center rounded-xl text-ink-600 hover:bg-ink-100 dark:text-ink-300 dark:hover:bg-ink-800"
              aria-label="Cerca"
            >
              <Search className="h-5 w-5" aria-hidden />
            </NavLink>

            <NavLink
              to="/notifiche"
              className="relative min-h-touch min-w-touch inline-flex items-center justify-center rounded-xl text-ink-600 hover:bg-ink-100 dark:text-ink-300 dark:hover:bg-ink-800"
              aria-label={`Notifiche${unread?.unread ? `, ${unread.unread} non lette` : ''}`}
            >
              <Bell className="h-5 w-5" aria-hidden />
              {unread && unread.unread > 0 ? (
                <span className="absolute right-1.5 top-1.5 flex h-4 min-w-4 items-center justify-center rounded-full bg-danger-600 px-1 text-[10px] font-bold text-white">
                  {unread.unread > 9 ? '9+' : unread.unread}
                </span>
              ) : null}
            </NavLink>

            <button
              type="button"
              onClick={() => setMenuOpen((open) => !open)}
              className="min-h-touch min-w-touch inline-flex items-center justify-center rounded-xl text-ink-600 hover:bg-ink-100 dark:text-ink-300 dark:hover:bg-ink-800"
              aria-label="Altre sezioni"
              aria-expanded={menuOpen}
            >
              <Menu className="h-5 w-5" aria-hidden />
            </button>
          </div>

          {menuOpen ? (
            <nav
              className="border-t border-ink-200 px-3 py-2 dark:border-ink-800"
              aria-label="Sezioni aggiuntive"
            >
              {secondaryItems.map((item) => (
                <SidebarLink key={item.to} item={item} />
              ))}
              <button
                type="button"
                onClick={handleLogout}
                className="flex min-h-touch w-full items-center gap-2.5 rounded-xl px-3 py-2.5 text-sm font-medium text-ink-700 hover:bg-ink-100 dark:text-ink-300 dark:hover:bg-ink-800"
              >
                <LogOut className="h-5 w-5" aria-hidden />
                Esci
              </button>
            </nav>
          ) : null}
        </header>

        {/* La barra desktop mostra ricerca e notifiche in alto a destra. */}
        <header className="sticky top-0 z-30 hidden border-b border-ink-200 bg-white/95 backdrop-blur lg:block dark:border-ink-800 dark:bg-ink-900/95">
          <div className="flex items-center justify-end gap-2 px-6 py-2.5">
            <NavLink
              to="/notifiche"
              className="relative inline-flex min-h-touch min-w-touch items-center justify-center rounded-xl text-ink-600 hover:bg-ink-100 dark:text-ink-300 dark:hover:bg-ink-800"
              aria-label={`Notifiche${unread?.unread ? `, ${unread.unread} non lette` : ''}`}
            >
              <Bell className="h-5 w-5" aria-hidden />
              {unread && unread.unread > 0 ? (
                <span className="absolute right-2 top-2 flex h-4 min-w-4 items-center justify-center rounded-full bg-danger-600 px-1 text-[10px] font-bold text-white">
                  {unread.unread > 9 ? '9+' : unread.unread}
                </span>
              ) : null}
            </NavLink>
          </div>
        </header>

        <main
          className="mx-auto w-full max-w-6xl flex-1 px-4 py-4 pb-28 sm:px-6 lg:pb-8"
          style={{
            paddingLeft: 'max(1rem, env(safe-area-inset-left))',
            paddingRight: 'max(1rem, env(safe-area-inset-right))',
          }}
        >
          <Outlet />
        </main>
      </div>

      {/* -------------------------------------------------------- tab bar mobile */}
      <nav className="tabbar lg:hidden" aria-label="Navigazione principale">
        <ul className="flex items-stretch justify-around">
          {primaryItems.map((item) => (
            <li key={item.to} className="flex-1">
              <NavLink
                to={item.to}
                end={item.to === '/'}
                className={({ isActive }) =>
                  clsx(
                    'flex min-h-touch flex-col items-center justify-center gap-0.5 px-1 py-2',
                    'text-[11px] font-medium transition-colors',
                    isActive
                      ? 'text-brand-600 dark:text-brand-400'
                      : 'text-ink-500 dark:text-ink-400',
                  )
                }
              >
                {({ isActive }) => (
                  <>
                    <item.icon
                      className="h-5 w-5"
                      strokeWidth={isActive ? 2.4 : 1.8}
                      aria-hidden
                    />
                    <span>{item.label}</span>
                  </>
                )}
              </NavLink>
            </li>
          ))}
        </ul>
      </nav>
    </div>
  )
}

function SidebarLink({ item }: { item: NavItem }) {
  return (
    <NavLink
      to={item.to}
      end={item.to === '/'}
      className={({ isActive }) =>
        clsx(
          'flex min-h-touch items-center gap-2.5 rounded-xl px-3 py-2.5 text-sm font-medium transition-colors',
          isActive
            ? 'bg-brand-50 text-brand-700 dark:bg-brand-900/40 dark:text-brand-200'
            : 'text-ink-700 hover:bg-ink-100 dark:text-ink-300 dark:hover:bg-ink-800',
        )
      }
    >
      <item.icon className="h-5 w-5 shrink-0" aria-hidden />
      <span className="truncate">{item.label}</span>
    </NavLink>
  )
}
