import React, { useState, useEffect, useMemo } from 'react';
import { createPortal } from 'react-dom';
import {
  Building2,
  X,
  Plus,
  Search,
  Edit2,
  Trash2,
  Check,
  AlertCircle,
  Loader2,
  FolderKanban,
  CheckCircle2,
} from 'lucide-react';
import { api } from '../services/api';
import type { Team, Project } from '../types';

interface ManageTeamsModalProps {
  isOpen: boolean;
  onClose: () => void;
  onTeamsChanged?: (updatedTeams: Team[]) => void;
  projects?: Project[];
}

export const ManageTeamsModal: React.FC<ManageTeamsModalProps> = ({
  isOpen,
  onClose,
  onTeamsChanged,
  projects = [],
}) => {
  const [teams, setTeams] = useState<Team[]>([]);
  const [loading, setLoading] = useState(true);
  const [searchQuery, setSearchQuery] = useState('');

  // Creation state
  const [isCreating, setIsCreating] = useState(false);
  const [newTeamName, setNewTeamName] = useState('');
  const [newTeamDesc, setNewTeamDesc] = useState('');
  const [submittingCreate, setSubmittingCreate] = useState(false);

  // Edit state
  const [editingTeamId, setEditingTeamId] = useState<string | null>(null);
  const [editName, setEditName] = useState('');
  const [editDesc, setEditDesc] = useState('');
  const [submittingEdit, setSubmittingEdit] = useState(false);

  // Delete state
  const [deletingTeamId, setDeletingTeamId] = useState<string | null>(null);
  const [confirmDeleteId, setConfirmDeleteId] = useState<string | null>(null);

  // Status & notifications
  const [actionError, setActionError] = useState<string | null>(null);
  const [actionSuccess, setActionSuccess] = useState<string | null>(null);

  const loadTeams = async () => {
    setLoading(true);
    setActionError(null);
    try {
      const items = await api.getTeams();
      setTeams(items);
    } catch (err: any) {
      setActionError(err?.message || 'Failed to load teams');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (!isOpen) return;
    let active = true;
    Promise.resolve().then(() => {
      if (!active) return;
      void loadTeams();
      setIsCreating(false);
      setEditingTeamId(null);
      setConfirmDeleteId(null);
      setActionError(null);
      setActionSuccess(null);
    });
    return () => {
      active = false;
    };
  }, [isOpen]);

  const showSuccess = (msg: string) => {
    setActionSuccess(msg);
    setTimeout(() => setActionSuccess(null), 3000);
  };

  // Map of project counts per team
  const projectCountByTeam = useMemo(() => {
    const map = new Map<string, number>();
    projects.forEach((p) => {
      map.set(p.team_id, (map.get(p.team_id) || 0) + 1);
    });
    return map;
  }, [projects]);

  // Filtered teams by search
  const filteredTeams = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    if (!q) return teams;
    return teams.filter(
      (t) =>
        t.name.toLowerCase().includes(q) ||
        (t.description && t.description.toLowerCase().includes(q))
    );
  }, [teams, searchQuery]);

  // Handle Create Team
  const handleCreateTeam = async (e: React.FormEvent) => {
    e.preventDefault();
    const name = newTeamName.trim();
    if (!name) return;

    setSubmittingCreate(true);
    setActionError(null);

    try {
      const created = await api.createTeam({
        name,
        description: newTeamDesc.trim() || undefined,
      });
      const updated = [...teams, created];
      setTeams(updated);
      onTeamsChanged?.(updated);
      setNewTeamName('');
      setNewTeamDesc('');
      setIsCreating(false);
      showSuccess(`Team "${created.name}" created successfully.`);
    } catch (err: any) {
      setActionError(err?.message || 'Failed to create team.');
    } finally {
      setSubmittingCreate(false);
    }
  };

  // Start editing
  const handleStartEdit = (t: Team) => {
    setEditingTeamId(t.id);
    setEditName(t.name);
    setEditDesc(t.description || '');
    setActionError(null);
    setConfirmDeleteId(null);
  };

  // Cancel editing
  const handleCancelEdit = () => {
    setEditingTeamId(null);
    setEditName('');
    setEditDesc('');
  };

  // Save Edit
  const handleSaveEdit = async (teamId: string) => {
    const name = editName.trim();
    if (!name) {
      setActionError('Team name cannot be empty.');
      return;
    }

    setSubmittingEdit(true);
    setActionError(null);

    try {
      const updated = await api.updateTeam(teamId, {
        name,
        description: editDesc.trim() || null,
      });
      const newTeams = teams.map((t) => (t.id === teamId ? updated : t));
      setTeams(newTeams);
      onTeamsChanged?.(newTeams);
      setEditingTeamId(null);
      showSuccess(`Team "${updated.name}" updated successfully.`);
    } catch (err: any) {
      setActionError(err?.message || 'Failed to update team.');
    } finally {
      setSubmittingEdit(false);
    }
  };

  // Handle Delete
  const handleDeleteTeam = async (team: Team) => {
    const pCount = projectCountByTeam.get(team.id) || 0;
    if (pCount > 0) {
      setActionError(
        `Cannot delete team "${team.name}": It has ${pCount} active project boundary/boundaries. Delete or reassign projects first.`
      );
      setConfirmDeleteId(null);
      return;
    }

    setDeletingTeamId(team.id);
    setActionError(null);

    try {
      await api.deleteTeam(team.id);
      const newTeams = teams.filter((t) => t.id !== team.id);
      setTeams(newTeams);
      onTeamsChanged?.(newTeams);
      setConfirmDeleteId(null);
      showSuccess(`Team "${team.name}" deleted successfully.`);
    } catch (err: any) {
      setActionError(err?.message || 'Failed to delete team.');
    } finally {
      setDeletingTeamId(null);
    }
  };

  if (!isOpen) return null;

  return createPortal(
    <div
      className="modal-backdrop"
      onClick={onClose}
      style={{
        position: 'fixed',
        inset: 0,
        backgroundColor: 'rgba(3, 7, 18, 0.82)',
        backdropFilter: 'blur(8px)',
        WebkitBackdropFilter: 'blur(8px)',
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        zIndex: 10005,
        padding: '1.25rem',
      }}
    >
      <div
        className="glass-panel"
        onClick={(e) => e.stopPropagation()}
        style={{
          width: '100%',
          maxWidth: '720px',
          maxHeight: '88vh',
          background: 'var(--bg-surface, #0d1322)',
          border: '1px solid rgba(255, 255, 255, 0.12)',
          borderRadius: '14px',
          boxShadow: '0 24px 48px rgba(0, 0, 0, 0.55), 0 0 0 1px rgba(56, 189, 248, 0.12)',
          display: 'flex',
          flexDirection: 'column',
          overflow: 'hidden',
          animation: 'fadeInScale 0.18s ease-out',
        }}
      >
        {/* Header */}
        <div
          style={{
            padding: '1.15rem 1.4rem',
            borderBottom: '1px solid rgba(255, 255, 255, 0.08)',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            background: 'rgba(255, 255, 255, 0.02)',
          }}
        >
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.65rem' }}>
            <div
              style={{
                width: '36px',
                height: '36px',
                borderRadius: '9px',
                background: 'rgba(56, 189, 248, 0.12)',
                border: '1px solid rgba(56, 189, 248, 0.25)',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
                color: '#38bdf8',
              }}
            >
              <Building2 size={19} />
            </div>
            <div>
              <h3 style={{ margin: 0, fontSize: '1.15rem', color: 'var(--text-primary)', fontWeight: 700 }}>
                Manage Organizational Teams
              </h3>
              <span style={{ fontSize: '0.74rem', color: '#64748b' }}>
                {teams.length} organizational unit(s) registered
              </span>
            </div>
          </div>
          <button
            type="button"
            className="btn-icon"
            onClick={onClose}
            title="Close"
            style={{
              background: 'transparent',
              border: 'none',
              color: '#94a3b8',
              cursor: 'pointer',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              padding: '4px',
              borderRadius: '6px',
            }}
          >
            <X size={18} />
          </button>
        </div>

        {/* Controls & Search Bar */}
        <div
          style={{
            padding: '0.9rem 1.4rem',
            borderBottom: '1px solid rgba(255, 255, 255, 0.06)',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            gap: '0.85rem',
            flexWrap: 'wrap',
          }}
        >
          <div
            style={{
              position: 'relative',
              flex: 1,
              minWidth: '220px',
              display: 'flex',
              alignItems: 'center',
            }}
          >
            <Search
              size={14}
              style={{ position: 'absolute', left: '0.75rem', color: '#64748b', pointerEvents: 'none' }}
            />
            <input
              type="text"
              placeholder="Search teams by name..."
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              style={{
                width: '100%',
                boxSizing: 'border-box',
                background: 'var(--bg-surface, #070b14)',
                border: '1px solid var(--border-medium)',
                borderRadius: '8px',
                padding: '0.45rem 1.8rem 0.45rem 2.2rem',
                color: 'var(--text-primary)',
                fontSize: '0.82rem',
                outline: 'none',
              }}
            />
            {searchQuery && (
              <button
                type="button"
                onClick={() => setSearchQuery('')}
                style={{
                  position: 'absolute',
                  right: '0.5rem',
                  background: 'transparent',
                  border: 'none',
                  color: '#64748b',
                  cursor: 'pointer',
                  fontSize: '0.8rem',
                }}
              >
                ✕
              </button>
            )}
          </div>

          <button
            type="button"
            className="btn btn-primary"
            onClick={() => {
              setIsCreating(!isCreating);
              setActionError(null);
            }}
            id="btn-manage-toggle-create"
            style={{
              height: '34px',
              padding: '0 0.95rem',
              borderRadius: '8px',
              fontSize: '0.8rem',
              fontWeight: 600,
              display: 'inline-flex',
              alignItems: 'center',
              gap: '0.35rem',
              background: '#2563eb',
              border: 'none',
              color: '#ffffff',
              cursor: 'pointer',
            }}
          >
            <Plus size={14} />
            <span>{isCreating ? 'Cancel' : 'New Team'}</span>
          </button>
        </div>

        {/* Notifications Ribbon */}
        {actionError && (
          <div
            style={{
              margin: '0.75rem 1.4rem 0 1.4rem',
              padding: '0.65rem 0.85rem',
              borderRadius: '8px',
              background: 'rgba(239, 68, 68, 0.15)',
              border: '1px solid rgba(239, 68, 68, 0.35)',
              display: 'flex',
              alignItems: 'center',
              gap: '0.5rem',
              color: '#fca5a5',
              fontSize: '0.8rem',
            }}
          >
            <AlertCircle size={15} style={{ flexShrink: 0 }} />
            <span>{actionError}</span>
          </div>
        )}

        {actionSuccess && (
          <div
            style={{
              margin: '0.75rem 1.4rem 0 1.4rem',
              padding: '0.65rem 0.85rem',
              borderRadius: '8px',
              background: 'rgba(16, 185, 129, 0.15)',
              border: '1px solid rgba(16, 185, 129, 0.35)',
              display: 'flex',
              alignItems: 'center',
              gap: '0.5rem',
              color: '#6ee7b7',
              fontSize: '0.8rem',
            }}
          >
            <CheckCircle2 size={15} style={{ flexShrink: 0 }} />
            <span>{actionSuccess}</span>
          </div>
        )}

        {/* Collapsible New Team Form */}
        {isCreating && (
          <form
            onSubmit={handleCreateTeam}
            style={{
              margin: '0.85rem 1.4rem 0 1.4rem',
              padding: '1rem',
              background: 'rgba(37, 99, 235, 0.08)',
              border: '1px solid rgba(37, 99, 235, 0.25)',
              borderRadius: '10px',
              display: 'flex',
              flexDirection: 'column',
              gap: '0.75rem',
            }}
          >
            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
              <span style={{ fontSize: '0.84rem', fontWeight: 700, color: '#60a5fa' }}>
                Define New Team
              </span>
              <button
                type="button"
                onClick={() => setIsCreating(false)}
                style={{
                  background: 'transparent',
                  border: 'none',
                  color: '#64748b',
                  cursor: 'pointer',
                  fontSize: '0.75rem',
                }}
              >
                ✕ Cancel
              </button>
            </div>

            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '0.75rem' }}>
              <div>
                <label style={{ fontSize: '0.76rem', color: '#94a3b8', display: 'block', marginBottom: '0.25rem' }}>
                  Team Name <span className="required-star">*</span>
                </label>
                <input
                  type="text"
                  required
                  placeholder="e.g. Vision Research, Data Platform"
                  value={newTeamName}
                  onChange={(e) => setNewTeamName(e.target.value)}
                  autoFocus
                  style={{
                    width: '100%',
                    boxSizing: 'border-box',
                    background: '#070b14',
                    border: '1px solid rgba(255, 255, 255, 0.12)',
                    borderRadius: '6px',
                    padding: '0.45rem 0.65rem',
                    color: '#ffffff',
                    fontSize: '0.82rem',
                    outline: 'none',
                  }}
                />
              </div>
              <div>
                <label style={{ fontSize: '0.76rem', color: '#94a3b8', display: 'block', marginBottom: '0.25rem' }}>
                  Description
                </label>
                <input
                  type="text"
                  placeholder="Optional mission or domain scope..."
                  value={newTeamDesc}
                  onChange={(e) => setNewTeamDesc(e.target.value)}
                  style={{
                    width: '100%',
                    boxSizing: 'border-box',
                    background: '#070b14',
                    border: '1px solid rgba(255, 255, 255, 0.12)',
                    borderRadius: '6px',
                    padding: '0.45rem 0.65rem',
                    color: '#ffffff',
                    fontSize: '0.82rem',
                    outline: 'none',
                  }}
                />
              </div>
            </div>

            <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '0.5rem', marginTop: '0.25rem' }}>
              <button
                type="submit"
                className="btn btn-primary"
                disabled={submittingCreate || !newTeamName.trim()}
                style={{
                  height: '32px',
                  padding: '0 0.85rem',
                  borderRadius: '6px',
                  fontSize: '0.78rem',
                  fontWeight: 600,
                  background: '#2563eb',
                  border: 'none',
                  color: '#ffffff',
                  cursor: submittingCreate ? 'not-allowed' : 'pointer',
                  display: 'inline-flex',
                  alignItems: 'center',
                  gap: '0.35rem',
                }}
              >
                {submittingCreate ? (
                  <>
                    <Loader2 size={13} className="spin" />
                    <span>Saving...</span>
                  </>
                ) : (
                  <>
                    <Check size={13} />
                    <span>Create Team</span>
                  </>
                )}
              </button>
            </div>
          </form>
        )}

        {/* Teams List Area */}
        <div
          style={{
            flex: 1,
            overflowY: 'auto',
            padding: '1rem 1.4rem',
            display: 'flex',
            flexDirection: 'column',
            gap: '0.75rem',
            maxHeight: '480px',
          }}
        >
          {loading ? (
            <div style={{ padding: '2.5rem', textAlign: 'center', color: '#94a3b8' }}>
              <Loader2 size={24} className="spin" style={{ margin: '0 auto 0.5rem auto' }} />
              <p style={{ fontSize: '0.85rem', margin: 0 }}>Loading organizational teams...</p>
            </div>
          ) : filteredTeams.length === 0 ? (
            <div
              style={{
                padding: '2.5rem',
                textAlign: 'center',
                color: '#64748b',
                background: 'rgba(255, 255, 255, 0.01)',
                borderRadius: '10px',
                border: '1px dashed rgba(255, 255, 255, 0.1)',
              }}
            >
              <Building2 size={36} style={{ margin: '0 auto 0.5rem auto', color: '#475569' }} />
              <p style={{ fontSize: '0.85rem', color: '#cbd5e1', margin: '0 0 0.25rem 0' }}>
                {searchQuery ? 'No teams match your search filter.' : 'No organizational teams found.'}
              </p>
              <p style={{ fontSize: '0.75rem', color: '#64748b', margin: 0 }}>
                Click "+ New Team" above to define your first team boundary.
              </p>
            </div>
          ) : (
            filteredTeams.map((team) => {
              const isEditing = editingTeamId === team.id;
              const isConfirmingDelete = confirmDeleteId === team.id;
              const isDeleting = deletingTeamId === team.id;
              const projCount = projectCountByTeam.get(team.id) || 0;

              return (
                <div
                  key={team.id}
                  style={{
                    background: 'var(--bg-surface-elevated, #090d18)',
                    border: isEditing
                      ? '1px solid #38bdf8'
                      : isConfirmingDelete
                      ? '1px solid #f87171'
                      : '1px solid var(--border-subtle, rgba(255, 255, 255, 0.08))',
                    borderRadius: '10px',
                    padding: '0.85rem 1rem',
                    display: 'flex',
                    flexDirection: 'column',
                    gap: '0.5rem',
                    transition: 'all 0.15s ease',
                  }}
                >
                  {isEditing ? (
                    /* Inline Edit Mode */
                    <div style={{ display: 'flex', flexDirection: 'column', gap: '0.65rem' }}>
                      <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '0.65rem' }}>
                        <div>
                          <label style={{ fontSize: '0.72rem', color: '#94a3b8', display: 'block', marginBottom: '0.2rem' }}>
                            Team Name <span className="required-star">*</span>
                          </label>
                          <input
                            type="text"
                            value={editName}
                            onChange={(e) => setEditName(e.target.value)}
                            style={{
                              width: '100%',
                              boxSizing: 'border-box',
                              background: '#050811',
                              border: '1px solid #38bdf8',
                              borderRadius: '6px',
                              padding: '0.4rem 0.6rem',
                              color: '#ffffff',
                              fontSize: '0.82rem',
                              outline: 'none',
                            }}
                          />
                        </div>
                        <div>
                          <label style={{ fontSize: '0.72rem', color: '#94a3b8', display: 'block', marginBottom: '0.2rem' }}>
                            Description
                          </label>
                          <input
                            type="text"
                            value={editDesc}
                            onChange={(e) => setEditDesc(e.target.value)}
                            placeholder="Optional description"
                            style={{
                              width: '100%',
                              boxSizing: 'border-box',
                              background: '#050811',
                              border: '1px solid rgba(255, 255, 255, 0.12)',
                              borderRadius: '6px',
                              padding: '0.4rem 0.6rem',
                              color: '#ffffff',
                              fontSize: '0.82rem',
                              outline: 'none',
                            }}
                          />
                        </div>
                      </div>

                      <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '0.45rem', marginTop: '0.2rem' }}>
                        <button
                          type="button"
                          onClick={handleCancelEdit}
                          style={{
                            height: '28px',
                            padding: '0 0.65rem',
                            borderRadius: '5px',
                            background: 'rgba(255, 255, 255, 0.06)',
                            border: 'none',
                            color: '#94a3b8',
                            fontSize: '0.75rem',
                            cursor: 'pointer',
                          }}
                        >
                          Cancel
                        </button>
                        <button
                          type="button"
                          onClick={() => handleSaveEdit(team.id)}
                          disabled={submittingEdit || !editName.trim()}
                          style={{
                            height: '28px',
                            padding: '0 0.8rem',
                            borderRadius: '5px',
                            background: '#0284c7',
                            border: 'none',
                            color: '#ffffff',
                            fontSize: '0.75rem',
                            fontWeight: 600,
                            cursor: 'pointer',
                            display: 'inline-flex',
                            alignItems: 'center',
                            gap: '0.3rem',
                          }}
                        >
                          {submittingEdit ? <Loader2 size={12} className="spin" /> : <Check size={12} />}
                          <span>Save Changes</span>
                        </button>
                      </div>
                    </div>
                  ) : (
                    /* Display Mode */
                    <div
                      style={{
                        display: 'flex',
                        alignItems: 'center',
                        justifyContent: 'space-between',
                        gap: '1rem',
                        flexWrap: 'wrap',
                      }}
                    >
                      <div style={{ display: 'flex', flexDirection: 'column', gap: '0.2rem', minWidth: 0, flex: 1 }}>
                        <div style={{ display: 'flex', alignItems: 'center', gap: '0.55rem' }}>
                          <span style={{ fontSize: '0.92rem', fontWeight: 700, color: 'var(--text-primary)' }}>
                            {team.name}
                          </span>
                          <span
                            style={{
                              fontSize: '0.7rem',
                              padding: '0.1rem 0.45rem',
                              borderRadius: '4px',
                              background: 'rgba(56, 189, 248, 0.1)',
                              border: '1px solid rgba(56, 189, 248, 0.25)',
                              color: 'var(--accent-cyan, #0284c7)',
                              display: 'inline-flex',
                              alignItems: 'center',
                              gap: '0.25rem',
                            }}
                          >
                            <FolderKanban size={11} />
                            <span>{projCount} {projCount === 1 ? 'project' : 'projects'}</span>
                          </span>
                        </div>
                        {team.description ? (
                          <p style={{ margin: 0, fontSize: '0.78rem', color: 'var(--text-secondary)', lineHeight: 1.4 }}>
                            {team.description}
                          </p>
                        ) : (
                          <p style={{ margin: 0, fontSize: '0.75rem', color: '#475569', fontStyle: 'italic' }}>
                            No description provided
                          </p>
                        )}
                      </div>

                      {/* Actions */}
                      <div style={{ display: 'flex', alignItems: 'center', gap: '0.45rem', flexShrink: 0 }}>
                        {isConfirmingDelete ? (
                          <div
                            style={{
                              display: 'flex',
                              alignItems: 'center',
                              gap: '0.4rem',
                              background: 'rgba(239, 68, 68, 0.15)',
                              padding: '0.25rem 0.5rem',
                              borderRadius: '6px',
                              border: '1px solid rgba(239, 68, 68, 0.35)',
                            }}
                          >
                            <span style={{ fontSize: '0.72rem', color: '#fca5a5', fontWeight: 600 }}>
                              Delete team?
                            </span>
                            <button
                              type="button"
                              onClick={() => handleDeleteTeam(team)}
                              disabled={isDeleting}
                              style={{
                                background: '#dc2626',
                                border: 'none',
                                color: '#ffffff',
                                fontSize: '0.72rem',
                                fontWeight: 700,
                                padding: '0.2rem 0.45rem',
                                borderRadius: '4px',
                                cursor: 'pointer',
                              }}
                            >
                              {isDeleting ? '...' : 'Yes, Delete'}
                            </button>
                            <button
                              type="button"
                              onClick={() => setConfirmDeleteId(null)}
                              style={{
                                background: 'transparent',
                                border: 'none',
                                color: '#94a3b8',
                                fontSize: '0.72rem',
                                cursor: 'pointer',
                              }}
                            >
                              Cancel
                            </button>
                          </div>
                        ) : (
                          <>
                            <button
                              type="button"
                              onClick={() => handleStartEdit(team)}
                              title="Edit team name & description"
                              style={{
                                height: '30px',
                                padding: '0 0.65rem',
                                borderRadius: '6px',
                                background: 'var(--bg-surface, rgba(255, 255, 255, 0.05))',
                                border: '1px solid var(--border-subtle)',
                                color: 'var(--text-primary)',
                                fontSize: '0.75rem',
                                fontWeight: 500,
                                display: 'inline-flex',
                                alignItems: 'center',
                                gap: '0.3rem',
                                cursor: 'pointer',
                                transition: 'all 0.15s ease',
                              }}
                            >
                              <Edit2 size={12} />
                              <span>Edit</span>
                            </button>

                            <button
                              type="button"
                              onClick={() => {
                                setConfirmDeleteId(team.id);
                                setActionError(null);
                              }}
                              title={
                                projCount > 0
                                  ? `Cannot delete: ${projCount} project(s) assigned`
                                  : 'Delete team'
                              }
                              style={{
                                height: '30px',
                                padding: '0 0.65rem',
                                borderRadius: '6px',
                                background: 'rgba(239, 68, 68, 0.08)',
                                border: '1px solid rgba(239, 68, 68, 0.2)',
                                color: '#f87171',
                                fontSize: '0.75rem',
                                fontWeight: 500,
                                display: 'inline-flex',
                                alignItems: 'center',
                                gap: '0.3rem',
                                cursor: 'pointer',
                                transition: 'all 0.15s ease',
                              }}
                            >
                              <Trash2 size={12} />
                              <span>Delete</span>
                            </button>
                          </>
                        )}
                      </div>
                    </div>
                  )}
                </div>
              );
            })
          )}
        </div>

        {/* Footer */}
        <div
          style={{
            padding: '0.85rem 1.4rem',
            borderTop: '1px solid rgba(255, 255, 255, 0.08)',
            display: 'flex',
            justifyContent: 'space-between',
            alignItems: 'center',
            background: 'rgba(255, 255, 255, 0.01)',
          }}
        >
          <span style={{ fontSize: '0.74rem', color: '#64748b' }}>
            Teams isolate projects, datasets, and experiment tracking permissions.
          </span>
          <button
            type="button"
            className="btn btn-secondary"
            onClick={onClose}
            style={{
              height: '34px',
              padding: '0 1rem',
              borderRadius: '8px',
              background: 'rgba(255, 255, 255, 0.06)',
              border: '1px solid rgba(255, 255, 255, 0.12)',
              color: '#cbd5e1',
              fontSize: '0.82rem',
              cursor: 'pointer',
            }}
          >
            Close
          </button>
        </div>
      </div>
    </div>,
    document.body
  );
};
