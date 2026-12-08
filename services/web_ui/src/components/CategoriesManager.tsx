import React, { useState, useEffect, useMemo } from 'react';
import {
  Layers,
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
  Tag,
  Sparkles,
} from 'lucide-react';
import { api } from '../services/api';
import type {
  TaxonomyCategoryItem,
  TaxonomyCategoryCreatePayload,
  TaxonomyCategoryUpdatePayload,
} from '../types';

export const COLOR_PRESETS = [
  { label: 'Purple', hex: '#a855f7', bg: 'rgba(168, 85, 247, 0.12)' },
  { label: 'Cyan', hex: '#06b6d4', bg: 'rgba(6, 182, 212, 0.12)' },
  { label: 'Emerald', hex: '#10b981', bg: 'rgba(16, 185, 129, 0.12)' },
  { label: 'Amber', hex: '#f59e0b', bg: 'rgba(245, 158, 11, 0.12)' },
  { label: 'Blue', hex: '#3b82f6', bg: 'rgba(59, 130, 246, 0.12)' },
  { label: 'Rose', hex: '#f43f5e', bg: 'rgba(244, 63, 94, 0.12)' },
  { label: 'Pink', hex: '#ec4899', bg: 'rgba(236, 72, 153, 0.12)' },
  { label: 'Sky', hex: '#38bdf8', bg: 'rgba(56, 189, 248, 0.12)' },
];

export const ICON_PRESETS = [
  'layers',
  'eye',
  'file-text',
  'mic',
  'database',
  'code',
  'sparkles',
  'cpu',
  'grid',
  'tag',
];

interface CategoriesManagerProps {
  onOpenCreateExternal?: boolean;
  onResetOpenCreateExternal?: () => void;
}

