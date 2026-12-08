import React, { useState, useEffect, useRef } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import {
  Layers,
  Database,
  Activity,
  CheckCircle,
  FileText,
  Search,
  Bell,
  User,
  Shield,
  LogOut,
  ChevronDown,
  Users,
  FolderKanban,
  Building2,
  Sun,
  Moon,
  Sliders,
} from 'lucide-react';
import { useTheme } from '../context/ThemeContext';
import { useAuth } from '../context/AuthContext';

const formatRole = (role?: string) => {
  if (!role) return 'ML Engineer';
  return role
    .split('_')
    .map((w) => w.charAt(0).toUpperCase() + w.slice(1).toLowerCase())
    .join(' ');
};

interface NavbarProps {
  searchTerm?: string;
  onSearchChange?: (val: string) => void;
}

export const Navbar: React.FC<NavbarProps> = ({ searchTerm, onSearchChange }) => {
  const location = useLocation();
  const navigate = useNavigate();
  const { theme, toggleTheme } = useTheme();
  const { user: userProfile, logout } = useAuth();
  const [showDropdown, setShowDropdown] = useState(false);
  const dropdownRef = useRef<HTMLDivElement>(null);

  // Close dropdown when clicking outside
  useEffect(() => {
    const handleClickOutside = (event: MouseEvent) => {
      if (dropdownRef.current && !dropdownRef.current.contains(event.target as Node)) {
        setShowDropdown(false);
      }
    };
    if (showDropdown) {
      document.addEventListener('mousedown', handleClickOutside);
    }
    return () => {
      document.removeEventListener('mousedown', handleClickOutside);
    };
  }, [showDropdown]);

  // Close dropdown on route change
  useEffect(() => {
    setShowDropdown(false);
  }, [location.pathname]);

  const handleSignOut = async () => {
    try {
      await logout();
    } catch (err) {
      console.error('Sign out error', err);
    } finally {
      setShowDropdown(false);
      navigate('/login');
    }
  };

  const pathname = location.pathname;
  const isModels = pathname.startsWith('/models') || pathname === '/';
  const isDatasets = pathname.startsWith('/datasets');
  const isProjects = pathname.startsWith('/projects');
  const isRuns = pathname.startsWith('/runs');
  const isApprovals = pathname.startsWith('/approvals');
  const isAudit = pathname.startsWith('/audit');
  const isProfile = pathname.startsWith('/profile');
  const isIdentity = pathname.startsWith('/admin/users') || pathname.startsWith('/users');

  const navItems = [
    { label: 'Projects', path: '/projects', icon: FolderKanban, active: isProjects },
    { label: 'Models', path: '/models', icon: Layers, active: isModels },
    { label: 'Datasets', path: '/datasets', icon: Database, active: isDatasets },
    { label: 'Training', path: '/runs', icon: Activity, active: isRuns },
    { label: 'Gate', path: '/approvals', icon: CheckCircle, active: isApprovals },
    { label: 'Audit', path: '/audit', icon: FileText, active: isAudit },
    {
      label: 'Access',
      title: 'Identity & Privilege Management',
      path: '/admin/users',
      icon: Shield,
      active: isIdentity,
    },
  ];

  return (
    <>
      <header className="navbar-header">
      <div className="navbar-left">
        <div
          className="navbar-brand"
          onClick={() => navigate('/models')}
          style={{ cursor: 'pointer' }}
          title="ProvenanceHub Enterprise Platform"
        >
          <div className="brand-icon-wrapper">
            <img src="/logo.png" alt="ProvenanceHub" className="brand-logo-img" />
          </div>
          <div className="brand-text">
            <span className="brand-title">SOVEREIGN AI</span>
            <span className="brand-subtitle">ENTERPRISE PLATFORM</span>
          </div>
        </div>

        <div className="nav-divider" />

        <nav className="navbar-nav-menu">
          {navItems.map((item) => {
            const Icon = item.icon;
            return (
              <button
                key={item.label}
                className={`nav-top-item ${item.active ? 'active' : ''}`}
                onClick={() => navigate(item.path)}
                type="button"
                id={`nav-top-${item.label.toLowerCase().replace(/[^a-z0-9]+/g, '-')}`}
                title={item.title || item.label}
              >
                <Icon size={16} className="nav-top-icon" />
                <span className="nav-top-label">{item.label}</span>
              </button>
            );
          })}
        </nav>
      </div>

      <div className="navbar-right">
        <div className="global-search-container">
          <Search size={15} className="search-icon" />
          <input
            type="text"
            placeholder="Search models, architectures, tags... (Press / to focus)"
            className="global-search-input"
            value={searchTerm || ''}
            onChange={(e) => onSearchChange && onSearchChange(e.target.value)}
          />
          <span className="search-shortcut">⌘K</span>
        </div>


        {/* Right utility buttons: Theme toggle & Notifications */}
        <div className="nav-controls-group">
          <button
            className="nav-action-btn theme-toggle-btn"
            title={theme === 'dark' ? 'Switch to Light Theme' : 'Switch to Dark Theme'}
            aria-label="Toggle Light/Dark Theme"
            type="button"
            onClick={toggleTheme}
            id="btn-toggle-theme"
          >
            {theme === 'dark' ? (
              <Sun size={17} className="nav-theme-sun" />
            ) : (
              <Moon size={17} className="nav-theme-moon" />
            )}
          </button>

          <button
            className="nav-action-btn nav-notification-btn"
            title="Notification Preferences"
            aria-label="Notification Preferences"
            type="button"
            onClick={() => navigate('/profile?tab=notifications')}
            id="btn-nav-notifications"
          >
            <Bell size={17} />
            <span className="nav-notification-badge" />
          </button>
        </div>

        <div className="nav-actions-divider" />

        {/* User Profile Chip & Dropdown Container */}
        <div className="user-profile-menu-container" ref={dropdownRef}>
          <div
            id="nav-user-profile"
            className={`user-profile-chip ${isProfile || showDropdown ? 'active' : ''}`}
            onClick={() => setShowDropdown(!showDropdown)}
            title="User Profile & Account Menu"
            style={{ cursor: 'pointer' }}
            role="button"
            tabIndex={0}
            onKeyDown={(e) => {
              if (e.key === 'Enter' || e.key === ' ') {
                e.preventDefault();
                setShowDropdown(!showDropdown);
              }
            }}
          >
            <div className="user-avatar-wrapper">
              <div className="user-avatar">
                {userProfile?.avatar_url ? (
                  <img
                    src={userProfile.avatar_url}
                    alt={userProfile.full_name}
                    style={{ width: '100%', height: '100%', borderRadius: '8px', objectFit: 'cover' }}
                  />
                ) : userProfile?.full_name ? (
                  userProfile.full_name
                    .split(' ')
                    .map((n) => n[0])
                    .join('')
                    .slice(0, 2)
                    .toUpperCase()
                ) : (
                  'MA'
                )}
              </div>
              <span className="user-status-dot" />
            </div>
            <div className="user-details">
              <span className="user-name">{userProfile?.full_name || 'Mostafa Amiri'}</span>
              <span className="user-role">{formatRole(userProfile?.role)}</span>
            </div>
            <ChevronDown
              size={14}
              className={`dropdown-chevron ${showDropdown ? 'chevron-open' : ''}`}
            />
          </div>

          {showDropdown && (
            <div className="user-dropdown-card" id="nav-user-dropdown">
              <div className="user-dropdown-header">
                <div className="dropdown-user-avatar">
                  {userProfile?.avatar_url ? (
                    <img
                      src={userProfile.avatar_url}
                      alt={userProfile.full_name}
                      style={{ width: '100%', height: '100%', borderRadius: '8px', objectFit: 'cover' }}
                    />
                  ) : (
                    userProfile?.full_name
                      ?.split(' ')
                      .map((n) => n[0])
                      .join('')
                      .slice(0, 2)
                      .toUpperCase() || 'MA'
                  )}
                </div>
                <div className="dropdown-user-info">
                  <div className="dropdown-user-name-row">
                    <span className="dropdown-name">{userProfile?.full_name || 'Mostafa Amiri'}</span>
                    <span className="dropdown-role-badge">{userProfile?.role || 'ML_ENGINEER'}</span>
                  </div>
                  <span className="dropdown-email">{userProfile?.email || 'mostafa@sovereign.ai'}</span>
                  <span className="dropdown-team">Team: {userProfile?.team || 'LLM Platform Core'}</span>
                </div>
              </div>

              <div className="user-dropdown-menu-list">
                <button
                  type="button"
                  id="nav-dropdown-profile"
                  className="user-dropdown-item"
                  onClick={() => {
                    setShowDropdown(false);
                    navigate('/profile?tab=overview');
                  }}
                >
                  <User size={16} className="dropdown-item-icon" />
                  <span>Profile Overview</span>
                </button>

                <button
                  type="button"
                  id="nav-dropdown-preferences"
                  className="user-dropdown-item"
                  onClick={() => {
                    setShowDropdown(false);
                    navigate('/profile?tab=preferences');
                  }}
                >
                  <Sliders size={16} className="dropdown-item-icon" />
                  <span>Calendar Preferences</span>
                </button>

                <button
                  type="button"
                  id="nav-dropdown-security"
                  className="user-dropdown-item"
                  onClick={() => {
                    setShowDropdown(false);
                    navigate('/profile?tab=security');
                  }}
                >
                  <Shield size={16} className="dropdown-item-icon" />
                  <span>Security &amp; API Tokens</span>
                </button>

                <button
                  type="button"
                  id="nav-dropdown-notifications"
                  className="user-dropdown-item"
                  onClick={() => {
                    setShowDropdown(false);
                    navigate('/profile?tab=notifications');
                  }}
                >
                  <Bell size={16} className="dropdown-item-icon" />
                  <span>Notification Settings</span>
                </button>

                <button
                  type="button"
                  id="nav-dropdown-activity"
                  className="user-dropdown-item"
                  onClick={() => {
                    setShowDropdown(false);
                    navigate('/profile?tab=activity');
                  }}
                >
                  <Activity size={16} className="dropdown-item-icon" />
                  <span>Audit &amp; Activity Log</span>
                </button>

                <button
                  type="button"
                  id="nav-dropdown-projects-list"
                  className="user-dropdown-item"
                  onClick={() => {
                    setShowDropdown(false);
                    navigate('/projects');
                  }}
                >
                  <FolderKanban size={16} className="dropdown-item-icon" />
                  <span>Projects &amp; Boundaries</span>
                </button>

                <div className="dropdown-divider" />

                <div className="dropdown-section-label">Organization &amp; Access</div>

                <button
                  type="button"
                  id="nav-dropdown-manage-teams"
                  className="user-dropdown-item"
                  onClick={() => {
                    setShowDropdown(false);
                    navigate('/admin/users?tab=teams');
                  }}
                >
                  <Building2 size={16} className="dropdown-item-icon" />
                  <span>Teams &amp; Workspaces</span>
                </button>

                <button
                  type="button"
                  id="nav-dropdown-users-admin"
                  className="user-dropdown-item"
                  onClick={() => {
                    setShowDropdown(false);
                    navigate('/admin/users');
                  }}
                >
                  <Users size={16} className="dropdown-item-icon" />
                  <span>User Management (Admin)</span>
                </button>

                <button
                  type="button"
                  id="nav-dropdown-taxonomies-admin"
                  className="user-dropdown-item"
                  onClick={() => {
                    setShowDropdown(false);
                    navigate('/admin/users?tab=taxonomies');
                  }}
                >
                  <Layers size={16} className="dropdown-item-icon" />
                  <span>Task Taxonomies (Admin)</span>
                </button>

                <button
                  type="button"
                  id="nav-dropdown-roles-admin"
                  className="user-dropdown-item"
                  onClick={() => {
                    setShowDropdown(false);
                    navigate('/admin/users?tab=roles');
                  }}
                >
                  <Shield size={16} className="dropdown-item-icon" />
                  <span>Roles &amp; Permissions</span>
                </button>

                <div className="dropdown-divider" />

                <button
                  type="button"
                  id="nav-dropdown-theme-toggle"
                  className="user-dropdown-item"
                  onClick={() => {
                    toggleTheme();
                  }}
                >
                  {theme === 'dark' ? (
                    <Moon size={16} className="dropdown-item-icon" />
                  ) : (
                    <Sun size={16} className="dropdown-item-icon" />
                  )}
                  <span>Theme: {theme === 'dark' ? 'Dark Mode (Active)' : 'Light Mode (Active)'}</span>
                </button>

                <div className="dropdown-divider" />

                <button
                  type="button"
                  id="nav-dropdown-signout"
                  className="user-dropdown-item signout-item"
                  onClick={handleSignOut}
                >
                  <LogOut size={16} className="dropdown-item-icon text-danger" />
                  <span>Sign Out</span>
                </button>
              </div>
            </div>
          )}
        </div>
      </div>

      <style>{`
        .navbar-header {
          display: flex;
          align-items: center;
          justify-content: space-between;
          padding: 0.75rem 2rem;
          background: rgba(10, 14, 24, 0.88);
          backdrop-filter: blur(20px);
          -webkit-backdrop-filter: blur(20px);
          border-bottom: 1px solid var(--border-subtle);
          position: sticky;
          top: 0;
          z-index: 50;
          gap: 1.5rem;
        }

        .navbar-left {
          display: flex;
          align-items: center;
          gap: 1.25rem;
          flex-shrink: 0;
        }

        .navbar-brand {
          display: flex;
          align-items: center;
          gap: 0.85rem;
          text-decoration: none;
          flex-shrink: 0;
        }

        .brand-icon-wrapper {
          position: relative;
          width: 38px;
          height: 38px;
          display: flex;
          align-items: center;
          justify-content: center;
          flex-shrink: 0;
          background: transparent;
          border: none;
        }

        .brand-logo-img {
          width: 100%;
          height: 100%;
          object-fit: contain;
          filter: drop-shadow(0 2px 5px rgba(0, 0, 0, 0.22));
          transition: transform 0.25s cubic-bezier(0.34, 1.56, 0.64, 1);
        }

        .navbar-brand:hover .brand-logo-img {
          transform: scale(1.1);
        }

        .brand-text {
          display: flex;
          flex-direction: column;
        }

        .brand-title {
          font-family: var(--font-display);
          font-size: 1.05rem;
          font-weight: 700;
          letter-spacing: 0.08em;
          background: linear-gradient(90deg, #ffffff, #94a3b8);
          -webkit-background-clip: text;
          -webkit-text-fill-color: transparent;
        }

        .brand-subtitle {
          font-size: 0.65rem;
          font-weight: 600;
          letter-spacing: 0.12em;
          color: var(--accent-cyan);
        }

        .nav-divider {
          width: 1px;
          height: 28px;
          background: var(--border-subtle);
          margin: 0 0.25rem;
        }

        .navbar-nav-menu {
          display: flex;
          align-items: center;
          gap: 0.35rem;
          overflow-x: auto;
          scrollbar-width: none;
        }

        .navbar-nav-menu::-webkit-scrollbar {
          display: none;
        }

        .nav-top-item {
          display: flex;
          align-items: center;
          gap: 0.5rem;
          padding: 0.45rem 0.8rem;
          border-radius: 8px;
          background: transparent;
          border: 1px solid transparent;
          color: var(--text-secondary);
          font-size: 0.835rem;
          font-weight: 500;
          cursor: pointer;
          transition: all var(--transition-fast);
          white-space: nowrap;
          text-decoration: none;
        }

        .nav-top-item:hover {
          background: rgba(255, 255, 255, 0.05);
          color: var(--text-primary);
          border-color: rgba(255, 255, 255, 0.08);
        }

        .nav-top-item.active {
          background: rgba(6, 182, 212, 0.12);
          border-color: rgba(6, 182, 212, 0.35);
          color: #ffffff;
          box-shadow: 0 0 12px rgba(6, 182, 212, 0.12);
        }

        .nav-top-item.active .nav-top-icon {
          color: var(--accent-cyan);
        }

        .nav-top-icon {
          color: var(--text-muted);
          transition: color var(--transition-fast);
        }

        .nav-top-item:hover .nav-top-icon {
          color: var(--text-primary);
        }

        .nav-top-label {
          letter-spacing: -0.01em;
        }

        .nav-top-badge {
          padding: 0.1rem 0.4rem;
          border-radius: 9999px;
          background: rgba(255, 255, 255, 0.06);
          font-size: 0.68rem;
          color: var(--text-muted);
          font-family: var(--font-mono);
          font-weight: 600;
        }

        .nav-top-item.active .nav-top-badge {
          background: rgba(6, 182, 212, 0.22);
          color: var(--accent-cyan);
        }

        .nav-top-chip {
          font-size: 0.62rem;
          font-family: var(--font-mono);
          font-weight: 700;
          padding: 0.1rem 0.4rem;
          border-radius: 4px;
          letter-spacing: 0.02em;
        }

        .nav-top-chip.chip-live {
          color: #10b981;
          background: rgba(16, 185, 129, 0.1);
          border: 1px solid rgba(16, 185, 129, 0.25);
        }

        .nav-top-chip.chip-done {
          color: #a78bfa;
          background: rgba(167, 139, 250, 0.1);
          border: 1px solid rgba(167, 139, 250, 0.25);
        }

        .navbar-right {
          display: flex;
          align-items: center;
          gap: 0.85rem;
          flex-shrink: 0;
          margin-right: 0.5rem;
        }

        .global-search-container {
          position: relative;
          display: flex;
          align-items: center;
          width: 250px;
        }

        .search-icon {
          position: absolute;
          left: 0.9rem;
          color: var(--text-muted);
          pointer-events: none;
        }

        .global-search-input {
          width: 100%;
          padding: 0.5rem 2.8rem 0.5rem 2.35rem;
          background: rgba(15, 23, 42, 0.6);
          border: 1px solid var(--border-medium);
          border-radius: 9px;
          color: var(--text-primary);
          font-size: 0.825rem;
          outline: none;
          transition: all var(--transition-fast);
        }

        .global-search-input:focus {
          border-color: var(--accent-cyan);
          background: rgba(15, 23, 42, 0.9);
          box-shadow: 0 0 0 3px rgba(6, 182, 212, 0.15);
        }

        .search-shortcut {
          position: absolute;
          right: 0.65rem;
          padding: 0.15rem 0.35rem;
          font-size: 0.65rem;
          font-family: var(--font-mono);
          background: rgba(255, 255, 255, 0.08);
          border: 1px solid var(--border-subtle);
          border-radius: 4px;
          color: var(--text-muted);
        }

        /* Navigation Controls Group */
        .nav-controls-group {
          display: flex;
          align-items: center;
          gap: 0.5rem;
        }

        /* Unified Nav Action Buttons (Theme & Bell) */
        .nav-action-btn {
          width: 38px !important;
          height: 38px !important;
          border-radius: 10px !important;
          background: rgba(255, 255, 255, 0.04);
          border: 1px solid var(--border-subtle, rgba(255, 255, 255, 0.1));
          color: var(--text-secondary, #94a3b8);
          display: inline-flex;
          align-items: center;
          justify-content: center;
          position: relative;
          cursor: pointer;
          outline: none;
          transition: all 0.2s cubic-bezier(0.4, 0, 0.2, 1);
          box-shadow: 0 1px 3px rgba(0, 0, 0, 0.2), inset 0 1px 0 rgba(255, 255, 255, 0.05);
          box-sizing: border-box;
          flex-shrink: 0;
        }

        .nav-action-btn:hover {
          background: rgba(255, 255, 255, 0.08);
          border-color: rgba(56, 189, 248, 0.4);
          color: #f8fafc;
          transform: translateY(-1px);
          box-shadow: 0 4px 12px rgba(0, 0, 0, 0.35), 0 0 12px rgba(56, 189, 248, 0.15);
        }

        .nav-action-btn:active {
          transform: translateY(0);
          background: rgba(255, 255, 255, 0.06);
        }

        /* Theme Icon Glows & Micro-interactions */
        .nav-theme-sun {
          color: var(--text-secondary, #94a3b8);
          transition: transform 0.3s cubic-bezier(0.34, 1.56, 0.64, 1), color 0.2s ease;
        }

        .theme-toggle-btn:hover .nav-theme-sun {
          color: #f59e0b;
          transform: rotate(20deg) scale(1.1);
          filter: drop-shadow(0 0 5px rgba(245, 158, 11, 0.4));
        }

        .nav-theme-moon {
          color: var(--text-secondary, #94a3b8);
          transition: transform 0.3s cubic-bezier(0.34, 1.56, 0.64, 1), color 0.2s ease;
        }

        .theme-toggle-btn:hover .nav-theme-moon {
          color: #38bdf8;
          transform: rotate(-15deg) scale(1.1);
          filter: drop-shadow(0 0 5px rgba(56, 189, 248, 0.4));
        }

        .nav-notification-btn {
          color: var(--text-secondary, #94a3b8);
        }

        .nav-notification-btn:hover {
          color: #38bdf8;
        }

        /* Notification Pulse Dot */
        .nav-notification-badge {
          position: absolute;
          top: 8px;
          right: 8px;
          width: 7px;
          height: 7px;
          border-radius: 50%;
          background: #10b981;
          box-shadow: 0 0 8px #10b981;
          border: 1.5px solid #0e131f;
          animation: navBadgePulse 2.2s infinite ease-in-out;
        }

        @keyframes navBadgePulse {
          0%, 100% {
            transform: scale(1);
            opacity: 1;
          }
          50% {
            transform: scale(1.25);
            opacity: 0.75;
          }
        }

        /* Refined Subtle Divider */
        .nav-actions-divider {
          width: 1px;
          height: 22px;
          background: var(--border-subtle, rgba(255, 255, 255, 0.1));
          margin: 0 0.15rem;
          flex-shrink: 0;
        }

        /* User Profile Chip */
        .user-profile-chip {
          display: flex;
          align-items: center;
          gap: 0.65rem;
          height: 38px;
          padding: 0 0.85rem 0 0.5rem;
          border-radius: 10px;
          background: rgba(255, 255, 255, 0.04);
          border: 1px solid var(--border-subtle, rgba(255, 255, 255, 0.1));
          box-shadow: 0 1px 3px rgba(0, 0, 0, 0.2), inset 0 1px 0 rgba(255, 255, 255, 0.05);
          transition: all 0.2s cubic-bezier(0.4, 0, 0.2, 1);
          user-select: none;
          box-sizing: border-box;
        }

        .user-profile-chip:hover,
        .user-profile-chip.active {
          border-color: rgba(56, 189, 248, 0.45);
          background: rgba(56, 189, 248, 0.08);
          transform: translateY(-1px);
          box-shadow: 0 4px 14px rgba(0, 0, 0, 0.35), 0 0 16px rgba(56, 189, 248, 0.16);
        }

        .user-profile-chip:active {
          transform: translateY(0);
        }

        /* User Avatar Wrapper with Live Status Indicator */
        .user-avatar-wrapper {
          position: relative;
          display: flex;
          align-items: center;
          justify-content: center;
          flex-shrink: 0;
        }

        .user-avatar {
          width: 28px;
          height: 28px;
          border-radius: 8px;
          background: linear-gradient(135deg, #0284c7 0%, #2563eb 50%, #4f46e5 100%);
          color: #ffffff;
          font-size: 0.75rem;
          font-weight: 700;
          letter-spacing: 0.02em;
          display: flex;
          align-items: center;
          justify-content: center;
          box-shadow: 0 2px 6px rgba(37, 99, 235, 0.35), inset 0 1px 1px rgba(255, 255, 255, 0.4);
        }

        .user-status-dot {
          position: absolute;
          bottom: -1px;
          right: -1px;
          width: 8px;
          height: 8px;
          border-radius: 50%;
          background: #10b981;
          box-shadow: 0 0 6px #10b981;
          border: 1.5px solid #0e131f;
        }

        .user-details {
          display: flex;
          flex-direction: column;
          justify-content: center;
          line-height: 1.2;
        }

        .user-name {
          font-size: 0.81rem;
          font-weight: 600;
          color: var(--text-primary, #f8fafc);
          letter-spacing: -0.01em;
          white-space: nowrap;
        }

        .user-role {
          font-size: 0.65rem;
          font-weight: 600;
          color: #38bdf8;
          letter-spacing: 0.02em;
          line-height: 1;
          margin-top: 1px;
          white-space: nowrap;
        }

        .user-profile-menu-container {
          position: relative;
          margin-right: 1.25rem;
        }

        .dropdown-chevron {
          color: var(--text-muted, #64748b);
          transition: transform 0.2s cubic-bezier(0.4, 0, 0.2, 1), color 0.2s ease;
          margin-left: 0.2rem;
          flex-shrink: 0;
        }

        .dropdown-chevron.chevron-open {
          transform: rotate(180deg);
          color: #38bdf8;
        }

        .user-dropdown-card {
          position: absolute;
          top: calc(100% + 8px);
          right: 0;
          width: 285px;
          max-height: calc(100vh - 75px);
          overflow-y: auto;
          overflow-x: hidden;
          background: rgba(14, 19, 31, 0.97);
          backdrop-filter: blur(20px);
          -webkit-backdrop-filter: blur(20px);
          border: 1px solid var(--border-medium);
          border-radius: 12px;
          box-shadow: var(--shadow-lg), 0 0 25px rgba(0, 0, 0, 0.6);
          z-index: 100;
          animation: dropdownFade 160ms cubic-bezier(0.16, 1, 0.3, 1);
          scrollbar-width: thin;
          scrollbar-color: rgba(255, 255, 255, 0.18) transparent;
        }

        .user-dropdown-card::-webkit-scrollbar {
          width: 4px;
        }

        .user-dropdown-card::-webkit-scrollbar-thumb {
          background: rgba(255, 255, 255, 0.18);
          border-radius: 4px;
        }

        .user-dropdown-card::-webkit-scrollbar-track {
          background: transparent;
        }

        @keyframes dropdownFade {
          from {
            opacity: 0;
            transform: translateY(-6px) scale(0.98);
          }
          to {
            opacity: 1;
            transform: translateY(0) scale(1);
          }
        }

        .user-dropdown-header {
          display: flex;
          align-items: center;
          gap: 0.75rem;
          padding: 0.8rem 1rem;
          background: rgba(255, 255, 255, 0.02);
          border-bottom: 1px solid var(--border-subtle);
        }

        .dropdown-user-avatar {
          width: 38px;
          height: 38px;
          border-radius: 8px;
          background: linear-gradient(135deg, #06b6d4, #6366f1);
          color: #ffffff;
          font-size: 0.9rem;
          font-weight: 700;
          display: flex;
          align-items: center;
          justify-content: center;
          flex-shrink: 0;
        }

        .dropdown-user-info {
          display: flex;
          flex-direction: column;
          gap: 0.12rem;
          overflow: hidden;
          flex: 1;
        }

        .dropdown-user-name-row {
          display: flex;
          align-items: center;
          justify-content: space-between;
          gap: 0.4rem;
        }

        .dropdown-name {
          font-size: 0.83rem;
          font-weight: 600;
          color: var(--text-primary);
          white-space: nowrap;
          overflow: hidden;
          text-overflow: ellipsis;
        }

        .dropdown-role-badge {
          font-size: 0.6rem;
          font-weight: 700;
          color: var(--accent-cyan);
          background: rgba(6, 182, 212, 0.12);
          border: 1px solid rgba(6, 182, 212, 0.3);
          padding: 0.1rem 0.35rem;
          border-radius: 4px;
          font-family: var(--font-mono);
          flex-shrink: 0;
        }

        .dropdown-email {
          font-size: 0.7rem;
          color: var(--text-muted);
          white-space: nowrap;
          overflow: hidden;
          text-overflow: ellipsis;
        }

        .dropdown-team {
          font-size: 0.66rem;
          color: var(--text-secondary);
          margin-top: 0.05rem;
          white-space: nowrap;
          overflow: hidden;
          text-overflow: ellipsis;
        }

        .user-dropdown-menu-list {
          padding: 0.35rem;
          display: flex;
          flex-direction: column;
          gap: 0.1rem;
        }

        .user-dropdown-item {
          display: flex;
          align-items: center;
          gap: 0.65rem;
          width: 100%;
          padding: 0.45rem 0.7rem;
          background: transparent;
          border: none;
          border-radius: 6px;
          color: var(--text-secondary);
          font-size: 0.8rem;
          font-weight: 500;
          cursor: pointer;
          text-align: left;
          transition: all var(--transition-fast);
        }

        .user-dropdown-item:hover {
          background: rgba(255, 255, 255, 0.05);
          color: var(--text-primary);
          transform: translateX(2px);
        }

        .user-dropdown-item:hover .dropdown-item-icon {
          color: var(--accent-cyan);
        }

        .dropdown-item-icon {
          color: var(--text-muted);
          flex-shrink: 0;
          transition: color var(--transition-fast);
        }

        .dropdown-divider {
          height: 1px;
          background: var(--border-subtle);
          margin: 0.25rem 0.35rem;
        }

        .dropdown-section-label {
          font-size: 0.65rem;
          font-weight: 700;
          color: var(--text-muted);
          text-transform: uppercase;
          letter-spacing: 0.06em;
          padding: 0.35rem 0.7rem 0.15rem;
        }

        .accent-text {
          color: var(--accent-cyan) !important;
        }

        .user-dropdown-item.signout-item {
          color: #f87171;
        }

        .user-dropdown-item.signout-item:hover {
          background: rgba(244, 63, 94, 0.12);
          color: var(--accent-rose);
        }

        .user-dropdown-item.signout-item .text-danger {
          color: #f87171;
        }

        .user-dropdown-item.signout-item:hover .text-danger {
          color: var(--accent-rose);
        }

        @media (max-width: 1200px) {
          .global-search-container {
            width: 220px;
          }
        }

        @media (max-width: 1024px) {
          .navbar-header {
            padding: 0.75rem 1rem;
            flex-wrap: wrap;
          }
          .navbar-left {
            width: 100%;
            justify-content: space-between;
          }
          .navbar-right {
            width: 100%;
            justify-content: flex-end;
          }
        }
      `}</style>
    </header>
  </>
  );
};
