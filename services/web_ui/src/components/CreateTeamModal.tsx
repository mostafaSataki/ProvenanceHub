import React, { useState } from 'react';
import { createPortal } from 'react-dom';
import {
  Building2,
  X,
  Loader2,
  CheckCircle2,
  AlertCircle,
  Plus,
} from 'lucide-react';
import { api } from '../services/api';
import type { Team } from '../types';

interface CreateTeamModalProps {
  isOpen: boolean;
  onClose: () => void;
  onTeamCreated?: (team: Team) => void;
}

export const CreateTeamModal: React.FC<CreateTeamModalProps> = ({
  isOpen,
  onClose,
  onTeamCreated,
}) => {
  const [name, setName] = useState('');
  const [description, setDescription] = useState('');
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [successCreated, setSuccessCreated] = useState<Team | null>(null);

  if (!isOpen) return null;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const trimmedName = name.trim();
    if (!trimmedName) {
      setError('Please provide a team identifier name.');
      return;
    }

    setIsSubmitting(true);
    setError(null);

    try {
      const created = await api.createTeam({
        name: trimmedName,
        description: description.trim() || undefined,
      });
      setSuccessCreated(created);
      setTimeout(() => {
        onTeamCreated?.(created);
        onClose();
        // Reset state
        setName('');
        setDescription('');
        setSuccessCreated(null);
      }, 700);
    } catch (err: any) {
      setError(err?.message || 'Failed to create organizational team.');
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleModalClose = () => {
    if (isSubmitting) return;
    setError(null);
    setSuccessCreated(null);
    onClose();
  };

  return createPortal(
    <div
      className="modal-backdrop"
      onClick={handleModalClose}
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
        padding: '1rem',
      }}
    >
      <div
        className="glass-panel"
        onClick={(e) => e.stopPropagation()}
        style={{
          width: '100%',
          maxWidth: '480px',
          background: '#0d1322',
          border: '1px solid rgba(255, 255, 255, 0.12)',
          borderRadius: '14px',
          boxShadow: '0 24px 48px rgba(0, 0, 0, 0.5), 0 0 0 1px rgba(56, 189, 248, 0.1)',
          overflow: 'hidden',
          display: 'flex',
          flexDirection: 'column',
          animation: 'fadeInScale 0.18s ease-out',
        }}
      >
        {/* Modal Header */}
        <div
          className="modal-header"
          style={{
            padding: '1.15rem 1.25rem',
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
              <h3 style={{ margin: 0, fontSize: '1.15rem', color: '#f8fafc', fontWeight: 700 }}>
                Create Organizational Team
              </h3>
            </div>
          </div>
          <button
            type="button"
            className="btn-icon"
            onClick={handleModalClose}
            title="Close"
            disabled={isSubmitting}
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

        <form onSubmit={handleSubmit}>
          <div
            className="modal-body"
            style={{
              display: 'flex',
              flexDirection: 'column',
              gap: '1.15rem',
              padding: '1.25rem',
            }}
          >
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
                <span>
                  Team <strong>{successCreated.name}</strong> created successfully!
                </span>
              </div>
            )}

            {/* Team Identifier Name */}
            <div className="form-group" style={{ display: 'flex', flexDirection: 'column', gap: '0.35rem' }}>
              <label
                className="form-label"
                style={{ fontSize: '0.82rem', fontWeight: 600, color: '#e2e8f0' }}
              >
                Team Identifier Name <span className="required-star">*</span>
              </label>
              <input
                type="text"
                required
                placeholder="e.g. AI Research Lab, Persian NLP, or Data Platform"
                className="input-field"
                value={name}
                onChange={(e) => setName(e.target.value)}
                autoFocus
                dir="auto"
                style={{
                  width: '100%',
                  boxSizing: 'border-box',
                  background: '#070b14',
                  border: '1px solid rgba(255, 255, 255, 0.12)',
                  borderRadius: '8px',
                  padding: '0.6rem 0.85rem',
                  color: '#ffffff',
                  fontSize: '0.85rem',
                  fontFamily: 'var(--font-sans)',
                  outline: 'none',
                }}
              />
              <span className="field-hint" style={{ fontSize: '0.74rem', color: '#64748b' }}>
                Unique organizational unit name used for project governance and access control.
              </span>
            </div>

            {/* Team Description */}
            <div className="form-group" style={{ display: 'flex', flexDirection: 'column', gap: '0.35rem' }}>
              <label
                className="form-label"
                style={{ fontSize: '0.82rem', fontWeight: 600, color: '#e2e8f0' }}
              >
                Team Description (Optional)
              </label>
              <textarea
                rows={3}
                placeholder="Briefly state the mission, research domain, or operational scope of this team..."
                className="input-field"
                dir="auto"
                style={{
                  width: '100%',
                  boxSizing: 'border-box',
                  background: '#070b14',
                  border: '1px solid rgba(255, 255, 255, 0.12)',
                  borderRadius: '8px',
                  padding: '0.65rem 0.85rem',
                  color: '#ffffff',
                  fontSize: '0.85rem',
                  fontFamily: 'var(--font-sans)',
                  lineHeight: 1.65,
                  outline: 'none',
                  resize: 'vertical',
                }}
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
              background: 'rgba(255, 255, 255, 0.01)',
            }}
          >
            <button
              type="button"
              className="btn btn-secondary"
              onClick={handleModalClose}
              disabled={isSubmitting}
              style={{
                height: '36px',
                padding: '0 1rem',
                borderRadius: '8px',
                fontSize: '0.82rem',
                fontWeight: 500,
                cursor: 'pointer',
              }}
            >
              Cancel
            </button>
            <button
              type="submit"
              className="btn btn-primary"
              disabled={isSubmitting || !name.trim()}
              id="btn-submit-create-team"
              style={{
                height: '36px',
                padding: '0 1.15rem',
                borderRadius: '8px',
                background: '#2563eb',
                border: 'none',
                color: '#ffffff',
                fontSize: '0.82rem',
                fontWeight: 600,
                display: 'inline-flex',
                alignItems: 'center',
                gap: '0.4rem',
                cursor: isSubmitting || !name.trim() ? 'not-allowed' : 'pointer',
                opacity: isSubmitting || !name.trim() ? 0.65 : 1,
              }}
            >
              {isSubmitting ? (
                <>
                  <Loader2 size={15} className="spin" />
                  <span>Creating Team...</span>
                </>
              ) : (
                <>
                  <Plus size={15} />
                  <span>Create Team</span>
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
