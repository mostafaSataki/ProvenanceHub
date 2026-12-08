import React, { useState, useEffect, useMemo } from 'react';
import {
  Cpu,
  Search,
  Plus,
  Edit2,
  Trash2,
  RefreshCw,
  X,
  AlertCircle,
  Grid,
  List,
  Loader2,
  Eye,
  CheckCircle,
  CheckCircle2,
  AlertTriangle,
  ExternalLink,
  Flame,
  Sparkles,
} from 'lucide-react';
import { api } from '../services/api';
import type {
  FrameworkTaxonomyItem,
  FrameworkTaxonomyCreatePayload,
  FrameworkTaxonomyUpdatePayload,
} from '../types';

export const FRAMEWORK_COLOR_PRESETS = [
  { label: 'PyTorch Red', hex: '#ee4c2c' },
  { label: 'HuggingFace Gold', hex: '#ff9d00' },
  { label: 'ONNX Blue', hex: '#005ced' },
  { label: 'TensorFlow Orange', hex: '#ff6f00' },
  { label: 'JAX Emerald', hex: '#10b981' },
  { label: 'vLLM Purple', hex: '#8b5cf6' },
  { label: 'DeepSpeed Cyan', hex: '#06b6d4' },
  { label: 'NVIDIA Green', hex: '#76b900' },
  { label: 'Paddle Blue', hex: '#0084ff' },
];

export const FRAMEWORK_ICON_PRESETS = [
  'cpu',
  'flame',
  'zap',
  'code',
  'layers',
  'rocket',
  'shield',
  'grid',
  'server',
];

interface FrameworksManagerProps {
  onOpenCreateExternal?: boolean;
  onResetOpenCreateExternal?: () => void;
}

