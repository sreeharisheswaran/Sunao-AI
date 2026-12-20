import { useEffect, useState } from 'react'
import { Link, NavLink, Outlet, useNavigate } from 'react-router-dom'
import {
  BarChart3,
  Bell,
  Bot,
  CalendarDays,
  CheckSquare,
  ClipboardList,
  History,
  Home,
  LogOut,
  Mic,
  RefreshCw,
  Settings,
  Store,
  TrendingUp,
} from 'lucide-react'
import { apiRequest } from '../lib/api'
import { useAuth } from '../lib/auth'
import { humanizeLabel } from '../lib/format'
import type { NotificationItem } from '../types'
import { SunaoMark } from './SunaoMark'

export function Layout() {
  const { user, organizationName, isDemo, enterDemo, resetDemo, logout } = useAuth()
  const navigate = useNavigate()
  const [unreadCount, setUnreadCount] = useState(0)
  const [demoBusy, setDemoBusy] = useState(false)

  const isManagerOrAdmin = user?.role === 'manager' || user?.role === 'admin'

  useEffect(() => {
    let active = true
    apiRequest<NotificationItem[]>('/notifications?unread_only=true')
      .then((list) => {
        if (active) setUnreadCount(list.length)
      })
      .catch(() => {})
    return () => {
      active = false
    }
  }, [])

  const navItems = [
    { to: '/', label: 'Dashboard', icon: Home, end: true },
    { to: '/record', label: 'Record Visit', icon: Mic, accent: true },
    { to: '/visits', label: 'Visits', icon: ClipboardList },
    { to: '/customers', label: 'Customers', icon: Store },
    { to: '/tasks', label: 'Follow-ups', icon: CheckSquare },
    ...(isManagerOrAdmin
      ? [
          { to: '/assistant', label: 'AI Assistant', icon: Bot },
          { to: '/summary', label: 'Daily Summary', icon: CalendarDays },
          { to: '/performance', label: 'Performance', icon: TrendingUp },
          { to: '/manager', label: 'Team Analytics', icon: BarChart3 },
          { to: '/audit', label: 'Audit Logs', icon: History },
        ]
      : []),
    { to: '/settings', label: 'Settings', icon: Settings },
  ]

  const mobileTabs = [
    { to: '/', label: 'Home', icon: Home, end: true },
    { to: '/visits', label: 'Visits', icon: ClipboardList },
    { to: '/record', label: 'Record', icon: Mic, center: true },
    { to: '/tasks', label: 'Tasks', icon: CheckSquare },
    {
      to: isManagerOrAdmin ? '/manager' : '/customers',
      label: isManagerOrAdmin ? 'Team' : 'Shops',
      icon: isManagerOrAdmin ? BarChart3 : Store,
    },
  ]

  const handleLogout = () => {
    logout()
    navigate('/welcome')
  }

  return (
    <div className="min-h-screen bg-[#f7f3ec] text-[#1a1714] flex flex-col lg:flex-row">
      {/* Desktop Night-Charcoal Sidebar (matching kaho.ai #library surface) */}
      <aside className="dark-surface hidden lg:flex lg:w-64 lg:flex-col lg:fixed lg:inset-y-0 bg-[#1b1916] text-[#ebdbb2] border-r border-[#ebdbb2]/10">
        <div className="flex items-center justify-between gap-2 px-5 py-5 border-b border-[#ebdbb2]/12">
          <Link to="/welcome" className="flex items-center gap-2.5 text-[#ebdbb2] min-w-0">
            <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-[10px] bg-[#ff7a3a] text-[#1a1714]">
              <SunaoMark className="h-5 w-5" color="#1a1714" />
            </span>
            <div className="min-w-0">
              <p className="font-display text-[22px] font-bold tracking-[-0.01em] leading-none">
                sunao
              </p>
              <p className="mt-1 truncate text-[11px] text-[#bdae93]">
                {organizationName || 'sunao.ai'}
              </p>
            </div>
          </Link>
        </div>

        <nav className="flex-1 space-y-1 px-3 py-4 overflow-y-auto">
          {navItems.map((item) => {
            const Icon = item.icon
            return (
              <NavLink
                key={item.to}
                to={item.to}
                end={item.end}
                className={({ isActive }) =>
                  `flex items-center gap-3 rounded-[12px] px-3.5 py-2.5 text-[14px] font-medium transition ${
                    item.accent
                      ? 'bg-[#ff7a3a] text-[#1a1714] font-semibold hover:bg-[#ff8e57] my-2.5 shadow-sm'
                      : isActive
                        ? 'bg-[#33302b] text-[#ebdbb2] shadow-[inset_0_0_0_1.5px_#ff7a3a]'
                        : 'text-[#bdae93] hover:bg-[#262320] hover:text-[#ebdbb2]'
                  }`
                }
              >
                <Icon className="h-4 w-4 shrink-0" />
                <span>{item.label}</span>
              </NavLink>
            )
          })}
        </nav>

        <div className="border-t border-[#ebdbb2]/12 p-4">
          <div className="flex items-center justify-between gap-2">
            <div className="min-w-0">
              <p className="truncate text-[14px] font-semibold text-[#ebdbb2]">{user?.full_name}</p>
              <p className="truncate text-[12px] text-[#bdae93]">{humanizeLabel(user?.role)}</p>
            </div>
            <button
              type="button"
              onClick={handleLogout}
              title="Sign out"
              className="rounded-[10px] p-2 text-[#bdae93] hover:bg-[#262320] hover:text-[#ff7a3a]"
            >
              <LogOut className="h-4 w-4" />
            </button>
          </div>
        </div>
      </aside>

      {/* Main Content Area */}
      <div className="flex-1 lg:pl-64 flex flex-col min-h-screen">
        {/* Frosted Cream Top Bar */}
        <header className="sunao-nav-glass sticky top-0 z-30 flex items-center justify-between gap-3 px-4 py-3 sm:px-6 h-[60px]">
          <Link to="/" className="flex items-center gap-2 lg:hidden text-[#1a1714]">
            <span className="flex h-8 w-8 items-center justify-center rounded-[9px] bg-[#ff7a3a] text-[#1a1714]">
              <SunaoMark className="h-5 w-5" color="#1a1714" />
            </span>
            <span className="font-display text-[21px] font-bold tracking-[-0.01em] leading-none">
              sunao
            </span>
          </Link>
          <div className="hidden lg:flex items-center gap-2.5 text-[13px] font-medium text-[#5a5148]">
            <span className="sunao-deva !text-[12px] !py-0.5 !px-2.5">सुनाओ</span>
            <span>{organizationName}</span>
            <span className="text-[#1a1714]/25">·</span>
            <span className="text-[#1a1714] font-semibold">{humanizeLabel(user?.role)}</span>
          </div>

          <div className="flex items-center gap-2">
            <Link
              to="/notifications"
              className="relative inline-flex h-9 w-9 items-center justify-center rounded-[10px] border border-[rgba(26,23,20,0.15)] bg-[#fffdf8] text-[#2e2a27] hover:border-[rgba(26,23,20,0.35)]"
              aria-label="Notifications"
            >
              <Bell className="h-4 w-4" />
              {unreadCount > 0 && (
                <span className="absolute -top-1 -right-1 flex h-4 min-w-4 items-center justify-center rounded-full bg-[#cc241d] px-1 text-[10px] font-bold text-[#fffdf8]">
                  {unreadCount > 9 ? '9+' : unreadCount}
                </span>
              )}
            </Link>
            <button
              type="button"
              onClick={handleLogout}
              className="lg:hidden inline-flex h-9 w-9 items-center justify-center rounded-[10px] border border-[rgba(26,23,20,0.15)] bg-[#fffdf8] text-[#2e2a27]"
              aria-label="Sign out"
            >
              <LogOut className="h-4 w-4" />
            </button>
          </div>
        </header>

        {isDemo && (
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#d95314]/30 bg-[#fff4e6] px-4 py-2 text-xs text-[#7a2c08] sm:px-6">
            <span className="font-semibold">
              Hackathon Demo Mode — isolated sandbox (5 employees, 22 customers). Real company data is untouched.
            </span>
            <div className="flex flex-wrap items-center gap-2">
              <button
                type="button"
                disabled={demoBusy}
                onClick={() => {
                  setDemoBusy(true)
                  const targetRole = user?.role === 'field_executive' ? 'manager' : 'field_executive'
                  void enterDemo(targetRole).finally(() => {
                    setDemoBusy(false)
                    navigate(targetRole === 'manager' ? '/summary' : '/')
                  })
                }}
                className="rounded-lg border border-[#d95314]/40 bg-[#fffdf8] px-2.5 py-1 font-semibold text-[#b5410e] hover:bg-[#ff7a3a]/15 disabled:opacity-50"
              >
                Switch to {user?.role === 'field_executive' ? 'Manager' : 'Field Exec'}
              </button>
              <button
                type="button"
                disabled={demoBusy}
                onClick={() => {
                  if (!window.confirm('Reset demo sandbox back to fresh sample data?')) return
                  setDemoBusy(true)
                  void resetDemo()
                    .then(() => window.location.reload())
                    .finally(() => setDemoBusy(false))
                }}
                className="inline-flex items-center gap-1 rounded-lg bg-[#1a1714] px-2.5 py-1 font-semibold text-[#ff7a3a] hover:bg-[#2b2621] disabled:opacity-50"
              >
                <RefreshCw className="h-3 w-3" /> Reset Demo Data
              </button>
            </div>
          </div>
        )}

        <main className="flex-1 px-4 py-6 pb-28 sm:px-6 lg:px-8 lg:pb-10 max-w-[1180px] w-full mx-auto">
          <Outlet />
        </main>
      </div>

      {/* Mobile Bottom Navigation */}
      <nav className="sunao-nav-glass lg:hidden fixed bottom-0 inset-x-0 z-40 border-t border-[rgba(26,23,20,0.15)]">
        <div className="grid grid-cols-5 items-center px-2 py-1.5">
          {mobileTabs.map((tab) => {
            const Icon = tab.icon
            if (tab.center) {
              return (
                <NavLink
                  key={tab.to}
                  to={tab.to}
                  className="flex flex-col items-center -mt-6"
                  aria-label="Record Visit"
                >
                  <span className="flex h-13 w-13 items-center justify-center rounded-full bg-[#1a1714] text-[#ff7a3a] shadow-[0_8px_20px_rgba(26,23,20,0.3)] ring-4 ring-[#f7f3ec]">
                    <Icon className="h-6 w-6" />
                  </span>
                  <span className="mt-0.5 text-[10px] font-semibold text-[#1a1714]">
                    {tab.label}
                  </span>
                </NavLink>
              )
            }
            return (
              <NavLink
                key={tab.to}
                to={tab.to}
                end={tab.end}
                className={({ isActive }) =>
                  `flex flex-col items-center gap-0.5 py-1 text-[10px] font-medium ${
                    isActive ? 'text-[#d95314]' : 'text-[#5a5148]'
                  }`
                }
              >
                <Icon className="h-5 w-5" />
                <span>{tab.label}</span>
              </NavLink>
            )
          })}
        </div>
      </nav>
    </div>
  )
}