export function CategoriesManager({
  onOpenCreateExternal,
  onResetOpenCreateExternal,
}: CategoriesManagerProps) {
  const [categories, setCategories] = useState<TaxonomyCategoryItem[]>([]);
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
  const [selectedCategory, setSelectedCategory] = useState<TaxonomyCategoryItem | null>(null);

  // Form fields
  const [formName, setFormName] = useState('');
  const [formSlug, setFormSlug] = useState('');
  const [slugManuallyEdited, setSlugManuallyEdited] = useState(false);
  const [formDescription, setFormDescription] = useState('');
  const [formColor, setFormColor] = useState('#3b82f6');
  const [formBgColor, setFormBgColor] = useState('rgba(59, 130, 246, 0.12)');
  const [formIconType, setFormIconType] = useState('layers');
  const [formSortOrder, setFormSortOrder] = useState(0);
  const [formIsActive, setFormIsActive] = useState(true);
  const [formError, setFormError] = useState('');

  const loadCategories = async () => {
    setLoading(true);
    setError('');
    try {
      const data = await api.getCategories();
      setCategories(data);
    } catch (err: any) {
      setError(err?.message || 'Failed to load taxonomy categories.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadCategories();
  }, []);

  useEffect(() => {
    if (onOpenCreateExternal) {
      handleOpenCreate();
      onResetOpenCreateExternal?.();
    }
  }, [onOpenCreateExternal]);

  const stats = useMemo(() => {
    const total = categories.length;
    const active = categories.filter((c) => c.is_active).length;
    const builtin = categories.filter((c) => c.is_builtin).length;
    const custom = total - builtin;
    return { total, active, builtin, custom };
  }, [categories]);

  const filteredCategories = useMemo(() => {
    return categories.filter((c) => {
      if (activeFilter === 'ACTIVE' && !c.is_active) return false;
      if (activeFilter === 'INACTIVE' && c.is_active) return false;

      if (searchTerm.trim()) {
        const q = searchTerm.toLowerCase();
        const matchName = c.name.toLowerCase().includes(q);
        const matchSlug = c.slug.toLowerCase().includes(q);
        const matchDesc = c.description.toLowerCase().includes(q);
        if (!matchName && !matchSlug && !matchDesc) return false;
      }
      return true;
    });
  }, [categories, activeFilter, searchTerm]);

  const handleOpenCreate = () => {
    setSelectedCategory(null);
    setFormName('');
    setFormSlug('');
    setSlugManuallyEdited(false);
    setFormDescription('');
    setFormColor('#3b82f6');
    setFormBgColor('rgba(59, 130, 246, 0.12)');
    setFormIconType('layers');
    setFormSortOrder(categories.length > 0 ? Math.max(...categories.map((c) => c.sort_order)) + 1 : 1);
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

  const handleSelectColorPreset = (hex: string, bg: string) => {
    setFormColor(hex);
    setFormBgColor(bg);
  };

  const handleCreateSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!formName.trim() || !formSlug.trim()) {
      setFormError('Category name and slug are required.');
      return;
    }

    setActionLoading(true);
    setFormError('');
    try {
      const payload: TaxonomyCategoryCreatePayload = {
        name: formName.trim(),
        slug: formSlug.trim().toLowerCase(),
        description: formDescription.trim(),
        color: formColor,
        bg_color: formBgColor,
        icon_type: formIconType,
        sort_order: Number(formSortOrder) || 0,
        is_active: formIsActive,
      };
      await api.createCategory(payload);
      setShowCreateModal(false);
      setSuccessMsg(`Category '${payload.name}' successfully registered.`);
      setTimeout(() => setSuccessMsg(''), 4000);
      await loadCategories();
    } catch (err: any) {
      setFormError(err?.message || 'Failed to create taxonomy category.');
    } finally {
      setActionLoading(false);
    }
  };

  const handleOpenEdit = (item: TaxonomyCategoryItem) => {
    setSelectedCategory(item);
    setFormName(item.name);
    setFormSlug(item.slug);
    setFormDescription(item.description);
    setFormColor(item.color || '#3b82f6');
    setFormBgColor(item.bg_color || 'rgba(59, 130, 246, 0.12)');
    setFormIconType(item.icon_type || 'layers');
    setFormSortOrder(item.sort_order);
    setFormIsActive(item.is_active);
    setFormError('');
    setShowEditModal(true);
  };

  const handleEditSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedCategory) return;
    if (!formName.trim()) {
      setFormError('Category name is required.');
      return;
    }

    setActionLoading(true);
    setFormError('');
    try {
      const payload: TaxonomyCategoryUpdatePayload = {
        name: formName.trim(),
        description: formDescription.trim(),
        color: formColor,
        bg_color: formBgColor,
        icon_type: formIconType,
        sort_order: Number(formSortOrder) || 0,
        is_active: formIsActive,
      };
      await api.updateCategory(selectedCategory.id, payload);
      setShowEditModal(false);
      setSuccessMsg(`Category '${formName.trim()}' updated successfully.`);
      setTimeout(() => setSuccessMsg(''), 4000);
      await loadCategories();
    } catch (err: any) {
      setFormError(err?.message || 'Failed to update taxonomy category.');
    } finally {
      setActionLoading(false);
    }
  };

  const handleOpenDelete = (item: TaxonomyCategoryItem) => {
    setSelectedCategory(item);
    setFormError('');
    setShowDeleteModal(true);
  };

  const handleDeleteSubmit = async () => {
    if (!selectedCategory) return;
    setActionLoading(true);
    setFormError('');
    try {
      await api.deleteCategory(selectedCategory.id);
      setShowDeleteModal(false);
      setSuccessMsg(`Category '${selectedCategory.name}' deleted successfully.`);
      setTimeout(() => setSuccessMsg(''), 4000);
      await loadCategories();
    } catch (err: any) {
      setFormError(err?.message || 'Failed to delete taxonomy category.');
    } finally {
      setActionLoading(false);
    }
  };

  const handleOpenInspect = (item: TaxonomyCategoryItem) => {
    setSelectedCategory(item);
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
          <div className="stat-icon-wrapper cyan-bg">
            <Tag size={20} className="text-cyan" />
          </div>
          <div className="stat-content">
            <span className="stat-label">Total Categories</span>
            <span className="stat-val">{stats.total}</span>
          </div>
        </div>

        <div className="stat-card">
          <div className="stat-icon-wrapper emerald-bg">
            <CheckCircle2 size={20} className="text-emerald" />
          </div>
          <div className="stat-content">
            <span className="stat-label">Active Domains</span>
            <span className="stat-val">{stats.active}</span>
          </div>
        </div>

        <div className="stat-card">
          <div className="stat-icon-wrapper blue-bg">
            <Layers size={20} className="text-blue" />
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
            <span className="stat-label">Custom Domains</span>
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
            placeholder="Search categories by name, slug, or description..."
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
            onClick={loadCategories}
            title="Refresh Categories"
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
          <p>Loading taxonomy categories...</p>
        </div>
      ) : filteredCategories.length === 0 ? (
        <div style={{ padding: '4rem 1rem', textAlign: 'center', background: 'var(--bg-card, #162034)', border: '1px dashed var(--border-color, #22324f)', borderRadius: '12px' }}>
          <Layers size={36} style={{ margin: '0 auto 0.75rem', color: 'var(--text-secondary, #94a3b8)' }} />
          <h3 style={{ fontSize: '1.05rem', color: '#f8fafc', margin: '0 0 0.35rem 0' }}>No categories found</h3>
          <p style={{ color: 'var(--text-secondary, #94a3b8)', fontSize: '0.85rem', marginBottom: '1.25rem' }}>
            No taxonomy categories match your filter criteria.
          </p>
          <button type="button" className="btn btn-primary" onClick={handleOpenCreate}>
            <Plus size={15} />
            <span>Create New Category</span>
          </button>
        </div>
      ) : viewMode === 'grid' ? (
        /* GRID VIEW */
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(320px, 1fr))', gap: '1.15rem' }}>
          {filteredCategories.map((cat) => (
            <div
              key={cat.id}
              className="category-card"
              style={{
                background: 'var(--bg-card, #162034)',
                border: `1px solid ${cat.color ? cat.color + '44' : 'var(--border-color, #22324f)'}`,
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
                        background: cat.bg_color || 'rgba(59, 130, 246, 0.12)',
                        border: `1px solid ${cat.color}66`,
                        display: 'flex',
                        alignItems: 'center',
                        justifyContent: 'center',
                        color: cat.color || '#3b82f6',
                      }}
                    >
                      <Layers size={20} />
                    </div>
                    <div>
                      <h4 style={{ margin: 0, fontSize: '0.98rem', fontWeight: 700, color: '#f8fafc' }}>
                        {cat.name}
                      </h4>
                      <code style={{ fontSize: '0.74rem', color: 'var(--text-secondary, #94a3b8)', background: 'rgba(0,0,0,0.25)', padding: '2px 5px', borderRadius: '4px' }}>
                        {cat.slug}
                      </code>
                    </div>
                  </div>

                  <div style={{ display: 'flex', alignItems: 'center', gap: '0.35rem' }}>
                    {cat.is_builtin ? (
                      <span style={{ fontSize: '0.68rem', padding: '2px 7px', borderRadius: '4px', background: 'rgba(56, 189, 248, 0.15)', color: '#38bdf8', fontWeight: 600 }}>
                        BUILT-IN
                      </span>
                    ) : (
                      <span style={{ fontSize: '0.68rem', padding: '2px 7px', borderRadius: '4px', background: 'rgba(192, 132, 252, 0.15)', color: '#c084fc', fontWeight: 600 }}>
                        CUSTOM
                      </span>
                    )}

                    <span style={{ fontSize: '0.68rem', padding: '2px 7px', borderRadius: '4px', background: cat.is_active ? 'rgba(16, 185, 129, 0.15)' : 'rgba(239, 68, 68, 0.15)', color: cat.is_active ? '#34d399' : '#f87171', fontWeight: 600 }}>
                      {cat.is_active ? 'ACTIVE' : 'DISABLED'}
                    </span>
                  </div>
                </div>

                <p style={{ fontSize: '0.82rem', color: 'var(--text-secondary, #cbd5e1)', lineHeight: 1.5, minHeight: '2.8rem', margin: '0.5rem 0' }}>
                  {cat.description || 'No detailed domain description provided.'}
                </p>

                <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem', fontSize: '0.75rem', color: 'var(--text-secondary, #94a3b8)', marginTop: '0.5rem' }}>
                  <span>Weight: <strong>{cat.sort_order}</strong></span>
                  <span>Color: <strong style={{ color: cat.color }}>{cat.color}</strong></span>
                </div>
              </div>

              {/* Action Buttons */}
              <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'flex-end', gap: '0.4rem', borderTop: '1px solid var(--border-color, #22324f)', paddingTop: '0.75rem', marginTop: '0.85rem' }}>
                <button
                  type="button"
                  className="btn btn-secondary"
                  style={{ padding: '0.35rem 0.6rem', fontSize: '0.75rem' }}
                  onClick={() => handleOpenInspect(cat)}
                  title="Inspect Details"
                >
                  <Eye size={13} />
                  <span>Inspect</span>
                </button>

                <button
                  type="button"
                  className="btn btn-secondary"
                  style={{ padding: '0.35rem 0.6rem', fontSize: '0.75rem' }}
                  onClick={() => handleOpenEdit(cat)}
                  title="Edit Category"
                >
                  <Edit2 size={13} />
                  <span>Edit</span>
                </button>

                {!cat.is_builtin && (
                  <button
                    type="button"
                    className="btn btn-danger"
                    style={{ padding: '0.35rem 0.6rem', fontSize: '0.75rem' }}
                    onClick={() => handleOpenDelete(cat)}
                    title="Delete Category"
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
                <th style={{ padding: '0.75rem 1rem' }}>Category &amp; Domain</th>
                <th style={{ padding: '0.75rem 1rem' }}>Identifier (Slug)</th>
                <th style={{ padding: '0.75rem 1rem' }}>Description</th>
                <th style={{ padding: '0.75rem 1rem' }}>Color &amp; Icon</th>
                <th style={{ padding: '0.75rem 1rem' }}>Status</th>
                <th style={{ padding: '0.75rem 1rem', textAlign: 'right' }}>Actions</th>
              </tr>
            </thead>
            <tbody>
              {filteredCategories.map((cat) => (
                <tr key={cat.id} style={{ borderBottom: '1px solid var(--border-color, #22324f)' }}>
                  <td style={{ padding: '0.75rem 1rem', fontWeight: 600, color: '#f8fafc' }}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
                      <span style={{ width: 10, height: 10, borderRadius: '50%', background: cat.color }} />
                      <span>{cat.name}</span>
                    </div>
                  </td>
                  <td style={{ padding: '0.75rem 1rem' }}>
                    <code style={{ fontSize: '0.75rem', background: 'rgba(0,0,0,0.25)', padding: '2px 6px', borderRadius: '4px' }}>
                      {cat.slug}
                    </code>
                  </td>
                  <td style={{ padding: '0.75rem 1rem', maxWidth: '280px', color: '#cbd5e1', whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>
                    {cat.description || '—'}
                  </td>
                  <td style={{ padding: '0.75rem 1rem' }}>
                    <span style={{ display: 'inline-flex', alignItems: 'center', gap: '0.35rem', padding: '2px 8px', borderRadius: '4px', background: cat.bg_color, color: cat.color, fontSize: '0.75rem' }}>
                      <Tag size={12} />
                      <span>{cat.icon_type}</span>
                    </span>
                  </td>
                  <td style={{ padding: '0.75rem 1rem' }}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: '0.4rem' }}>
                      <span style={{ fontSize: '0.7rem', padding: '2px 6px', borderRadius: '4px', background: cat.is_active ? 'rgba(16, 185, 129, 0.15)' : 'rgba(239, 68, 68, 0.15)', color: cat.is_active ? '#34d399' : '#f87171' }}>
                        {cat.is_active ? 'Active' : 'Disabled'}
                      </span>
                      {cat.is_builtin && (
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
                        onClick={() => handleOpenInspect(cat)}
                      >
                        <Eye size={12} />
                      </button>
                      <button
                        type="button"
                        className="btn btn-secondary"
                        style={{ padding: '0.25rem 0.5rem', fontSize: '0.75rem' }}
                        onClick={() => handleOpenEdit(cat)}
                      >
                        <Edit2 size={12} />
                      </button>
                      {!cat.is_builtin && (
                        <button
                          type="button"
                          className="btn btn-danger"
                          style={{ padding: '0.25rem 0.5rem', fontSize: '0.75rem' }}
                          onClick={() => handleOpenDelete(cat)}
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
                <Layers size={20} className="text-blue" />
                <h3 style={{ margin: 0, fontSize: '1.15rem', color: '#f8fafc' }}>Create Taxonomy Category</h3>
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
                  Category Name *
                </label>
                <input
                  type="text"
                  className="form-control"
                  placeholder="e.g. Robotics & Embodied AI"
                  value={formName}
                  onChange={(e) => handleNameChange(e.target.value)}
                  required
                  style={{ width: '100%' }}
                />
              </div>

              <div className="form-group" style={{ marginBottom: '1rem' }}>
                <label className="form-label" style={{ display: 'block', fontSize: '0.82rem', fontWeight: 600, color: '#f8fafc', marginBottom: '0.35rem' }}>
                  Category Slug * (Unique Identifier)
                </label>
                <input
                  type="text"
                  className="form-control"
                  placeholder="e.g. robotics"
                  value={formSlug}
                  onChange={(e) => {
                    setFormSlug(e.target.value);
                    setSlugManuallyEdited(true);
                  }}
                  required
                  style={{ width: '100%', fontFamily: 'monospace' }}
                />
                <small style={{ color: 'var(--text-secondary, #94a3b8)', fontSize: '0.74rem' }}>
                  Lowercase letters, digits, and hyphens only. Used in APIs and task groupings.
                </small>
              </div>

              <div className="form-group" style={{ marginBottom: '1rem' }}>
                <label className="form-label" style={{ display: 'block', fontSize: '0.82rem', fontWeight: 600, color: '#f8fafc', marginBottom: '0.35rem' }}>
                  Description
                </label>
                <textarea
                  className="form-control"
                  rows={3}
                  placeholder="Briefly describe the domain scope and intended use cases..."
                  value={formDescription}
                  onChange={(e) => setFormDescription(e.target.value)}
                  style={{ width: '100%', resize: 'vertical' }}
                />
              </div>

              {/* Color Preset Palette */}
              <div className="form-group" style={{ marginBottom: '1rem' }}>
                <label className="form-label" style={{ display: 'block', fontSize: '0.82rem', fontWeight: 600, color: '#f8fafc', marginBottom: '0.35rem' }}>
                  Theme Accent Color
                </label>
                <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', flexWrap: 'wrap', marginBottom: '0.5rem' }}>
                  {COLOR_PRESETS.map((preset) => (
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
                      onClick={() => handleSelectColorPreset(preset.hex, preset.bg)}
                      title={preset.label}
                    />
                  ))}
                  <input
                    type="color"
                    value={formColor}
                    onChange={(e) => handleSelectColorPreset(e.target.value, `${e.target.value}22`)}
                    style={{ width: 32, height: 32, padding: 0, border: 'none', cursor: 'pointer', borderRadius: '4px', background: 'transparent' }}
                    title="Custom Color"
                  />
                </div>
              </div>

              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '1rem', marginBottom: '1.25rem' }}>
                <div className="form-group">
                  <label className="form-label" style={{ display: 'block', fontSize: '0.82rem', fontWeight: 600, color: '#f8fafc', marginBottom: '0.35rem' }}>
                    Icon Type
                  </label>
                  <select
                    className="form-control"
                    value={formIconType}
                    onChange={(e) => setFormIconType(e.target.value)}
                    style={{ width: '100%' }}
                  >
                    {ICON_PRESETS.map((icon) => (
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
                  id="cat-create-active"
                  checked={formIsActive}
                  onChange={(e) => setFormIsActive(e.target.checked)}
                  style={{ width: 16, height: 16, cursor: 'pointer' }}
                />
                <label htmlFor="cat-create-active" style={{ fontSize: '0.85rem', color: '#f8fafc', cursor: 'pointer' }}>
                  Active for platform selection and model registration
                </label>
              </div>

              <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'flex-end', gap: '0.65rem' }}>
                <button type="button" className="btn btn-secondary" onClick={() => setShowCreateModal(false)} disabled={actionLoading}>
                  Cancel
                </button>
                <button type="submit" className="btn btn-primary" disabled={actionLoading} style={{ display: 'flex', alignItems: 'center', gap: '0.4rem' }}>
                  {actionLoading && <Loader2 size={15} className="animate-spin" />}
                  <span>Save Category</span>
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* EDIT MODAL */}
      {showEditModal && selectedCategory && (
        <div className="modal-backdrop" style={{ position: 'fixed', inset: 0, background: 'rgba(0,0,0,0.7)', zIndex: 9999, display: 'flex', alignItems: 'center', justifyContent: 'center', padding: '1rem' }}>
          <div className="modal-card" style={{ background: 'var(--bg-card, #162034)', border: '1px solid var(--border-color, #22324f)', borderRadius: '12px', width: '100%', maxWidth: '580px', maxHeight: '90vh', overflowY: 'auto', padding: '1.5rem', boxShadow: '0 20px 40px rgba(0,0,0,0.5)' }}>
            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: '1.25rem', borderBottom: '1px solid var(--border-color, #22324f)', paddingBottom: '0.85rem' }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
                <Edit2 size={18} className="text-blue" />
                <h3 style={{ margin: 0, fontSize: '1.15rem', color: '#f8fafc' }}>Edit Category: {selectedCategory.name}</h3>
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
                  Category Name *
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

              {/* Color Preset Palette */}
              <div className="form-group" style={{ marginBottom: '1rem' }}>
                <label className="form-label" style={{ display: 'block', fontSize: '0.82rem', fontWeight: 600, color: '#f8fafc', marginBottom: '0.35rem' }}>
                  Theme Accent Color
                </label>
                <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', flexWrap: 'wrap', marginBottom: '0.5rem' }}>
                  {COLOR_PRESETS.map((preset) => (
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
                      onClick={() => handleSelectColorPreset(preset.hex, preset.bg)}
                      title={preset.label}
                    />
                  ))}
                  <input
                    type="color"
                    value={formColor}
                    onChange={(e) => handleSelectColorPreset(e.target.value, `${e.target.value}22`)}
                    style={{ width: 32, height: 32, padding: 0, border: 'none', cursor: 'pointer', borderRadius: '4px', background: 'transparent' }}
                  />
                </div>
              </div>

              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '1rem', marginBottom: '1.25rem' }}>
                <div className="form-group">
                  <label className="form-label" style={{ display: 'block', fontSize: '0.82rem', fontWeight: 600, color: '#f8fafc', marginBottom: '0.35rem' }}>
                    Icon Type
                  </label>
                  <select
                    className="form-control"
                    value={formIconType}
                    onChange={(e) => setFormIconType(e.target.value)}
                    style={{ width: '100%' }}
                  >
                    {ICON_PRESETS.map((icon) => (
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
                  id="cat-edit-active"
                  checked={formIsActive}
                  onChange={(e) => setFormIsActive(e.target.checked)}
                  style={{ width: 16, height: 16, cursor: 'pointer' }}
                />
                <label htmlFor="cat-edit-active" style={{ fontSize: '0.85rem', color: '#f8fafc', cursor: 'pointer' }}>
                  Active for platform selection and model registration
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
      {showDeleteModal && selectedCategory && (
        <div className="modal-backdrop" style={{ position: 'fixed', inset: 0, background: 'rgba(0,0,0,0.7)', zIndex: 9999, display: 'flex', alignItems: 'center', justifyContent: 'center', padding: '1rem' }}>
          <div className="modal-card" style={{ background: 'var(--bg-card, #162034)', border: '1px solid rgba(239, 68, 68, 0.4)', borderRadius: '12px', width: '100%', maxWidth: '480px', padding: '1.5rem', boxShadow: '0 20px 40px rgba(0,0,0,0.6)' }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: '0.65rem', marginBottom: '1rem' }}>
              <div style={{ width: 40, height: 40, borderRadius: '50%', background: 'rgba(239, 68, 68, 0.15)', display: 'flex', alignItems: 'center', justifyContent: 'center', color: '#f87171' }}>
                <AlertTriangle size={22} />
              </div>
              <h3 style={{ margin: 0, fontSize: '1.15rem', color: '#f8fafc' }}>Confirm Category Deletion</h3>
            </div>

            <p style={{ fontSize: '0.88rem', color: '#cbd5e1', lineHeight: 1.6, marginBottom: '1.25rem' }}>
              Are you sure you want to permanently delete category <strong>{selectedCategory.name}</strong> (<code style={{ color: '#38bdf8' }}>{selectedCategory.slug}</code>)?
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
      {showInspectModal && selectedCategory && (
        <div className="modal-backdrop" style={{ position: 'fixed', inset: 0, background: 'rgba(0,0,0,0.7)', zIndex: 9999, display: 'flex', alignItems: 'center', justifyContent: 'center', padding: '1rem' }}>
          <div className="modal-card" style={{ background: 'var(--bg-card, #162034)', border: '1px solid var(--border-color, #22324f)', borderRadius: '12px', width: '100%', maxWidth: '540px', padding: '1.5rem', boxShadow: '0 20px 40px rgba(0,0,0,0.5)' }}>
            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: '1.25rem', borderBottom: '1px solid var(--border-color, #22324f)', paddingBottom: '0.85rem' }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
                <Eye size={18} className="text-cyan" />
                <h3 style={{ margin: 0, fontSize: '1.15rem', color: '#f8fafc' }}>Category Details</h3>
              </div>
              <button type="button" className="btn btn-secondary" style={{ padding: '0.3rem', width: 28, height: 28 }} onClick={() => setShowInspectModal(false)}>
                <X size={16} />
              </button>
            </div>

            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '0.85rem', marginBottom: '1.25rem', fontSize: '0.85rem' }}>
              <div>
                <span style={{ color: 'var(--text-secondary, #94a3b8)', display: 'block', fontSize: '0.75rem' }}>Name:</span>
                <strong style={{ color: '#f8fafc' }}>{selectedCategory.name}</strong>
              </div>
              <div>
                <span style={{ color: 'var(--text-secondary, #94a3b8)', display: 'block', fontSize: '0.75rem' }}>Slug:</span>
                <code style={{ color: '#38bdf8' }}>{selectedCategory.slug}</code>
              </div>
              <div>
                <span style={{ color: 'var(--text-secondary, #94a3b8)', display: 'block', fontSize: '0.75rem' }}>System Type:</span>
                <span style={{ color: selectedCategory.is_builtin ? '#38bdf8' : '#c084fc', fontWeight: 600 }}>
                  {selectedCategory.is_builtin ? 'System Standard (Built-in)' : 'Custom Defined'}
                </span>
              </div>
              <div>
                <span style={{ color: 'var(--text-secondary, #94a3b8)', display: 'block', fontSize: '0.75rem' }}>Status:</span>
                <span style={{ color: selectedCategory.is_active ? '#34d399' : '#f87171', fontWeight: 600 }}>
                  {selectedCategory.is_active ? 'Active' : 'Disabled'}
                </span>
              </div>
              <div>
                <span style={{ color: 'var(--text-secondary, #94a3b8)', display: 'block', fontSize: '0.75rem' }}>Sort Weight:</span>
                <span style={{ color: '#f8fafc' }}>{selectedCategory.sort_order}</span>
              </div>
              <div>
                <span style={{ color: 'var(--text-secondary, #94a3b8)', display: 'block', fontSize: '0.75rem' }}>Color Token:</span>
                <span style={{ color: selectedCategory.color, fontWeight: 700 }}>{selectedCategory.color}</span>
              </div>
            </div>

            <div style={{ marginBottom: '1.25rem' }}>
              <span style={{ color: 'var(--text-secondary, #94a3b8)', display: 'block', fontSize: '0.75rem', marginBottom: '0.35rem' }}>Description:</span>
              <p style={{ background: 'rgba(0,0,0,0.25)', padding: '0.75rem', borderRadius: '6px', fontSize: '0.84rem', color: '#cbd5e1', margin: 0, lineHeight: 1.5 }}>
                {selectedCategory.description || 'No description provided.'}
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
