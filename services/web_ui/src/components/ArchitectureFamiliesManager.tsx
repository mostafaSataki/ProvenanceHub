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
  CheckCircle2,
  Layers,
  Sparkles,
} from 'lucide-react';
import { api } from '../services/api';
import type {
  ArchitectureFamilyItem,
  ArchitectureFamilyCreatePayload,
  ArchitectureFamilyUpdatePayload,
  TaskTypeItem,
  TaxonomyCategoryItem,
  FrameworkTaxonomyItem,
} from '../types';

export const ARCH_CATEGORY_META: Record<string, { label: string; color: string; bg: string; border: string }> = {
  ocr: {
    label: 'OCR & Document Intelligence',
    color: '#a855f7',
    bg: 'rgba(168, 85, 247, 0.12)',
    border: 'rgba(168, 85, 247, 0.3)',
  },
  'computer-vision': {
    label: 'Computer Vision & Multimodal',
    color: '#06b6d4',
    bg: 'rgba(6, 182, 212, 0.12)',
    border: 'rgba(6, 182, 212, 0.3)',
  },
  nlp: {
    label: 'Natural Language Processing',
    color: '#10b981',
    bg: 'rgba(16, 185, 129, 0.12)',
    border: 'rgba(16, 185, 129, 0.3)',
  },
  audio: {
    label: 'Audio & Speech',
    color: '#f59e0b',
    bg: 'rgba(245, 158, 11, 0.12)',
    border: 'rgba(245, 158, 11, 0.3)',
  },
  tabular: {
    label: 'Tabular & Forecasting',
    color: '#ec4899',
    bg: 'rgba(236, 72, 153, 0.12)',
    border: 'rgba(236, 72, 153, 0.3)',
  },
  general: {
    label: 'General Foundation',
    color: '#3b82f6',
    bg: 'rgba(59, 130, 246, 0.12)',
    border: 'rgba(59, 130, 246, 0.3)',
  },
};

export const FRAMEWORK_OPTIONS = ['PyTorch', 'HuggingFace', 'ONNX', 'TensorFlow', 'JAX', 'vLLM'];

interface ArchitectureFamiliesManagerProps {
  onOpenCreateExternal?: boolean;
  onResetOpenCreateExternal?: () => void;
}