export function FrameworksManager({
  onOpenCreateExternal,
  onResetOpenCreateExternal,
}: FrameworksManagerProps) {
  const [frameworks, setFrameworks] = useState<FrameworkTaxonomyItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [actionLoading, setActionLoading] = useState(false);
  const [error, setError] = useState('');
  const [successMsg, setSuccessMsg] = useState('');

  // Filtering & View Mode
  const [searchTerm, setSearchTerm] = useState('');
  const [activeFilter, setActiveFilter] = useState<'ALL' | 'ACTIVE' | 'INACTIVE'>('ALL');
  const [viewMode, setViewMode] = useState<'grid' | 'table'>('grid');

  // Modals
  const [showCreateModal, setShowCreateModal] = useState(false);
  const [showEditModal, setShowEditModal] = useState(false);
  const [showDeleteModal, setShowDeleteModal] = useState(false);
  const [showInspectModal, setShowInspectModal] = useState(false);
  const [selectedFramework, setSelectedFramework] = useState<FrameworkTaxonomyItem | null>(null);

  // Form fields
  const [formName, setFormName] = useState('');
  const [formSlug, setFormSlug] = useState('');
  const [slugManuallyEdited, setSlugManuallyEdited] = useState(false);
  const [formDescription, setFormDescription] = useState('');
  const [formWebsiteUrl, setFormWebsiteUrl] = useState('');
  const [formColor, setFormColor] = useState('#ee4c2c');
  const [formIconType, setFormIconType] = useState('cpu');
  const [formSortOrder, setFormSortOrder] = useState(0);
  const [formIsActive, setFormIsActive] = useState(true);
  const [formError, setFormError] = useState('');

  const loadFrameworks = async () => {
    setLoading(true);
    setError('');
    try {
      const data = await api.getFrameworks();
      setFrameworks(data);
    } catch (err: any) {
      setError(err?.message || 'Failed to load ML frameworks.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadFrameworks();
  }, []);

  useEffect(() => {
    if (onOpenCreateExternal) {
      handleOpenCreate();
      onResetOpenCreateExternal?.();
    }
  }, [onOpenCreateExternal]);

  const stats = useMemo(() => {
    const total = frameworks.length;
    const active = frameworks.filter((f) => f.is_active).length;
    const builtin = frameworks.filter((f) => f.is_builtin).length;
    const custom = total - builtin;
    return { total, active, builtin, custom };
  }, [frameworks]);

  const filteredFrameworks = useMemo(() => {
    return frameworks.filter((f) => {
      if (activeFilter === 'ACTIVE' && !f.is_active) return false;
      if (activeFilter === 'INACTIVE' && f.is_active) return false;

      if (searchTerm.trim()) {
        const q = searchTerm.toLowerCase();
        const matchName = f.name.toLowerCase().includes(q);
        const matchSlug = f.slug.toLowerCase().includes(q);
        const matchDesc = f.description.toLowerCase().includes(q);
        const matchUrl = f.website_url.toLowerCase().includes(q);
        if (!matchName && !matchSlug && !matchDesc && !matchUrl) return false;
      }
      return true;
    });
  }, [frameworks, activeFilter, searchTerm]);

  const handleOpenCreate = () => {
    setSelectedFramework(null);
    setFormName('');
    setFormSlug('');
    setSlugManuallyEdited(false);
    setFormDescription('');
    setFormWebsiteUrl('');
    setFormColor('#3b82f6');
    setFormIconType('cpu');
    setFormSortOrder(frameworks.length > 0 ? Math.max(...frameworks.map((f) => f.sort_order)) + 1 : 1);
    setFormIsActive(true);
    setFormError('');
    setShowCreateModal(true);
  };

  const handleNameChange = (val: string) => {
    setFormName(val);
    if (!slugManuallyEdited) {
      const generated = val
        .trim()
        .toLowerCase()
        .replace(/[^a-z0-9]+/g, '-')
        .replace(/^-+|-+$/g, '');
      setFormSlug(generated);
    }
  };

  const handleCreateSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!formName.trim() || !formSlug.trim()) {
      setFormError('Framework name and slug are required.');
      return;
    }

    setActionLoading(true);
    setFormError('');
    try {
      const payload: FrameworkTaxonomyCreatePayload = {
        name: formName.trim(),
        slug: formSlug.trim().toLowerCase(),
        description: formDescription.trim(),
        website_url: formWebsiteUrl.trim(),
        color: formColor,
        icon_type: formIconType,
        sort_order: Number(formSortOrder) || 0,
        is_active: formIsActive,
      };
      await api.createFramework(payload);
      setShowCreateModal(false);
      setSuccessMsg(`Framework '${payload.name}' successfully registered.`);
      setTimeout(() => setSuccessMsg(''), 4000);
      await loadFrameworks();
    } catch (err: any) {
      setFormError(err?.message || 'Failed to create ML framework.');
    } finally {
      setActionLoading(false);
    }
  };

  const handleOpenEdit = (item: FrameworkTaxonomyItem) => {
    setSelectedFramework(item);
    setFormName(item.name);
    setFormSlug(item.slug);
    setFormDescription(item.description);
    setFormWebsiteUrl(item.website_url);
    setFormColor(item.color || '#3b82f6');
    setFormIconType(item.icon_type || 'cpu');
    setFormSortOrder(item.sort_order);
    setFormIsActive(item.is_active);
    setFormError('');
    setShowEditModal(true);
  };

  const handleEditSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedFramework) return;
    if (!formName.trim()) {
      setFormError('Framework name is required.');
      return;
    }

    setActionLoading(true);
    setFormError('');
    try {
      const payload: FrameworkTaxonomyUpdatePayload = {
        name: formName.trim(),
        description: formDescription.trim(),
        website_url: formWebsiteUrl.trim(),
        color: formColor,
        icon_type: formIconType,
        sort_order: Number(formSortOrder) || 0,
        is_active: formIsActive,
      };
      await api.updateFramework(selectedFramework.id, payload);
      setShowEditModal(false);
      setSuccessMsg(`Framework '${formName.trim()}' updated successfully.`);
      setTimeout(() => setSuccessMsg(''), 4000);
      await loadFrameworks();
    } catch (err: any) {
      setFormError(err?.message || 'Failed to update ML framework.');
    } finally {
      setActionLoading(false);
    }
  };

  const handleOpenDelete = (item: FrameworkTaxonomyItem) => {
    setSelectedFramework(item);
    setFormError('');
    setShowDeleteModal(true);
  };

  const handleDeleteSubmit = async () => {
    if (!selectedFramework) return;
    setActionLoading(true);
    setFormError('');
    try {
      await api.deleteFramework(selectedFramework.id);
      setShowDeleteModal(false);
      setSuccessMsg(`Framework '${selectedFramework.name}' deleted successfully.`);
      setTimeout(() => setSuccessMsg(''), 4000);
      await loadFrameworks();
    } catch (err: any) {
      setFormError(err?.message || 'Failed to delete ML framework.');
    } finally {
      setActionLoading(false);
    }
  };

  const handleOpenInspect = (item: FrameworkTaxonomyItem) => {
    setSelectedFramework(item);
    setShowInspectModal(true);
  };

  return (
    <div className="taxonomy-mgr-container" style={{ display: 'flex', flexDirection: 'column', gap: '1.25rem', paddingBottom: '3rem' }}>
      {/* Notifications */}
      {successMsg && (
        <div className="alert-banner alert-success" role="status">
          <CheckCircle size={18} />
          <span>{successMsg}</span>
        </div>
      )}

      {error && (
        <div className="alert-banner alert-error" role="alert">
          <AlertCircle size={18} />
          <span>{error}</span>
        </div>
      )}

      {/* Universal KPI Stats Grid */}
      <div className="users-stats-grid">
        <div className="stat-card">
          <div className="stat-icon-wrapper amber-bg">
            <Flame size={20} className="text-amber" />
          </div>
          <div className="stat-content">
            <span className="stat-label">Total Frameworks</span>
            <span className="stat-val">{stats.total}</span>
          </div>
        </div>

        <div className="stat-card">
          <div className="stat-icon-wrapper emerald-bg">
            <CheckCircle2 size={20} className="text-emerald" />
          </div>
          <div className="stat-content">
            <span className="stat-label">Active Runtimes</span>
            <span className="stat-val">{stats.active}</span>
          </div>
        </div>

        <div className="stat-card">
          <div className="stat-icon-wrapper cyan-bg">
            <Cpu size={20} className="text-cyan" />
          </div>
          <div className="stat-content">
            <span className="stat-label">Built-in Standards</span>
            <span className="stat-val">{stats.builtin}</span>
          </div>
        </div>

        <div className="stat-card">
          <div className="stat-icon-wrapper purple-bg">
            <Sparkles size={20} className="text-purple" />
          </div>
          <div className="stat-content">
            <span className="stat-label">Custom Extensions</span>
            <span className="stat-val">{stats.custom}</span>
          </div>
        </div>
      </div>

      {/* Standard Search & Filter Toolbar */}
      <div className="users-toolbar" style={{ margin: '0.25rem 0 0.5rem 0' }}>
        <div className="search-box-wrapper">
          <Search size={16} className="search-box-icon" />
          <input
            type="text"
            className="search-box-input"
            placeholder="Search frameworks by name, slug, or website..."
            value={searchTerm}
            onChange={(e) => setSearchTerm(e.target.value)}
          />
          {searchTerm && (
            <button
              type="button"
              className="teams-search-clear"
              style={{ right: '0.85rem' }}
              onClick={() => setSearchTerm('')}
            >
              <X size={14} />
            </button>
          )}
        </div>

        <div className="filters-row">
          <select
            className="filter-select"
            value={activeFilter}
            onChange={(e) => setActiveFilter(e.target.value as any)}
          >
            <option value="ALL">All Status</option>
            <option value="ACTIVE">Active Only</option>
            <option value="INACTIVE">Inactive</option>
          </select>

          <button
            type="button"
            className="btn-refresh"
            onClick={loadFrameworks}
            title="Refresh Frameworks"
            disabled={loading}
          >
            <RefreshCw size={15} className={loading ? 'spin-icon' : ''} />
          </button>

          <div className="view-mode-toggle">
            <button
              type="button"
              className={`btn-icon ${viewMode === 'grid' ? 'active' : ''}`}
              onClick={() => setViewMode('grid')}
              title="Grid View"
            >
              <Grid size={15} />
            </button>
            <button
              type="button"
              className={`btn-icon ${viewMode === 'table' ? 'active' : ''}`}
              onClick={() => setViewMode('table')}
              title="Table View"
            >
              <List size={15} />
            </button>
          </div>
        </div>
      </div>

      {/* Main Content */}
      {loading ? (
        <div style={{ padding: '4rem 1rem', textAlign: 'center', color: 'var(--text-secondary, #94a3b8)' }}>
          <Loader2 size={32} className="animate-spin" style={{ margin: '0 auto 0.75rem' }} />
          <p>Loading ML frameworks...</p>
        </div>
      ) : filteredFrameworks.length === 0 ? (
        <div style={{ padding: '4rem 1rem', textAlign: 'center', background: 'var(--bg-card, #162034)', border: '1px dashed var(--border-color, #22324f)', borderRadius: '12px' }}>
          <Cpu size={36} style={{ margin: '0 auto 0.75rem', color: 'var(--text-secondary, #94a3b8)' }} />
          <h3 style={{ fontSize: '1.05rem', color: '#f8fafc', margin: '0 0 0.35rem 0' }}>No frameworks found</h3>
          <p style={{ color: 'var(--text-secondary, #94a3b8)', fontSize: '0.85rem', marginBottom: '1.25rem' }}>
            No frameworks match your search or filter settings.
          </p>
          <button type="button" className="btn btn-primary" onClick={handleOpenCreate}>
            <Plus size={15} />
            <span>Register New Framework</span>
          </button>
        </div>
      ) : viewMode === 'grid' ? (
        /* GRID VIEW */
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(320px, 1fr))', gap: '1.15rem' }}>
          {filteredFrameworks.map((fw) => (
            <div
              key={fw.id}
              className="framework-card"
              style={{
                background: 'var(--bg-card, #162034)',
                border: `1px solid ${fw.color ? fw.color + '44' : 'var(--border-color, #22324f)'}`,
                borderRadius: '12px',
                padding: '1.15rem',
                display: 'flex',
                flexDirection: 'column',
                justifyContent: 'space-between',
                transition: 'transform 0.15s, border-color 0.15s',
              }}
            >
              <div>
                <div style={{ display: 'flex', alignItems: 'flex-start', justifyContent: 'space-between', gap: '0.5rem', marginBottom: '0.65rem' }}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: '0.65rem' }}>
                    <div
                      style={{
                        width: 38,
                        height: 38,
                        borderRadius: '8px',
                        background: `${fw.color}1c`,
                        border: `1px solid ${fw.color}55`,
                        display: 'flex',
                        alignItems: 'center',
                        justifyContent: 'center',
                        color: fw.color || '#3b82f6',
                      }}
                    >
                      <Cpu size={20} />
                    </div>
                    <div>
                      <h4 style={{ margin: 0, fontSize: '0.98rem', fontWeight: 700, color: '#f8fafc' }}>
                        {fw.name}
                      </h4>
                      <code style={{ fontSize: '0.74rem', color: 'var(--text-secondary, #94a3b8)', background: 'rgba(0,0,0,0.25)', padding: '2px 5px', borderRadius: '4px' }}>
                        {fw.slug}
                      </code>
                    </div>
                  </div>

                  <div style={{ display: 'flex', alignItems: 'center', gap: '0.35rem' }}>
                    {fw.is_builtin ? (
                      <span style={{ fontSize: '0.68rem', padding: '2px 7px', borderRadius: '4px', background: 'rgba(56, 189, 248, 0.15)', color: '#38bdf8', fontWeight: 600 }}>
                        BUILT-IN
                      </span>
                    ) : (
                      <span style={{ fontSize: '0.68rem', padding: '2px 7px', borderRadius: '4px', background: 'rgba(192, 132, 252, 0.15)', color: '#c084fc', fontWeight: 600 }}>
                        CUSTOM
                      </span>
                    )}

                    <span style={{ fontSize: '0.68rem', padding: '2px 7px', borderRadius: '4px', background: fw.is_active ? 'rgba(16, 185, 129, 0.15)' : 'rgba(239, 68, 68, 0.15)', color: fw.is_active ? '#34d399' : '#f87171', fontWeight: 600 }}>
                      {fw.is_active ? 'ACTIVE' : 'DISABLED'}
                    </span>
                  </div>
                </div>

                <p style={{ fontSize: '0.82rem', color: 'var(--text-secondary, #cbd5e1)', lineHeight: 1.5, minHeight: '2.8rem', margin: '0.5rem 0' }}>
                  {fw.description || 'No detailed framework description provided.'}
                </p>

                {fw.website_url && (
                  <div style={{ marginBottom: '0.5rem' }}>
                    <a
                      href={fw.website_url}
                      target="_blank"
                      rel="noopener noreferrer"
                      style={{ fontSize: '0.75rem', color: '#38bdf8', display: 'inline-flex', alignItems: 'center', gap: '0.3rem', textDecoration: 'none' }}
                    >
                      <ExternalLink size={12} />
                      <span>{fw.website_url.replace(/^https?:\/\//, '')}</span>
                    </a>
                  </div>
                )}

                <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem', fontSize: '0.75rem', color: 'var(--text-secondary, #94a3b8)', marginTop: '0.4rem' }}>
                  <span>Weight: <strong>{fw.sort_order}</strong></span>
                  <span>Color: <strong style={{ color: fw.color }}>{fw.color}</strong></span>
                </div>
              </div>

              {/* Action Buttons */}
              <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'flex-end', gap: '0.4rem', borderTop: '1px solid var(--border-color, #22324f)', paddingTop: '0.75rem', marginTop: '0.85rem' }}>
                <button
                  type="button"
                  className="btn btn-secondary"
                  style={{ padding: '0.35rem 0.6rem', fontSize: '0.75rem' }}
                  onClick={() => handleOpenInspect(fw)}
                  title="Inspect Details"
                >
                  <Eye size={13} />
                  <span>Inspect</span>
                </button>

                <button
                  type="button"
                  className="btn btn-secondary"
                  style={{ padding: '0.35rem 0.6rem', fontSize: '0.75rem' }}
                  onClick={() => handleOpenEdit(fw)}
                  title="Edit Framework"
                >
                  <Edit2 size={13} />
                  <span>Edit</span>
                </button>

                {!fw.is_builtin && (
                  <button
                    type="button"
                    className="btn btn-danger"
                    style={{ padding: '0.35rem 0.6rem', fontSize: '0.75rem' }}
                    onClick={() => handleOpenDelete(fw)}
                    title="Delete Framework"
                  >
                    <Trash2 size={13} />
                    <span>Delete</span>
                  </button>
                )}
              </div>
            </div>
          ))}
        </div>
      ) : (
        /* TABLE VIEW */
        <div style={{ background: 'var(--bg-card, #162034)', border: '1px solid var(--border-color, #22324f)', borderRadius: '10px', overflowX: 'auto' }}>
          <table className="data-table" style={{ width: '100%', borderCollapse: 'collapse', fontSize: '0.84rem' }}>
            <thead>
              <tr style={{ background: 'rgba(0,0,0,0.2)', borderBottom: '1px solid var(--border-color, #22324f)', textAlign: 'left', color: 'var(--text-secondary, #94a3b8)' }}>
                <th style={{ padding: '0.75rem 1rem' }}>Framework Name</th>
                <th style={{ padding: '0.75rem 1rem' }}>Identifier (Slug)</th>
                <th style={{ padding: '0.75rem 1rem' }}>Documentation URL</th>
                <th style={{ padding: '0.75rem 1rem' }}>Description</th>
                <th style={{ padding: '0.75rem 1rem' }}>Status</th>
                <th style={{ padding: '0.75rem 1rem', textAlign: 'right' }}>Actions</th>
              </tr>
            </thead>
            <tbody>
              {filteredFrameworks.map((fw) => (
                <tr key={fw.id} style={{ borderBottom: '1px solid var(--border-color, #22324f)' }}>
                  <td style={{ padding: '0.75rem 1rem', fontWeight: 600, color: '#f8fafc' }}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
                      <span style={{ width: 10, height: 10, borderRadius: '50%', background: fw.color }} />
                      <span>{fw.name}</span>
                    </div>
                  </td>
                  <td style={{ padding: '0.75rem 1rem' }}>
                    <code style={{ fontSize: '0.75rem', background: 'rgba(0,0,0,0.25)', padding: '2px 6px', borderRadius: '4px' }}>
                      {fw.slug}
                    </code>
                  </td>
                  <td style={{ padding: '0.75rem 1rem' }}>
                    {fw.website_url ? (
                      <a href={fw.website_url} target="_blank" rel="noopener noreferrer" style={{ color: '#38bdf8', textDecoration: 'none', display: 'inline-flex', alignItems: 'center', gap: '0.3rem' }}>
                        <ExternalLink size={12} />
                        <span>{fw.website_url.replace(/^https?:\/\//, '').slice(0, 24)}...</span>
                      </a>
                    ) : (
                      <span style={{ color: 'var(--text-secondary, #94a3b8)' }}>—</span>
                    )}
                  </td>
                  <td style={{ padding: '0.75rem 1rem', maxWidth: '280px', color: '#cbd5e1', whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>
                    {fw.description || '—'}
                  </td>
                  <td style={{ padding: '0.75rem 1rem' }}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: '0.4rem' }}>
                      <span style={{ fontSize: '0.7rem', padding: '2px 6px', borderRadius: '4px', background: fw.is_active ? 'rgba(16, 185, 129, 0.15)' : 'rgba(239, 68, 68, 0.15)', color: fw.is_active ? '#34d399' : '#f87171' }}>
                        {fw.is_active ? 'Active' : 'Disabled'}
                      </span>
                      {fw.is_builtin && (
                        <span style={{ fontSize: '0.7rem', padding: '2px 6px', borderRadius: '4px', background: 'rgba(56, 189, 248, 0.15)', color: '#38bdf8' }}>
                          Built-in
                        </span>
                      )}
                    </div>
                  </td>
                  <td style={{ padding: '0.75rem 1rem', textAlign: 'right' }}>
                    <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'flex-end', gap: '0.35rem' }}>
                      <button
                        type="button"
                        className="btn btn-secondary"
                        style={{ padding: '0.25rem 0.5rem', fontSize: '0.75rem' }}
                        onClick={() => handleOpenInspect(fw)}
                      >
                        <Eye size={12} />
                      </button>
                      <button
                        type="button"
                        className="btn btn-secondary"
                        style={{ padding: '0.25rem 0.5rem', fontSize: '0.75rem' }}
                        onClick={() => handleOpenEdit(fw)}
                      >
                        <Edit2 size={12} />
                      </button>
                      {!fw.is_builtin && (
                        <button
                          type="button"
                          className="btn btn-danger"
                          style={{ padding: '0.25rem 0.5rem', fontSize: '0.75rem' }}
                          onClick={() => handleOpenDelete(fw)}
                        >
                          <Trash2 size={12} />
                        </button>
                      )}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {/* CREATE MODAL */}
      {showCreateModal && (
        <div className="modal-backdrop" style={{ position: 'fixed', inset: 0, background: 'rgba(0,0,0,0.7)', zIndex: 9999, display: 'flex', alignItems: 'center', justifyContent: 'center', padding: '1rem' }}>
          <div className="modal-card" style={{ background: 'var(--bg-card, #162034)', border: '1px solid var(--border-color, #22324f)', borderRadius: '12px', width: '100%', maxWidth: '580px', maxHeight: '90vh', overflowY: 'auto', padding: '1.5rem', boxShadow: '0 20px 40px rgba(0,0,0,0.5)' }}>
            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: '1.25rem', borderBottom: '1px solid var(--border-color, #22324f)', paddingBottom: '0.85rem' }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
                <Cpu size={20} className="text-orange" />
                <h3 style={{ margin: 0, fontSize: '1.15rem', color: '#f8fafc' }}>Register Machine Learning Framework</h3>
              </div>
              <button type="button" className="btn btn-secondary" style={{ padding: '0.3rem', width: 28, height: 28 }} onClick={() => setShowCreateModal(false)}>
                <X size={16} />
              </button>
            </div>

            {formError && (
              <div className="alert-banner alert-error" style={{ marginBottom: '1rem', padding: '0.65rem 0.85rem', display: 'flex', alignItems: 'center', gap: '0.5rem', background: 'rgba(239, 68, 68, 0.1)', border: '1px solid rgba(239, 68, 68, 0.3)', borderRadius: '6px', color: '#f87171', fontSize: '0.85rem' }}>
                <AlertCircle size={16} />
                <span>{formError}</span>
              </div>
            )}

            <form onSubmit={handleCreateSubmit}>
              <div className="form-group" style={{ marginBottom: '1rem' }}>
                <label className="form-label" style={{ display: 'block', fontSize: '0.82rem', fontWeight: 600, color: '#f8fafc', marginBottom: '0.35rem' }}>
                  Framework Name *
                </label>
                <input
                  type="text"
                  className="form-control"
                  placeholder="e.g. Apple MLX"
                  value={formName}
                  onChange={(e) => handleNameChange(e.target.value)}
                  required
                  style={{ width: '100%' }}
                />
              </div>

              <div className="form-group" style={{ marginBottom: '1rem' }}>
                <label className="form-label" style={{ display: 'block', fontSize: '0.82rem', fontWeight: 600, color: '#f8fafc', marginBottom: '0.35rem' }}>
                  Framework Slug * (Unique Identifier)
                </label>
                <input
                  type="text"
                  className="form-control"
                  placeholder="e.g. apple-mlx"
                  value={formSlug}
                  onChange={(e) => {
                    setFormSlug(e.target.value);
                    setSlugManuallyEdited(true);
                  }}
                  required
                  style={{ width: '100%', fontFamily: 'monospace' }}
                />
                <small style={{ color: 'var(--text-secondary, #94a3b8)', fontSize: '0.74rem' }}>
                  Lowercase letters, digits, and hyphens only. Used in model specs and training configurations.
                </small>
              </div>

              <div className="form-group" style={{ marginBottom: '1rem' }}>
                <label className="form-label" style={{ display: 'block', fontSize: '0.82rem', fontWeight: 600, color: '#f8fafc', marginBottom: '0.35rem' }}>
                  Website or Documentation URL
                </label>
                <input
                  type="url"
                  className="form-control"
                  placeholder="https://github.com/..."
                  value={formWebsiteUrl}
                  onChange={(e) => setFormWebsiteUrl(e.target.value)}
                  style={{ width: '100%' }}
                />
              </div>

              <div className="form-group" style={{ marginBottom: '1rem' }}>
                <label className="form-label" style={{ display: 'block', fontSize: '0.82rem', fontWeight: 600, color: '#f8fafc', marginBottom: '0.35rem' }}>
                  Description
                </label>
                <textarea
                  className="form-control"
                  rows={3}
                  placeholder="Brief summary of execution speed, targeted hardware, or features..."
                  value={formDescription}
                  onChange={(e) => setFormDescription(e.target.value)}
                  style={{ width: '100%', resize: 'vertical' }}
                />
              </div>

              {/* Color Presets */}
              <div className="form-group" style={{ marginBottom: '1rem' }}>
                <label className="form-label" style={{ display: 'block', fontSize: '0.82rem', fontWeight: 600, color: '#f8fafc', marginBottom: '0.35rem' }}>
                  Theme Brand Color
                </label>
                <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', flexWrap: 'wrap', marginBottom: '0.5rem' }}>
                  {FRAMEWORK_COLOR_PRESETS.map((preset) => (
                    <button
                      key={preset.hex}
                      type="button"
                      style={{
                        width: 28,
                        height: 28,
                        borderRadius: '6px',
                        background: preset.hex,
                        border: formColor === preset.hex ? '2px solid #ffffff' : '1px solid rgba(255,255,255,0.2)',
                        cursor: 'pointer',
                      }}
                      onClick={() => setFormColor(preset.hex)}
                      title={preset.label}
                    />
                  ))}
                  <input
                    type="color"
                    value={formColor}
                    onChange={(e) => setFormColor(e.target.value)}
                    style={{ width: 32, height: 32, padding: 0, border: 'none', cursor: 'pointer', borderRadius: '4px', background: 'transparent' }}
                  />
                </div>
              </div>

              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '1rem', marginBottom: '1.25rem' }}>
                <div className="form-group">
                  <label className="form-label" style={{ display: 'block', fontSize: '0.82rem', fontWeight: 600, color: '#f8fafc', marginBottom: '0.35rem' }}>
                    Icon Identifier
                  </label>
                  <select
                    className="form-control"
                    value={formIconType}
                    onChange={(e) => setFormIconType(e.target.value)}
                    style={{ width: '100%' }}
                  >
                    {FRAMEWORK_ICON_PRESETS.map((icon) => (
                      <option key={icon} value={icon}>{icon}</option>
                    ))}
                  </select>
                </div>

                <div className="form-group">
                  <label className="form-label" style={{ display: 'block', fontSize: '0.82rem', fontWeight: 600, color: '#f8fafc', marginBottom: '0.35rem' }}>
                    Sort Order Weight
                  </label>
                  <input
                    type="number"
                    className="form-control"
                    value={formSortOrder}
                    onChange={(e) => setFormSortOrder(parseInt(e.target.value) || 0)}
                    style={{ width: '100%' }}
                  />
                </div>
              </div>

              <div style={{ display: 'flex', alignItems: 'center', gap: '0.6rem', marginBottom: '1.5rem', background: 'rgba(0,0,0,0.2)', padding: '0.75rem', borderRadius: '8px' }}>
                <input
                  type="checkbox"
                  id="fw-create-active"
                  checked={formIsActive}
                  onChange={(e) => setFormIsActive(e.target.checked)}
                  style={{ width: 16, height: 16, cursor: 'pointer' }}
                />
                <label htmlFor="fw-create-active" style={{ fontSize: '0.85rem', color: '#f8fafc', cursor: 'pointer' }}>
                  Active for model assignment and catalog filter selection
                </label>
              </div>

              <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'flex-end', gap: '0.65rem' }}>
                <button type="button" className="btn btn-secondary" onClick={() => setShowCreateModal(false)} disabled={actionLoading}>
                  Cancel
                </button>
                <button type="submit" className="btn btn-primary" disabled={actionLoading} style={{ display: 'flex', alignItems: 'center', gap: '0.4rem' }}>
                  {actionLoading && <Loader2 size={15} className="animate-spin" />}
                  <span>Save Framework</span>
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* EDIT MODAL */}
      {showEditModal && selectedFramework && (
        <div className="modal-backdrop" style={{ position: 'fixed', inset: 0, background: 'rgba(0,0,0,0.7)', zIndex: 9999, display: 'flex', alignItems: 'center', justifyContent: 'center', padding: '1rem' }}>
          <div className="modal-card" style={{ background: 'var(--bg-card, #162034)', border: '1px solid var(--border-color, #22324f)', borderRadius: '12px', width: '100%', maxWidth: '580px', maxHeight: '90vh', overflowY: 'auto', padding: '1.5rem', boxShadow: '0 20px 40px rgba(0,0,0,0.5)' }}>
            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: '1.25rem', borderBottom: '1px solid var(--border-color, #22324f)', paddingBottom: '0.85rem' }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
                <Edit2 size={18} className="text-orange" />
                <h3 style={{ margin: 0, fontSize: '1.15rem', color: '#f8fafc' }}>Edit Framework: {selectedFramework.name}</h3>
              </div>
              <button type="button" className="btn btn-secondary" style={{ padding: '0.3rem', width: 28, height: 28 }} onClick={() => setShowEditModal(false)}>
                <X size={16} />
              </button>
            </div>

            {formError && (
              <div className="alert-banner alert-error" style={{ marginBottom: '1rem', padding: '0.65rem 0.85rem', display: 'flex', alignItems: 'center', gap: '0.5rem', background: 'rgba(239, 68, 68, 0.1)', border: '1px solid rgba(239, 68, 68, 0.3)', borderRadius: '6px', color: '#f87171', fontSize: '0.85rem' }}>
                <AlertCircle size={16} />
                <span>{formError}</span>
              </div>
            )}

            <form onSubmit={handleEditSubmit}>
              <div className="form-group" style={{ marginBottom: '1rem' }}>
                <label className="form-label" style={{ display: 'block', fontSize: '0.82rem', fontWeight: 600, color: '#f8fafc', marginBottom: '0.35rem' }}>
                  Framework Name *
                </label>
                <input
                  type="text"
                  className="form-control"
                  value={formName}
                  onChange={(e) => setFormName(e.target.value)}
                  required
                  style={{ width: '100%' }}
                />
              </div>

              <div className="form-group" style={{ marginBottom: '1rem' }}>
                <label className="form-label" style={{ display: 'block', fontSize: '0.82rem', fontWeight: 600, color: '#f8fafc', marginBottom: '0.35rem' }}>
                  Slug (Immutable Key)
                </label>
                <input
                  type="text"
                  className="form-control"
                  value={formSlug}
                  disabled
                  style={{ width: '100%', fontFamily: 'monospace', opacity: 0.65 }}
                />
              </div>

              <div className="form-group" style={{ marginBottom: '1rem' }}>
                <label className="form-label" style={{ display: 'block', fontSize: '0.82rem', fontWeight: 600, color: '#f8fafc', marginBottom: '0.35rem' }}>
                  Website or Documentation URL
                </label>
                <input
                  type="url"
                  className="form-control"
                  value={formWebsiteUrl}
                  onChange={(e) => setFormWebsiteUrl(e.target.value)}
                  style={{ width: '100%' }}
                />
              </div>

              <div className="form-group" style={{ marginBottom: '1rem' }}>
                <label className="form-label" style={{ display: 'block', fontSize: '0.82rem', fontWeight: 600, color: '#f8fafc', marginBottom: '0.35rem' }}>
                  Description
                </label>
                <textarea
                  className="form-control"
                  rows={3}
                  value={formDescription}
                  onChange={(e) => setFormDescription(e.target.value)}
                  style={{ width: '100%', resize: 'vertical' }}
                />
              </div>

              {/* Color Presets */}
              <div className="form-group" style={{ marginBottom: '1rem' }}>
                <label className="form-label" style={{ display: 'block', fontSize: '0.82rem', fontWeight: 600, color: '#f8fafc', marginBottom: '0.35rem' }}>
                  Theme Brand Color
                </label>
                <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', flexWrap: 'wrap', marginBottom: '0.5rem' }}>
                  {FRAMEWORK_COLOR_PRESETS.map((preset) => (
                    <button
                      key={preset.hex}
                      type="button"
                      style={{
                        width: 28,
                        height: 28,
                        borderRadius: '6px',
                        background: preset.hex,
                        border: formColor === preset.hex ? '2px solid #ffffff' : '1px solid rgba(255,255,255,0.2)',
                        cursor: 'pointer',
                      }}
                      onClick={() => setFormColor(preset.hex)}
                      title={preset.label}
                    />
                  ))}
                  <input
                    type="color"
                    value={formColor}
                    onChange={(e) => setFormColor(e.target.value)}
                    style={{ width: 32, height: 32, padding: 0, border: 'none', cursor: 'pointer', borderRadius: '4px', background: 'transparent' }}
                  />
                </div>
              </div>

              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '1rem', marginBottom: '1.25rem' }}>
                <div className="form-group">
                  <label className="form-label" style={{ display: 'block', fontSize: '0.82rem', fontWeight: 600, color: '#f8fafc', marginBottom: '0.35rem' }}>
                    Icon Identifier
                  </label>
                  <select
                    className="form-control"
                    value={formIconType}
                    onChange={(e) => setFormIconType(e.target.value)}
                    style={{ width: '100%' }}
                  >
                    {FRAMEWORK_ICON_PRESETS.map((icon) => (
                      <option key={icon} value={icon}>{icon}</option>
                    ))}
                  </select>
                </div>

                <div className="form-group">
                  <label className="form-label" style={{ display: 'block', fontSize: '0.82rem', fontWeight: 600, color: '#f8fafc', marginBottom: '0.35rem' }}>
                    Sort Order Weight
                  </label>
                  <input
                    type="number"
                    className="form-control"
                    value={formSortOrder}
                    onChange={(e) => setFormSortOrder(parseInt(e.target.value) || 0)}
                    style={{ width: '100%' }}
                  />
                </div>
              </div>

              <div style={{ display: 'flex', alignItems: 'center', gap: '0.6rem', marginBottom: '1.5rem', background: 'rgba(0,0,0,0.2)', padding: '0.75rem', borderRadius: '8px' }}>
                <input
                  type="checkbox"
                  id="fw-edit-active"
                  checked={formIsActive}
                  onChange={(e) => setFormIsActive(e.target.checked)}
                  style={{ width: 16, height: 16, cursor: 'pointer' }}
                />
                <label htmlFor="fw-edit-active" style={{ fontSize: '0.85rem', color: '#f8fafc', cursor: 'pointer' }}>
                  Active for model assignment and catalog filter selection
                </label>
              </div>

              <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'flex-end', gap: '0.65rem' }}>
                <button type="button" className="btn btn-secondary" onClick={() => setShowEditModal(false)} disabled={actionLoading}>
                  Cancel
                </button>
                <button type="submit" className="btn btn-primary" disabled={actionLoading} style={{ display: 'flex', alignItems: 'center', gap: '0.4rem' }}>
                  {actionLoading && <Loader2 size={15} className="animate-spin" />}
                  <span>Save Changes</span>
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* DELETE CONFIRMATION MODAL */}
      {showDeleteModal && selectedFramework && (
        <div className="modal-backdrop" style={{ position: 'fixed', inset: 0, background: 'rgba(0,0,0,0.7)', zIndex: 9999, display: 'flex', alignItems: 'center', justifyContent: 'center', padding: '1rem' }}>
          <div className="modal-card" style={{ background: 'var(--bg-card, #162034)', border: '1px solid rgba(239, 68, 68, 0.4)', borderRadius: '12px', width: '100%', maxWidth: '480px', padding: '1.5rem', boxShadow: '0 20px 40px rgba(0,0,0,0.6)' }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: '0.65rem', marginBottom: '1rem' }}>
              <div style={{ width: 40, height: 40, borderRadius: '50%', background: 'rgba(239, 68, 68, 0.15)', display: 'flex', alignItems: 'center', justifyContent: 'center', color: '#f87171' }}>
                <AlertTriangle size={22} />
              </div>
              <h3 style={{ margin: 0, fontSize: '1.15rem', color: '#f8fafc' }}>Confirm Framework Deletion</h3>
            </div>

            <p style={{ fontSize: '0.88rem', color: '#cbd5e1', lineHeight: 1.6, marginBottom: '1.25rem' }}>
              Are you sure you want to delete ML framework <strong>{selectedFramework.name}</strong> (<code style={{ color: '#38bdf8' }}>{selectedFramework.slug}</code>)?
            </p>

            {formError && (
              <div className="alert-banner alert-error" style={{ marginBottom: '1rem', padding: '0.65rem 0.85rem', display: 'flex', alignItems: 'center', gap: '0.5rem', background: 'rgba(239, 68, 68, 0.1)', border: '1px solid rgba(239, 68, 68, 0.3)', borderRadius: '6px', color: '#f87171', fontSize: '0.85rem' }}>
                <AlertCircle size={16} />
                <span>{formError}</span>
              </div>
            )}

            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'flex-end', gap: '0.65rem' }}>
              <button type="button" className="btn btn-secondary" onClick={() => setShowDeleteModal(false)} disabled={actionLoading}>
                Cancel
              </button>
              <button
                type="button"
                className="btn btn-danger"
                disabled={actionLoading}
                onClick={handleDeleteSubmit}
                style={{ display: 'flex', alignItems: 'center', gap: '0.4rem', background: '#ef4444', color: '#ffffff', border: 'none' }}
              >
                {actionLoading && <Loader2 size={15} className="animate-spin" />}
                <span>Delete Permanently</span>
              </button>
            </div>
          </div>
        </div>
      )}

      {/* INSPECT MODAL */}
      {showInspectModal && selectedFramework && (
        <div className="modal-backdrop" style={{ position: 'fixed', inset: 0, background: 'rgba(0,0,0,0.7)', zIndex: 9999, display: 'flex', alignItems: 'center', justifyContent: 'center', padding: '1rem' }}>
          <div className="modal-card" style={{ background: 'var(--bg-card, #162034)', border: '1px solid var(--border-color, #22324f)', borderRadius: '12px', width: '100%', maxWidth: '540px', padding: '1.5rem', boxShadow: '0 20px 40px rgba(0,0,0,0.5)' }}>
            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: '1.25rem', borderBottom: '1px solid var(--border-color, #22324f)', paddingBottom: '0.85rem' }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
                <Eye size={18} className="text-cyan" />
                <h3 style={{ margin: 0, fontSize: '1.15rem', color: '#f8fafc' }}>ML Framework Details</h3>
              </div>
              <button type="button" className="btn btn-secondary" style={{ padding: '0.3rem', width: 28, height: 28 }} onClick={() => setShowInspectModal(false)}>
                <X size={16} />
              </button>
            </div>

            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '0.85rem', marginBottom: '1.25rem', fontSize: '0.85rem' }}>
              <div>
                <span style={{ color: 'var(--text-secondary, #94a3b8)', display: 'block', fontSize: '0.75rem' }}>Name:</span>
                <strong style={{ color: '#f8fafc' }}>{selectedFramework.name}</strong>
              </div>
              <div>
                <span style={{ color: 'var(--text-secondary, #94a3b8)', display: 'block', fontSize: '0.75rem' }}>Slug:</span>
                <code style={{ color: '#38bdf8' }}>{selectedFramework.slug}</code>
              </div>
              <div>
                <span style={{ color: 'var(--text-secondary, #94a3b8)', display: 'block', fontSize: '0.75rem' }}>System Type:</span>
                <span style={{ color: selectedFramework.is_builtin ? '#38bdf8' : '#c084fc', fontWeight: 600 }}>
                  {selectedFramework.is_builtin ? 'System Standard (Built-in)' : 'Custom Defined'}
                </span>
              </div>
              <div>
                <span style={{ color: 'var(--text-secondary, #94a3b8)', display: 'block', fontSize: '0.75rem' }}>Status:</span>
                <span style={{ color: selectedFramework.is_active ? '#34d399' : '#f87171', fontWeight: 600 }}>
                  {selectedFramework.is_active ? 'Active' : 'Disabled'}
                </span>
              </div>
              <div>
                <span style={{ color: 'var(--text-secondary, #94a3b8)', display: 'block', fontSize: '0.75rem' }}>Sort Weight:</span>
                <span style={{ color: '#f8fafc' }}>{selectedFramework.sort_order}</span>
              </div>
              <div>
                <span style={{ color: 'var(--text-secondary, #94a3b8)', display: 'block', fontSize: '0.75rem' }}>Brand Color:</span>
                <span style={{ color: selectedFramework.color, fontWeight: 700 }}>{selectedFramework.color}</span>
              </div>
            </div>

            {selectedFramework.website_url && (
              <div style={{ marginBottom: '1rem' }}>
                <span style={{ color: 'var(--text-secondary, #94a3b8)', display: 'block', fontSize: '0.75rem', marginBottom: '0.25rem' }}>Website:</span>
                <a href={selectedFramework.website_url} target="_blank" rel="noopener noreferrer" style={{ color: '#38bdf8', fontSize: '0.85rem', display: 'inline-flex', alignItems: 'center', gap: '0.4rem', textDecoration: 'none' }}>
                  <ExternalLink size={13} />
                  <span>{selectedFramework.website_url}</span>
                </a>
              </div>
            )}

            <div style={{ marginBottom: '1.25rem' }}>
              <span style={{ color: 'var(--text-secondary, #94a3b8)', display: 'block', fontSize: '0.75rem', marginBottom: '0.35rem' }}>Description:</span>
              <p style={{ background: 'rgba(0,0,0,0.25)', padding: '0.75rem', borderRadius: '6px', fontSize: '0.84rem', color: '#cbd5e1', margin: 0, lineHeight: 1.5 }}>
                {selectedFramework.description || 'No description provided.'}
              </p>
            </div>

            <div style={{ display: 'flex', justifyContent: 'flex-end' }}>
              <button type="button" className="btn btn-secondary" onClick={() => setShowInspectModal(false)}>
                Close
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
