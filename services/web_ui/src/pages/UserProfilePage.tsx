import React, { useState, useEffect, useRef } from 'react';
import { useSearchParams } from 'react-router-dom';
import {
  User,
  Shield,
  Key,
  Bell,
  Activity,
  Smartphone,
  Lock,
  CheckCircle,
  AlertTriangle,
  Copy,
  Check,
  Trash2,
  Plus,
  RefreshCw,
  Camera,
  ExternalLink,
  Layers,
  Database,
  Cpu,
  Building,
  X,
  Calendar,
  Sliders,
  Globe,
} from 'lucide-react';
import { api } from '../services/api';
import { useCalendar } from '../context/CalendarContext';
import type {
  UserProfile,
  UserPermissions,
  UserActivity,
  UserSessionItem,
  ApiTokenItem,
  ApiTokenCreateResult,
  NotificationPreferences,
} from '../types';

export const UserProfilePage: React.FC = () => {
  const [searchParams] = useSearchParams();
  const [activeTab, setActiveTab] = useState<'overview' | 'preferences' | 'security' | 'notifications' | 'activity'>('overview');

  const {
    calendarType,
    setCalendarType,
    numberSystem,
    setNumberSystem,
    formatDate,
    formatDateTime,
    formatTime,
  } = useCalendar();
  const [calendarSuccessMsg, setCalendarSuccessMsg] = useState('');

  useEffect(() => {
    const tabParam = searchParams.get('tab');
    if (tabParam === 'preferences' || tabParam === 'security' || tabParam === 'notifications' || tabParam === 'activity' || tabParam === 'overview') {
      setActiveTab(tabParam);
    }
  }, [searchParams]);

  const [profile, setProfile] = useState<UserProfile | null>(null);
  const [permissions, setPermissions] = useState<UserPermissions | null>(null);
  const [activity, setActivity] = useState<UserActivity[]>([]);
  const [sessions, setSessions] = useState<UserSessionItem[]>([]);
  const [tokens, setTokens] = useState<ApiTokenItem[]>([]);
  const [notifications, setNotifications] = useState<NotificationPreferences | null>(null);
  const [loading, setLoading] = useState<boolean>(true);

  // Edit profile state
  const [fullNameInput, setFullNameInput] = useState('');
  const [savingProfile, setSavingProfile] = useState(false);
  const [profileSuccessMsg, setProfileSuccessMsg] = useState('');

  // Avatar upload
  const fileInputRef = useRef<HTMLInputElement>(null);
  const [uploadingAvatar, setUploadingAvatar] = useState(false);

  // Token creation modal
  const [showCreateTokenModal, setShowCreateTokenModal] = useState(false);
  const [newTokenName, setNewTokenName] = useState('');
  const [newTokenDays, setNewTokenDays] = useState(30);
  const [selectedScopes, setSelectedScopes] = useState<string[]>(['CREATE_MODEL', 'CREATE_DATASET']);
  const [creatingToken, setCreatingToken] = useState(false);
  const [createdTokenResult, setCreatedTokenResult] = useState<ApiTokenCreateResult | null>(null);
  const [copiedToken, setCopiedToken] = useState(false);

  // Danger zone confirmation
  const [confirmTerminateSessionId, setConfirmTerminateSessionId] = useState<string | null>(null);
  const [confirmRevokeAllTokens, setConfirmRevokeAllTokens] = useState(false);
  const [confirmRevokeAllSessions, setConfirmRevokeAllSessions] = useState(false);

  // Notification save feedback
  const [savingNotifs, setSavingNotifs] = useState(false);
  const [notifSuccessMsg, setNotifSuccessMsg] = useState('');

  const loadData = async () => {
    setLoading(true);
    try {
      const [profData, permsData, actData, sessData, tokData, notifData] = await Promise.all([
        api.getProfile(),
        api.getPermissions(),
        api.getActivity(25),
        api.getSessions(),
        api.getTokens(),
        api.getNotificationPreferences(),
      ]);
      setProfile(profData);
      if (profData) {
        setFullNameInput(profData.full_name);
      }
      setPermissions(permsData);
      setActivity(actData);
      setSessions(sessData);
      setTokens(tokData);
      setNotifications(notifData);
    } catch (err) {
      console.error('Failed to load profile data', err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, []);

  const handleSaveProfile = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!profile) return;
    setSavingProfile(true);
    setProfileSuccessMsg('');
    try {
      const updated = await api.updateProfile({ full_name: fullNameInput });
      setProfile(updated);
      setProfileSuccessMsg('Profile information updated successfully.');
      setTimeout(() => setProfileSuccessMsg(''), 4000);
    } catch (err) {
      console.error('Failed to update profile', err);
    } finally {
      setSavingProfile(false);
    }
  };

  const handleAvatarFileChange = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setUploadingAvatar(true);
    try {
      const res = await api.uploadAvatar(file);
      if (profile) {
        setProfile({ ...profile, avatar_url: res.avatar_url });
      }
      setProfileSuccessMsg('Avatar updated successfully.');
      setTimeout(() => setProfileSuccessMsg(''), 4000);
    } catch (err) {
      console.error('Failed to upload avatar', err);
      alert('Avatar upload failed: Make sure file is an image (PNG, JPEG, WebP, GIF) under 2MB.');
    } finally {
      setUploadingAvatar(false);
      if (fileInputRef.current) fileInputRef.current.value = '';
    }
  };

  const handleCreateToken = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newTokenName.trim()) return;
    setCreatingToken(true);
    try {
      const res = await api.createToken({
        name: newTokenName.trim(),
        expires_in_days: newTokenDays,
        scopes: selectedScopes,
      });
      setCreatedTokenResult(res);
      setShowCreateTokenModal(false);
      setNewTokenName('');
      const updatedTokens = await api.getTokens();
      setTokens(updatedTokens);
    } catch (err) {
      console.error('Failed to create token', err);
      alert('Failed to generate token. Please verify scopes and try again.');
    } finally {
      setCreatingToken(false);
    }
  };

  const handleRevokeToken = async (id: string) => {
    if (!confirm('Are you sure you want to revoke this API token? Any active scripts using it will lose access immediately.')) {
      return;
    }
    await api.revokeToken(id);
    const updated = await api.getTokens();
    setTokens(updated);
  };

  const handleRevokeAllTokens = async () => {
    await api.revokeAllTokens();
    setConfirmRevokeAllTokens(false);
    const updated = await api.getTokens();
    setTokens(updated);
  };

  const handleRevokeSession = async (id: string) => {
    await api.revokeSession(id);
    setConfirmTerminateSessionId(null);
    const updated = await api.getSessions();
    setSessions(updated);
  };

  const handleRevokeAllSessions = async () => {
    await api.revokeAllSessions();
    setConfirmRevokeAllSessions(false);
    const updated = await api.getSessions();
    setSessions(updated);
  };

  const handleToggleNotification = (key: keyof NotificationPreferences) => {
    if (!notifications) return;
    setNotifications({
      ...notifications,
      [key]: !notifications[key],
    });
  };

  const handleSaveNotifications = async () => {
    if (!notifications) return;
    setSavingNotifs(true);
    setNotifSuccessMsg('');
    try {
      const res = await api.updateNotificationPreferences(notifications);
      setNotifications(res);
      setNotifSuccessMsg('Notification preferences saved successfully.');
      setTimeout(() => setNotifSuccessMsg(''), 4000);
    } catch (err) {
      console.error('Failed to update notification preferences', err);
    } finally {
      setSavingNotifs(false);
    }
  };

  const copyToClipboard = (text: string) => {
    navigator.clipboard.writeText(text);
    setCopiedToken(true);
    setTimeout(() => setCopiedToken(false), 2500);
  };

  if (loading) {
    return (
      <div className="profile-loading-state">
        <RefreshCw size={36} className="animate-spin text-primary" />
        <p>Loading user profile and security context...</p>
      </div>
    );
  }

  const userInitials = profile?.full_name
    ? profile.full_name
        .split(' ')
        .map((n) => n[0])
        .join('')
        .slice(0, 2)
        .toUpperCase()
    : 'US';

  return (
    <div className="profile-page-wrapper">
      {/* Profile Header Card */}
      <header className="profile-header glass-card">
        <div className="profile-header-main">
          <div className="profile-avatar-container">
            {profile?.avatar_url ? (
              <img src={profile.avatar_url} alt={profile.full_name} className="profile-avatar-img" />
            ) : (
              <div className="profile-avatar-placeholder">{userInitials}</div>
            )}
            <button
              type="button"
              className="profile-avatar-upload-btn"
              title="Upload new avatar"
              onClick={() => fileInputRef.current?.click()}
              disabled={uploadingAvatar}
            >
              <Camera size={14} />
            </button>
            <input
              type="file"
              ref={fileInputRef}
              style={{ display: 'none' }}
              accept="image/png, image/jpeg, image/webp, image/gif"
              onChange={handleAvatarFileChange}
            />
          </div>

          <div className="profile-header-meta">
            <div className="profile-header-title-row">
              <h1 className="profile-name">{profile?.full_name}</h1>
              <span className="profile-status-chip active">
                <span className="status-dot-pulse" />
                {profile?.status || 'Active'}
              </span>
              <span className="profile-idp-badge" title="Identity verified via Corporate SSO / LDAP">
                <Shield size={13} />
                Corporate SSO
              </span>
            </div>

            <div className="profile-header-subrow">
              <span className="profile-email">{profile?.email}</span>
              <span className="profile-sep">•</span>
              <span className="profile-username">@{profile?.username}</span>
              <span className="profile-sep">•</span>
              <span className="profile-team-badge">
                <Building size={13} />
                {profile?.team}
              </span>
              <span className="profile-sep">•</span>
              <span className="profile-role-badge">
                <Lock size={13} />
                {profile?.role}
              </span>
            </div>
          </div>
        </div>

        <div className="profile-header-stats">
          <div className="profile-stat-box">
            <span className="stat-label">System Calendar</span>
            <span className="stat-val text-primary font-medium">
              {calendarType === 'jalali' ? 'Solar Hijri' : 'Gregorian'}
            </span>
          </div>
          <div className="profile-stat-box">
            <span className="stat-label">Last Login</span>
            <span className="stat-val">{profile?.last_login ? formatDate(profile.last_login) : formatDate('2026-09-08 10:32')}</span>
          </div>
          <div className="profile-stat-box">
            <span className="stat-label">Active Tokens</span>
            <span className="stat-val text-accent">{tokens.filter((t) => !t.is_revoked).length}</span>
          </div>
          <div className="profile-stat-box">
            <span className="stat-label">Active Sessions</span>
            <span className="stat-val text-primary">{sessions.length}</span>
          </div>
        </div>
      </header>

      {/* Profile Navigation Tabs */}
      <nav className="profile-tabs-nav">
        <button
          id="profile-tab-overview"
          type="button"
          className={`profile-tab-item ${activeTab === 'overview' ? 'active' : ''}`}
          onClick={() => setActiveTab('overview')}
        >
          <User size={16} />
          <span>Overview</span>
        </button>
        <button
          id="profile-tab-preferences"
          type="button"
          className={`profile-tab-item ${activeTab === 'preferences' ? 'active' : ''}`}
          onClick={() => setActiveTab('preferences')}
        >
          <Sliders size={16} />
          <span>Calendar Preferences</span>
        </button>
        <button
          id="profile-tab-security"
          type="button"
          className={`profile-tab-item ${activeTab === 'security' ? 'active' : ''}`}
          onClick={() => setActiveTab('security')}
        >
          <Key size={16} />
          <span>Security & Tokens</span>
          {tokens.some((t) => !t.is_revoked) && <span className="tab-badge">{tokens.filter((t) => !t.is_revoked).length}</span>}
        </button>
        <button
          id="profile-tab-notifications"
          type="button"
          className={`profile-tab-item ${activeTab === 'notifications' ? 'active' : ''}`}
          onClick={() => setActiveTab('notifications')}
        >
          <Bell size={16} />
          <span>Notifications</span>
        </button>
        <button
          id="profile-tab-activity"
          type="button"
          className={`profile-tab-item ${activeTab === 'activity' ? 'active' : ''}`}
          onClick={() => setActiveTab('activity')}
        >
          <Activity size={16} />
          <span>Recent Activity</span>
        </button>
      </nav>

      {/* TAB 1: OVERVIEW */}
      {activeTab === 'overview' && (
        <div className="profile-tab-content">
          {/* Preferences Quick Banner */}
          <div className="profile-preferences-banner glass-card mb-4">
            <div className="pref-banner-left">
              <div className="pref-banner-icon-box">
                <Calendar size={20} className="text-primary" />
              </div>
              <div className="pref-banner-text">
                <h4 className="pref-banner-title">
                  {calendarType === 'jalali' ? 'Active System Calendar: Solar Hijri (Jalali)' : 'Active System Calendar: Gregorian'}
                </h4>
                <p className="pref-banner-sub">
                  {calendarType === 'jalali'
                    ? `Today: ${formatDate(new Date(), { month: 'long', day: 'numeric', year: 'numeric' })} • Solar Hijri Calendar`
                    : `Today: ${formatDate(new Date())} • Standard International Calendar`}
                </p>
              </div>
            </div>
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={() => setActiveTab('preferences')}
              id="btn-overview-manage-calendar"
            >
              <Sliders size={14} />
              <span>Manage Calendar</span>
            </button>
          </div>

          <div className="profile-two-col-grid">
            {/* Personal Information */}
            <section className="profile-card glass-card">
              <div className="card-header">
                <div>
                  <h3 className="card-title">Personal Information</h3>
                  <p className="card-subtitle">Manage your personal details and identity settings</p>
                </div>
              </div>

              {profileSuccessMsg && (
                <div className="alert-box success">
                  <CheckCircle size={16} />
                  <span>{profileSuccessMsg}</span>
                </div>
              )}

              <form onSubmit={handleSaveProfile} className="profile-form">
                <div className="form-group">
                  <label htmlFor="input-full-name">
                    Full Name <span className="field-editable-badge">Editable</span>
                  </label>
                  <input
                    id="input-full-name"
                    type="text"
                    className="form-input"
                    value={fullNameInput}
                    onChange={(e) => setFullNameInput(e.target.value)}
                    required
                  />
                  <span className="field-hint">Your name as displayed across training runs, approvals, and model releases.</span>
                </div>

                <div className="form-group">
                  <label htmlFor="input-username">
                    Username <span className="field-locked-badge"><Lock size={11} /> AD / LDAP Controlled</span>
                  </label>
                  <input
                    id="input-username"
                    type="text"
                    className="form-input readonly"
                    value={profile?.username || ''}
                    readOnly
                    disabled
                  />
                </div>

                <div className="form-group">
                  <label htmlFor="input-email">
                    Corporate Email <span className="field-locked-badge"><Lock size={11} /> Identity Provider Controlled</span>
                  </label>
                  <input
                    id="input-email"
                    type="email"
                    className="form-input readonly"
                    value={profile?.email || ''}
                    readOnly
                    disabled
                  />
                </div>

                <div className="form-grid-2">
                  <div className="form-group">
                    <label htmlFor="input-role">
                      Platform Role <span className="field-locked-badge"><Lock size={11} /> RBAC</span>
                    </label>
                    <input
                      id="input-role"
                      type="text"
                      className="form-input readonly"
                      value={profile?.role || ''}
                      readOnly
                      disabled
                    />
                  </div>
                  <div className="form-group">
                    <label htmlFor="input-status">
                      Account Status <span className="field-locked-badge"><Lock size={11} /> Read-only</span>
                    </label>
                    <input
                      id="input-status"
                      type="text"
                      className="form-input readonly"
                      value={profile?.status || 'Active'}
                      readOnly
                      disabled
                    />
                  </div>
                </div>

                <div className="form-actions">
                  <button
                    id="btn-save-profile"
                    type="submit"
                    className="btn btn-primary"
                    disabled={savingProfile || fullNameInput === profile?.full_name}
                  >
                    {savingProfile ? 'Saving...' : 'Save Changes'}
                  </button>
                </div>
              </form>
            </section>

            {/* Team & Access Card */}
            <section className="profile-card glass-card">
              <div className="card-header">
                <div>
                  <h3 className="card-title">Team & Access Matrix</h3>
                  <p className="card-subtitle">Active project access and role-based permissions</p>
                </div>
                <span className="badge-pill role">{permissions?.role}</span>
              </div>

              <div className="team-summary-box">
                <div className="team-item">
                  <span className="team-label">Current Team</span>
                  <span className="team-val">
                    <Building size={14} className="text-primary" />
                    {permissions?.team}
                  </span>
                </div>
                <div className="team-item">
                  <span className="team-label">Assigned Role</span>
                  <span className="team-val">
                    <Shield size={14} className="text-accent" />
                    {permissions?.role}
                  </span>
                </div>
              </div>

              <div className="projects-section">
                <span className="section-label">Assigned Projects</span>
                <div className="projects-tag-list">
                  {permissions?.projects.map((proj) => (
                    <span key={proj} className="project-tag">
                      <Layers size={12} />
                      {proj}
                    </span>
                  ))}
                </div>
              </div>

              <div className="permissions-matrix-section">
                <span className="section-label">Platform Capability Matrix</span>
                <div className="permissions-table-wrapper">
                  <table className="permissions-table">
                    <thead>
                      <tr>
                        <th>Resource / Domain</th>
                        <th>Granted Authority</th>
                        <th>Status</th>
                      </tr>
                    </thead>
                    <tbody>
                      {permissions &&
                        Object.entries(permissions.permissions).map(([resName, permLevel]) => {
                          const isDenied = permLevel === 'No';
                          const isExecute = permLevel.includes('Execute') || permLevel.includes('Yes');
                          return (
                            <tr key={resName}>
                              <td className="resource-name">
                                {resName === 'Model' && <Cpu size={14} className="res-icon" />}
                                {resName === 'Dataset' && <Database size={14} className="res-icon" />}
                                {resName === 'Training' && <Activity size={14} className="res-icon" />}
                                {resName === 'Evaluation' && <CheckCircle size={14} className="res-icon" />}
                                {resName === 'Approval' && <Shield size={14} className="res-icon" />}
                                {resName === 'Production' && <ExternalLink size={14} className="res-icon" />}
                                {resName}
                              </td>
                              <td className="perm-level font-mono">{permLevel}</td>
                              <td>
                                {isDenied ? (
                                  <span className="perm-status-chip denied">Disabled</span>
                                ) : isExecute ? (
                                  <span className="perm-status-chip active">Granted</span>
                                ) : (
                                  <span className="perm-status-chip read">Read-Only</span>
                                )}
                              </td>
                            </tr>
                          );
                        })}
                    </tbody>
                  </table>
                </div>
              </div>
            </section>
          </div>
        </div>
      )}

      {/* TAB 2: PREFERENCES & CALENDAR */}
      {activeTab === 'preferences' && (
        <div className="profile-tab-content">
          <section className="profile-card glass-card" style={{ maxWidth: '680px' }}>
            <div className="card-header">
              <div>
                <h3 className="card-title">Calendar Preferences</h3>
                <p className="card-subtitle">
                  Select the calendar system used for date displays across the platform.
                </p>
              </div>
            </div>

            {calendarSuccessMsg && (
              <div className="alert-box success">
                <CheckCircle size={16} />
                <span>{calendarSuccessMsg}</span>
              </div>
            )}

            <div className="calendar-selection-simple">
              {/* Option 1: Solar Hijri (Shamsi) */}
              <div
                id="calendar-card-jalali"
                className={`calendar-simple-row ${calendarType === 'jalali' ? 'selected' : ''}`}
                onClick={() => {
                  setCalendarType('jalali');
                  setCalendarSuccessMsg('Calendar system set to Solar Hijri (Jalali).');
                  setTimeout(() => setCalendarSuccessMsg(''), 3000);
                }}
                role="button"
                tabIndex={0}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' || e.key === ' ') {
                    e.preventDefault();
                    setCalendarType('jalali');
                  }
                }}
              >
                <div className="radio-circle">
                  {calendarType === 'jalali' && <div className="radio-dot" />}
                </div>
                <div className="simple-row-icon jalali-icon">
                  <Calendar size={18} />
                </div>
                <div className="simple-row-content">
                  <div className="simple-row-title-wrap">
                    <span className="simple-row-title">Solar Hijri</span>
                    <span className="simple-row-badge">Jalali</span>
                  </div>
                  <span className="simple-row-date">
                    Today: {new Intl.DateTimeFormat(numberSystem === 'latin' ? 'fa-IR-u-ca-persian-nu-latn' : 'fa-IR-u-ca-persian', {
                      calendar: 'persian',
                      year: 'numeric',
                      month: 'long',
                      day: 'numeric',
                    }).format(new Date())}
                  </span>
                </div>
                {calendarType === 'jalali' && (
                  <span className="simple-row-check">
                    <Check size={16} />
                  </span>
                )}
              </div>

              {/* Option 2: Gregorian */}
              <div
                id="calendar-card-gregorian"
                className={`calendar-simple-row ${calendarType === 'gregorian' ? 'selected' : ''}`}
                onClick={() => {
                  setCalendarType('gregorian');
                  setCalendarSuccessMsg('Calendar system set to Gregorian.');
                  setTimeout(() => setCalendarSuccessMsg(''), 3000);
                }}
                role="button"
                tabIndex={0}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' || e.key === ' ') {
                    e.preventDefault();
                    setCalendarType('gregorian');
                  }
                }}
              >
                <div className="radio-circle">
                  {calendarType === 'gregorian' && <div className="radio-dot" />}
                </div>
                <div className="simple-row-icon gregorian-icon">
                  <Globe size={18} />
                </div>
                <div className="simple-row-content">
                  <div className="simple-row-title-wrap">
                    <span className="simple-row-title">Gregorian</span>
                    <span className="simple-row-badge">Standard</span>
                  </div>
                  <span className="simple-row-date">
                    Today: {new Intl.DateTimeFormat('en-US', {
                      year: 'numeric',
                      month: 'long',
                      day: 'numeric',
                    }).format(new Date())}
                  </span>
                </div>
                {calendarType === 'gregorian' && (
                  <span className="simple-row-check">
                    <Check size={16} />
                  </span>
                )}
              </div>

              {/* Inline number system option when Jalali is selected */}
              {calendarType === 'jalali' && (
                <div className="simple-num-system-inline">
                  <span className="simple-num-label">Number Format:</span>
                  <div className="simple-num-toggles">
                    <button
                      type="button"
                      id="btn-num-persian"
                      className={`simple-num-pill ${numberSystem === 'persian' ? 'active' : ''}`}
                      onClick={() => setNumberSystem('persian')}
                    >
                      Persian Digits
                    </button>
                    <button
                      type="button"
                      id="btn-num-latin"
                      className={`simple-num-pill ${numberSystem === 'latin' ? 'active' : ''}`}
                      onClick={() => setNumberSystem('latin')}
                    >
                      Latin Digits
                    </button>
                  </div>
                </div>
              )}
            </div>
          </section>
        </div>
      )}

      {/* TAB 3: SECURITY & TOKENS */}
      {activeTab === 'security' && (
        <div className="profile-tab-content">
          <div className="profile-vertical-stack">
            {/* Section 3.4: API Tokens */}
            <section className="profile-card glass-card">
              <div className="card-header">
                <div>
                  <h3 className="card-title">Personal API Tokens</h3>
                  <p className="card-subtitle">
                    Programmatic access tokens for automation, training pipelines, and CI/CD.
                  </p>
                </div>
                <button
                  id="btn-open-create-token"
                  type="button"
                  className="btn btn-primary btn-sm"
                  onClick={() => setShowCreateTokenModal(true)}
                >
                  <Plus size={15} />
                  <span>Generate New Token</span>
                </button>
              </div>

              {tokens.length === 0 ? (
                <div className="empty-state-box">
                  <Key size={32} className="text-subtle" />
                  <p>No active API tokens found.</p>
                  <span>Generate a personal API token to authenticate CLI scripts and pipeline runs.</span>
                </div>
              ) : (
                <div className="tokens-table-container">
                  <table className="profile-data-table">
                    <thead>
                      <tr>
                        <th>Token Name</th>
                        <th>Prefix / Fingerprint</th>
                        <th>Created</th>
                        <th>Expires</th>
                        <th>Last Used</th>
                        <th>Status</th>
                        <th style={{ textAlign: 'right' }}>Action</th>
                      </tr>
                    </thead>
                    <tbody>
                      {tokens.map((tok) => {
                        const isExpired = new Date(tok.expires_at) < new Date();
                        return (
                          <tr key={tok.id} className={tok.is_revoked || isExpired ? 'row-inactive' : ''}>
                            <td className="token-name-col">
                              <span className="token-name font-semibold">{tok.name}</span>
                              {tok.scopes && tok.scopes.length > 0 && (
                                <div className="token-scopes-pills">
                                  {tok.scopes.map((s) => (
                                    <span key={s} className="scope-pill">{s}</span>
                                  ))}
                                </div>
                              )}
                            </td>
                            <td>
                              <code className="token-prefix-code">{tok.token_prefix}</code>
                            </td>
                            <td>{formatDate(tok.created_at)}</td>
                            <td>
                              <span className={isExpired ? 'text-danger font-medium' : ''}>
                                {tok.expires_at ? formatDate(tok.expires_at) : 'Never'}
                              </span>
                            </td>
                            <td>
                              {tok.last_used_at
                                ? formatDate(tok.last_used_at)
                                : <span className="text-subtle">Never</span>}
                            </td>
                            <td>
                              {tok.is_revoked ? (
                                <span className="status-badge revoked">Revoked</span>
                              ) : isExpired ? (
                                <span className="status-badge expired">Expired</span>
                              ) : (
                                <span className="status-badge active">Active</span>
                              )}
                            </td>
                            <td style={{ textAlign: 'right' }}>
                              {!tok.is_revoked && !isExpired && (
                                <button
                                  type="button"
                                  className="btn-text-danger"
                                  onClick={() => handleRevokeToken(tok.id)}
                                  title="Revoke Token"
                                >
                                  <Trash2 size={15} />
                                  <span>Revoke</span>
                                </button>
                              )}
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              )}
            </section>

            {/* Section 3.1: Active Sessions */}
            <section className="profile-card glass-card">
              <div className="card-header">
                <div>
                  <h3 className="card-title">Active Devices & Sessions</h3>
                  <p className="card-subtitle">Devices currently authenticated to your account</p>
                </div>
              </div>

              <div className="sessions-list">
                {sessions.map((sess) => (
                  <div key={sess.id} className={`session-row ${sess.is_current ? 'current-session' : ''}`}>
                    <div className="session-icon-box">
                      <Smartphone size={20} />
                    </div>
                    <div className="session-info">
                      <div className="session-title-row">
                        <span className="session-device font-medium">{sess.client_device}</span>
                        {sess.is_current && (
                          <span className="session-current-chip">Current Device</span>
                        )}
                      </div>
                      <div className="session-meta-row">
                        <span>Connected: {formatDateTime(sess.created_at)}</span>
                        <span className="sep">•</span>
                        <span>Last Active: {formatTime(sess.last_active_at)}</span>
                        {sess.ip_address_approx && (
                          <>
                            <span className="sep">•</span>
                            <span>Network: {sess.ip_address_approx}</span>
                          </>
                        )}
                      </div>
                    </div>

                    <div className="session-action">
                      {sess.is_current ? (
                        <button
                          type="button"
                          className="btn btn-subtle btn-sm"
                          onClick={() => setConfirmTerminateSessionId(sess.id)}
                        >
                          Sign Out Current
                        </button>
                      ) : (
                        <button
                          type="button"
                          className="btn btn-outline-danger btn-sm"
                          onClick={() => handleRevokeSession(sess.id)}
                        >
                          Terminate
                        </button>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            </section>

            {/* Section 3.2 & 3.3: Corporate Identity Provider Notice */}
            <div className="profile-two-col-grid">
              <section className="profile-card glass-card">
                <div className="card-header">
                  <h3 className="card-title">Password Management</h3>
                </div>
                <div className="idp-notice-content">
                  <Shield size={28} className="text-primary mb-2" />
                  <p className="font-medium text-foreground">
                    Password management is handled by your organization's identity provider.
                  </p>
                  <p className="text-subtle text-sm mt-1">
                    To change your corporate credentials or reset your domain password, please visit your enterprise Active Directory / Keycloak self-service portal.
                  </p>
                </div>
              </section>

              <section className="profile-card glass-card">
                <div className="card-header">
                  <h3 className="card-title">Two-Factor Authentication (2FA)</h3>
                </div>
                <div className="idp-notice-content">
                  <CheckCircle size={28} className="text-success mb-2" />
                  <p className="font-medium text-foreground">
                    Multi-Factor Authentication is enforced by Corporate SSO.
                  </p>
                  <p className="text-subtle text-sm mt-1">
                    Hardware tokens (FIDO2/WebAuthn) and TOTP authenticators are validated directly through your organization's Single Sign-On gateway upon login.
                  </p>
                </div>
              </section>
            </div>

            {/* Section 9: Danger Zone */}
            <section className="profile-card danger-card">
              <div className="card-header">
                <div>
                  <h3 className="card-title text-danger">Danger Zone</h3>
                  <p className="card-subtitle">Irreversible actions for emergency account security</p>
                </div>
                <AlertTriangle size={20} className="text-danger" />
              </div>

              <div className="danger-actions-list">
                <div className="danger-item">
                  <div className="danger-item-text">
                    <span className="danger-title font-medium">Revoke All Personal API Tokens</span>
                    <span className="danger-desc text-subtle text-sm">
                      Immediately invalidate all automation tokens. All background pipelines and CI jobs using your credentials will cease to authenticate.
                    </span>
                  </div>
                  <button
                    id="btn-danger-revoke-tokens"
                    type="button"
                    className="btn btn-danger btn-sm"
                    onClick={() => setConfirmRevokeAllTokens(true)}
                  >
                    Revoke All Tokens
                  </button>
                </div>

                <div className="danger-divider" />

                <div className="danger-item">
                  <div className="danger-item-text">
                    <span className="danger-title font-medium">Terminate All Other Active Sessions</span>
                    <span className="danger-desc text-subtle text-sm">
                      Sign out of all browsers and devices except your current active window.
                    </span>
                  </div>
                  <button
                    id="btn-danger-terminate-sessions"
                    type="button"
                    className="btn btn-danger btn-sm"
                    onClick={() => setConfirmRevokeAllSessions(true)}
                  >
                    Terminate All Other Sessions
                  </button>
                </div>
              </div>
            </section>
          </div>
        </div>
      )}

      {/* TAB 3: NOTIFICATIONS */}
      {activeTab === 'notifications' && (
        <div className="profile-tab-content">
          <section className="profile-card glass-card" style={{ maxWidth: '840px' }}>
            <div className="card-header">
              <div>
                <h3 className="card-title">Operational Notification Preferences</h3>
                <p className="card-subtitle">
                  Configure alert triggers for model training runs, quality gates, and deployment lifecycles.
                </p>
              </div>
            </div>

            {notifSuccessMsg && (
              <div className="alert-box success">
                <CheckCircle size={16} />
                <span>{notifSuccessMsg}</span>
              </div>
            )}

            {notifications && (
              <div className="notification-toggles-list">
                <div className="notif-toggle-item">
                  <div className="toggle-text">
                    <span className="toggle-title font-medium">Training Completed</span>
                    <span className="toggle-desc text-subtle text-sm">Alert when your MLflow training runs successfully conclude</span>
                  </div>
                  <label className="switch">
                    <input
                      type="checkbox"
                      checked={notifications.training_completed}
                      onChange={() => handleToggleNotification('training_completed')}
                    />
                    <span className="slider round" />
                  </label>
                </div>

                <div className="notif-toggle-item">
                  <div className="toggle-text">
                    <span className="toggle-title font-medium">Training Failed</span>
                    <span className="toggle-desc text-subtle text-sm">Immediate notification if a distributed training run crashes or errors</span>
                  </div>
                  <label className="switch">
                    <input
                      type="checkbox"
                      checked={notifications.training_failed}
                      onChange={() => handleToggleNotification('training_failed')}
                    />
                    <span className="slider round" />
                  </label>
                </div>

                <div className="notif-toggle-item">
                  <div className="toggle-text">
                    <span className="toggle-title font-medium">Evaluation Completed</span>
                    <span className="toggle-desc text-subtle text-sm">Alert when benchmark suite finishes scoring model metrics</span>
                  </div>
                  <label className="switch">
                    <input
                      type="checkbox"
                      checked={notifications.evaluation_completed}
                      onChange={() => handleToggleNotification('evaluation_completed')}
                    />
                    <span className="slider round" />
                  </label>
                </div>

                <div className="notif-toggle-item">
                  <div className="toggle-text">
                    <span className="toggle-title font-medium">Model Approval Requested</span>
                    <span className="toggle-desc text-subtle text-sm">Notification when a team member submits a model version for promotion approval</span>
                  </div>
                  <label className="switch">
                    <input
                      type="checkbox"
                      checked={notifications.model_approval_requested}
                      onChange={() => handleToggleNotification('model_approval_requested')}
                    />
                    <span className="slider round" />
                  </label>
                </div>

                <div className="notif-toggle-item">
                  <div className="toggle-text">
                    <span className="toggle-title font-medium">Model Approved</span>
                    <span className="toggle-desc text-subtle text-sm">Alert when your requested model version is approved by designated approvers</span>
                  </div>
                  <label className="switch">
                    <input
                      type="checkbox"
                      checked={notifications.model_approved}
                      onChange={() => handleToggleNotification('model_approved')}
                    />
                    <span className="slider round" />
                  </label>
                </div>

                <div className="notif-toggle-item">
                  <div className="toggle-text">
                    <span className="toggle-title font-medium">Model Rejected</span>
                    <span className="toggle-desc text-subtle text-sm">Alert if a governance board rejects a candidate model version</span>
                  </div>
                  <label className="switch">
                    <input
                      type="checkbox"
                      checked={notifications.model_rejected}
                      onChange={() => handleToggleNotification('model_rejected')}
                    />
                    <span className="slider round" />
                  </label>
                </div>

                <div className="notif-toggle-item">
                  <div className="toggle-text">
                    <span className="toggle-title font-medium">Model Deployment Completed</span>
                    <span className="toggle-desc text-subtle text-sm">Notification when a model finishes rolling out to sovereign inference endpoints</span>
                  </div>
                  <label className="switch">
                    <input
                      type="checkbox"
                      checked={notifications.model_deployment_completed}
                      onChange={() => handleToggleNotification('model_deployment_completed')}
                    />
                    <span className="slider round" />
                  </label>
                </div>

                <div className="notif-toggle-item">
                  <div className="toggle-text">
                    <span className="toggle-title font-medium">Model Deployment Failed</span>
                    <span className="toggle-desc text-subtle text-sm">Urgent alert if model serving endpoint fails health check rollout</span>
                  </div>
                  <label className="switch">
                    <input
                      type="checkbox"
                      checked={notifications.model_deployment_failed}
                      onChange={() => handleToggleNotification('model_deployment_failed')}
                    />
                    <span className="slider round" />
                  </label>
                </div>
              </div>
            )}

            <div className="form-actions mt-4">
              <button
                id="btn-save-notifications"
                type="button"
                className="btn btn-primary"
                onClick={handleSaveNotifications}
                disabled={savingNotifs}
              >
                {savingNotifs ? 'Saving Preferences...' : 'Save Notification Preferences'}
              </button>
            </div>
          </section>
        </div>
      )}

      {/* TAB 4: RECENT ACTIVITY */}
      {activeTab === 'activity' && (
        <div className="profile-tab-content">
          <section className="profile-card glass-card">
            <div className="card-header">
              <div>
                <h3 className="card-title">Recent Account Activity</h3>
                <p className="card-subtitle">
                  Append-only immutable record of your actions from the platform audit trail
                </p>
              </div>
            </div>

            {activity.length === 0 ? (
              <div className="empty-state-box">
                <Activity size={32} className="text-subtle" />
                <p>No recorded account activity yet.</p>
              </div>
            ) : (
              <div className="activity-timeline">
                {activity.map((item) => (
                  <div key={item.id} className="activity-timeline-item">
                    <div className="timeline-marker">
                      <span className="marker-dot" />
                      <span className="marker-line" />
                    </div>
                    <div className="timeline-body">
                      <div className="timeline-header">
                        <span className="activity-desc font-medium">{item.description}</span>
                        <span className="activity-time text-subtle text-xs">
                          {formatDateTime(item.timestamp)}
                        </span>
                      </div>
                      <div className="activity-meta">
                        <span className="meta-tag action">{item.action}</span>
                        <span className="meta-tag resource">{item.resource_type}</span>
                        <span className="meta-tag id font-mono">{item.resource_id}</span>
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </section>
        </div>
      )}

      {/* Modal: Create API Token */}
      {showCreateTokenModal && (
        <div className="modal-backdrop">
          <div className="modal-dialog glass-card">
            <div className="modal-header">
              <h3 className="modal-title">Generate Personal API Token</h3>
              <button
                type="button"
                className="modal-close-btn"
                onClick={() => setShowCreateTokenModal(false)}
                title="Close"
              >
                <X size={18} />
              </button>
            </div>

            <form onSubmit={handleCreateToken} className="modal-form">
              <div className="form-group">
                <label htmlFor="token-name-input">Token Name</label>
                <input
                  id="token-name-input"
                  type="text"
                  placeholder="e.g. training-pipeline, local-cli-tool"
                  className="form-input"
                  value={newTokenName}
                  onChange={(e) => setNewTokenName(e.target.value)}
                  required
                />
              </div>

              <div className="form-group">
                <label htmlFor="token-expiration-select">Expiration</label>
                <select
                  id="token-expiration-select"
                  className="form-select"
                  value={newTokenDays}
                  onChange={(e) => setNewTokenDays(Number(e.target.value))}
                >
                  <option value={7}>7 Days</option>
                  <option value={30}>30 Days (Recommended)</option>
                  <option value={60}>60 Days</option>
                  <option value={90}>90 Days</option>
                  <option value={180}>180 Days</option>
                  <option value={365}>365 Days (Maximum)</option>
                </select>
                <span className="field-hint">
                  Permanent tokens are disallowed per security policy.
                </span>
              </div>

              <div className="form-group">
                <label>Permission Scopes</label>
                <div className="scopes-checklist">
                  {['CREATE_MODEL', 'CREATE_DATASET', 'CREATE_RUN', 'CREATE_EVALUATION'].map((sc) => (
                    <label key={sc} className="scope-checkbox-label">
                      <input
                        type="checkbox"
                        checked={selectedScopes.includes(sc)}
                        onChange={(e) => {
                          if (e.target.checked) {
                            setSelectedScopes([...selectedScopes, sc]);
                          } else {
                            setSelectedScopes(selectedScopes.filter((s) => s !== sc));
                          }
                        }}
                      />
                      <span>{sc}</span>
                    </label>
                  ))}
                </div>
                <span className="field-hint">
                  Scopes are validated server-side and cannot exceed your assigned role ({profile?.role}).
                </span>
              </div>

              <div className="modal-actions">
                <button
                  type="button"
                  className="btn btn-secondary"
                  onClick={() => setShowCreateTokenModal(false)}
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  className="btn btn-primary"
                  disabled={creatingToken || !newTokenName.trim()}
                >
                  {creatingToken ? 'Generating...' : 'Generate Token'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Modal: Token Created Successfully (One-time Reveal) */}
      {createdTokenResult && (
        <div className="modal-backdrop">
          <div className="modal-dialog glass-card token-reveal-dialog">
            <div className="modal-header">
              <div className="modal-title-with-icon">
                <CheckCircle size={22} className="text-success" />
                <h3 className="modal-title">API Token Generated</h3>
              </div>
            </div>

            <div className="token-reveal-body">
              <div className="alert-box warning">
                <AlertTriangle size={18} />
                <div>
                  <strong>Store this secret securely!</strong>
                  <p>
                    This is the only time this token will be displayed. It is encrypted with SHA-256 and cannot be retrieved again.
                  </p>
                </div>
              </div>

              <div className="secret-reveal-box">
                <code className="token-secret-text">{createdTokenResult.token}</code>
                <button
                  type="button"
                  className="btn-copy-token"
                  onClick={() => copyToClipboard(createdTokenResult.token)}
                  title="Copy to clipboard"
                >
                  {copiedToken ? <Check size={18} className="text-success" /> : <Copy size={18} />}
                </button>
              </div>

              <div className="token-meta-summary">
                <div>
                  <span className="meta-label">Name:</span>
                  <span className="meta-val">{createdTokenResult.name}</span>
                </div>
                <div>
                  <span className="meta-label">Expires:</span>
                  <span className="meta-val">
                    {formatDate(createdTokenResult.expires_at)}
                  </span>
                </div>
              </div>

              <div className="modal-actions mt-4">
                <button
                  type="button"
                  className="btn btn-primary"
                  onClick={() => setCreatedTokenResult(null)}
                >
                  I have saved this token securely
                </button>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Confirmation Modal: Terminate Current Session */}
      {confirmTerminateSessionId && (
        <div className="modal-backdrop">
          <div className="modal-dialog glass-card confirmation-dialog">
            <div className="modal-header">
              <h3 className="modal-title">Confirm Sign Out</h3>
            </div>
            <div className="modal-body">
              <p>Are you sure you want to sign out of your current session?</p>
              <p className="text-subtle text-sm mt-1">
                You will need to re-authenticate with your identity provider to access the platform.
              </p>
            </div>
            <div className="modal-actions">
              <button
                type="button"
                className="btn btn-secondary"
                onClick={() => setConfirmTerminateSessionId(null)}
              >
                Cancel
              </button>
              <button
                type="button"
                className="btn btn-danger"
                onClick={() => handleRevokeSession(confirmTerminateSessionId)}
              >
                Sign Out
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Confirmation Modal: Revoke All Tokens */}
      {confirmRevokeAllTokens && (
        <div className="modal-backdrop">
          <div className="modal-dialog glass-card confirmation-dialog">
            <div className="modal-header">
              <h3 className="modal-title text-danger">Revoke All Personal API Tokens</h3>
            </div>
            <div className="modal-body">
              <p>Are you sure you want to revoke all personal API tokens?</p>
              <p className="text-danger text-sm mt-1">
                This action is irreversible. All automation pipelines and programmatic tools will immediately lose access.
              </p>
            </div>
            <div className="modal-actions">
              <button
                type="button"
                className="btn btn-secondary"
                onClick={() => setConfirmRevokeAllTokens(false)}
              >
                Cancel
              </button>
              <button
                type="button"
                className="btn btn-danger"
                onClick={handleRevokeAllTokens}
              >
                Yes, Revoke All Tokens
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Confirmation Modal: Terminate All Sessions */}
      {confirmRevokeAllSessions && (
        <div className="modal-backdrop">
          <div className="modal-dialog glass-card confirmation-dialog">
            <div className="modal-header">
              <h3 className="modal-title text-danger">Terminate All Other Sessions</h3>
            </div>
            <div className="modal-body">
              <p>Are you sure you want to terminate all other active devices?</p>
              <p className="text-subtle text-sm mt-1">
                All other logged-in browsers and devices will be signed out immediately.
              </p>
            </div>
            <div className="modal-actions">
              <button
                type="button"
                className="btn btn-secondary"
                onClick={() => setConfirmRevokeAllSessions(false)}
              >
                Cancel
              </button>
              <button
                type="button"
                className="btn btn-danger"
                onClick={handleRevokeAllSessions}
              >
                Yes, Terminate Other Sessions
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