export function ArchitectureFamiliesManager({
  onOpenCreateExternal,
  onResetOpenCreateExternal,
}: ArchitectureFamiliesManagerProps) {
  const [families, setFamilies] = useState<ArchitectureFamilyItem[]>([]);
  const [availableTasks, setAvailableTasks] = useState<TaskTypeItem[]>([]);
  const [categories, setCategories] = useState<TaxonomyCategoryItem[]>([]);
  const [frameworks, setFrameworks] = useState<FrameworkTaxonomyItem[]>([]);
  const [loading, setLoading] = useState<boolean>(true);
  const [refreshing, setRefreshing] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);

  // Filters
  const [searchQuery, setSearchQuery] = useState<string>('');
  const [selectedCategory, setSelectedCategory] = useState<string>('ALL');
  const [selectedFramework, setSelectedFramework] = useState<string>('ALL');
  const [activeOnly, setActiveOnly] = useState<boolean>(false);
  const [viewMode, setViewMode] = useState<'grid' | 'table'>('grid');

  // Modals state
  const [isCreateModalOpen, setIsCreateModalOpen] = useState<boolean>(false);
  const [isEditModalOpen, setIsEditModalOpen] = useState<boolean>(false);
  const [isDeleteModalOpen, setIsDeleteModalOpen] = useState<boolean>(false);
  const [isInspectModalOpen, setIsInspectModalOpen] = useState<boolean>(false);

  const [activeFamily, setActiveFamily] = useState<ArchitectureFamilyItem | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState<boolean>(false);

  // Form State for Create/Edit
  const [formData, setFormData] = useState<{
    name: string;
    slug: string;
    category: string;
    default_framework: string;
    description: string;
    classesInput: string;
    supportedTasks: string[];
    is_active: boolean;
    sort_order: number;
  }>({
    name: '',
    slug: '',
    category: 'general',
    default_framework: 'PyTorch',
    description: '',
    classesInput: '',
    supportedTasks: [],
    is_active: true,
    sort_order: 0,
  });

  const loadData = async () => {
    try {
      setError(null);
      const [fetchedFamilies, fetchedTasks, fetchedCats, fetchedFws] = await Promise.all([
        api.getArchitectureFamilies(false),
        api.getTaskTypes(false),
        api.getCategories(false).catch(() => []),
        api.getFrameworks(false).catch(() => []),
      ]);
      setFamilies(fetchedFamilies);
      setAvailableTasks(fetchedTasks);
      if (fetchedCats && fetchedCats.length > 0) {
        setCategories(fetchedCats);
      }
      if (fetchedFws && fetchedFws.length > 0) {
        setFrameworks(fetchedFws);
      }
    } catch (err: any) {
      setError(err?.message || 'Failed to load architecture families.');
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  };

  const categoryMetaMap = useMemo(() => {
    const map: Record<string, { label: string; color: string; bg: string; border: string }> = {
      ...ARCH_CATEGORY_META,
    };
    categories.forEach((cat) => {
      map[cat.slug] = {
        label: cat.name,
        color: cat.color,
        bg: `${cat.color}1f`,
        border: `${cat.color}4d`,
      };
    });
    return map;
  }, [categories]);

  const availableCategoryList = useMemo(() => {
    if (categories.length > 0) {
      return categories.map((c) => ({
        slug: c.slug,
        name: c.name,
        color: c.color,
      }));
    }
    return Object.entries(ARCH_CATEGORY_META).map(([k, m]) => ({
      slug: k,
      name: m.label,
      color: m.color,
    }));
  }, [categories]);

  const availableFrameworkList = useMemo(() => {
    if (frameworks.length > 0) {
      return frameworks.map((f) => f.name);
    }
    return FRAMEWORK_OPTIONS;
  }, [frameworks]);

  useEffect(() => {
    loadData();
  }, []);

  useEffect(() => {
    if (onOpenCreateExternal) {
      handleOpenCreate();
      onResetOpenCreateExternal?.();
    }
  }, [onOpenCreateExternal]);

  const handleRefresh = () => {
    setRefreshing(true);
    loadData();
  };

  // Stats calculation
  const stats = useMemo(() => {
    const total = families.length;
    const active = families.filter((f) => f.is_active).length;
    const builtin = families.filter((f) => f.is_builtin).length;
    const custom = families.filter((f) => !f.is_builtin).length;
    return { total, active, builtin, custom };
  }, [families]);

  // Filtered list
  const filteredFamilies = useMemo(() => {
    return families.filter((f) => {
      if (activeOnly && !f.is_active) return false;
      if (selectedCategory !== 'ALL' && f.category !== selectedCategory) return false;
      if (selectedFramework !== 'ALL' && f.default_framework !== selectedFramework) return false;

      if (searchQuery.trim()) {
        const q = searchQuery.toLowerCase();
        const matchName = f.name.toLowerCase().includes(q);
        const matchSlug = f.slug.toLowerCase().includes(q);
        const matchDesc = f.description.toLowerCase().includes(q);
        const matchClasses = (f.architecture_classes || []).some((c) => c.toLowerCase().includes(q));
        const matchTasks = (f.supported_tasks || []).some((t) => t.toLowerCase().includes(q));
        if (!matchName && !matchSlug && !matchDesc && !matchClasses && !matchTasks) return false;
      }

      return true;
    });
  }, [families, activeOnly, selectedCategory, selectedFramework, searchQuery]);

  // Handle open Create Modal
  const handleOpenCreate = () => {
    setFormData({
      name: '',
      slug: '',
      category: 'general',
      default_framework: 'PyTorch',
      description: '',
      classesInput: '',
      supportedTasks: [],
      is_active: true,
      sort_order: (families.length + 1) * 5,
    });
    setActionError(null);
    setIsCreateModalOpen(true);
  };

  // Handle open Edit Modal
  const handleOpenEdit = (family: ArchitectureFamilyItem) => {
    setActiveFamily(family);
    setFormData({
      name: family.name,
      slug: family.slug,
      category: family.category || 'general',
      default_framework: family.default_framework || 'PyTorch',
      description: family.description || '',
      classesInput: (family.architecture_classes || []).join(', '),
      supportedTasks: family.supported_tasks || [],
      is_active: family.is_active,
      sort_order: family.sort_order || 0,
    });
    setActionError(null);
    setIsEditModalOpen(true);
  };

  // Handle open Delete Modal
  const handleOpenDelete = (family: ArchitectureFamilyItem) => {
    setActiveFamily(family);
    setActionError(null);
    setIsDeleteModalOpen(true);
  };

  // Handle open Inspect Modal
  const handleOpenInspect = (family: ArchitectureFamilyItem) => {
    setActiveFamily(family);
    setIsInspectModalOpen(true);
  };

  // Submit Create
  const handleCreateSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!formData.name.trim()) {
      setActionError('Family Name is required.');
      return;
    }
    const cleanSlug = (formData.slug.trim() || formData.name.trim().toLowerCase().replace(/[^a-z0-9]+/g, '-'))
      .replace(/^-+|-+$/g, '');

    if (!cleanSlug) {
      setActionError('A valid slug identifier is required.');
      return;
    }

    const classesArray = formData.classesInput
      .split(',')
      .map((c) => c.trim())
      .filter(Boolean);

    setIsSubmitting(true);
    setActionError(null);

    try {
      const payload: ArchitectureFamilyCreatePayload = {
        name: formData.name.trim(),
        slug: cleanSlug,
        category: formData.category,
        default_framework: formData.default_framework,
        description: formData.description.trim(),
        architecture_classes: classesArray,
        supported_tasks: formData.supportedTasks,
        is_active: formData.is_active,
        sort_order: formData.sort_order,
      };

      const created = await api.createArchitectureFamily(payload);
      setFamilies((prev) => [...prev, created]);
      setIsCreateModalOpen(false);
    } catch (err: any) {
      setActionError(err?.message || 'Failed to create architecture family.');
    } finally {
      setIsSubmitting(false);
    }
  };

  // Submit Update
  const handleUpdateSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeFamily) return;

    if (!formData.name.trim()) {
      setActionError('Family Name cannot be empty.');
      return;
    }

    const classesArray = formData.classesInput
      .split(',')
      .map((c) => c.trim())
      .filter(Boolean);

    setIsSubmitting(true);
    setActionError(null);

    try {
      const payload: ArchitectureFamilyUpdatePayload = {
        name: formData.name.trim(),
        category: formData.category,
        default_framework: formData.default_framework,
        description: formData.description.trim(),
        architecture_classes: classesArray,
        supported_tasks: formData.supportedTasks,
        is_active: formData.is_active,
        sort_order: formData.sort_order,
      };

      const updated = await api.updateArchitectureFamily(activeFamily.id, payload);
      setFamilies((prev) => prev.map((f) => (f.id === updated.id ? updated : f)));
      setIsEditModalOpen(false);
      setActiveFamily(null);
    } catch (err: any) {
      setActionError(err?.message || 'Failed to update architecture family.');
    } finally {
      setIsSubmitting(false);
    }
  };

  // Submit Delete
  const handleDeleteSubmit = async () => {
    if (!activeFamily) return;
    setIsSubmitting(true);
    setActionError(null);

    try {
      await api.deleteArchitectureFamily(activeFamily.id);
      setFamilies((prev) => prev.filter((f) => f.id !== activeFamily.id));
      setIsDeleteModalOpen(false);
      setActiveFamily(null);
    } catch (err: any) {
      setActionError(err?.message || 'Failed to delete architecture family.');
    } finally {
      setIsSubmitting(false);
    }
  };

  // Toggle active status inline
  const handleToggleActive = async (family: ArchitectureFamilyItem) => {
    try {
      const updated = await api.updateArchitectureFamily(family.id, {
        is_active: !family.is_active,
      });
      setFamilies((prev) => prev.map((f) => (f.id === updated.id ? updated : f)));
    } catch (err: any) {
      alert(`Could not toggle active state: ${err?.message || 'Error'}`);
    }
  };

  return (
    <div className="taxonomy-manager-container" style={{ display: 'flex', flexDirection: 'column', gap: '1.25rem' }}>
      {/* Universal KPI Stats Grid */}
      <div className="users-stats-grid">
        <div className="stat-card">
          <div className="stat-icon-wrapper cyan-bg">
            <Cpu size={20} className="text-cyan" />
          </div>
          <div className="stat-content">
            <span className="stat-label">Total Architectures</span>
            <span className="stat-val">{stats.total}</span>
          </div>
        </div>

        <div className="stat-card">
          <div className="stat-icon-wrapper emerald-bg">
            <CheckCircle2 size={20} className="text-emerald" />
          </div>
          <div className="stat-content">
            <span className="stat-label">Active for Catalog</span>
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
            placeholder="Search architecture by name, slug, class, or task..."
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            id="input-search-arch-families"
          />
          {searchQuery && (
            <button
              type="button"
              className="teams-search-clear"
              style={{ right: '0.85rem' }}
              onClick={() => setSearchQuery('')}
            >
              <X size={14} />
            </button>
          )}
        </div>

        <div className="filters-row">
          <select
            className="filter-select"
            value={selectedCategory}
            onChange={(e) => setSelectedCategory(e.target.value)}
            id="select-filter-arch-category"
          >
            <option value="ALL">All Categories</option>
            {availableCategoryList.map((cat) => (
              <option key={cat.slug} value={cat.slug}>
                {cat.name}
              </option>
            ))}
          </select>

          <select
            className="filter-select"
            value={selectedFramework}
            onChange={(e) => setSelectedFramework(e.target.value)}
            id="select-filter-arch-framework"
          >
            <option value="ALL">All Frameworks</option>
            {availableFrameworkList.map((fw) => (
              <option key={fw} value={fw}>
                {fw}
              </option>
            ))}
          </select>

          <label style={{ display: 'inline-flex', alignItems: 'center', gap: '0.4rem', fontSize: '0.8rem', color: 'var(--text-secondary)', cursor: 'pointer', userSelect: 'none' }}>
            <input
              type="checkbox"
              checked={activeOnly}
              onChange={(e) => setActiveOnly(e.target.checked)}
              id="chk-arch-active-only"
              style={{ cursor: 'pointer', accentColor: 'var(--accent-cyan)' }}
            />
            <span>Active Only</span>
          </label>

          <button
            type="button"
            className="btn-refresh"
            onClick={handleRefresh}
            title="Refresh List"
            disabled={refreshing}
            id="btn-refresh-arch-families"
          >
            <RefreshCw size={15} className={refreshing ? 'spin-icon' : ''} />
          </button>

          <div className="view-mode-toggle">
            <button
              type="button"
              className={`btn-icon ${viewMode === 'grid' ? 'active' : ''}`}
              onClick={() => setViewMode('grid')}
              title="Card Grid View"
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

      {/* --------------------------------------------------------------------- */}
      {/* ERROR BANNER                                                          */}
      {/* --------------------------------------------------------------------- */}
      {error && (
        <div
          style={{
            padding: '0.8rem 1rem',
            background: 'rgba(244, 63, 94, 0.12)',
            border: '1px solid rgba(244, 63, 94, 0.35)',
            borderRadius: 'var(--radius-md)',
            color: 'var(--accent-rose, #f43f5e)',
            fontSize: '0.85rem',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
          }}
        >
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
            <AlertCircle size={16} />
            <span>{error}</span>
          </div>
          <button type="button" className="btn-icon-tiny" onClick={loadData}>
            <RefreshCw size={13} />
          </button>
        </div>
      )}

      {/* --------------------------------------------------------------------- */}
      {/* CONTENT: GRID OR TABLE VIEW                                           */}
      {/* --------------------------------------------------------------------- */}
      {loading ? (
        <div style={{ textAlign: 'center', padding: '4rem 1rem', color: 'var(--text-muted)' }}>
          <Loader2 size={32} className="animate-spin" style={{ margin: '0 auto 1rem auto', color: 'var(--primary-color, #0284c7)' }} />
          <p style={{ fontSize: '0.9rem' }}>Loading architecture taxonomies from Sovereign database...</p>
        </div>
      ) : filteredFamilies.length === 0 ? (
        <div
          style={{
            textAlign: 'center',
            padding: '3.5rem 1.5rem',
            background: 'var(--bg-surface-elevated, rgba(15, 23, 42, 0.3))',
            borderRadius: 'var(--radius-lg, 12px)',
            border: '1px dashed var(--border-medium)',
          }}
        >
          <Cpu size={40} style={{ margin: '0 auto 0.8rem auto', color: 'var(--text-muted)', opacity: 0.6 }} />
          <h4 style={{ margin: '0 0 0.4rem 0', color: 'var(--text-primary)', fontSize: '1.1rem' }}>
            No Architecture Families Found
          </h4>
          <p style={{ margin: '0 0 1.2rem 0', color: 'var(--text-muted)', fontSize: '0.85rem', maxWidth: '440px', marginInline: 'auto' }}>
            {searchQuery || selectedCategory !== 'ALL' || selectedFramework !== 'ALL'
              ? 'No architecture family matches the current filter query. Try clearing your search or filter criteria.'
              : 'No architecture families are registered in the platform database yet.'}
          </p>
          {(searchQuery || selectedCategory !== 'ALL' || selectedFramework !== 'ALL') ? (
            <button
              type="button"
              className="btn btn-secondary"
              onClick={() => {
                setSearchQuery('');
                setSelectedCategory('ALL');
                setSelectedFramework('ALL');
                setActiveOnly(false);
              }}
            >
              Clear All Filters
            </button>
          ) : (
            <button type="button" className="btn btn-primary" onClick={handleOpenCreate}>
              <Plus size={15} />
              <span>Create First Family</span>
            </button>
          )}
        </div>
      ) : viewMode === 'grid' ? (
        /* GRID CARDS VIEW */
        <div
          style={{
            display: 'grid',
            gridTemplateColumns: 'repeat(auto-fill, minmax(320px, 1fr))',
            gap: '1.1rem',
          }}
        >
          {filteredFamilies.map((family) => {
            const catMeta = categoryMetaMap[family.category] || categoryMetaMap.general || ARCH_CATEGORY_META.general;

            return (
              <div
                key={family.id}
                className="glass-panel"
                style={{
                  padding: '1.25rem',
                  borderRadius: 'var(--radius-lg, 12px)',
                  display: 'flex',
                  flexDirection: 'column',
                  gap: '0.9rem',
                  position: 'relative',
                  border: family.is_active ? '1px solid var(--border-subtle)' : '1px dashed var(--border-subtle)',
                  opacity: family.is_active ? 1 : 0.65,
                  transition: 'all 0.2s ease',
                }}
                id={`arch-family-card-${family.slug}`}
              >
                {/* Card Top Row: Name, Category, Builtin/Custom Badge */}
                <div style={{ display: 'flex', alignItems: 'flex-start', justifyContent: 'space-between', gap: '0.5rem' }}>
                  <div>
                    <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', flexWrap: 'wrap' }}>
                      <h3 style={{ margin: 0, fontSize: '1.15rem', fontWeight: 800, color: 'var(--text-primary)' }}>
                        {family.name}
                      </h3>
                      {family.is_builtin ? (
                        <span
                          style={{
                            fontSize: '0.68rem',
                            padding: '0.12rem 0.4rem',
                            borderRadius: '4px',
                            background: 'rgba(56, 189, 248, 0.12)',
                            color: '#38bdf8',
                            border: '1px solid rgba(56, 189, 248, 0.3)',
                            fontWeight: 700,
                          }}
                        >
                          BUILT-IN
                        </span>
                      ) : (
                        <span
                          style={{
                            fontSize: '0.68rem',
                            padding: '0.12rem 0.4rem',
                            borderRadius: '4px',
                            background: 'rgba(168, 85, 247, 0.12)',
                            color: '#c084fc',
                            border: '1px solid rgba(168, 85, 247, 0.3)',
                            fontWeight: 700,
                          }}
                        >
                          CUSTOM
                        </span>
                      )}
                    </div>
                    <code style={{ fontSize: '0.75rem', color: '#64748b', fontFamily: 'var(--font-mono)' }}>
                      slug: {family.slug}
                    </code>
                  </div>

                  <div style={{ display: 'flex', alignItems: 'center', gap: '0.3rem' }}>
                    <span className="badge badge-framework" style={{ fontSize: '0.72rem' }}>
                      {family.default_framework}
                    </span>
                  </div>
                </div>

                {/* Category Pill */}
                <div style={{ display: 'flex', alignItems: 'center', gap: '0.4rem' }}>
                  <span
                    style={{
                      fontSize: '0.72rem',
                      padding: '0.15rem 0.5rem',
                      borderRadius: '4px',
                      background: catMeta.bg,
                      color: catMeta.color,
                      border: `1px solid ${catMeta.border}`,
                      fontWeight: 600,
                    }}
                  >
                    {catMeta.label}
                  </span>
                </div>

                {/* Description */}
                <p style={{ margin: 0, fontSize: '0.82rem', color: 'var(--text-secondary)', lineHeight: '1.45', flex: 1 }}>
                  {family.description || 'No detailed architectural description registered.'}
                </p>

                {/* Model Classes Chips */}
                {family.architecture_classes && family.architecture_classes.length > 0 && (
                  <div>
                    <span style={{ fontSize: '0.7rem', color: '#64748b', textTransform: 'uppercase', fontWeight: 600, display: 'block', marginBottom: '0.25rem' }}>
                      Associated Classes ({family.architecture_classes.length})
                    </span>
                    <div style={{ display: 'flex', gap: '0.3rem', flexWrap: 'wrap' }}>
                      {family.architecture_classes.map((cls) => (
                        <code
                          key={cls}
                          style={{
                            fontSize: '0.72rem',
                            padding: '0.1rem 0.4rem',
                            background: 'var(--bg-surface-elevated, rgba(15, 23, 42, 0.5))',
                            borderRadius: '4px',
                            border: '1px solid var(--border-subtle)',
                            color: '#38bdf8',
                            fontFamily: 'var(--font-mono)',
                          }}
                        >
                          {cls}
                        </code>
                      ))}
                    </div>
                  </div>
                )}

                {/* Supported Tasks */}
                {family.supported_tasks && family.supported_tasks.length > 0 && (
                  <div>
                    <span style={{ fontSize: '0.7rem', color: '#64748b', textTransform: 'uppercase', fontWeight: 600, display: 'block', marginBottom: '0.25rem' }}>
                      Recommended Tasks
                    </span>
                    <div style={{ display: 'flex', gap: '0.3rem', flexWrap: 'wrap' }}>
                      {family.supported_tasks.map((tsk) => (
                        <span key={tsk} className="tag-pill" style={{ fontSize: '0.72rem', padding: '0.1rem 0.45rem' }}>
                          #{tsk}
                        </span>
                      ))}
                    </div>
                  </div>
                )}

                {/* Card Actions Footer */}
                <div
                  style={{
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'space-between',
                    paddingTop: '0.75rem',
                    borderTop: '1px solid var(--border-subtle)',
                  }}
                >
                  <button
                    type="button"
                    onClick={() => handleToggleActive(family)}
                    className="btn btn-secondary btn-sm"
                    style={{ fontSize: '0.75rem', padding: '0.25rem 0.55rem' }}
                    title={family.is_active ? 'Deactivate this architecture family' : 'Activate this architecture family'}
                  >
                    <span style={{ display: 'inline-block', width: '8px', height: '8px', borderRadius: '50%', background: family.is_active ? '#34d399' : '#64748b', marginRight: '0.35rem' }} />
                    <span>{family.is_active ? 'Active' : 'Disabled'}</span>
                  </button>

                  <div style={{ display: 'flex', alignItems: 'center', gap: '0.35rem' }}>
                    <button
                      type="button"
                      className="btn-icon-tiny"
                      onClick={() => handleOpenInspect(family)}
                      title="Inspect Details"
                      id={`btn-inspect-arch-${family.slug}`}
                    >
                      <Eye size={13} />
                    </button>
                    <button
                      type="button"
                      className="btn-icon-tiny"
                      onClick={() => handleOpenEdit(family)}
                      title="Edit Architecture Family"
                      id={`btn-edit-arch-mgr-${family.slug}`}
                    >
                      <Edit2 size={13} />
                    </button>
                    {!family.is_builtin && (
                      <button
                        type="button"
                        className="btn-icon-tiny"
                        onClick={() => handleOpenDelete(family)}
                        title="Delete Custom Architecture Family"
                        id={`btn-delete-arch-mgr-${family.slug}`}
                        style={{ color: 'var(--accent-rose)' }}
                      >
                        <Trash2 size={13} />
                      </button>
                    )}
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      ) : (
        /* TABLE VIEW */
        <div className="data-table-container">
          <table className="data-table">
            <thead>
              <tr>
                <th>Family &amp; Slug</th>
                <th>Category</th>
                <th>Framework</th>
                <th>Associated Classes</th>
                <th>Recommended Tasks</th>
                <th>Type</th>
                <th>Status</th>
                <th style={{ textAlign: 'right' }}>Actions</th>
              </tr>
            </thead>
            <tbody>
              {filteredFamilies.map((family) => {
                const catMeta = categoryMetaMap[family.category] || categoryMetaMap.general || ARCH_CATEGORY_META.general;

                return (
                  <tr key={family.id} id={`arch-row-${family.slug}`}>
                    <td>
                      <div style={{ display: 'flex', flexDirection: 'column' }}>
                        <span style={{ fontWeight: 700, color: 'var(--text-primary)', fontSize: '0.9rem' }}>
                          {family.name}
                        </span>
                        <code style={{ fontSize: '0.72rem', color: '#64748b', fontFamily: 'var(--font-mono)' }}>
                          {family.slug}
                        </code>
                      </div>
                    </td>
                    <td>
                      <span
                        style={{
                          fontSize: '0.72rem',
                          padding: '0.15rem 0.5rem',
                          borderRadius: '4px',
                          background: catMeta.bg,
                          color: catMeta.color,
                          border: `1px solid ${catMeta.border}`,
                          fontWeight: 600,
                          whiteSpace: 'nowrap',
                        }}
                      >
                        {catMeta.label}
                      </span>
                    </td>
                    <td>
                      <span className="badge badge-framework" style={{ fontSize: '0.72rem' }}>
                        {family.default_framework}
                      </span>
                    </td>
                    <td>
                      <div style={{ display: 'flex', gap: '0.25rem', flexWrap: 'wrap', maxWidth: '220px' }}>
                        {(family.architecture_classes || []).slice(0, 2).map((c) => (
                          <code
                            key={c}
                            style={{
                              fontSize: '0.7rem',
                              padding: '0.08rem 0.35rem',
                              background: 'var(--bg-surface-elevated)',
                              borderRadius: '3px',
                              border: '1px solid var(--border-subtle)',
                              color: '#38bdf8',
                              fontFamily: 'var(--font-mono)',
                            }}
                          >
                            {c}
                          </code>
                        ))}
                        {(family.architecture_classes || []).length > 2 && (
                          <span style={{ fontSize: '0.7rem', color: '#64748b' }}>
                            +{(family.architecture_classes || []).length - 2} more
                          </span>
                        )}
                      </div>
                    </td>
                    <td>
                      <div style={{ display: 'flex', gap: '0.25rem', flexWrap: 'wrap', maxWidth: '180px' }}>
                        {(family.supported_tasks || []).slice(0, 2).map((t) => (
                          <span key={t} className="tag-pill" style={{ fontSize: '0.7rem', padding: '0.08rem 0.35rem' }}>
                            #{t}
                          </span>
                        ))}
                        {(family.supported_tasks || []).length > 2 && (
                          <span style={{ fontSize: '0.7rem', color: '#64748b' }}>
                            +{(family.supported_tasks || []).length - 2}
                          </span>
                        )}
                      </div>
                    </td>
                    <td>
                      {family.is_builtin ? (
                        <span
                          style={{
                            fontSize: '0.68rem',
                            padding: '0.12rem 0.4rem',
                            borderRadius: '4px',
                            background: 'rgba(56, 189, 248, 0.12)',
                            color: '#38bdf8',
                            border: '1px solid rgba(56, 189, 248, 0.3)',
                            fontWeight: 700,
                          }}
                        >
                          BUILT-IN
                        </span>
                      ) : (
                        <span
                          style={{
                            fontSize: '0.68rem',
                            padding: '0.12rem 0.4rem',
                            borderRadius: '4px',
                            background: 'rgba(168, 85, 247, 0.12)',
                            color: '#c084fc',
                            border: '1px solid rgba(168, 85, 247, 0.3)',
                            fontWeight: 700,
                          }}
                        >
                          CUSTOM
                        </span>
                      )}
                    </td>
                    <td>
                      <button
                        type="button"
                        onClick={() => handleToggleActive(family)}
                        style={{
                          background: 'none',
                          border: 'none',
                          cursor: 'pointer',
                          display: 'inline-flex',
                          alignItems: 'center',
                          gap: '0.35rem',
                          fontSize: '0.78rem',
                          color: family.is_active ? '#34d399' : '#64748b',
                        }}
                      >
                        <span style={{ display: 'inline-block', width: '8px', height: '8px', borderRadius: '50%', background: family.is_active ? '#34d399' : '#64748b' }} />
                        <span>{family.is_active ? 'Active' : 'Disabled'}</span>
                      </button>
                    </td>
                    <td style={{ textAlign: 'right' }}>
                      <div style={{ display: 'inline-flex', alignItems: 'center', gap: '0.3rem' }}>
                        <button
                          type="button"
                          className="btn-icon-tiny"
                          onClick={() => handleOpenInspect(family)}
                          title="Inspect Details"
                        >
                          <Eye size={13} />
                        </button>
                        <button
                          type="button"
                          className="btn-icon-tiny"
                          onClick={() => handleOpenEdit(family)}
                          title="Edit Architecture Family"
                        >
                          <Edit2 size={13} />
                        </button>
                        {!family.is_builtin && (
                          <button
                            type="button"
                            className="btn-icon-tiny"
                            onClick={() => handleOpenDelete(family)}
                            title="Delete Custom Family"
                            style={{ color: 'var(--accent-rose)' }}
                          >
                            <Trash2 size={13} />
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}

      {/* --------------------------------------------------------------------- */}
      {/* MODAL: CREATE ARCHITECTURE FAMILY (C)                                */}
      {/* --------------------------------------------------------------------- */}
      {isCreateModalOpen && (
        <div className="modal-backdrop" onClick={() => setIsCreateModalOpen(false)}>
          <div
            className="modal-content"
            onClick={(e) => e.stopPropagation()}
            style={{ maxWidth: '600px', width: '100%', maxHeight: '90vh', display: 'flex', flexDirection: 'column' }}
          >
            <div className="modal-header">
              <div className="modal-title-group">
                <Plus size={20} className="text-cyan" />
                <h3 style={{ margin: 0, fontSize: '1.2rem' }}>Register Architecture Family</h3>
              </div>
              <button
                type="button"
                className="btn-icon"
                onClick={() => setIsCreateModalOpen(false)}
                aria-label="Close"
              >
                <X size={18} />
              </button>
            </div>

            <form onSubmit={handleCreateSubmit} style={{ display: 'flex', flexDirection: 'column', flex: 1, minHeight: 0 }}>
              <div className="modal-body" style={{ overflowY: 'auto', flex: 1, display: 'flex', flexDirection: 'column', gap: '1rem' }}>
                {actionError && (
                  <div
                    style={{
                      padding: '0.7rem 0.9rem',
                      background: 'rgba(244, 63, 94, 0.12)',
                      border: '1px solid rgba(244, 63, 94, 0.35)',
                      borderRadius: 'var(--radius-md, 8px)',
                      color: 'var(--accent-rose, #f43f5e)',
                      fontSize: '0.85rem',
                      display: 'flex',
                      alignItems: 'center',
                      gap: '0.5rem',
                    }}
                  >
                    <AlertCircle size={16} />
                    <span>{actionError}</span>
                  </div>
                )}

                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '0.8rem' }}>
                  <div className="form-group">
                    <label className="form-label">
                      Family Name <span className="required-star">*</span>
                    </label>
                    <input
                      type="text"
                      className="input-field"
                      placeholder="e.g. Mamba SSM, ConvNeXt, DiT"
                      value={formData.name}
                      onChange={(e) => {
                        const newName = e.target.value;
                        setFormData((prev) => ({
                          ...prev,
                          name: newName,
                          slug: prev.slug === '' || prev.slug === prev.name.toLowerCase().replace(/[^a-z0-9]+/g, '-')
                            ? newName.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '')
                            : prev.slug,
                        }));
                      }}
                      required
                      autoFocus
                      id="input-create-arch-name"
                    />
                  </div>

                  <div className="form-group">
                    <label className="form-label">
                      Slug Identifier <span className="required-star">*</span>
                    </label>
                    <input
                      type="text"
                      className="input-field font-mono"
                      placeholder="e.g. mamba-ssm, convnext"
                      value={formData.slug}
                      onChange={(e) => setFormData({ ...formData, slug: e.target.value.toLowerCase().replace(/[^a-z0-9-]/g, '') })}
                      required
                      id="input-create-arch-slug"
                    />
                  </div>
                </div>

                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '0.8rem' }}>
                  <div className="form-group">
                    <label className="form-label">Category / Domain</label>
                    <select
                      className="select-field"
                      value={formData.category}
                      onChange={(e) => setFormData({ ...formData, category: e.target.value })}
                      id="select-create-arch-category"
                    >
                      {availableCategoryList.map((c) => (
                        <option key={c.slug} value={c.slug}>
                          {c.name} ({c.slug})
                        </option>
                      ))}
                    </select>
                  </div>

                  <div className="form-group">
                    <label className="form-label">Default Framework</label>
                    <select
                      className="select-field"
                      value={formData.default_framework}
                      onChange={(e) => setFormData({ ...formData, default_framework: e.target.value })}
                      id="select-create-arch-framework"
                    >
                      {availableFrameworkList.map((f) => (
                        <option key={f} value={f}>
                          {f}
                        </option>
                      ))}
                    </select>
                  </div>
                </div>

                <div className="form-group">
                  <label className="form-label">Technical Description</label>
                  <textarea
                    className="input-field"
                    style={{ minHeight: '68px', resize: 'vertical' }}
                    placeholder="Brief description of the model family, architectural lineage, and target applications..."
                    value={formData.description}
                    onChange={(e) => setFormData({ ...formData, description: e.target.value })}
                    id="input-create-arch-desc"
                  />
                </div>

                <div className="form-group">
                  <label className="form-label">
                    Associated Architecture Classes (Comma-separated)
                  </label>
                  <input
                    type="text"
                    className="input-field font-mono"
                    placeholder="e.g. MambaForCausalLM, MambaLMHeadModel"
                    value={formData.classesInput}
                    onChange={(e) => setFormData({ ...formData, classesInput: e.target.value })}
                    id="input-create-arch-classes"
                  />
                  <span style={{ fontSize: '0.72rem', color: '#64748b', marginTop: '0.2rem' }}>
                    Specific PyTorch / HuggingFace classes categorized under this family.
                  </span>
                </div>

                <div className="form-group">
                  <label className="form-label">Recommended Tasks</label>
                  <div style={{ display: 'flex', gap: '0.35rem', flexWrap: 'wrap', maxHeight: '110px', overflowY: 'auto', padding: '0.4rem', border: '1px solid var(--border-subtle)', borderRadius: '6px' }}>
                    {availableTasks.map((t) => {
                      const isSelected = formData.supportedTasks.includes(t.slug);
                      return (
                        <button
                          key={t.slug}
                          type="button"
                          onClick={() => {
                            setFormData((prev) => ({
                              ...prev,
                              supportedTasks: isSelected
                                ? prev.supportedTasks.filter((s) => s !== t.slug)
                                : [...prev.supportedTasks, t.slug],
                            }));
                          }}
                          style={{
                            fontSize: '0.72rem',
                            padding: '0.2rem 0.5rem',
                            borderRadius: '4px',
                            cursor: 'pointer',
                            background: isSelected ? 'var(--primary-color, #0284c7)' : 'var(--bg-surface-elevated)',
                            color: isSelected ? '#fff' : 'var(--text-secondary)',
                            border: `1px solid ${isSelected ? 'var(--primary-color)' : 'var(--border-subtle)'}`,
                          }}
                        >
                          #{t.name}
                        </button>
                      );
                    })}
                  </div>
                </div>

                <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', padding: '0.5rem 0' }}>
                  <label style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', cursor: 'pointer' }}>
                    <input
                      type="checkbox"
                      checked={formData.is_active}
                      onChange={(e) => setFormData({ ...formData, is_active: e.target.checked })}
                    />
                    <span style={{ fontSize: '0.85rem', color: 'var(--text-primary)', fontWeight: 600 }}>
                      Active for Model Catalog selection
                    </span>
                  </label>
                </div>
              </div>

              <div className="modal-footer" style={{ display: 'flex', justifyContent: 'flex-end', gap: '0.6rem', padding: '1rem' }}>
                <button
                  type="button"
                  className="btn btn-secondary"
                  onClick={() => setIsCreateModalOpen(false)}
                  disabled={isSubmitting}
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  className="btn btn-primary"
                  disabled={isSubmitting}
                  id="btn-submit-create-arch"
                  style={{ minWidth: '140px', justifyContent: 'center' }}
                >
                  {isSubmitting ? (
                    <>
                      <Loader2 size={15} className="animate-spin" />
                      <span>Creating...</span>
                    </>
                  ) : (
                    <>
                      <Plus size={15} />
                      <span>Create Family</span>
                    </>
                  )}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* --------------------------------------------------------------------- */}
      {/* MODAL: EDIT ARCHITECTURE FAMILY (U)                                  */}
      {/* --------------------------------------------------------------------- */}
      {isEditModalOpen && activeFamily && (
        <div className="modal-backdrop" onClick={() => setIsEditModalOpen(false)}>
          <div
            className="modal-content"
            onClick={(e) => e.stopPropagation()}
            style={{ maxWidth: '600px', width: '100%', maxHeight: '90vh', display: 'flex', flexDirection: 'column' }}
          >
            <div className="modal-header">
              <div className="modal-title-group">
                <Edit2 size={20} className="text-cyan" />
                <h3 style={{ margin: 0, fontSize: '1.2rem' }}>Edit Architecture Family: {activeFamily.name}</h3>
              </div>
              <button
                type="button"
                className="btn-icon"
                onClick={() => setIsEditModalOpen(false)}
                aria-label="Close"
              >
                <X size={18} />
              </button>
            </div>

            <form onSubmit={handleUpdateSubmit} style={{ display: 'flex', flexDirection: 'column', flex: 1, minHeight: 0 }}>
              <div className="modal-body" style={{ overflowY: 'auto', flex: 1, display: 'flex', flexDirection: 'column', gap: '1rem' }}>
                {actionError && (
                  <div
                    style={{
                      padding: '0.7rem 0.9rem',
                      background: 'rgba(244, 63, 94, 0.12)',
                      border: '1px solid rgba(244, 63, 94, 0.35)',
                      borderRadius: 'var(--radius-md, 8px)',
                      color: 'var(--accent-rose, #f43f5e)',
                      fontSize: '0.85rem',
                      display: 'flex',
                      alignItems: 'center',
                      gap: '0.5rem',
                    }}
                  >
                    <AlertCircle size={16} />
                    <span>{actionError}</span>
                  </div>
                )}

                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '0.8rem' }}>
                  <div className="form-group">
                    <label className="form-label">
                      Family Name <span className="required-star">*</span>
                    </label>
                    <input
                      type="text"
                      className="input-field"
                      value={formData.name}
                      onChange={(e) => setFormData({ ...formData, name: e.target.value })}
                      required
                      id="input-edit-arch-name"
                    />
                  </div>

                  <div className="form-group">
                    <label className="form-label">Slug Identifier (Immutable)</label>
                    <input
                      type="text"
                      className="input-field font-mono"
                      value={formData.slug}
                      disabled
                      style={{ opacity: 0.65, cursor: 'not-allowed' }}
                    />
                  </div>
                </div>

                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '0.8rem' }}>
                  <div className="form-group">
                    <label className="form-label">Category / Domain</label>
                    <select
                      className="select-field"
                      value={formData.category}
                      onChange={(e) => setFormData({ ...formData, category: e.target.value })}
                      id="select-edit-arch-category"
                    >
                      {availableCategoryList.map((c) => (
                        <option key={c.slug} value={c.slug}>
                          {c.name} ({c.slug})
                        </option>
                      ))}
                    </select>
                  </div>

                  <div className="form-group">
                    <label className="form-label">Default Framework</label>
                    <select
                      className="select-field"
                      value={formData.default_framework}
                      onChange={(e) => setFormData({ ...formData, default_framework: e.target.value })}
                      id="select-edit-arch-framework"
                    >
                      {availableFrameworkList.map((f) => (
                        <option key={f} value={f}>
                          {f}
                        </option>
                      ))}
                    </select>
                  </div>
                </div>

                <div className="form-group">
                  <label className="form-label">Technical Description</label>
                  <textarea
                    className="input-field"
                    style={{ minHeight: '68px', resize: 'vertical' }}
                    value={formData.description}
                    onChange={(e) => setFormData({ ...formData, description: e.target.value })}
                    id="input-edit-arch-desc"
                  />
                </div>

                <div className="form-group">
                  <label className="form-label">
                    Associated Architecture Classes (Comma-separated)
                  </label>
                  <input
                    type="text"
                    className="input-field font-mono"
                    value={formData.classesInput}
                    onChange={(e) => setFormData({ ...formData, classesInput: e.target.value })}
                    id="input-edit-arch-classes"
                  />
                </div>

                <div className="form-group">
                  <label className="form-label">Recommended Tasks</label>
                  <div style={{ display: 'flex', gap: '0.35rem', flexWrap: 'wrap', maxHeight: '110px', overflowY: 'auto', padding: '0.4rem', border: '1px solid var(--border-subtle)', borderRadius: '6px' }}>
                    {availableTasks.map((t) => {
                      const isSelected = formData.supportedTasks.includes(t.slug);
                      return (
                        <button
                          key={t.slug}
                          type="button"
                          onClick={() => {
                            setFormData((prev) => ({
                              ...prev,
                              supportedTasks: isSelected
                                ? prev.supportedTasks.filter((s) => s !== t.slug)
                                : [...prev.supportedTasks, t.slug],
                            }));
                          }}
                          style={{
                            fontSize: '0.72rem',
                            padding: '0.2rem 0.5rem',
                            borderRadius: '4px',
                            cursor: 'pointer',
                            background: isSelected ? 'var(--primary-color, #0284c7)' : 'var(--bg-surface-elevated)',
                            color: isSelected ? '#fff' : 'var(--text-secondary)',
                            border: `1px solid ${isSelected ? 'var(--primary-color)' : 'var(--border-subtle)'}`,
                          }}
                        >
                          #{t.name}
                        </button>
                      );
                    })}
                  </div>
                </div>

                <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', padding: '0.5rem 0' }}>
                  <label style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', cursor: 'pointer' }}>
                    <input
                      type="checkbox"
                      checked={formData.is_active}
                      onChange={(e) => setFormData({ ...formData, is_active: e.target.checked })}
                    />
                    <span style={{ fontSize: '0.85rem', color: 'var(--text-primary)', fontWeight: 600 }}>
                      Active for Model Catalog selection
                    </span>
                  </label>
                </div>
              </div>

              <div className="modal-footer" style={{ display: 'flex', justifyContent: 'flex-end', gap: '0.6rem', padding: '1rem' }}>
                <button
                  type="button"
                  className="btn btn-secondary"
                  onClick={() => setIsEditModalOpen(false)}
                  disabled={isSubmitting}
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  className="btn btn-primary"
                  disabled={isSubmitting}
                  id="btn-submit-update-arch"
                  style={{ minWidth: '140px', justifyContent: 'center' }}
                >
                  {isSubmitting ? (
                    <>
                      <Loader2 size={15} className="animate-spin" />
                      <span>Saving...</span>
                    </>
                  ) : (
                    <>
                      <RefreshCw size={15} />
                      <span>Save Changes</span>
                    </>
                  )}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* --------------------------------------------------------------------- */}
      {/* MODAL: DELETE CONFIRMATION (D)                                        */}
      {/* --------------------------------------------------------------------- */}
      {isDeleteModalOpen && activeFamily && (
        <div className="modal-backdrop" onClick={() => setIsDeleteModalOpen(false)}>
          <div
            className="modal-content"
            onClick={(e) => e.stopPropagation()}
            style={{ maxWidth: '480px', width: '100%' }}
          >
            <div className="modal-header">
              <div className="modal-title-group">
                <Trash2 size={20} className="text-rose" />
                <h3 style={{ margin: 0, fontSize: '1.2rem', color: 'var(--accent-rose, #f43f5e)' }}>
                  Delete Architecture Family
                </h3>
              </div>
              <button
                type="button"
                className="btn-icon"
                onClick={() => setIsDeleteModalOpen(false)}
                aria-label="Close"
              >
                <X size={18} />
              </button>
            </div>

            <div className="modal-body" style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
              {actionError && (
                <div
                  style={{
                    padding: '0.7rem 0.9rem',
                    background: 'rgba(244, 63, 94, 0.12)',
                    border: '1px solid rgba(244, 63, 94, 0.35)',
                    borderRadius: 'var(--radius-md, 8px)',
                    color: 'var(--accent-rose, #f43f5e)',
                    fontSize: '0.85rem',
                    display: 'flex',
                    alignItems: 'center',
                    gap: '0.5rem',
                  }}
                >
                  <AlertCircle size={16} />
                  <span>{actionError}</span>
                </div>
              )}

              <p style={{ margin: 0, fontSize: '0.9rem', color: 'var(--text-secondary)', lineHeight: '1.5' }}>
                Are you sure you want to permanently delete the custom architecture family{' '}
                <strong style={{ color: 'var(--text-primary)' }}>{activeFamily.name}</strong> ({activeFamily.slug})?
              </p>

              <div
                style={{
                  padding: '0.75rem',
                  background: 'rgba(244, 63, 94, 0.08)',
                  border: '1px solid rgba(244, 63, 94, 0.25)',
                  borderRadius: '6px',
                  fontSize: '0.78rem',
                  color: 'var(--accent-rose)',
                }}
              >
                ⚠️ If any models currently reference this architecture family, deletion will be blocked by database integrity rules.
              </div>
            </div>

            <div className="modal-footer" style={{ display: 'flex', justifyContent: 'flex-end', gap: '0.6rem', padding: '1rem' }}>
              <button
                type="button"
                className="btn btn-secondary"
                onClick={() => setIsDeleteModalOpen(false)}
                disabled={isSubmitting}
              >
                Cancel
              </button>
              <button
                type="button"
                className="btn btn-danger"
                onClick={handleDeleteSubmit}
                disabled={isSubmitting}
                id="btn-confirm-delete-arch"
                style={{ background: 'var(--accent-rose, #f43f5e)', color: '#fff', minWidth: '120px', justifyContent: 'center' }}
              >
                {isSubmitting ? (
                  <>
                    <Loader2 size={15} className="animate-spin" />
                    <span>Deleting...</span>
                  </>
                ) : (
                  <>
                    <Trash2 size={15} />
                    <span>Delete Family</span>
                  </>
                )}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* --------------------------------------------------------------------- */}
      {/* MODAL: INSPECT FAMILY DETAILS (R)                                     */}
      {/* --------------------------------------------------------------------- */}
      {isInspectModalOpen && activeFamily && (
        <div className="modal-backdrop" onClick={() => setIsInspectModalOpen(false)}>
          <div
            className="modal-content"
            onClick={(e) => e.stopPropagation()}
            style={{ maxWidth: '560px', width: '100%' }}
          >
            <div className="modal-header">
              <div className="modal-title-group">
                <Cpu size={20} className="text-cyan" />
                <h3 style={{ margin: 0, fontSize: '1.2rem' }}>Architecture Specification: {activeFamily.name}</h3>
              </div>
              <button
                type="button"
                className="btn-icon"
                onClick={() => setIsInspectModalOpen(false)}
                aria-label="Close"
              >
                <X size={18} />
              </button>
            </div>

            <div className="modal-body" style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
              <div className="spec-item-list" style={{ display: 'flex', flexDirection: 'column', gap: '0.6rem' }}>
                <div className="spec-row" style={{ display: 'flex', justifyContent: 'space-between' }}>
                  <span className="spec-k">Family Name</span>
                  <span className="spec-v font-mono">{activeFamily.name}</span>
                </div>
                <div className="spec-row" style={{ display: 'flex', justifyContent: 'space-between' }}>
                  <span className="spec-k">Slug Identifier</span>
                  <span className="spec-v font-mono">{activeFamily.slug}</span>
                </div>
                <div className="spec-row" style={{ display: 'flex', justifyContent: 'space-between' }}>
                  <span className="spec-k">Category</span>
                  <span className="spec-v">{categoryMetaMap[activeFamily.category]?.label || activeFamily.category}</span>
                </div>
                <div className="spec-row" style={{ display: 'flex', justifyContent: 'space-between' }}>
                  <span className="spec-k">Default Framework</span>
                  <span className="spec-v">{activeFamily.default_framework}</span>
                </div>
                <div className="spec-row" style={{ display: 'flex', justifyContent: 'space-between' }}>
                  <span className="spec-k">Type</span>
                  <span className="spec-v">{activeFamily.is_builtin ? 'Built-in Platform Standard' : 'Custom User Extension'}</span>
                </div>
                <div className="spec-row" style={{ display: 'flex', justifyContent: 'space-between' }}>
                  <span className="spec-k">Status</span>
                  <span className="spec-v">{activeFamily.is_active ? 'Active' : 'Disabled'}</span>
                </div>
              </div>

              <div>
                <span className="spec-k" style={{ display: 'block', marginBottom: '0.3rem' }}>Description</span>
                <p style={{ margin: 0, fontSize: '0.85rem', color: 'var(--text-secondary)', lineHeight: '1.5' }}>
                  {activeFamily.description || 'No description provided.'}
                </p>
              </div>

              <div>
                <span className="spec-k" style={{ display: 'block', marginBottom: '0.3rem' }}>Associated Model Classes</span>
                <div style={{ display: 'flex', gap: '0.35rem', flexWrap: 'wrap' }}>
                  {(activeFamily.architecture_classes || []).map((cls) => (
                    <code
                      key={cls}
                      style={{
                        fontSize: '0.75rem',
                        padding: '0.15rem 0.45rem',
                        borderRadius: '4px',
                        background: 'var(--bg-surface-elevated)',
                        border: '1px solid var(--border-subtle)',
                        color: '#38bdf8',
                        fontFamily: 'var(--font-mono)',
                      }}
                    >
                      {cls}
                    </code>
                  ))}
                </div>
              </div>
            </div>

            <div className="modal-footer" style={{ display: 'flex', justifyContent: 'flex-end', padding: '1rem' }}>
              <button
                type="button"
                className="btn btn-secondary"
                onClick={() => setIsInspectModalOpen(false)}
              >
                Close
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
