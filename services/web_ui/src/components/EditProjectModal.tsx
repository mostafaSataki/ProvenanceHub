import React, { useState, useEffect } from 'react';
import {
  FolderKanban,
  X,
  Save,
  Building2,
  Users,
  ArrowRightLeft,
  Trash2,
  AlertTriangle,
  CheckCircle2,
  Plus,
  Loader2,
  Info,
} from 'lucide-react';
import { api } from '../services/api';
import type { Project, Team, ProjectPermission, ProjectShare } from '../types';

interface EditProjectModalProps {
  isOpen: boolean;
  onClose: () => void;
  project: Project | null;
  teams: Team[];
  onProjectUpdated: (updatedProject: Project) => void;
  onProjectDeleted?: (deletedProjectId: string) => void;
}

type TabType = 'general' | 'collaboration' | 'danger';

export const EditProjectModal: React.FC<EditProjectModalProps> = ({
  isOpen,
  onClose,
  project,
  teams,
  onProjectUpdated,
  onProjectDeleted,
}) => {
  const [activeTab, setActiveTab] = useState<TabType>('general');

  // General tab form state
  const [name, setName] = useState('');
  const [description, setDescription] = useState('');
  const [isTransferring, setIsTransferring] = useState(false);
  const [selectedTeamId, setSelectedTeamId] = useState('');
  const [savingGeneral, setSavingGeneral] = useState(false);

  // Collaboration tab state
  const [shares, setShares] = useState<ProjectShare[]>([]);
  const [loadingShares, setLoadingShares] = useState(false);
  const [newShareTeamId, setNewShareTeamId] = useState('');
  const [newSharePerm, setNewSharePerm] = useState<ProjectPermission>('viewer');
  const [addingShare, setAddingShare] = useState(false);
  const [actionPendingId, setActionPendingId] = useState<string | null>(null);

  // Danger tab state
  const [confirmDeleteName, setConfirmDeleteName] = useState('');
  const [deleting, setDeleting] = useState(false);

  // Notifications
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [successMessage, setSuccessMessage] = useState<string | null>(null);

  // Populate data when project changes
  useEffect(() => {
    if (project && isOpen) {
      setName(project.name);
      setDescription(project.description || '');
      setSelectedTeamId(project.team_id);
      setIsTransferring(false);
      setActiveTab('general');
      setErrorMessage(null);
      setSuccessMessage(null);
      setConfirmDeleteName('');

      // Load shares
      setLoadingShares(true);
      api
        .getProjectShares(project.id)
        .then((res) => setShares(res))
        .catch(() => setShares([]))
        .finally(() => setLoadingShares(false));
    }
  }, [project, isOpen]);

  const showSuccess = (msg: string) => {
    setSuccessMessage(msg);
    setTimeout(() => setSuccessMessage(null), 3500);
  };

  if (!isOpen || !project) return null;

  const currentTeam = teams.find((t) => t.id === project.team_id);
  const eligibleShareTeams = teams.filter(
    (t) => t.id !== project.team_id && !shares.some((s) => s.team_id === t.id)
  );

  // Save General details (Name, Description, and optionally Transfer Team)
  const handleSaveGeneral = async (e: React.FormEvent) => {
    e.preventDefault();
    const trimmedName = name.trim();
    if (!trimmedName) {
      setErrorMessage('Project name cannot be empty.');
      return;
    }

    setSavingGeneral(true);
    setErrorMessage(null);
    try {
      const willTransfer = isTransferring && selectedTeamId !== project.team_id;
      const updated = await api.updateProject(project.id, {
        name: trimmedName,
        description: description.trim() || null,
        team_id: willTransfer ? selectedTeamId : undefined,
      });

      onProjectUpdated(updated);
      setIsTransferring(false);
      showSuccess(
        willTransfer
          ? 'Project updated and ownership transferred successfully.'
          : 'Project details updated successfully.'
      );

      // Refresh shares if team was transferred
      if (willTransfer) {
        const updatedShares = await api.getProjectShares(updated.id);
        setShares(updatedShares);
      }
    } catch (err: any) {
      setErrorMessage(err?.message || 'Failed to update project');
    } finally {
      setSavingGeneral(false);
    }
  };

  // Add a collaborating team
  const handleAddShare = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newShareTeamId) return;

    setAddingShare(true);
    setErrorMessage(null);
    try {
      const created = await api.shareProject(project.id, {
        team_id: newShareTeamId,
        permission: newSharePerm,
      });
      setShares((prev) => [...prev, created]);
      setNewShareTeamId('');
      setNewSharePerm('viewer');
      showSuccess('Collaborating team added successfully.');
    } catch (err: any) {
      setErrorMessage(err?.message || 'Failed to share project with team');
    } finally {
      setAddingShare(false);
    }
  };

  // Update permission of a shared team
  const handleUpdatePermission = async (teamId: string, perm: ProjectPermission) => {
    setActionPendingId(teamId);
    setErrorMessage(null);
    try {
      const updated = await api.updateProjectShare(project.id, teamId, {
        permission: perm,
      });
      setShares((prev) => prev.map((s) => (s.team_id === teamId ? updated : s)));
      showSuccess('Collaborator permission updated successfully.');
    } catch (err: any) {
      setErrorMessage(err?.message || 'Failed to update permission');
    } finally {
      setActionPendingId(null);
    }
  };

  // Revoke sharing from a team
  const handleRevokeShare = async (teamId: string) => {
    setActionPendingId(teamId);
    setErrorMessage(null);
    try {
      await api.unshareProject(project.id, teamId);
      setShares((prev) => prev.filter((s) => s.team_id !== teamId));
      showSuccess('Team access revoked successfully.');
    } catch (err: any) {
      setErrorMessage(err?.message || 'Failed to revoke team access');
    } finally {
      setActionPendingId(null);
    }
  };

  // Delete project
  const handleDeleteProject = async () => {
    if (confirmDeleteName !== project.name) {
      setErrorMessage('Project confirmation name does not match.');
      return;
    }

    setDeleting(true);
    setErrorMessage(null);
    try {
      await api.deleteProject(project.id);
      onProjectDeleted?.(project.id);
      onClose();
    } catch (err: any) {
      setErrorMessage(err?.message || 'Failed to delete project');
    } finally {
      setDeleting(false);
    }
  };

  return (
    <div className="modal-backdrop" onClick={onClose} style={{ zIndex: 1100 }}>
      <div
        className="modal-content glass-panel edit-project-dialog"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Header */}
        <div className="edit-project-header">
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.85rem' }}>
            <div
              style={{
                width: '42px',
                height: '42px',
                borderRadius: '10px',
                background: 'linear-gradient(135deg, rgba(56, 189, 248, 0.2), rgba(99, 102, 241, 0.2))',
                border: '1px solid rgba(56, 189, 248, 0.35)',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
                color: '#38bdf8',
                boxShadow: '0 4px 12px rgba(56, 189, 248, 0.15)',
              }}
            >
              <FolderKanban size={22} />
            </div>
            <div>
              <h3 className="edit-project-header-title">
                Project Settings &amp; Collaboration
              </h3>
              <p className="edit-project-header-sub">
                {project.name} &bull; UUID: <code style={{ color: 'var(--accent-cyan, #0284c7)', fontSize: '0.75rem' }}>{project.id.slice(0, 8)}...</code>
              </p>
            </div>
          </div>
          <button
            type="button"
            className="btn-icon"
            onClick={onClose}
            style={{ width: '32px', height: '32px', borderRadius: '8px' }}
          >
            <X size={16} />
          </button>
        </div>

        {/* Tab Navigation */}
        <div className="edit-project-tabs-bar">
          <button
            type="button"
            onClick={() => setActiveTab('general')}
            className={`edit-project-tab-btn ${activeTab === 'general' ? 'active' : ''}`}
          >
            <Building2 size={15} />
            <span>General &amp; Ownership</span>
          </button>

          <button
            type="button"
            onClick={() => setActiveTab('collaboration')}
            className={`edit-project-tab-btn ${activeTab === 'collaboration' ? 'active' : ''}`}
          >
            <Users size={15} />
            <span>Collaborating Teams</span>
            {shares.length > 0 && (
              <span className="edit-project-badge-count">
                {shares.length}
              </span>
            )}
          </button>

          <button
            type="button"
            onClick={() => setActiveTab('danger')}
            className={`edit-project-tab-btn tab-danger ${activeTab === 'danger' ? 'active' : ''}`}
          >
            <AlertTriangle size={15} />
            <span>Danger Zone</span>
          </button>
        </div>

        {/* Notifications */}
        {errorMessage && (
          <div
            style={{
              margin: '1rem 1.5rem 0 1.5rem',
              padding: '0.75rem 1rem',
              borderRadius: '8px',
              background: 'rgba(239, 68, 68, 0.12)',
              border: '1px solid rgba(239, 68, 68, 0.3)',
              color: '#ef4444',
              fontSize: '0.84rem',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'space-between',
            }}
          >
            <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
              <AlertTriangle size={16} />
              <span>{errorMessage}</span>
            </div>
            <button
              type="button"
              onClick={() => setErrorMessage(null)}
              style={{ background: 'transparent', border: 'none', color: '#ef4444', cursor: 'pointer' }}
            >
              ✕
            </button>
          </div>
        )}

        {successMessage && (
          <div
            style={{
              margin: '1rem 1.5rem 0 1.5rem',
              padding: '0.75rem 1rem',
              borderRadius: '8px',
              background: 'rgba(16, 185, 129, 0.12)',
              border: '1px solid rgba(16, 185, 129, 0.3)',
              color: '#10b981',
              fontSize: '0.84rem',
              display: 'flex',
              alignItems: 'center',
              gap: '0.5rem',
            }}
          >
            <CheckCircle2 size={16} />
            <span>{successMessage}</span>
          </div>
        )}

        {/* Body Content */}
        <div style={{ padding: '1.5rem', overflowY: 'auto', flex: 1 }}>
          {/* TAB 1: General & Team Transfer */}
          {activeTab === 'general' && (
            <form onSubmit={handleSaveGeneral} style={{ display: 'flex', flexDirection: 'column', gap: '1.25rem' }}>
              <div>
                <label className="edit-project-label">
                  Project Name <span className="required-star">*</span>
                </label>
                <input
                  type="text"
                  className="edit-project-input"
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  placeholder="e.g. LLM-FineTuning-V2"
                  required
                  dir="auto"
                />
              </div>

              <div>
                <label className="edit-project-label">
                  Project Description
                </label>
                <textarea
                  className="edit-project-input"
                  value={description}
                  onChange={(e) => setDescription(e.target.value)}
                  placeholder="Describe the scope, objectives, or datasets governed by this project..."
                  rows={3}
                  dir="auto"
                  style={{ resize: 'vertical', fontFamily: 'var(--font-sans)', lineHeight: 1.65 }}
                />
              </div>

              {/* Primary Owner Team Section */}
              <div className="edit-project-section-card">
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '0.75rem' }}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
                    <Building2 size={16} className="text-cyan" />
                    <span className="edit-project-card-title">
                      Primary Owner Team
                    </span>
                  </div>
                  <span className="edit-project-team-pill">
                    {currentTeam?.name || 'Unassigned'}
                  </span>
                </div>

                <p className="edit-project-subtext" style={{ marginBottom: '0.85rem' }}>
                  The primary owning team holds data governance authority, resource quotas, and lifecycle control.
                </p>

                {/* Transfer Toggle */}
                {!isTransferring ? (
                  <button
                    type="button"
                    onClick={() => setIsTransferring(true)}
                    className="edit-project-transfer-btn"
                  >
                    <ArrowRightLeft size={13} className="text-cyan" />
                    <span>Transfer Ownership to another Team...</span>
                  </button>
                ) : (
                  <div className="edit-project-transfer-box">
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                      <span className="edit-project-transfer-title">
                        Select destination team for transfer:
                      </span>
                      <button
                        type="button"
                        onClick={() => {
                          setIsTransferring(false);
                          setSelectedTeamId(project.team_id);
                        }}
                        className="edit-project-cancel-btn"
                      >
                        Cancel Transfer
                      </button>
                    </div>

                    <select
                      className="edit-project-select"
                      value={selectedTeamId}
                      onChange={(e) => setSelectedTeamId(e.target.value)}
                    >
                      {teams.map((t) => (
                        <option key={t.id} value={t.id}>
                          {t.name} {t.id === project.team_id ? '(Current Owner)' : ''}
                        </option>
                      ))}
                    </select>

                    <div className="edit-project-warning-box">
                      <Info size={14} style={{ marginTop: '0.1rem', flexShrink: 0 }} />
                      <span>
                        Notice: Transferring primary ownership transfers administrative governance and default permissions to the new team.
                      </span>
                    </div>
                  </div>
                )}
              </div>

              {/* Submit Footer */}
              <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '0.75rem', marginTop: '0.5rem' }}>
                <button
                  type="button"
                  className="btn btn-secondary"
                  onClick={onClose}
                  style={{ borderRadius: '8px', padding: '0.55rem 1.15rem', fontSize: '0.85rem' }}
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  className="btn btn-primary"
                  disabled={savingGeneral}
                  style={{
                    display: 'flex',
                    alignItems: 'center',
                    gap: '0.45rem',
                    borderRadius: '8px',
                    padding: '0.55rem 1.25rem',
                    fontSize: '0.85rem',
                  }}
                >
                  {savingGeneral ? (
                    <>
                      <Loader2 size={15} className="animate-spin" />
                      <span>Saving...</span>
                    </>
                  ) : (
                    <>
                      <Save size={15} />
                      <span>Save Changes</span>
                    </>
                  )}
                </button>
              </div>
            </form>
          )}

          {/* TAB 2: Multi-Team Collaboration */}
          {activeTab === 'collaboration' && (
            <div style={{ display: 'flex', flexDirection: 'column', gap: '1.25rem' }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                <div>
                  <h4 className="edit-project-section-title">
                    Collaborating Teams &amp; Access Roles
                  </h4>
                  <p className="edit-project-subtext">
                    Share this project across multiple teams with granular access levels.
                  </p>
                </div>
              </div>

              {/* List of Shared Teams */}
              {loadingShares ? (
                <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'center', padding: '2rem', gap: '0.65rem', color: 'var(--text-muted)' }}>
                  <Loader2 size={20} className="animate-spin text-cyan" />
                  <span>Loading collaborating teams...</span>
                </div>
              ) : shares.length === 0 ? (
                <div className="edit-project-empty-card">
                  <Users size={32} className="edit-project-empty-icon" />
                  <span className="edit-project-empty-title">
                    No additional teams have been granted access to this project yet.
                  </span>
                  <span className="edit-project-empty-sub">
                    Use the form below to select a team and grant collaboration permissions.
                  </span>
                </div>
              ) : (
                <div style={{ display: 'flex', flexDirection: 'column', gap: '0.65rem' }}>
                  {shares.map((s) => {
                    const isPending = actionPendingId === s.team_id;
                    const permColor =
                      s.permission === 'admin'
                        ? '#c084fc'
                        : s.permission === 'contributor'
                        ? '#34d399'
                        : '#38bdf8';

                    return (
                      <div key={s.team_id} className="edit-project-share-row">
                        <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem' }}>
                          <div className="edit-project-team-avatar">
                            <Building2 size={16} />
                          </div>
                          <div>
                            <span className="edit-project-team-name">
                              {s.team_name || teams.find((t) => t.id === s.team_id)?.name || s.team_id}
                            </span>
                            <span className="edit-project-subtext">
                              Collaborating Team
                            </span>
                          </div>
                        </div>

                        <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem' }}>
                          {/* Permission Select */}
                          <select
                            disabled={isPending}
                            value={s.permission}
                            onChange={(e) => handleUpdatePermission(s.team_id, e.target.value as ProjectPermission)}
                            className="edit-project-perm-select"
                            style={{ color: permColor, borderColor: `${permColor}40` }}
                          >
                            <option value="viewer">Viewer (Read-only)</option>
                            <option value="contributor">Contributor (Models &amp; Datasets)</option>
                            <option value="admin">Admin (Full Control)</option>
                          </select>

                          {/* Revoke Share Button */}
                          <button
                            type="button"
                            disabled={isPending}
                            onClick={() => handleRevokeShare(s.team_id)}
                            title="Revoke access for this team"
                            className="btn-action-delete"
                            style={{ width: '32px', height: '32px', padding: 0 }}
                          >
                            {isPending ? <Loader2 size={14} className="animate-spin" /> : <Trash2 size={14} />}
                          </button>
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}

              {/* Add Collaborator Section */}
              <div className="edit-project-section-card" style={{ marginTop: '0.5rem' }}>
                <h5 className="edit-project-card-title">
                  Add Collaborating Team
                </h5>

                <form
                  onSubmit={handleAddShare}
                  style={{
                    display: 'grid',
                    gridTemplateColumns: '1fr 160px auto',
                    gap: '0.75rem',
                    alignItems: 'center',
                  }}
                >
                  <select
                    className="edit-project-select"
                    value={newShareTeamId}
                    onChange={(e) => setNewShareTeamId(e.target.value)}
                  >
                    <option value="">-- Select Team to Share With --</option>
                    {eligibleShareTeams.map((t) => (
                      <option key={t.id} value={t.id}>
                        {t.name}
                      </option>
                    ))}
                  </select>

                  <select
                    className="edit-project-select"
                    value={newSharePerm}
                    onChange={(e) => setNewSharePerm(e.target.value as ProjectPermission)}
                  >
                    <option value="viewer">Viewer</option>
                    <option value="contributor">Contributor</option>
                    <option value="admin">Admin</option>
                  </select>

                  <button
                    type="submit"
                    disabled={!newShareTeamId || addingShare}
                    className="btn btn-primary"
                    style={{
                      display: 'flex',
                      alignItems: 'center',
                      gap: '0.4rem',
                      borderRadius: '8px',
                      padding: '0.55rem 1rem',
                      fontSize: '0.84rem',
                      whiteSpace: 'nowrap',
                    }}
                  >
                    {addingShare ? (
                      <Loader2 size={15} className="animate-spin" />
                    ) : (
                      <Plus size={15} />
                    )}
                    <span>Share Project</span>
                  </button>
                </form>
              </div>
            </div>
          )}

          {/* TAB 3: Danger Zone */}
          {activeTab === 'danger' && (
            <div style={{ display: 'flex', flexDirection: 'column', gap: '1.25rem' }}>
              <div className="edit-project-danger-box">
                <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', marginBottom: '0.65rem' }}>
                  <AlertTriangle size={18} className="text-red-400" />
                  <h4 className="edit-project-danger-title">
                    Permanently Delete Project
                  </h4>
                </div>

                <p className="edit-project-danger-sub">
                  Deleting this project revokes all team access and removes all associated metadata and boundary definitions. This action cannot be undone.
                </p>

                <div style={{ display: 'flex', flexDirection: 'column', gap: '0.75rem' }}>
                  <label className="edit-project-danger-label">
                    To confirm deletion, type the project name (<strong>{project.name}</strong>) below:
                  </label>
                  <input
                    type="text"
                    className="edit-project-input edit-project-danger-input"
                    value={confirmDeleteName}
                    onChange={(e) => setConfirmDeleteName(e.target.value)}
                    placeholder={project.name}
                  />

                  <div style={{ display: 'flex', justifyContent: 'flex-end', marginTop: '0.25rem' }}>
                    <button
                      type="button"
                      disabled={confirmDeleteName !== project.name || deleting}
                      onClick={handleDeleteProject}
                      className="btn btn-danger"
                      style={{
                        display: 'flex',
                        alignItems: 'center',
                        gap: '0.45rem',
                        fontSize: '0.84rem',
                        fontWeight: 600,
                        padding: '0.55rem 1.15rem',
                      }}
                    >
                      {deleting ? (
                        <>
                          <Loader2 size={15} className="animate-spin" />
                          <span>Deleting...</span>
                        </>
                      ) : (
                        <>
                          <Trash2 size={15} />
                          <span>Delete Project Permanently</span>
                        </>
                      )}
                    </button>
                  </div>
                </div>
              </div>
            </div>
          )}
        </div>

        {/* Scoped Styles for EditProjectModal */}
        <style>{`
          .edit-project-dialog {
            max-width: 680px;
            width: 95%;
            border-radius: 16px;
            background: linear-gradient(145deg, rgba(15, 23, 42, 0.98), rgba(10, 15, 30, 0.98));
            border: 1px solid rgba(255, 255, 255, 0.12);
            box-shadow: 0 25px 50px -12px rgba(0, 0, 0, 0.75), 0 0 25px rgba(56, 189, 248, 0.12);
            overflow: hidden;
            display: flex;
            flex-direction: column;
            max-height: 88vh;
          }

          .edit-project-header {
            padding: 1.25rem 1.5rem;
            border-bottom: 1px solid rgba(255, 255, 255, 0.08);
            display: flex;
            align-items: center;
            justify-content: space-between;
            background: rgba(255, 255, 255, 0.02);
          }

          .edit-project-header-title {
            margin: 0;
            font-size: 1.2rem;
            font-weight: 700;
            color: var(--text-primary, #f8fafc);
            letter-spacing: -0.01em;
          }

          .edit-project-header-sub {
            margin: 0.15rem 0 0 0;
            font-size: 0.8rem;
            color: var(--text-muted, #94a3b8);
          }

          .edit-project-tabs-bar {
            display: flex;
            gap: 0.5rem;
            padding: 0.75rem 1.5rem;
            background: rgba(0, 0, 0, 0.25);
            border-bottom: 1px solid rgba(255, 255, 255, 0.06);
          }

          .edit-project-tab-btn {
            display: flex;
            align-items: center;
            gap: 0.5rem;
            padding: 0.5rem 0.9rem;
            border-radius: 8px;
            font-size: 0.84rem;
            font-weight: 600;
            cursor: pointer;
            border: none;
            transition: all 0.18s ease;
            background: transparent;
            color: #94a3b8;
          }

          .edit-project-tab-btn:hover {
            color: #f1f5f9;
            background: rgba(255, 255, 255, 0.05);
          }

          .edit-project-tab-btn.active {
            background: rgba(255, 255, 255, 0.08);
            color: #38bdf8;
            box-shadow: inset 0 0 0 1px rgba(56, 189, 248, 0.35);
          }

          .edit-project-tab-btn.tab-danger {
            color: #94a3b8;
          }

          .edit-project-tab-btn.tab-danger:hover {
            color: #f87171;
            background: rgba(239, 68, 68, 0.08);
          }

          .edit-project-tab-btn.tab-danger.active {
            background: rgba(239, 68, 68, 0.12);
            color: #ef4444;
            box-shadow: inset 0 0 0 1px rgba(239, 68, 68, 0.35);
          }

          .edit-project-badge-count {
            background: rgba(56, 189, 248, 0.2);
            color: #38bdf8;
            padding: 0.1rem 0.45rem;
            border-radius: 10px;
            fontSize: 0.72rem;
          }

          .edit-project-section-title {
            margin: 0;
            font-size: 0.95rem;
            font-weight: 700;
            color: var(--text-primary, #f1f5f9);
          }

          .edit-project-card-title {
            margin: 0 0 0.75rem 0;
            font-size: 0.86rem;
            font-weight: 700;
            color: var(--text-primary, #f1f5f9);
          }

          .edit-project-subtext {
            font-size: 0.78rem;
            color: var(--text-muted, #94a3b8);
            margin: 0.2rem 0 0 0;
            line-height: 1.45;
          }

          .edit-project-section-card {
            background: rgba(15, 23, 42, 0.6);
            border-radius: 12px;
            border: 1px solid rgba(255, 255, 255, 0.08);
            padding: 1.15rem;
          }

          .edit-project-empty-card {
            padding: 2.2rem 1.5rem;
            text-align: center;
            background: rgba(255, 255, 255, 0.02);
            border-radius: 12px;
            border: 1px dashed rgba(255, 255, 255, 0.14);
            display: flex;
            flex-direction: column;
            align-items: center;
            gap: 0.55rem;
          }

          .edit-project-empty-icon {
            color: #64748b;
          }

          .edit-project-empty-title {
            font-size: 0.88rem;
            color: var(--text-primary, #f1f5f9);
            font-weight: 600;
          }

          .edit-project-empty-sub {
            font-size: 0.78rem;
            color: var(--text-muted, #94a3b8);
            max-width: 400px;
            line-height: 1.45;
          }

          .edit-project-input,
          .edit-project-select {
            width: 100%;
            background: rgba(10, 15, 28, 0.8);
            border: 1px solid rgba(255, 255, 255, 0.14);
            border-radius: 8px;
            padding: 0.6rem 0.85rem;
            color: #f8fafc;
            font-size: 0.85rem;
            font-family: var(--font-sans) !important;
            line-height: 1.6;
            outline: none;
            transition: border-color 0.15s ease, box-shadow 0.15s ease;
            box-sizing: border-box;
          }

          .edit-project-input:focus,
          .edit-project-select:focus {
            border-color: #38bdf8;
            box-shadow: 0 0 0 3px rgba(56, 189, 248, 0.15);
          }

          .edit-project-label {
            display: block;
            font-size: 0.84rem;
            font-weight: 600;
            color: var(--text-primary, #f1f5f9);
            margin-bottom: 0.4rem;
          }

          .edit-project-share-row {
            display: flex;
            align-items: center;
            justify-content: space-between;
            padding: 0.75rem 1rem;
            background: rgba(255, 255, 255, 0.03);
            border-radius: 10px;
            border: 1px solid rgba(255, 255, 255, 0.08);
            transition: all 0.2s;
          }

          .edit-project-team-avatar {
            width: 34px;
            height: 34px;
            border-radius: 8px;
            background: rgba(255, 255, 255, 0.05);
            border: 1px solid rgba(255, 255, 255, 0.1);
            display: flex;
            align-items: center;
            justify-content: center;
            color: #94a3b8;
          }

          .edit-project-team-name {
            font-size: 0.88rem;
            font-weight: 600;
            color: var(--text-primary, #f8fafc);
            display: block;
          }

          .edit-project-perm-select {
            background: #0f172a;
            border-radius: 8px;
            padding: 0.35rem 0.65rem;
            font-size: 0.8rem;
            font-weight: 600;
            cursor: pointer;
          }

          .edit-project-team-pill {
            background: rgba(56, 189, 248, 0.12);
            color: #38bdf8;
            border: 1px solid rgba(56, 189, 248, 0.25);
            padding: 0.2rem 0.6rem;
            border-radius: 12px;
            font-size: 0.75rem;
            font-weight: 600;
          }

          .edit-project-transfer-btn {
            display: flex;
            align-items: center;
            gap: 0.45rem;
            background: rgba(255, 255, 255, 0.05);
            border: 1px solid rgba(255, 255, 255, 0.1);
            border-radius: 8px;
            padding: 0.45rem 0.85rem;
            color: var(--text-primary, #cbd5e1);
            font-size: 0.8rem;
            cursor: pointer;
            transition: all 0.2s;
          }

          .edit-project-transfer-btn:hover {
            background: rgba(255, 255, 255, 0.08);
            border-color: rgba(56, 189, 248, 0.3);
          }

          .edit-project-transfer-box {
            background: rgba(15, 23, 42, 0.6);
            border-radius: 10px;
            border: 1px solid rgba(56, 189, 248, 0.3);
            padding: 0.85rem;
            display: flex;
            flex-direction: column;
            gap: 0.75rem;
          }

          .edit-project-transfer-title {
            font-size: 0.82rem;
            font-weight: 600;
            color: #38bdf8;
          }

          .edit-project-cancel-btn {
            background: transparent;
            border: none;
            color: #94a3b8;
            cursor: pointer;
            font-size: 0.75rem;
          }

          .edit-project-cancel-btn:hover {
            color: #f87171;
          }

          .edit-project-warning-box {
            display: flex;
            align-items: flex-start;
            gap: 0.45rem;
            font-size: 0.76rem;
            color: #fcd34d;
            background: rgba(245, 158, 11, 0.1);
            padding: 0.5rem 0.75rem;
            border-radius: 6px;
            border: 1px solid rgba(245, 158, 11, 0.2);
          }

          .edit-project-danger-box {
            background: rgba(239, 68, 68, 0.08);
            border-radius: 12px;
            border: 1px solid rgba(239, 68, 68, 0.25);
            padding: 1.25rem;
          }

          .edit-project-danger-title {
            margin: 0;
            font-size: 0.95rem;
            font-weight: 700;
            color: #f87171;
          }

          .edit-project-danger-sub {
            margin: 0 0 1rem 0;
            font-size: 0.82rem;
            color: #fca5a5;
            line-height: 1.5;
          }

          .edit-project-danger-label {
            font-size: 0.78rem;
            color: #cbd5e1;
          }

          .edit-project-danger-input {
            border-color: rgba(239, 68, 68, 0.3) !important;
          }

          /* ==========================================================================
             LIGHT THEME OVERRIDES FOR EDIT PROJECT MODAL
             ========================================================================== */
          [data-theme="light"] .edit-project-dialog {
            background: #ffffff !important;
            border: 1px solid #e2e8f0 !important;
            box-shadow: 0 24px 48px rgba(0, 0, 0, 0.15) !important;
          }

          [data-theme="light"] .edit-project-header {
            background: #ffffff !important;
            border-bottom: 1px solid #e2e8f0 !important;
          }

          [data-theme="light"] .edit-project-header-title {
            color: #0f172a !important;
          }

          [data-theme="light"] .edit-project-header-sub {
            color: #64748b !important;
          }

          [data-theme="light"] .edit-project-tabs-bar {
            background: #f8fafc !important;
            border-bottom: 1px solid #e2e8f0 !important;
          }

          [data-theme="light"] .edit-project-tab-btn {
            color: #64748b !important;
          }

          [data-theme="light"] .edit-project-tab-btn:hover {
            color: #0f172a !important;
            background: #e2e8f0 !important;
          }

          [data-theme="light"] .edit-project-tab-btn.active {
            background: #ffffff !important;
            color: #0284c7 !important;
            box-shadow: 0 1px 3px rgba(0, 0, 0, 0.08), inset 0 0 0 1px #e2e8f0 !important;
          }

          [data-theme="light"] .edit-project-tab-btn.tab-danger {
            color: #64748b !important;
          }

          [data-theme="light"] .edit-project-tab-btn.tab-danger:hover {
            color: #dc2626 !important;
            background: #fee2e2 !important;
          }

          [data-theme="light"] .edit-project-tab-btn.tab-danger.active {
            background: #fef2f2 !important;
            color: #dc2626 !important;
            box-shadow: 0 1px 3px rgba(220, 38, 38, 0.1), inset 0 0 0 1px #fecaca !important;
          }

          [data-theme="light"] .edit-project-badge-count {
            background: #e0f2fe !important;
            color: #0284c7 !important;
          }

          [data-theme="light"] .edit-project-section-title {
            color: #0f172a !important;
          }

          [data-theme="light"] .edit-project-card-title {
            color: #0f172a !important;
          }

          [data-theme="light"] .edit-project-subtext {
            color: #64748b !important;
          }

          [data-theme="light"] .edit-project-section-card {
            background: #f8fafc !important;
            border: 1px solid #e2e8f0 !important;
            box-shadow: 0 1px 3px rgba(0, 0, 0, 0.04) !important;
          }

          [data-theme="light"] .edit-project-empty-card {
            background: #f8fafc !important;
            border: 1px dashed #cbd5e1 !important;
          }

          [data-theme="light"] .edit-project-empty-icon {
            color: #94a3b8 !important;
          }

          [data-theme="light"] .edit-project-empty-title {
            color: #0f172a !important;
          }

          [data-theme="light"] .edit-project-empty-sub {
            color: #64748b !important;
          }

          [data-theme="light"] .edit-project-label {
            color: #0f172a !important;
          }

          [data-theme="light"] .edit-project-input,
          [data-theme="light"] .edit-project-select {
            background: #ffffff !important;
            border: 1px solid #cbd5e1 !important;
            color: #0f172a !important;
          }

          [data-theme="light"] .edit-project-input:focus,
          [data-theme="light"] .edit-project-select:focus {
            border-color: #0284c7 !important;
            box-shadow: 0 0 0 3px rgba(2, 132, 199, 0.15) !important;
          }

          [data-theme="light"] .edit-project-share-row {
            background: #ffffff !important;
            border: 1px solid #e2e8f0 !important;
            box-shadow: 0 1px 3px rgba(0, 0, 0, 0.04) !important;
          }

          [data-theme="light"] .edit-project-team-avatar {
            background: #f1f5f9 !important;
            border: 1px solid #e2e8f0 !important;
            color: #475569 !important;
          }

          [data-theme="light"] .edit-project-team-name {
            color: #0f172a !important;
          }

          [data-theme="light"] .edit-project-perm-select {
            background: #ffffff !important;
            border: 1px solid #cbd5e1 !important;
          }

          [data-theme="light"] .edit-project-team-pill {
            background: #e0f2fe !important;
            color: #0284c7 !important;
            border-color: #bae6fd !important;
          }

          [data-theme="light"] .edit-project-transfer-btn {
            background: #ffffff !important;
            border: 1px solid #cbd5e1 !important;
            color: #0f172a !important;
          }

          [data-theme="light"] .edit-project-transfer-btn:hover {
            background: #f1f5f9 !important;
            border-color: #94a3b8 !important;
          }

          [data-theme="light"] .edit-project-transfer-box {
            background: #f0f9ff !important;
            border: 1px solid #bae6fd !important;
          }

          [data-theme="light"] .edit-project-transfer-title {
            color: #0284c7 !important;
          }

          [data-theme="light"] .edit-project-cancel-btn {
            color: #64748b !important;
          }

          [data-theme="light"] .edit-project-cancel-btn:hover {
            color: #dc2626 !important;
          }

          [data-theme="light"] .edit-project-warning-box {
            background: #fffbeb !important;
            border: 1px solid #fde68a !important;
            color: #b45309 !important;
          }

          [data-theme="light"] .edit-project-danger-box {
            background: #fff1f2 !important;
            border: 1px solid #fecdd3 !important;
          }

          [data-theme="light"] .edit-project-danger-title {
            color: #e11d48 !important;
          }

          [data-theme="light"] .edit-project-danger-sub {
            color: #9f1239 !important;
          }

          [data-theme="light"] .edit-project-danger-label {
            color: #334155 !important;
          }
        `}</style>
      </div>
    </div>
  );
};
