import React from 'react'
import { useNavigate, useLocation } from 'react-router-dom'
import { Shield, LogOut, LayoutDashboard, FileText, MapPin } from 'lucide-react'
import { signOutEverywhere } from '../lib/supabase'

const LINKS = [
  { to: '/dashboard', icon: LayoutDashboard, label: 'Dashboard' },
  { to: '/claims',    icon: FileText,        label: 'Claims'    },
  { to: '/policy',    icon: Shield,          label: 'Policy'    },
]

/** Top navigation shared by Dashboard and Claims (previously duplicated). */
export default function AppNav({ profile }) {
  const navigate = useNavigate()
  const path = useLocation().pathname

  return (
    <nav className="app-nav">
      <img src="/logo-dark.webp" alt="ARKA" className="app-nav-logo" />
      <div className="app-nav-links">
        {LINKS.map(({ to, icon: Icon, label }) => (
          <button
            key={to}
            className={`app-nav-link ${path === to ? 'app-nav-active' : ''}`}
            onClick={() => navigate(to)}
            aria-label={label}
            aria-current={path === to ? 'page' : undefined}
          >
            <Icon size={15} aria-hidden="true" /><span className="app-nav-label">{label}</span>
          </button>
        ))}
      </div>
      <div className="app-nav-right">
        {profile?.city && (
          <span className="app-nav-chip"><MapPin size={10} /> {profile.city}</span>
        )}
        {profile?.platform && (
          <span className="app-nav-chip" style={{ textTransform: 'capitalize' }}>{profile.platform}</span>
        )}
        <button className="app-nav-signout" onClick={signOutEverywhere} aria-label="Sign out">
          <LogOut size={14} aria-hidden="true" /> <span className="app-nav-label">Sign Out</span>
        </button>
      </div>
    </nav>
  )
}
