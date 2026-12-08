import React, { useState, useEffect } from 'react';
import { createPortal } from 'react-dom';
import { useNavigate } from 'react-router-dom';
import {
  FolderPlus,
  Building2,
  X,
  Loader2,
  CheckCircle2,
  AlertCircle,
  ExternalLink,
} from 'lucide-react';
import { api } from '../services/api';
import type { Team, Project } from '../types';

interface CreateProjectModalProps {
  isOpen: boolean;
  onClose: () => void;
  onProjectCreated?: (project: Project) => void;
  defaultTeamId?: string;
}

export const CreateProjectModal: React.FC<CreateProjectModalProps> = ({
  isOpen,
  onClose,
  onProjectCreated,
  defaultTeamId,
}) => {
  const navigate = useNavigate();
  const [teams, setTeams] = useState<Team[]>([]);
  const [loadingTeams, setLoadingTeams] = useState(false);
  const [selectedTeamId, setSelectedTeamId] = useState<string>(defaultTeamId || '');
  const [name, setName] = useState('');
  const [description, setDescription] = useState('');
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [successCreated, setSuccessCreated] = useState<Project | null>(null);

  useEffect(() => {
    let active = true;
    if (!isOpen) {
      Promise.resolve().then(() => {
        if (!active) return;
        setError(null);
        setSuccessCreated(null);
      });
      return () => {
        active = false;
      };
    }

    Promise.resolve().then(() => {
      if (active) setLoadingTeams(true);
    });
    api.getTeams()
      .then((items) => {
        if (!active) return;
        setTeams(items);
        if (items.length > 0) {
          setSelectedTeamId((prev) => prev || defaultTeamId || items[0].id);
        }
      })
      .catch((err) => {
        console.warn('Failed to load teams', err);
      })
      .finally(() => {
        if (active) setLoadingTeams(false);
      });

    return () => {
      active = false;
    };
  }, [isOpen, defaultTeamId]);

  if (!isOpen) return null;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);

    const cleanName = name.trim();
    if (!cleanName) {
      setError('Project name is required.');
      return;
    }

    if (!/^[a-zA-Z0-9_-]+$/.test(cleanName)) {
      setError('Project name may only contain alphanumeric characters, hyphens (-), and underscores (_).');
      return;
    }

    if (!selectedTeamId) {
      setError('Please select a parent team for this project boundary.');
      return;
    }

    setIsSubmitting(true);
    try {
      const created = await api.createProject({
        team_id: selectedTeamId,
        name: cleanName,
        description: description.trim() || undefined,
      });

      setSuccessCreated(created);
      if (onProjectCreated) {
        onProjectCreated(created);
      }

      setTimeout(() => {
        onClose();
        setName('');
        setDescription('');
        setSuccessCreated(null);
      }, 1000);
    } catch (err: any) {
      setError(err?.message || 'Failed to create project boundary. Please verify unique name.');
    } finally {
      setIsSubmitting(false);
    }
  };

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
        zIndex: 9999,
        padding: '1.25rem',
      }}
    >
      <div
        className="modal-content glass-panel"
        onClick={(e) => e.stopPropagation()}
        style={{
          maxWidth: '560px',
          width: '95%',
          border: '1px solid rgba(56, 189, 248, 0.3)',
          boxShadow: '0 20px 50px rgba(0, 0, 0, 0.65)',
        }}
      >
        <div className="modal-header">
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.65rem' }}>
            <div
              style={{
                width: '36px',
                height: '36px',
                borderRadius: '8px',
                background: 'rgba(56, 189, 248, 0.15)',
                border: '1px solid rgba(56, 189, 248, 0.3)',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
                color: '#38bdf8',
              }}
            >
              <FolderPlus size={19} />
            </div>
            <div>
              <h3 style={{ margin: 0, fontSize: '1.15rem', color: '#f8fafc' }}>
                Create Project Boundary
              </h3>
            </div>
          </div>
          <button
            type="button"
            className="btn-icon"
            onClick={onClose}
            title="Close"
            disabled={isSubmitting}
          >
            <X size={18} />
          </button>
        </div>

        <form onSubmit={handleSubmit}>
          <div className="modal-body" style={{ display: 'flex', flexDirection: 'column', gap: '1.15rem', padding: '1.25rem' }}>

            {error && (
              <div
                style={{
                  padding: '0.75rem 0.95rem',
                  borderRadius: '8px',
                  background: 'rgba(239, 68, 68, 0.15)',
                  border: '1px solid rgba(239, 68, 68, 0.35)',
                  display: 'flex',
                  alignItems: 'center',
                  gap: '0.5rem',
                  color: '#fca5a5',
                  fontSize: '0.82rem',
                }}
              >
                <AlertCircle size={16} style={{ flexShrink: 0 }} />
                <span>{error}</span>
              </div>
            )}

            {successCreated && (
              <div
                style={{
                  padding: '0.75rem 0.95rem',
                  borderRadius: '8px',
                  background: 'rgba(16, 185, 129, 0.15)',
                  border: '1px solid rgba(16, 185, 129, 0.35)',
                  display: 'flex',
                  alignItems: 'center',
                  gap: '0.5rem',
                  color: '#6ee7b7',
                  fontSize: '0.82rem',
                }}
              >
                <CheckCircle2 size={16} style={{ flexShrink: 0 }} />
                <span>Project boundary <strong>{successCreated.name}</strong> created successfully!</span>
              </div>
            )}

            {/* Parent Team Selection */}
            <div className="form-group">
              <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: '0.35rem' }}>
                <label className="form-label" style={{ display: 'flex', alignItems: 'center', gap: '0.35rem', margin: 0 }}>
                  <Building2 size={14} color="#94a3b8" />
                  <span>Parent Team <span className="required-star">*</span></span>
                </label>
                <button
                  type="button"
                  onClick={() => {
                    onClose();
                    navigate('/teams');
                  }}
                  className="modal-field-referral-link"
                  id="btn-refer-teams-page"
                  title="Go to Teams page to create or manage teams"
                >
                  <span>Teams Page</span>
                  <ExternalLink size={11} />
                </button>
              </div>

              {loadingTeams ? (
                <div style={{ display: 'flex', alignItems: 'center', gap: '0.4rem', fontSize: '0.82rem', color: '#94a3b8' }}>
                  <Loader2 size={14} className="spin" /> Loading teams...
                </div>
              ) : teams.length === 0 ? (
                <div
                  style={{
                    padding: '0.65rem 0.85rem',
                    borderRadius: '8px',
                    background: 'rgba(245, 158, 11, 0.1)',
                    border: '1px solid rgba(245, 158, 11, 0.25)',
                    color: '#fbbf24',
                    fontSize: '0.8rem',
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'space-between',
                    gap: '0.5rem',
                  }}
                >
                  <span>No teams found. Define a team on the Teams page first.</span>
                  <button
                    type="button"
                    onClick={() => {
                      onClose();
                      navigate('/teams');
                    }}
                    className="btn btn-primary"
                    style={{ fontSize: '0.75rem', height: '28px', padding: '0 0.65rem', display: 'inline-flex', alignItems: 'center', gap: '0.35rem' }}
                  >
                    <span>Teams Page</span>
                    <ExternalLink size={11} />
                  </button>
                </div>
              ) : (
                <select
                  className="select-field"
                  style={{ width: '100%' }}
                  value={selectedTeamId}
                  onChange={(e) => setSelectedTeamId(e.target.value)}
                  required
                >
                  {teams.map((t) => (
                    <option key={t.id} value={t.id}>
                      {t.name} ({t.description || 'Organizational Team'})
                    </option>
                  ))}
                </select>
              )}
              <span className="field-hint" style={{ fontSize: '0.74rem', color: '#64748b' }}>
                The administrative unit and RBAC membership owning this project boundary.
              </span>
            </div>

            {/* Project Identifier Name */}
            <div className="form-group">
              <label className="form-label">Project Identifier Name <span className="required-star">*</span></label>
              <input
                type="text"
                required
                placeholder="e.g. Speech-AI-Lab, Persian-Vision-OCR, or core-llm"
                className="input-field"
                value={name}
                onChange={(e) => setName(e.target.value)}
                autoFocus
                dir="auto"
              />
              <span className="field-hint" style={{ fontSize: '0.74rem', color: '#64748b' }}>
                Unique slug name for MLflow tracking, artifacts path, and lakeFS repository branch.
              </span>
            </div>

            {/* Project Description */}
            <div className="form-group">
              <label className="form-label">Project Boundary Description</label>
              <textarea
                rows={3}
                placeholder="Briefly state the research scope, models, or data domains governed by this project..."
                className="input-field"
                dir="auto"
                style={{ resize: 'vertical', fontFamily: 'var(--font-sans)', lineHeight: 1.65 }}
                value={description}
                onChange={(e) => setDescription(e.target.value)}
              />
            </div>
          </div>

          <div
            className="modal-footer"
            style={{
              padding: '0.95rem 1.25rem',
              borderTop: '1px solid rgba(255, 255, 255, 0.08)',
              display: 'flex',
              justifyContent: 'flex-end',
              gap: '0.75rem',
            }}
          >
            <button
              type="button"
              className="btn btn-secondary"
              onClick={onClose}
              disabled={isSubmitting}
            >
              Cancel
            </button>
            <button
              type="submit"
              className="btn btn-primary"
              disabled={isSubmitting || loadingTeams || !name.trim()}
              style={{ display: 'inline-flex', alignItems: 'center', gap: '0.45rem' }}
            >
              {isSubmitting ? (
                <>
                  <Loader2 size={14} className="spin" />
                  <span>Creating Boundary...</span>
                </>
              ) : (
                <>
                  <FolderPlus size={15} />
                  <span>Create Project Boundary</span>
                </>
              )}
            </button>
          </div>
        </form>
      </div>
    </div>,
    document.body
  );
};
