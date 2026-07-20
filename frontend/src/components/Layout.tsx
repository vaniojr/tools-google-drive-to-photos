import { Link, Outlet } from 'react-router-dom'

import { UserMenu } from '../features/auth/UserMenu'
import { WorkerHealthBadge } from './WorkerHealthBadge'

/**
 * Application shell. Business logic must never live here (CLAUDE.md Frontend
 * Rules) — this only arranges the header and routed page content.
 */
export function Layout() {
  return (
    <div className="min-h-screen bg-white text-gray-900 dark:bg-gray-950 dark:text-gray-100">
      <header className="flex items-center justify-between border-b border-gray-200 px-6 py-4 dark:border-gray-800">
        <div className="flex items-center gap-6">
          <h1 className="text-lg font-semibold">Google Drive to Photos Migrator</h1>
          <nav className="flex items-center gap-4 text-sm text-gray-600 dark:text-gray-400">
            <Link to="/" className="hover:underline">
              Dashboard
            </Link>
            <Link to="/migrations" className="hover:underline">
              Migration history
            </Link>
          </nav>
        </div>
        <div className="flex items-center gap-3">
          <WorkerHealthBadge />
          <UserMenu />
        </div>
      </header>
      <main className="mx-auto max-w-4xl px-6 py-8">
        <Outlet />
      </main>
    </div>
  )
}
