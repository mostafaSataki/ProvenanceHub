import React, { useState, useEffect, useMemo } from 'react';
import { createPortal } from 'react-dom';
import { useNavigate } from 'react-router-dom';
import {
  Building2,
  Plus,
  Users,
  FolderKanban,
  ChevronRight,
  UserPlus,
  Pencil,
  Trash2,
  Loader2,
  CheckCircle2,
  AlertCircle,
  AlertTriangle,
  X,
  Search,
  RotateCcw,
  ExternalLink,
  Shield,
} from 'lucide-react';
import { api } from '../services/api';
import type { Team, Project, TeamMember, UserAdminItem } from '../types';
import { CreateTeamModal } from '../components/CreateTeamModal';
import { EditTeamModal } from '../components/EditTeamModal';

interface TeamsPageProps {
  externalSearch?: string;
  embedded?: boolean;
  onOpenCreateExternal?: boolean;
  onResetOpenCreateExternal?: () => void;
}

export const TeamsPage: React.FC<TeamsPageProps> = ({
  externalSearch = '',
  embedded = false,
  onOpenCreateExternal,
  onResetOpenCreateExternal,
}) => {
  const navigate = useNavigate();

  // Core Data State
  const [teams, setTeams] = useState<Team[]>([]);
  const [projects, setProjects] = useState<Project[]>([]);
  const [loading, setLoading] = useState(true);
  const [searchQuery, setSearchQuery] = useState('');

  // Expand / Cache State
  const [expandedTeamId, setExpandedTeamId] = useState<string | null>(null);
  const [teamMembersCache, setTeamMembersCache] = useState<Map<string, TeamMember[]>>(new Map());
  const [loadingTeamMembers, setLoadingTeamMembers] = useState<string | null>(null);

  // Add Member State
  const [addingMemberToTeamId, setAddingMemberToTeamId] = useState<string | null>(null);
  const [availableUsers, setAvailableUsers] = useState<UserAdminItem[]>([]);
  const [loadingUsers, setLoadingUsers] = useState(false);
  const [selectedUserId, setSelectedUserId] = useState('');
  const [selectedRole, setSelectedRole] = useState('MEMBER');
  const [submittingMember, setSubmittingMember] = useState(false);
  const [updatingMemberKey, setUpdatingMemberKey] = useState<string | null>(null);

  // Member Delete State
  const [memberToDelete, setMemberToDelete] = useState<{
    id: string;
    name: string;
    username?: string;
    role: string;
    teamId: string;
    teamName: string;
  } | null>(null);
  const [deletingUserId, setDeletingUserId] = useState<string | null>(null);

  // Team Modals State
  const [isCreateModalOpen, setIsCreateModalOpen] = useState(false);
  const [editingTeam, setEditingTeam] = useState<Team | null>(null);
  const [teamToDelete, setTeamToDelete] = useState<Team | null>(null);
  const [deletingTeam, setDeletingTeam] = useState(false);
  const [teamDeleteError, setTeamDeleteError] = useState<string | null>(null);

  // Notifications
  const [pageSuccess, setPageSuccess] = useState<string | null>(null);
  const [pageError, setPageError] = useState<string | null>(null);

  const showSuccess = (msg: string) => {
    setPageSuccess(msg);
    setTimeout(() => setPageSuccess(null), 3500);
  };

  const showError = (msg: string) => {
    setPageError(msg);
    setTimeout(() => setPageError(null), 4500);
  };

  // Sync external search
  useEffect(() => {
    if (!externalSearch) return;
    let active = true;
    Promise.resolve().then(() => {
      if (active) setSearchQuery(externalSearch);
    });
    return () => {
      active = false;
    };
  }, [externalSearch]);

  // Sync external create trigger
  useEffect(() => {
    if (!onOpenCreateExternal) return;
    let active = true;
    Promise.resolve().then(() => {
      if (!active) return;
      setIsCreateModalOpen(true);
      if (onResetOpenCreateExternal) {
        onResetOpenCreateExternal();
      }
    });
    return () => {
      active = false;
    };
  }, [onOpenCreateExternal, onResetOpenCreateExternal]);

  // Load all initial data
  const loadData = async () => {
    setLoading(true);
    setPageError(null);
    try {
      const [teamsRes, projsRes] = await Promise.all([
        api.getTeams(),
        api.getProjects(),
      ]);
      const fetchedTeams = teamsRes || [];
      setTeams(fetchedTeams);
      setProjects(projsRes || []);

      // Concurrently pre-fetch team members for all teams so badges and metrics load immediately
      if (fetchedTeams.length > 0) {
        const memberEntries = await Promise.all(
          fetchedTeams.map(async (t): Promise<[string, TeamMember[]]> => {
            try {
              const members = await api.getTeamMembers(t.id);
              return [t.id, members];
            } catch {
              return [t.id, []];
            }
          })
        );
        setTeamMembersCache(new Map(memberEntries));
      } else {
        setTeamMembersCache(new Map());
      }
    } catch (err: any) {
      showError(err?.message || 'Failed to load teams catalog.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    let active = true;
    Promise.resolve().then(() => {
      if (active) {
        void loadData();
      }
    });
    return () => {
      active = false;
    };
  }, []);

  // Filtered Teams
  const filteredTeams = useMemo(() => {
    const q = searchQuery.toLowerCase().trim();
    if (!q) return teams;
    return teams.filter(
      (t) =>
        t.name.toLowerCase().includes(q) ||
        (t.description && t.description.toLowerCase().includes(q))
    );
  }, [teams, searchQuery]);

  // Expand / Collapse team and lazy-load members
  const handleExpandTeam = async (teamId: string) => {
    if (expandedTeamId === teamId) {
      setExpandedTeamId(null);
      setAddingMemberToTeamId(null);
      return;
    }
    setExpandedTeamId(teamId);
    setAddingMemberToTeamId(null);

    if (!teamMembersCache.has(teamId)) {
      setLoadingTeamMembers(teamId);
      try {
        const members = await api.getTeamMembers(teamId);
        setTeamMembersCache((prev) => new Map(prev).set(teamId, members));
      } catch {
        setTeamMembersCache((prev) => new Map(prev).set(teamId, []));
      } finally {
        setLoadingTeamMembers(null);
      }
    }
  };

  // Open inline add member form
  const handleOpenAddMember = async (teamId: string) => {
    if (addingMemberToTeamId === teamId) {
      setAddingMemberToTeamId(null);
      return;
    }
    setAddingMemberToTeamId(teamId);
    setSelectedUserId('');
    setSelectedRole('MEMBER');

    if (availableUsers.length === 0) {
      setLoadingUsers(true);
      try {
        const res = await api.listUsers({ limit: 150 });
        setAvailableUsers(res.items || []);
      } catch {
        // ignore fallback
      } finally {
        setLoadingUsers(false);
      }
    }
  };

  // Submit Add or Update Member
  const handleSubmitMember = async (e: React.FormEvent, teamId: string) => {
    e.preventDefault();
    if (!selectedUserId) return;
    setSubmittingMember(true);
    try {
      const isAlreadyMember = (teamMembersCache.get(teamId) || []).some((m) => m.user_id === selectedUserId);
      if (isAlreadyMember) {
        await api.updateTeamMember(teamId, selectedUserId, selectedRole);
        showSuccess('Team member role updated successfully.');
      } else {
        await api.addTeamMember(teamId, {
          user_id: selectedUserId,
          role: selectedRole,
        });
        showSuccess('Member added to team successfully.');
      }
      const refreshed = await api.getTeamMembers(teamId);
      setTeamMembersCache((prev) => new Map(prev).set(teamId, refreshed));
      setAddingMemberToTeamId(null);
    } catch (err: any) {
      showError(err?.message || 'Failed to save team member.');
    } finally {
      setSubmittingMember(false);
    }
  };

  // Inline role update directly from member row
  const handleUpdateMemberRoleInline = async (teamId: string, userId: string, newRole: string) => {
    const key = `${teamId}:${userId}`;
    setUpdatingMemberKey(key);
    try {
      await api.updateTeamMember(teamId, userId, newRole);
      const refreshed = await api.getTeamMembers(teamId);
      setTeamMembersCache((prev) => new Map(prev).set(teamId, refreshed));
      showSuccess(`Role updated to ${newRole}.`);
    } catch (err: any) {
      showError(err?.message || 'Failed to update member role.');
    } finally {
      setUpdatingMemberKey(null);
    }
  };

  // Confirm remove member
  const handleConfirmRemoveMember = async () => {
    if (!memberToDelete) return;
    setDeletingUserId(memberToDelete.id);
    try {
      await api.removeTeamMember(memberToDelete.teamId, memberToDelete.id);
      const refreshed = await api.getTeamMembers(memberToDelete.teamId);
      setTeamMembersCache((prev) => new Map(prev).set(memberToDelete.teamId, refreshed));
      showSuccess(`Member "${memberToDelete.name}" removed from team.`);
      setMemberToDelete(null);
    } catch (err: any) {
      showError(err?.message || 'Failed to remove member.');
    } finally {
      setDeletingUserId(null);
    }
  };

  // Confirm delete team
  const handleConfirmDeleteTeam = async () => {
    if (!teamToDelete) return;
    const pCount = projects.filter((p) => p.team_id === teamToDelete.id).length;
    if (pCount > 0) return;

    setDeletingTeam(true);
    setTeamDeleteError(null);
    try {
      await api.deleteTeam(teamToDelete.id);
      const deletedId = teamToDelete.id;
      const deletedName = teamToDelete.name;
      setTeams((prev) => prev.filter((t) => t.id !== deletedId));
      if (expandedTeamId === deletedId) setExpandedTeamId(null);
      setTeamMembersCache((prev) => {
        const n = new Map(prev);
        n.delete(deletedId);
        return n;
      });
      setTeamToDelete(null);
      showSuccess(`Team "${deletedName}" deleted successfully.`);
    } catch (err: any) {
      setTeamDeleteError(err?.message || 'Failed to delete team.');
    } finally {
      setDeletingTeam(false);
    }
  };

  // Total members calculation
  const totalCachedMembers = useMemo(() => {
    let count = 0;
    teamMembersCache.forEach((m) => {
      count += m.length;
    });
    return count;
  }, [teamMembersCache]);

  return (
    <div className={`teams-page-container ${embedded ? 'embedded' : ''}`}>
      {/* Top Banner / Hero (Only when standalone) */}
      {!embedded && (
        <div className="teams-page-hero glass-panel">
          <div className="teams-page-hero-content">
            <div className="teams-hero-icon">
              <Building2 size={28} />
            </div>
            <div>
              <h1 className="teams-hero-title">Organizational Teams &amp; Workspaces</h1>
              <p className="teams-hero-subtitle">
                Manage multi-tenant team boundaries, assign research scientists, and govern project isolation.
              </p>
            </div>
          </div>

          <div className="teams-page-hero-actions">
            <button
              type="button"
              className="btn btn-secondary"
              onClick={loadData}
              title="Refresh Teams Catalog"
              style={{ display: 'inline-flex', alignItems: 'center', gap: '0.4rem', height: '36px', padding: '0 0.9rem' }}
            >
              <RotateCcw size={14} className={loading ? 'animate-spin' : ''} />
              <span>Refresh</span>
            </button>
            <button
              type="button"
              className="btn btn-primary hf-btn-add-project btn-primary-create"
              onClick={() => setIsCreateModalOpen(true)}
            >
              <Plus size={15} />
              <span>New Team</span>
            </button>
          </div>
        </div>
      )}

      {/* KPI Stats Overview */}
      <div className="users-stats-grid">
        <div className="stat-card">
          <div className="stat-icon-wrapper cyan-bg">
            <Building2 size={20} className="text-cyan" />
          </div>
          <div className="stat-content">
            <span className="stat-label">Total Teams</span>
            <span className="stat-val">{teams.length}</span>
          </div>
        </div>

        <div className="stat-card">
          <div className="stat-icon-wrapper emerald-bg">
            <FolderKanban size={20} className="text-emerald" />
          </div>
          <div className="stat-content">
            <span className="stat-label">Active Projects</span>
            <span className="stat-val">{projects.length}</span>
          </div>
        </div>

        <div className="stat-card">
          <div className="stat-icon-wrapper purple-bg">
            <Users size={20} className="text-purple" />
          </div>
          <div className="stat-content">
            <span className="stat-label">Assigned Members</span>
            <span className="stat-val">{loading ? '...' : totalCachedMembers}</span>
          </div>
        </div>

        <div className="stat-card">
          <div className="stat-icon-wrapper blue-bg">
            <Shield size={20} className="text-blue" />
          </div>
          <div className="stat-content">
            <span className="stat-label">Security Boundaries</span>
            <span className="stat-val">{teams.length}</span>
          </div>
        </div>
      </div>

      {/* Filter Toolbar */}
      <div className="users-toolbar" style={{ margin: '1.25rem 0' }}>
        <div className="search-box-wrapper">
          <Search size={16} className="search-box-icon" />
          <input
            type="text"
            className="search-box-input"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            placeholder="Search teams by name or description..."
          />
          {searchQuery && (
            <button
              type="button"
              className="teams-search-clear"
              onClick={() => setSearchQuery('')}
              style={{ right: '0.85rem' }}
            >
              <X size={14} />
            </button>
          )}
        </div>

        <div className="filters-row">
          <button
            type="button"
            className="btn-refresh"
            onClick={loadData}
            title="Refresh Teams Catalog"
            disabled={loading}
          >
            <RotateCcw size={15} className={loading ? 'animate-spin' : ''} />
          </button>
          {!embedded && (
            <button
              type="button"
              className="btn btn-primary hf-btn-add-project btn-primary-create"
              onClick={() => setIsCreateModalOpen(true)}
              id="btn-create-team-standalone"
            >
              <Plus size={15} />
              <span>Create New Team</span>
            </button>
          )}
        </div>
      </div>

      {/* Notification Toasts */}
      {pageSuccess && (
        <div className="teams-alert-banner success">
          <CheckCircle2 size={16} />
          <span>{pageSuccess}</span>
        </div>
      )}
      {pageError && (
        <div className="teams-alert-banner error">
          <AlertCircle size={16} />
          <span>{pageError}</span>
        </div>
      )}

      {/* Main Teams List Area */}
      {loading ? (
        <div className="loading-state-container glass-panel" style={{ padding: '3.5rem', textAlign: 'center' }}>
          <Loader2 size={32} className="animate-spin" style={{ margin: '0 auto 1rem', color: '#0284c7' }} />
          <p style={{ margin: 0, color: 'var(--text-muted)' }}>Loading organizational teams catalog...</p>
        </div>
      ) : filteredTeams.length === 0 ? (
        <div className="empty-catalog-state glass-panel" style={{ padding: '3.5rem 2rem', textAlign: 'center' }}>
          <Building2 size={48} className="empty-icon" style={{ color: 'var(--text-muted)', margin: '0 auto 1rem' }} />
          <h3 style={{ margin: '0 0 0.5rem', color: 'var(--text-primary)' }}>
            {searchQuery ? 'No teams match your search criteria' : 'No organizational teams defined yet'}
          </h3>
          <p style={{ margin: '0 0 1.5rem', color: 'var(--text-secondary)', fontSize: '0.88rem' }}>
            {searchQuery
              ? 'Try searching with a different term or clear the filter.'
              : 'Define your first team boundary to organize projects, models, datasets, and scientists.'}
          </p>
          {searchQuery ? (
            <button
              type="button"
              className="btn btn-secondary"
              onClick={() => setSearchQuery('')}
            >
              Clear Search Filter
            </button>
          ) : (
            <button
              type="button"
              className="btn btn-primary"
              onClick={() => setIsCreateModalOpen(true)}
            >
              <Plus size={15} /> Create First Team
            </button>
          )}
        </div>
      ) : (
        <div className="teams-cards-list">
          {filteredTeams.map((team) => {
            const isExpanded = expandedTeamId === team.id;
            const teamProjects = projects.filter((p) => p.team_id === team.id);
            const hasCachedMembers = teamMembersCache.has(team.id);
            const members = teamMembersCache.get(team.id) || [];
            const isLoadingMembers = loadingTeamMembers === team.id || (!hasCachedMembers && loading);
            const isAddingMember = addingMemberToTeamId === team.id;

            return (
              <div
                key={team.id}
                className={`team-expand-card ${isExpanded ? 'expanded' : ''}`}
                id={`team-card-${team.id}`}
              >
                {/* Clickable Card Header */}
                <div
                  className="team-card-header"
                  onClick={() => handleExpandTeam(team.id)}
                >
                  <div style={{ display: 'flex', alignItems: 'center', gap: '0.9rem', flex: 1, minWidth: 0 }}>
                    <div className="team-card-avatar">
                      <Building2 size={20} />
                    </div>
                    <div style={{ flex: 1, minWidth: 0 }}>
                      <div style={{ display: 'flex', alignItems: 'center', gap: '0.65rem', flexWrap: 'wrap' }}>
                        <span className="team-card-name">{team.name}</span>
                        <span className="team-card-badge">
                          <Users size={11} /> {isLoadingMembers ? '...' : `${members.length} member${members.length !== 1 ? 's' : ''}`}
                        </span>
                        <span className="team-card-badge">
                          <FolderKanban size={11} /> {teamProjects.length} project{teamProjects.length !== 1 ? 's' : ''}
                        </span>
                      </div>
                      {team.description ? (
                        <span className="team-card-desc" dir="auto">{team.description}</span>
                      ) : (
                        <span className="team-card-desc" style={{ fontStyle: 'italic', opacity: 0.65 }}>
                          No description provided
                        </span>
                      )}
                    </div>
                  </div>

                  <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem' }}>
                    <ChevronRight
                      size={19}
                      className={`team-card-chevron ${isExpanded ? 'rotated' : ''}`}
                    />
                  </div>
                </div>

                {/* Expanded Card Content */}
                {isExpanded && (
                  <div className="team-card-body">
                    {/* Action Bar */}
                    <div className="team-card-actions">
                      <span style={{ fontSize: '0.74rem', color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.05em', fontWeight: 700 }}>
                        Team Members &amp; Scientists ({isLoadingMembers ? '...' : members.length})
                      </span>
                      <div style={{ display: 'flex', gap: '0.45rem', alignItems: 'center' }}>
                        <button
                          type="button"
                          className="btn-inspector-add-member"
                          onClick={(e) => {
                            e.stopPropagation();
                            handleOpenAddMember(team.id);
                          }}
                        >
                          <UserPlus size={12} />
                          <span>{isAddingMember ? 'Cancel' : '+ Add Member'}</span>
                        </button>
                        <button
                          type="button"
                          className="btn-team-edit"
                          onClick={(e) => {
                            e.stopPropagation();
                            setEditingTeam(team);
                          }}
                          title="Edit team name and description"
                        >
                          <Pencil size={11} />
                          <span>Edit Team</span>
                        </button>
                        <button
                          type="button"
                          className="btn-team-delete"
                          onClick={(e) => {
                            e.stopPropagation();
                            setTeamToDelete(team);
                            setTeamDeleteError(null);
                          }}
                          title={teamProjects.length > 0 ? `Cannot delete: ${teamProjects.length} active project(s)` : 'Delete this team'}
                        >
                          <Trash2 size={11} />
                          <span>Delete Team</span>
                        </button>
                      </div>
                    </div>

                    {/* Inline Add Member Form */}
                    {isAddingMember && (
                      <form
                        onSubmit={(e) => handleSubmitMember(e, team.id)}
                        className="team-card-add-form"
                        onClick={(e) => e.stopPropagation()}
                      >
                        {loadingUsers ? (
                          <div style={{ fontSize: '0.76rem', color: 'var(--text-muted)', display: 'flex', alignItems: 'center', gap: '6px', padding: '0.35rem 0' }}>
                            <Loader2 size={13} className="animate-spin" /> Loading users list...
                          </div>
                        ) : (
                          <>
                            <div style={{ display: 'grid', gridTemplateColumns: '1fr 130px', gap: '0.5rem' }}>
                              <div>
                                <label style={{ display: 'block', fontSize: '0.68rem', color: 'var(--text-muted)', marginBottom: '2px', fontWeight: 600 }}>
                                  Select User:
                                </label>
                                <select
                                  value={selectedUserId}
                                  onChange={(e) => {
                                    const uid = e.target.value;
                                    setSelectedUserId(uid);
                                    const existingMember = members.find((m) => m.user_id === uid);
                                    if (existingMember) {
                                      setSelectedRole(existingMember.role);
                                    }
                                  }}
                                  className="team-tab-select"
                                >
                                  <option value="">— Choose a user to assign —</option>
                                  {availableUsers.map((u) => {
                                    const existingMember = members.find((m) => m.user_id === u.id);
                                    return (
                                      <option key={u.id} value={u.id}>
                                        {u.full_name ? `${u.full_name} (@${u.username})` : `@${u.username}`}
                                        {existingMember ? ` (current role: ${existingMember.role})` : ''}
                                      </option>
                                    );
                                  })}
                                </select>
                              </div>
                              <div>
                                <label style={{ display: 'block', fontSize: '0.68rem', color: 'var(--text-muted)', marginBottom: '2px', fontWeight: 600 }}>
                                  Role:
                                </label>
                                <select
                                  value={selectedRole}
                                  onChange={(e) => setSelectedRole(e.target.value)}
                                  className="team-tab-select"
                                >
                                  <option value="MEMBER">MEMBER</option>
                                  <option value="LEAD">LEAD</option>
                                  <option value="OWNER">OWNER</option>
                                  <option value="VIEWER">VIEWER</option>
                                </select>
                              </div>
                            </div>
                            <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '0.45rem', marginTop: '0.35rem' }}>
                              <button
                                type="button"
                                className="btn btn-secondary"
                                style={{ fontSize: '0.74rem', padding: '0.25rem 0.65rem' }}
                                onClick={() => setAddingMemberToTeamId(null)}
                              >
                                Cancel
                              </button>
                              <button
                                type="submit"
                                disabled={submittingMember || !selectedUserId}
                                style={{
                                  fontSize: '0.74rem',
                                  padding: '0.25rem 0.8rem',
                                  background: '#0284c7',
                                  border: 'none',
                                  color: '#fff',
                                  borderRadius: '6px',
                                  fontWeight: 600,
                                  cursor: submittingMember || !selectedUserId ? 'not-allowed' : 'pointer',
                                  display: 'inline-flex',
                                  alignItems: 'center',
                                  gap: '4px',
                                }}
                              >
                                {submittingMember ? <Loader2 size={12} className="animate-spin" /> : <Plus size={12} />}
                                <span>{members.some((m) => m.user_id === selectedUserId) ? 'Update Role' : 'Add Member'}</span>
                              </button>
                            </div>
                          </>
                        )}
                      </form>
                    )}

                    {/* Members List Grid */}
                    {isLoadingMembers ? (
                      <div style={{ padding: '1.25rem', textAlign: 'center', color: 'var(--text-muted)', fontSize: '0.8rem' }}>
                        <Loader2 size={18} className="animate-spin" style={{ margin: '0 auto 0.4rem' }} />
                        <p style={{ margin: 0 }}>Loading team members...</p>
                      </div>
                    ) : members.length === 0 ? (
                      <div style={{ padding: '1.25rem', textAlign: 'center', color: 'var(--text-muted)', fontSize: '0.82rem', fontStyle: 'italic' }}>
                        No members assigned to this team boundary yet.
                      </div>
                    ) : (
                      <div className="team-members-grid">
                        {members.map((m) => (
                          <div key={m.user_id} className="team-member-row">
                            <div style={{ display: 'flex', alignItems: 'center', gap: '0.65rem' }}>
                              <div
                                className="team-member-avatar"
                                style={{
                                  background: m.role === 'OWNER' ? 'rgba(14, 165, 233, 0.2)' : 'rgba(99, 102, 241, 0.2)',
                                  color: m.role === 'OWNER' ? '#0284c7' : '#6366f1',
                                }}
                              >
                                {(m.username || 'U')[0].toUpperCase()}
                              </div>
                              <div>
                                <span className="team-member-name">{m.full_name || m.username}</span>
                                {m.full_name && m.username && (
                                  <span className="team-member-username">@{m.username}</span>
                                )}
                              </div>
                            </div>
                            <div style={{ display: 'flex', alignItems: 'center', gap: '0.45rem' }}>
                              <select
                                value={m.role}
                                disabled={updatingMemberKey === `${team.id}:${m.user_id}`}
                                onChange={(e) => {
                                  e.stopPropagation();
                                  handleUpdateMemberRoleInline(team.id, m.user_id, e.target.value);
                                }}
                                onClick={(e) => e.stopPropagation()}
                                className={`team-role-select ${m.role.toLowerCase()}`}
                                title={`Change role of ${m.username || 'member'}`}
                                style={{
                                  fontSize: '0.74rem',
                                  fontWeight: 600,
                                  padding: '3px 8px',
                                  borderRadius: '5px',
                                  border: '1px solid var(--border-subtle, rgba(255, 255, 255, 0.15))',
                                  background: 'var(--bg-card, #1e293b)',
                                  color: m.role === 'OWNER' ? '#38bdf8' : m.role === 'LEAD' ? '#a855f7' : '#94a3b8',
                                  cursor: updatingMemberKey === `${team.id}:${m.user_id}` ? 'wait' : 'pointer',
                                }}
                              >
                                <option value="MEMBER">MEMBER</option>
                                <option value="LEAD">LEAD</option>
                                <option value="OWNER">OWNER</option>
                                <option value="VIEWER">VIEWER</option>
                              </select>
                              <button
                                type="button"
                                className="btn-team-remove-member"
                                onClick={(e) => {
                                  e.stopPropagation();
                                  setMemberToDelete({
                                    id: m.user_id,
                                    name: m.full_name || m.username || m.user_id,
                                    username: m.username || undefined,
                                    role: m.role,
                                    teamId: team.id,
                                    teamName: team.name,
                                  });
                                }}
                                disabled={deletingUserId === m.user_id}
                                title={`Remove ${m.username || 'member'} from team`}
                              >
                                {deletingUserId === m.user_id ? (
                                  <Loader2 size={13} className="animate-spin" />
                                ) : (
                                  <Trash2 size={13} />
                                )}
                              </button>
                            </div>
                          </div>
                        ))}
                      </div>
                    )}

                    {/* Team Projects Preview */}
                    {teamProjects.length > 0 && (
                      <div className="team-projects-section">
                        <span className="team-projects-title">
                          Bound Projects ({teamProjects.length})
                        </span>
                        <div className="team-projects-chips">
                          {teamProjects.map((p) => (
                            <span
                              key={p.id}
                              className="team-project-chip"
                              onClick={(e) => {
                                e.stopPropagation();
                                navigate(`/projects?team=${team.id}`);
                              }}
                              title={`View ${p.name} in Projects`}
                            >
                              <FolderKanban size={12} color="#0284c7" />
                              <span>{p.name}</span>
                              <ExternalLink size={10} style={{ opacity: 0.6 }} />
                            </span>
                          ))}
                        </div>
                      </div>
                    )}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}

      {/* GUI Team Creator Modal */}
      <CreateTeamModal
        isOpen={isCreateModalOpen}
        onClose={() => setIsCreateModalOpen(false)}
        onTeamCreated={async (newTeam) => {
          setTeams((prev) => [newTeam, ...prev]);
          showSuccess(`Team "${newTeam.name}" created successfully.`);
          try {
            const members = await api.getTeamMembers(newTeam.id);
            setTeamMembersCache((prev) => new Map(prev).set(newTeam.id, members));
          } catch {
            setTeamMembersCache((prev) => new Map(prev).set(newTeam.id, []));
          }
        }}
      />

      {/* GUI Specific Team Editor Modal */}
      <EditTeamModal
        isOpen={Boolean(editingTeam)}
        onClose={() => setEditingTeam(null)}
        team={editingTeam}
        onTeamUpdated={(updatedTeam) => {
          setTeams((prev) => prev.map((t) => (t.id === updatedTeam.id ? updatedTeam : t)));
          showSuccess(`Team "${updatedTeam.name}" updated successfully.`);
        }}
      />

      {/* Custom Confirmation Modal Dialog for Removing Team Member */}
      {memberToDelete &&
        createPortal(
          <div
            className="modal-backdrop"
            onClick={() => !deletingUserId && setMemberToDelete(null)}
            style={{
              position: 'fixed',
              inset: 0,
              backgroundColor: 'rgba(3, 7, 18, 0.82)',
              backdropFilter: 'blur(8px)',
              WebkitBackdropFilter: 'blur(8px)',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              zIndex: 10025,
              padding: '1.25rem',
            }}
          >
            <div
              className="glass-panel modal-confirm-delete-member"
              onClick={(e) => e.stopPropagation()}
              style={{
                width: '100%',
                maxWidth: '460px',
                borderRadius: '14px',
                overflow: 'hidden',
                animation: 'fadeInScale 0.18s ease-out',
                position: 'relative',
              }}
            >
              {/* Header */}
              <div
                style={{
                  padding: '1.15rem 1.35rem',
                  borderBottom: '1px solid var(--border-subtle, rgba(255, 255, 255, 0.08))',
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'space-between',
                  background: 'rgba(239, 68, 68, 0.08)',
                }}
              >
                <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem' }}>
                  <div
                    style={{
                      width: '38px',
                      height: '38px',
                      borderRadius: '10px',
                      background: 'rgba(239, 68, 68, 0.18)',
                      border: '1px solid rgba(239, 68, 68, 0.35)',
                      display: 'flex',
                      alignItems: 'center',
                      justifyContent: 'center',
                      color: '#ef4444',
                    }}
                  >
                    <Trash2 size={20} />
                  </div>
                  <div>
                    <h3 style={{ margin: 0, fontSize: '1.05rem', fontWeight: 700, color: 'var(--text-primary)' }}>
                      Remove Team Member
                    </h3>
                    <span style={{ fontSize: '0.74rem', color: 'var(--text-muted)' }}>
                      Revoke access from &ldquo;{memberToDelete.teamName}&rdquo;
                    </span>
                  </div>
                </div>
                <button
                  type="button"
                  className="btn-icon"
                  onClick={() => !deletingUserId && setMemberToDelete(null)}
                  style={{ background: 'transparent', border: 'none', color: 'var(--text-muted)', cursor: 'pointer' }}
                >
                  <X size={17} />
                </button>
              </div>

              {/* Body */}
              <div style={{ padding: '1.25rem 1.35rem', display: 'flex', flexDirection: 'column', gap: '0.9rem' }}>
                <p style={{ margin: 0, fontSize: '0.84rem', color: 'var(--text-primary)', lineHeight: 1.55 }}>
                  Are you sure you want to remove <strong>{memberToDelete.name}</strong> from team <strong>&ldquo;{memberToDelete.teamName}&rdquo;</strong>?
                </p>
                <div
                  style={{
                    fontSize: '0.77rem',
                    color: '#94a3b8',
                    background: 'rgba(255, 255, 255, 0.03)',
                    border: '1px dashed var(--border-subtle, rgba(255, 255, 255, 0.12))',
                    borderRadius: '8px',
                    padding: '0.65rem 0.85rem',
                    lineHeight: 1.55,
                  }}
                >
                  ⚠️ <strong>Warning:</strong> Removing this member will revoke their access to all project assets, models, and datasets within this team boundary.
                </div>
              </div>

              {/* Footer */}
              <div
                style={{
                  padding: '0.9rem 1.35rem',
                  borderTop: '1px solid var(--border-subtle, rgba(255, 255, 255, 0.08))',
                  background: 'rgba(255, 255, 255, 0.015)',
                  display: 'flex',
                  justifyContent: 'flex-end',
                  gap: '0.65rem',
                }}
              >
                <button
                  type="button"
                  onClick={() => setMemberToDelete(null)}
                  disabled={!!deletingUserId}
                  className="btn btn-secondary"
                  style={{ padding: '0.45rem 1rem', fontSize: '0.82rem', borderRadius: '7px', cursor: deletingUserId ? 'not-allowed' : 'pointer' }}
                >
                  Cancel
                </button>
                <button
                  type="button"
                  onClick={handleConfirmRemoveMember}
                  disabled={!!deletingUserId}
                  style={{
                    padding: '0.45rem 1.15rem',
                    fontSize: '0.82rem',
                    borderRadius: '7px',
                    background: '#ef4444',
                    border: 'none',
                    color: '#ffffff',
                    fontWeight: 600,
                    cursor: deletingUserId ? 'not-allowed' : 'pointer',
                    display: 'inline-flex',
                    alignItems: 'center',
                    gap: '0.45rem',
                    boxShadow: '0 2px 10px rgba(239, 68, 68, 0.35)',
                  }}
                >
                  {deletingUserId ? (
                    <>
                      <Loader2 size={14} className="animate-spin" />
                      <span>Removing...</span>
                    </>
                  ) : (
                    <>
                      <Trash2 size={14} />
                      <span>Yes, Remove Member</span>
                    </>
                  )}
                </button>
              </div>
            </div>
          </div>,
          document.body
        )}

      {/* Custom Confirmation Modal Dialog for Deleting Team */}
      {teamToDelete && (() => {
        const pCount = projects.filter((p) => p.team_id === teamToDelete.id).length;
        return createPortal(
          <div
            className="modal-backdrop"
            onClick={() => !deletingTeam && setTeamToDelete(null)}
            style={{
              position: 'fixed',
              inset: 0,
              backgroundColor: 'rgba(3, 7, 18, 0.82)',
              backdropFilter: 'blur(8px)',
              WebkitBackdropFilter: 'blur(8px)',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              zIndex: 10025,
              padding: '1.25rem',
            }}
          >
            <div
              className="glass-panel modal-confirm-delete-member"
              onClick={(e) => e.stopPropagation()}
              style={{
                width: '100%',
                maxWidth: '460px',
                borderRadius: '14px',
                overflow: 'hidden',
                animation: 'fadeInScale 0.18s ease-out',
                position: 'relative',
              }}
            >
              {/* Header */}
              <div
                style={{
                  padding: '1.15rem 1.35rem',
                  borderBottom: '1px solid var(--border-subtle, rgba(255, 255, 255, 0.08))',
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'space-between',
                  background: pCount > 0 ? 'rgba(234, 179, 8, 0.06)' : 'rgba(239, 68, 68, 0.08)',
                }}
              >
                <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem' }}>
                  <div
                    style={{
                      width: '38px',
                      height: '38px',
                      borderRadius: '10px',
                      background: pCount > 0 ? 'rgba(234, 179, 8, 0.15)' : 'rgba(239, 68, 68, 0.18)',
                      border: pCount > 0 ? '1px solid rgba(234, 179, 8, 0.35)' : '1px solid rgba(239, 68, 68, 0.35)',
                      display: 'flex',
                      alignItems: 'center',
                      justifyContent: 'center',
                      color: pCount > 0 ? '#eab308' : '#ef4444',
                    }}
                  >
                    {pCount > 0 ? <AlertTriangle size={20} /> : <Trash2 size={20} />}
                  </div>
                  <div>
                    <h3 style={{ margin: 0, fontSize: '1.05rem', fontWeight: 700, color: 'var(--text-primary)' }}>
                      {pCount > 0 ? 'Cannot Delete Team' : 'Delete Team'}
                    </h3>
                    <span style={{ fontSize: '0.74rem', color: 'var(--text-muted)' }}>
                      {pCount > 0 ? 'Active project dependencies found' : 'Permanent team boundary removal'}
                    </span>
                  </div>
                </div>
                <button
                  type="button"
                  className="btn-icon"
                  onClick={() => !deletingTeam && setTeamToDelete(null)}
                  style={{ background: 'transparent', border: 'none', color: 'var(--text-muted)', cursor: 'pointer' }}
                >
                  <X size={17} />
                </button>
              </div>

              {/* Body */}
              <div style={{ padding: '1.25rem 1.35rem', display: 'flex', flexDirection: 'column', gap: '0.9rem' }}>
                {teamDeleteError && (
                  <div style={{ fontSize: '0.78rem', color: '#ef4444', background: 'rgba(239, 68, 68, 0.1)', border: '1px solid rgba(239, 68, 68, 0.25)', padding: '0.5rem 0.75rem', borderRadius: '8px', display: 'flex', alignItems: 'center', gap: '6px' }}>
                    <AlertCircle size={14} /> {teamDeleteError}
                  </div>
                )}

                {pCount > 0 ? (
                  <>
                    <div
                      style={{
                        padding: '0.85rem',
                        borderRadius: '8px',
                        background: 'rgba(234, 179, 8, 0.08)',
                        border: '1px solid rgba(234, 179, 8, 0.25)',
                        fontSize: '0.82rem',
                        color: 'var(--text-primary)',
                        lineHeight: 1.55,
                      }}
                    >
                      Team <strong>&ldquo;{teamToDelete.name}&rdquo;</strong> contains <strong>{pCount}</strong> active project boundary{pCount > 1 ? 'ies' : ''}.
                    </div>
                    <p style={{ margin: 0, fontSize: '0.78rem', color: 'var(--text-secondary)', lineHeight: 1.55 }}>
                      To preserve platform governance and prevent orphaned models and datasets, teams with active projects cannot be deleted. Please delete or reassign its projects first.
                    </p>
                  </>
                ) : (
                  <>
                    <p style={{ margin: 0, fontSize: '0.84rem', color: 'var(--text-primary)', lineHeight: 1.55 }}>
                      Are you sure you want to permanently delete <strong>&ldquo;{teamToDelete.name}&rdquo;</strong>?
                    </p>
                    <div
                      style={{
                        fontSize: '0.77rem',
                        color: '#94a3b8',
                        background: 'rgba(255, 255, 255, 0.03)',
                        border: '1px dashed var(--border-subtle, rgba(255, 255, 255, 0.12))',
                        borderRadius: '8px',
                        padding: '0.65rem 0.85rem',
                        lineHeight: 1.55,
                      }}
                    >
                      ⚠️ <strong>Warning:</strong> All team memberships, access boundaries, and settings will be permanently deleted. This action cannot be undone.
                    </div>
                  </>
                )}
              </div>

              {/* Footer */}
              <div
                style={{
                  padding: '0.9rem 1.35rem',
                  borderTop: '1px solid var(--border-subtle, rgba(255, 255, 255, 0.08))',
                  background: 'rgba(255, 255, 255, 0.015)',
                  display: 'flex',
                  justifyContent: 'flex-end',
                  gap: '0.65rem',
                }}
              >
                {pCount > 0 ? (
                  <button
                    type="button"
                    onClick={() => setTeamToDelete(null)}
                    className="btn btn-secondary"
                    style={{ padding: '0.45rem 1.1rem', fontSize: '0.82rem', borderRadius: '7px' }}
                  >
                    Close
                  </button>
                ) : (
                  <>
                    <button
                      type="button"
                      onClick={() => setTeamToDelete(null)}
                      disabled={deletingTeam}
                      className="btn btn-secondary"
                      style={{ padding: '0.45rem 1rem', fontSize: '0.82rem', borderRadius: '7px', cursor: deletingTeam ? 'not-allowed' : 'pointer' }}
                    >
                      Cancel
                    </button>
                    <button
                      type="button"
                      onClick={handleConfirmDeleteTeam}
                      disabled={deletingTeam}
                      style={{
                        padding: '0.45rem 1.15rem',
                        fontSize: '0.82rem',
                        borderRadius: '7px',
                        background: '#ef4444',
                        border: 'none',
                        color: '#ffffff',
                        fontWeight: 600,
                        cursor: deletingTeam ? 'not-allowed' : 'pointer',
                        display: 'inline-flex',
                        alignItems: 'center',
                        gap: '0.45rem',
                        boxShadow: '0 2px 10px rgba(239, 68, 68, 0.35)',
                      }}
                    >
                      {deletingTeam ? (
                        <>
                          <Loader2 size={14} className="animate-spin" />
                          <span>Deleting...</span>
                        </>
                      ) : (
                        <>
                          <Trash2 size={14} />
                          <span>Yes, Delete Team</span>
                        </>
                      )}
                    </button>
                  </>
                )}
              </div>
            </div>
          </div>,
          document.body
        );
      })()}
    </div>
  );
};
