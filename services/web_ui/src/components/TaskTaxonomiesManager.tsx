import React, { useState, useEffect, useMemo } from 'react';
import {
  Layers,
  Search,
  RefreshCw,
  Plus,
  Edit2,
  Trash2,
  CheckCircle,
  AlertTriangle,
  X,
  FileText,
  Eye,
  Scan,
  Cpu,
  Code,
  Mic,
  Volume2,
  Database,
  TrendingUp,
  Sparkles,
  Tag,
  Globe,
  CheckCircle2,
  Info,
  ShieldCheck,
  ToggleLeft,
  ToggleRight,
  Bot,
  Brain,
  Network,
  ShieldAlert,
  Activity,
  Boxes,
  Wrench,
  MessageSquare,
} from 'lucide-react';
import { api } from '../services/api';
import type {
  TaskTypeItem,
  TaskTypeCreatePayload,
  TaskTypeUpdatePayload,
} from '../types';

export const CATEGORY_META: Record<string, { label: string; color: string; bg: string; border: string }> = {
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
    label: 'Tabular & Time-Series',
    color: '#6366f1',
    bg: 'rgba(99, 102, 241, 0.12)',
    border: 'rgba(99, 102, 241, 0.3)',
  },
  genai: {
    label: 'Generative AI & LLMs',
    color: '#ec4899',
    bg: 'rgba(236, 72, 153, 0.12)',
    border: 'rgba(236, 72, 153, 0.3)',
  },
  robotics: {
    label: 'Robotics & Embodied AI',
    color: '#f97316',
    bg: 'rgba(249, 115, 22, 0.12)',
    border: 'rgba(249, 115, 22, 0.3)',
  },
  security: {
    label: 'Safety & Security',
    color: '#e11d48',
    bg: 'rgba(225, 29, 72, 0.12)',
    border: 'rgba(225, 29, 72, 0.3)',
  },
  other: {
    label: 'Other & Custom',
    color: '#94a3b8',
    bg: 'rgba(148, 163, 184, 0.12)',
    border: 'rgba(148, 163, 184, 0.3)',
  },
};

const DYNAMIC_PALETTE = [
  { color: '#8b5cf6', bg: 'rgba(139, 92, 246, 0.12)', border: 'rgba(139, 92, 246, 0.3)' },
  { color: '#ec4899', bg: 'rgba(236, 72, 153, 0.12)', border: 'rgba(236, 72, 153, 0.3)' },
  { color: '#14b8a6', bg: 'rgba(20, 184, 166, 0.12)', border: 'rgba(20, 184, 166, 0.3)' },
  { color: '#f97316', bg: 'rgba(249, 115, 22, 0.12)', border: 'rgba(249, 115, 22, 0.3)' },
  { color: '#0ea5e9', bg: 'rgba(14, 165, 233, 0.12)', border: 'rgba(14, 165, 233, 0.3)' },
  { color: '#84cc16', bg: 'rgba(132, 204, 22, 0.12)', border: 'rgba(132, 204, 22, 0.3)' },
  { color: '#e11d48', bg: 'rgba(225, 29, 72, 0.12)', border: 'rgba(225, 29, 72, 0.3)' },
  { color: '#d946ef', bg: 'rgba(217, 70, 239, 0.12)', border: 'rgba(217, 70, 239, 0.3)' },
];

export const getCategoryMeta = (catKey: string): { label: string; color: string; bg: string; border: string } => {
  if (!catKey) {
    return CATEGORY_META.other;
  }
  if (CATEGORY_META[catKey]) {
    return CATEGORY_META[catKey];
  }
  let hash = 0;
  for (let i = 0; i < catKey.length; i++) {
    hash = catKey.charCodeAt(i) + ((hash << 5) - hash);
  }
  const colorIndex = Math.abs(hash) % DYNAMIC_PALETTE.length;
  const picked = DYNAMIC_PALETTE[colorIndex];
  const formattedLabel = catKey
    .split('-')
    .map((w) => w.charAt(0).toUpperCase() + w.slice(1))
    .join(' ');

  return {
    label: formattedLabel,
    color: picked.color,
    bg: picked.bg,
    border: picked.border,
  };
};

export interface IconOptionItem {
  id: string;
  label: string;
  icon: React.ComponentType<{ size?: number; className?: string }>;
}

export const ICON_OPTIONS: IconOptionItem[] = [
  { id: 'scan', label: 'Scan / OCR', icon: Scan },
  { id: 'file-text', label: 'Document / Text', icon: FileText },
  { id: 'code', label: 'Code & Scripts', icon: Code },
  { id: 'message-square', label: 'Chat / Dialogue', icon: MessageSquare },
  { id: 'eye', label: 'Eye / Vision', icon: Eye },
  { id: 'boxes', label: '3D & Spatial', icon: Boxes },
  { id: 'layers', label: 'Layers & Multimodal', icon: Layers },
  { id: 'brain', label: 'Neural / Deep Learning', icon: Brain },
  { id: 'bot', label: 'AI Agent / Bot', icon: Bot },
  { id: 'cpu', label: 'Compute / Inference', icon: Cpu },
  { id: 'sparkles', label: 'Generative / Creative', icon: Sparkles },
  { id: 'mic', label: 'Microphone / Voice', icon: Mic },
  { id: 'volume-2', label: 'Audio / Speaker', icon: Volume2 },
  { id: 'database', label: 'Database / Tabular', icon: Database },
  { id: 'trending-up', label: 'Chart / Time-Series', icon: TrendingUp },
  { id: 'network', label: 'Network / Graph', icon: Network },
  { id: 'activity', label: 'Signals / Activity', icon: Activity },
  { id: 'shield-alert', label: 'Safety / Guardrails', icon: ShieldAlert },
  { id: 'wrench', label: 'Tools / Execution', icon: Wrench },
  { id: 'globe', label: 'Globe / Multilingual', icon: Globe },
  { id: 'tag', label: 'Tag / Classification', icon: Tag },
];

export const renderTaskIcon = (iconType: string, category: string, size = 16) => {
  switch (iconType) {
    case 'scan':
    case 'edit-3':
    case 'help-circle':
    case 'layout':
    case 'table':
      return <Scan size={size} />;
    case 'eye':
    case 'image':
    case 'grid':
    case 'crosshair':
    case 'palette':
    case 'film':
      return <Eye size={size} />;
    case 'file-text':
      return <FileText size={size} />;
    case 'cpu':
      return <Cpu size={size} />;
    case 'code':
      return <Code size={size} />;
    case 'mic':
    case 'radio':
      return <Mic size={size} />;
    case 'volume-2':
      return <Volume2 size={size} />;
    case 'database':
      return <Database size={size} />;
    case 'trending-up':
      return <TrendingUp size={size} />;
    case 'globe':
      return <Globe size={size} />;
    case 'sparkles':
      return <Sparkles size={size} />;
    case 'tag':
      return <Tag size={size} />;
    case 'brain':
      return <Brain size={size} />;
    case 'bot':
      return <Bot size={size} />;
    case 'network':
      return <Network size={size} />;
    case 'shield-alert':
      return <ShieldAlert size={size} />;
    case 'activity':
      return <Activity size={size} />;
    case 'boxes':
      return <Boxes size={size} />;
    case 'wrench':
      return <Wrench size={size} />;
    case 'message-square':
      return <MessageSquare size={size} />;
    case 'layers':
      return <Layers size={size} />;
    default:
      if (category === 'ocr') return <Scan size={size} />;
      if (category === 'computer-vision') return <Eye size={size} />;
      if (category === 'audio') return <Mic size={size} />;
      if (category === 'tabular') return <Database size={size} />;
      if (category === 'genai') return <Sparkles size={size} />;
      if (category === 'robotics') return <Bot size={size} />;
      if (category === 'security') return <ShieldAlert size={size} />;
      return <FileText size={size} />;
  }
};

interface TaskTaxonomiesManagerProps {
  onOpenCreateExternal?: boolean;
  onResetOpenCreateExternal?: () => void;
}

export const TaskTaxonomiesManager: React.FC<TaskTaxonomiesManagerProps> = ({
  onOpenCreateExternal,
  onResetOpenCreateExternal,
}) => {
  const [taskTypes, setTaskTypes] = useState<TaskTypeItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [searchTerm, setSearchTerm] = useState('');
  const [selectedCategory, setSelectedCategory] = useState<string>('ALL');

  // Modals
  const [showCreateModal, setShowCreateModal] = useState(false);
  const [showEditModal, setShowEditModal] = useState(false);
  const [showDeleteModal, setShowDeleteModal] = useState(false);
  const [targetTask, setTargetTask] = useState<TaskTypeItem | null>(null);

  // Form - Create
  const [createSlug, setCreateSlug] = useState('');
  const [createName, setCreateName] = useState('');
  const [createCategory, setCreateCategory] = useState('ocr');
  const [isCustomCreateCategory, setIsCustomCreateCategory] = useState(false);
  const [customCreateCategoryInput, setCustomCreateCategoryInput] = useState('');
  const [createDescription, setCreateDescription] = useState('');
  const [createIconType, setCreateIconType] = useState('scan');
  const [createSortOrder, setCreateSortOrder] = useState<number>(10);
  const [createLoading, setCreateLoading] = useState(false);

  // Form - Edit
  const [editName, setEditName] = useState('');
  const [editCategory, setEditCategory] = useState('ocr');
  const [isCustomEditCategory, setIsCustomEditCategory] = useState(false);
  const [customEditCategoryInput, setCustomEditCategoryInput] = useState('');
  const [editDescription, setEditDescription] = useState('');
  const [editIconType, setEditIconType] = useState('scan');
  const [editSortOrder, setEditSortOrder] = useState<number>(0);
  const [editIsActive, setEditIsActive] = useState(true);
  const [editLoading, setEditLoading] = useState(false);

  // Delete
  const [deleteLoading, setDeleteLoading] = useState(false);

  // Notifications
  const [successMsg, setSuccessMsg] = useState('');
  const [errorMsg, setErrorMsg] = useState('');
  const [modalError, setModalError] = useState('');

  const showSuccess = (msg: string) => {
    setSuccessMsg(msg);
    setTimeout(() => setSuccessMsg(''), 4000);
  };

  const showError = (msg: string) => {
    setErrorMsg(msg);
    setTimeout(() => setErrorMsg(''), 5000);
  };

  const loadTaxonomies = async () => {
    setLoading(true);
    try {
      const data = await api.getTaskTypes();
      setTaskTypes(data);
    } catch (err: any) {
      showError(err.message || 'Failed to fetch task types');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadTaxonomies();
  }, []);

  useEffect(() => {
    if (onOpenCreateExternal) {
      setShowCreateModal(true);
      setIsCustomCreateCategory(false);
      setCustomCreateCategoryInput('');
      if (onResetOpenCreateExternal) onResetOpenCreateExternal();
    }
  }, [onOpenCreateExternal, onResetOpenCreateExternal]);

  // Statistics
  const stats = useMemo(() => {
    const total = taskTypes.length;
    const active = taskTypes.filter((t) => t.is_active).length;
    const custom = taskTypes.filter((t) => !t.is_builtin).length;
    const categories = new Set(taskTypes.map((t) => t.category)).size;
    return { total, active, custom, categories };
  }, [taskTypes]);

  // Dynamic list of available categories (presets + any custom in taskTypes)
  const availableCategories = useMemo(() => {
    const presetKeys = Object.keys(CATEGORY_META);
    const customKeys = Array.from(new Set(taskTypes.map((t) => t.category))).filter(
      (k) => !presetKeys.includes(k)
    );
    return [...presetKeys, ...customKeys];
  }, [taskTypes]);

  // Filtered tasks
  const filteredTasks = useMemo(() => {
    return taskTypes.filter((t) => {
      const matchCat = selectedCategory === 'ALL' || t.category === selectedCategory;
      const term = searchTerm.toLowerCase().trim();
      const matchSearch =
        !term ||
        t.name.toLowerCase().includes(term) ||
        t.slug.toLowerCase().includes(term) ||
        t.description.toLowerCase().includes(term) ||
        t.category.toLowerCase().includes(term);
      return matchCat && matchSearch;
    });
  }, [taskTypes, selectedCategory, searchTerm]);

  // Handle Toggle Active
  const handleToggleActive = async (task: TaskTypeItem) => {
    try {
      const updated = await api.updateTaskType(task.id, { is_active: !task.is_active });
      setTaskTypes((prev) => prev.map((t) => (t.id === task.id ? updated : t)));
      showSuccess(`Task type '${task.name}' is now ${updated.is_active ? 'Active' : 'Inactive'}.`);
    } catch (err: any) {
      showError(err.message || 'Failed to toggle task active state');
    }
  };

  // Handle Create
  const handleCreateSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setModalError('');
    setCreateLoading(true);
    try {
      const finalCategory = isCustomCreateCategory
        ? customCreateCategoryInput.trim().toLowerCase().replace(/[^a-z0-9-]/g, '-')
        : createCategory;

      if (!finalCategory) {
        throw new Error('Please specify a category name or select an existing one.');
      }

      const payload: TaskTypeCreatePayload = {
        slug: createSlug.trim().toLowerCase(),
        name: createName.trim(),
        category: finalCategory,
        description: createDescription.trim(),
        icon_type: createIconType.trim() || 'scan',
        sort_order: createSortOrder,
        is_active: true,
      };
      const created = await api.createTaskType(payload);
      setTaskTypes((prev) => [...prev, created]);
      setShowCreateModal(false);
      setCreateSlug('');
      setCreateName('');
      setCreateDescription('');
      setIsCustomCreateCategory(false);
      setCustomCreateCategoryInput('');
      setCreateIconType('scan');
      showSuccess(`Task type '${created.name}' created successfully!`);
    } catch (err: any) {
      setModalError(err.message || 'Failed to create task type');
    } finally {
      setCreateLoading(false);
    }
  };

  // Open Edit Modal
  const openEditModal = (task: TaskTypeItem) => {
    setTargetTask(task);
    setEditName(task.name);
    setEditCategory(task.category);
    setIsCustomEditCategory(false);
    setCustomEditCategoryInput('');
    setEditDescription(task.description);
    setEditIconType(task.icon_type);
    setEditSortOrder(task.sort_order);
    setEditIsActive(task.is_active);
    setModalError('');
    setShowEditModal(true);
  };

  // Handle Edit Submit
  const handleEditSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!targetTask) return;
    setModalError('');
    setEditLoading(true);
    try {
      const finalCategory = isCustomEditCategory
        ? customEditCategoryInput.trim().toLowerCase().replace(/[^a-z0-9-]/g, '-')
        : editCategory;

      if (!finalCategory) {
        throw new Error('Please specify a category name or select an existing one.');
      }

      const payload: TaskTypeUpdatePayload = {
        name: editName.trim(),
        category: finalCategory,
        description: editDescription.trim(),
        icon_type: editIconType.trim() || 'scan',
        sort_order: editSortOrder,
        is_active: editIsActive,
      };
      const updated = await api.updateTaskType(targetTask.id, payload);
      setTaskTypes((prev) => prev.map((t) => (t.id === targetTask.id ? updated : t)));
      setShowEditModal(false);
      setTargetTask(null);
      setIsCustomEditCategory(false);
      setCustomEditCategoryInput('');
      showSuccess(`Task type '${updated.name}' updated successfully.`);
    } catch (err: any) {
      setModalError(err.message || 'Failed to update task type');
    } finally {
      setEditLoading(false);
    }
  };

  // Open Delete Modal
  const openDeleteModal = (task: TaskTypeItem) => {
    setTargetTask(task);
    setModalError('');
    setShowDeleteModal(true);
  };

  // Handle Delete Submit
  const handleDeleteSubmit = async () => {
    if (!targetTask) return;
    setModalError('');
    setDeleteLoading(true);
    try {
      await api.deleteTaskType(targetTask.id);
      setTaskTypes((prev) => prev.filter((t) => t.id !== targetTask.id));
      setShowDeleteModal(false);
      setTargetTask(null);
      showSuccess(`Custom task type '${targetTask.name}' has been permanently deleted.`);
    } catch (err: any) {
      setModalError(err.message || 'Failed to delete task type');
    } finally {
      setDeleteLoading(false);
    }
  };

  return (
    <div className="taxonomies-manager-container">
      {/* Notifications */}
      {successMsg && (
        <div className="alert-banner alert-success" role="status">
          <CheckCircle size={18} />
          <span>{successMsg}</span>
        </div>
      )}
      {errorMsg && (
        <div className="alert-banner alert-error" role="alert">
          <AlertTriangle size={18} />
          <span>{errorMsg}</span>
        </div>
      )}

      {/* KPI Stats Overview */}
      <div className="users-stats-grid">
        <div className="stat-card">
          <div className="stat-icon-wrapper cyan-bg">
            <Layers size={20} className="text-cyan" />
          </div>
          <div className="stat-content">
            <span className="stat-label">Total Tasks</span>
            <span className="stat-val">{stats.total}</span>
          </div>
        </div>

        <div className="stat-card">
          <div className="stat-icon-wrapper emerald-bg">
            <CheckCircle2 size={20} className="text-emerald" />
          </div>
          <div className="stat-content">
            <span className="stat-label">Active &amp; Available</span>
            <span className="stat-val">{stats.active}</span>
          </div>
        </div>

        <div className="stat-card">
          <div className="stat-icon-wrapper purple-bg">
            <Sparkles size={20} className="text-purple" />
          </div>
          <div className="stat-content">
            <span className="stat-label">Custom Registered</span>
            <span className="stat-val">{stats.custom}</span>
          </div>
        </div>

        <div className="stat-card">
          <div className="stat-icon-wrapper amber-bg">
            <Tag size={20} className="text-amber" />
          </div>
          <div className="stat-content">
            <span className="stat-label">Taxonomy Categories</span>
            <span className="stat-val">{stats.categories}</span>
          </div>
        </div>
      </div>

      {/* Search & Refresh Toolbar (Full Width) */}
      <div className="users-toolbar" style={{ margin: '1.25rem 0 0.85rem 0' }}>
        <div className="search-box-wrapper">
          <Search size={16} className="search-box-icon" />
          <input
            type="text"
            className="search-box-input"
            placeholder="Search tasks by title, technical slug, or description..."
            value={searchTerm}
            onChange={(e) => setSearchTerm(e.target.value)}
          />
          {searchTerm && (
            <button
              type="button"
              className="teams-search-clear"
              onClick={() => setSearchTerm('')}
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
            onClick={loadTaxonomies}
            title="Refresh Task List"
            disabled={loading}
          >
            <RefreshCw size={15} className={loading ? 'spin-icon' : ''} />
          </button>
        </div>
      </div>

      {/* Category Pills / Tags Bar (Below Search) */}
      <div className="tax-cat-pills-row">
        <button
          type="button"
          className={`tax-cat-pill ${selectedCategory === 'ALL' ? 'active' : ''}`}
          onClick={() => setSelectedCategory('ALL')}
        >
          All Categories ({taskTypes.length})
        </button>
        {availableCategories.map((catKey) => {
          const meta = getCategoryMeta(catKey);
          const count = taskTypes.filter((t) => t.category === catKey).length;
          if (count === 0 && (catKey === 'other' || !['ocr', 'computer-vision', 'nlp', 'audio', 'tabular'].includes(catKey))) {
            return null;
          }
          return (
            <button
              key={catKey}
              type="button"
              className={`tax-cat-pill ${selectedCategory === catKey ? 'active' : ''}`}
              onClick={() => setSelectedCategory(catKey)}
              style={
                selectedCategory === catKey
                  ? { borderColor: meta.color, color: meta.color, background: meta.bg }
                  : undefined
              }
            >
              {meta.label} ({count})
            </button>
          );
        })}
      </div>

      {/* Task Types Table */}
      <div className="tax-table-wrapper">
        {loading ? (
          <div className="tax-loading-state">
            <RefreshCw size={24} className="spin-icon" />
            <span>Loading task types catalog...</span>
          </div>
        ) : filteredTasks.length === 0 ? (
          <div className="tax-empty-state">
            <Layers size={40} className="tax-empty-icon" />
            <h3>No Task Types Found</h3>
            <p>
              {searchTerm
                ? `No tasks matched the query "${searchTerm}". Try resetting search or category.`
                : 'No task types defined in this category yet.'}
            </p>
            {searchTerm && (
              <button
                type="button"
                className="btn btn-secondary"
                onClick={() => setSearchTerm('')}
                style={{ marginTop: '0.8rem' }}
              >
                Clear Search
              </button>
            )}
          </div>
        ) : (
          <table className="tax-table">
            <thead>
              <tr>
                <th style={{ width: '40px' }}>Icon</th>
                <th>Task Name &amp; Technical Slug</th>
                <th>Category</th>
                <th>Description</th>
                <th style={{ textAlign: 'center', width: '120px' }}>Origin</th>
                <th style={{ textAlign: 'center', width: '100px' }}>Status</th>
                <th style={{ textAlign: 'right', width: '100px' }}>Actions</th>
              </tr>
            </thead>
            <tbody>
              {filteredTasks.map((t) => {
                const catMeta = getCategoryMeta(t.category);
                return (
                  <tr key={t.id} className={!t.is_active ? 'tax-row-inactive' : ''}>
                    {/* Icon */}
                    <td style={{ textAlign: 'center' }}>
                      <div
                        className="tax-table-icon"
                        style={{ color: catMeta.color, background: catMeta.bg }}
                        title={t.icon_type}
                      >
                        {renderTaskIcon(t.icon_type, t.category, 16)}
                      </div>
                    </td>

                    {/* Task Name & Slug */}
                    <td>
                      <div className="tax-name-cell">
                        <span className="tax-primary-name">{t.name}</span>
                        <span className="tax-slug-badge" title="Unique Slug Identifier">
                          <code>{t.slug}</code>
                        </span>
                      </div>
                    </td>

                    {/* Category */}
                    <td>
                      <span
                        className="tax-cat-badge"
                        style={{
                          color: catMeta.color,
                          background: catMeta.bg,
                          borderColor: catMeta.border,
                        }}
                      >
                        {catMeta.label}
                      </span>
                    </td>

                    {/* Description */}
                    <td>
                      <span className="tax-desc-text" title={t.description}>
                        {t.description || '—'}
                      </span>
                    </td>

                    {/* Origin (Built-in vs Custom) */}
                    <td style={{ textAlign: 'center', whiteSpace: 'nowrap' }}>
                      {t.is_builtin ? (
                        <span className="badge-system-builtin" title="Platform Built-in Taxonomy">
                          <ShieldCheck size={12} />
                          <span>Built-in</span>
                        </span>
                      ) : (
                        <span className="badge-custom-task" title="Custom Registered Task">
                          <Sparkles size={12} />
                          <span>Custom</span>
                        </span>
                      )}
                    </td>

                    {/* Status Active Toggle */}
                    <td style={{ textAlign: 'center' }}>
                      <button
                        type="button"
                        className={`tax-toggle-btn ${t.is_active ? 'active' : 'inactive'}`}
                        onClick={() => handleToggleActive(t)}
                        title={t.is_active ? 'Click to deactivate' : 'Click to activate'}
                      >
                        {t.is_active ? (
                          <>
                            <ToggleRight size={20} className="toggle-icon-on" />
                            <span className="toggle-lbl">Active</span>
                          </>
                        ) : (
                          <>
                            <ToggleLeft size={20} className="toggle-icon-off" />
                            <span className="toggle-lbl">Inactive</span>
                          </>
                        )}
                      </button>
                    </td>

                    {/* Actions */}
                    <td style={{ textAlign: 'right' }}>
                      <div className="tax-action-btns">
                        <button
                          type="button"
                          className="tax-btn-icon-action"
                          onClick={() => openEditModal(t)}
                          title="Edit Task Type"
                        >
                          <Edit2 size={14} />
                        </button>

                        {!t.is_builtin ? (
                          <button
                            type="button"
                            className="tax-btn-icon-action delete"
                            onClick={() => openDeleteModal(t)}
                            title="Delete Custom Task Type"
                          >
                            <Trash2 size={14} />
                          </button>
                        ) : (
                          <button
                            type="button"
                            className="tax-btn-icon-action disabled"
                            disabled
                            title="System built-in tasks cannot be deleted (deactivate instead)"
                          >
                            <Trash2 size={14} />
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        )}
      </div>

      {/* CREATE MODAL */}
      {showCreateModal && (
        <div className="modal-backdrop" onClick={() => setShowCreateModal(false)}>
          <div className="modal-dialog tax-modal" onClick={(e) => e.stopPropagation()}>
            <div className="modal-header">
              <div className="modal-title-wrap">
                <div className="modal-icon-badge">
                  <Plus size={18} />
                </div>
                <div>
                  <h2 className="modal-title">Define New Task Type</h2>
                  <p className="modal-subtitle">Add a custom task to the platform taxonomy catalog.</p>
                </div>
              </div>
              <button
                type="button"
                className="modal-close-btn"
                onClick={() => setShowCreateModal(false)}
              >
                <X size={18} />
              </button>
            </div>

            <form onSubmit={handleCreateSubmit}>
              <div className="modal-body">
                {modalError && (
                  <div className="alert-banner alert-error" style={{ marginBottom: '1rem' }}>
                    <AlertTriangle size={16} />
                    <span>{modalError}</span>
                  </div>
                )}

                <div className="form-group">
                  <label className="form-label">
                    Technical Slug <span className="required-star">*</span>
                  </label>
                  <input
                    type="text"
                    required
                    placeholder="e.g. invoice-parsing, document-qa, 3d-reconstruction"
                    className="input-field"
                    value={createSlug}
                    onChange={(e) => setCreateSlug(e.target.value.toLowerCase().replace(/[^a-z0-9-]/g, '-'))}
                  />
                  <span className="field-hint">
                    Unique identifier used by API, SDK, and metadata. Only lowercase letters, numbers, and hyphens.
                  </span>
                </div>

                <div className="form-group">
                  <label className="form-label">
                    Display Name <span className="required-star">*</span>
                  </label>
                  <input
                    type="text"
                    required
                    placeholder="e.g. Invoice Parsing & Key Information Extraction"
                    className="input-field"
                    value={createName}
                    onChange={(e) => setCreateName(e.target.value)}
                  />
                </div>

                <div className="form-row" style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '1rem' }}>
                  <div className="form-group">
                    <label className="form-label">
                      Category <span className="required-star">*</span>
                    </label>
                    <select
                      className="select-field"
                      value={isCustomCreateCategory ? '__custom__' : createCategory}
                      onChange={(e) => {
                        const val = e.target.value;
                        if (val === '__custom__') {
                          setIsCustomCreateCategory(true);
                        } else {
                          setIsCustomCreateCategory(false);
                          setCreateCategory(val);
                        }
                      }}
                    >
                      {availableCategories.map((catKey) => {
                        const meta = getCategoryMeta(catKey);
                        return (
                          <option key={catKey} value={catKey}>
                            {meta.label}
                          </option>
                        );
                      })}
                      <option value="__custom__">+ Define New / Custom Category...</option>
                    </select>
                    {isCustomCreateCategory && (
                      <div style={{ marginTop: '0.4rem' }}>
                        <input
                          type="text"
                          required
                          placeholder="e.g. robotics, generative-ai, synthetic-data"
                          className="input-field"
                          value={customCreateCategoryInput}
                          onChange={(e) => setCustomCreateCategoryInput(e.target.value.toLowerCase().replace(/[^a-z0-9-]/g, '-'))}
                          autoFocus
                        />
                        <span className="field-hint">Enter lowercase slug (e.g. medical-ai).</span>
                      </div>
                    )}
                  </div>

                  <div className="form-group">
                    <label className="form-label">Sort Weight Order</label>
                    <input
                      type="number"
                      min={0}
                      className="input-field"
                      value={createSortOrder}
                      onChange={(e) => setCreateSortOrder(parseInt(e.target.value, 10) || 0)}
                    />
                    <span className="field-hint">Placement priority order in dropdowns.</span>
                  </div>
                </div>

                {/* Visual Icon Representation Picker */}
                <div className="form-group">
                  <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: '0.2rem' }}>
                    <label className="form-label" style={{ marginBottom: 0 }}>
                      Icon Representation
                    </label>
                    <span className="selected-icon-caption">
                      Selected: <strong>{ICON_OPTIONS.find((i) => i.id === createIconType)?.label || createIconType}</strong>
                    </span>
                  </div>
                  <div className="icon-grid-picker">
                    {ICON_OPTIONS.map((opt) => {
                      const IconComp = opt.icon;
                      const isSelected = createIconType === opt.id;
                      return (
                        <button
                          key={opt.id}
                          type="button"
                          className={`icon-grid-btn ${isSelected ? 'active' : ''}`}
                          onClick={() => setCreateIconType(opt.id)}
                          title={opt.label}
                        >
                          <IconComp size={18} />
                        </button>
                      );
                    })}
                  </div>
                </div>

                <div className="form-group">
                  <label className="form-label">Description</label>
                  <textarea
                    rows={3}
                    placeholder="Describe the expected inputs, outputs, or objectives for this task type..."
                    className="textarea-field"
                    value={createDescription}
                    onChange={(e) => setCreateDescription(e.target.value)}
                  />
                </div>
              </div>

              <div className="modal-footer">
                <button
                  type="button"
                  className="btn btn-secondary"
                  onClick={() => setShowCreateModal(false)}
                  disabled={createLoading}
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  className="btn btn-primary"
                  disabled={createLoading || !createSlug || !createName}
                >
                  {createLoading ? (
                    <>
                      <RefreshCw size={15} className="spin-icon" />
                      <span>Creating...</span>
                    </>
                  ) : (
                    <span>Register Task Type</span>
                  )}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* EDIT MODAL */}
      {showEditModal && targetTask && (
        <div className="modal-backdrop" onClick={() => setShowEditModal(false)}>
          <div className="modal-dialog tax-modal" onClick={(e) => e.stopPropagation()}>
            <div className="modal-header">
              <div className="modal-title-wrap">
                <div className="modal-icon-badge" style={{ background: 'rgba(56, 189, 248, 0.15)', color: '#38bdf8' }}>
                  <Edit2 size={18} />
                </div>
                <div>
                  <h2 className="modal-title">Edit Task Type</h2>
                  <p className="modal-subtitle">Update parameters for <code>{targetTask.slug}</code></p>
                </div>
              </div>
              <button
                type="button"
                className="modal-close-btn"
                onClick={() => setShowEditModal(false)}
              >
                <X size={18} />
              </button>
            </div>

            <form onSubmit={handleEditSubmit}>
              <div className="modal-body">
                {modalError && (
                  <div className="alert-banner alert-error" style={{ marginBottom: '1rem' }}>
                    <AlertTriangle size={16} />
                    <span>{modalError}</span>
                  </div>
                )}

                <div className="form-group">
                  <label className="form-label">Technical Slug</label>
                  <input
                    type="text"
                    disabled
                    className="input-field"
                    value={targetTask.slug}
                    style={{ opacity: 0.6, cursor: 'not-allowed' }}
                  />
                  <span className="field-hint">
                    {targetTask.is_builtin
                      ? 'System built-in slugs cannot be modified.'
                      : 'Technical slugs cannot be modified once created to preserve historical dataset/model references.'}
                  </span>
                </div>

                <div className="form-group">
                  <label className="form-label">
                    Display Name <span className="required-star">*</span>
                  </label>
                  <input
                    type="text"
                    required
                    className="input-field"
                    value={editName}
                    onChange={(e) => setEditName(e.target.value)}
                  />
                </div>

                <div className="form-row" style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '1rem' }}>
                  <div className="form-group">
                    <label className="form-label">Category</label>
                    <select
                      className="select-field"
                      value={isCustomEditCategory ? '__custom__' : editCategory}
                      onChange={(e) => {
                        const val = e.target.value;
                        if (val === '__custom__') {
                          setIsCustomEditCategory(true);
                        } else {
                          setIsCustomEditCategory(false);
                          setEditCategory(val);
                        }
                      }}
                    >
                      {availableCategories.map((catKey) => {
                        const meta = getCategoryMeta(catKey);
                        return (
                          <option key={catKey} value={catKey}>
                            {meta.label}
                          </option>
                        );
                      })}
                      <option value="__custom__">+ Define New / Custom Category...</option>
                    </select>
                    {isCustomEditCategory && (
                      <div style={{ marginTop: '0.4rem' }}>
                        <input
                          type="text"
                          required
                          placeholder="e.g. robotics, generative-ai, synthetic-data"
                          className="input-field"
                          value={customEditCategoryInput}
                          onChange={(e) => setCustomEditCategoryInput(e.target.value.toLowerCase().replace(/[^a-z0-9-]/g, '-'))}
                          autoFocus
                        />
                        <span className="field-hint">Enter lowercase slug (e.g. medical-ai).</span>
                      </div>
                    )}
                  </div>

                  <div className="form-group">
                    <label className="form-label">Sort Weight Order</label>
                    <input
                      type="number"
                      min={0}
                      className="input-field"
                      value={editSortOrder}
                      onChange={(e) => setEditSortOrder(parseInt(e.target.value, 10) || 0)}
                    />
                    <span className="field-hint">Placement priority order in dropdowns.</span>
                  </div>
                </div>

                {/* Visual Icon Representation Picker */}
                <div className="form-group">
                  <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: '0.2rem' }}>
                    <label className="form-label" style={{ marginBottom: 0 }}>
                      Icon Representation
                    </label>
                    <span className="selected-icon-caption">
                      Selected: <strong>{ICON_OPTIONS.find((i) => i.id === editIconType)?.label || editIconType}</strong>
                    </span>
                  </div>
                  <div className="icon-grid-picker">
                    {ICON_OPTIONS.map((opt) => {
                      const IconComp = opt.icon;
                      const isSelected = editIconType === opt.id;
                      return (
                        <button
                          key={opt.id}
                          type="button"
                          className={`icon-grid-btn ${isSelected ? 'active' : ''}`}
                          onClick={() => setEditIconType(opt.id)}
                          title={opt.label}
                        >
                          <IconComp size={18} />
                        </button>
                      );
                    })}
                  </div>
                </div>

                <div className="form-group">
                  <label className="form-label">Description</label>
                  <textarea
                    rows={3}
                    className="textarea-field"
                    value={editDescription}
                    onChange={(e) => setEditDescription(e.target.value)}
                  />
                </div>

                <div className="form-group" style={{ display: 'flex', alignItems: 'center', gap: '0.8rem', marginTop: '0.5rem' }}>
                  <label className="form-label" style={{ marginBottom: 0 }}>Availability Status:</label>
                  <button
                    type="button"
                    className={`tax-toggle-btn ${editIsActive ? 'active' : 'inactive'}`}
                    onClick={() => setEditIsActive(!editIsActive)}
                  >
                    {editIsActive ? (
                      <>
                        <ToggleRight size={20} className="toggle-icon-on" />
                        <span className="toggle-lbl">Active in Catalog Dropdowns</span>
                      </>
                    ) : (
                      <>
                        <ToggleLeft size={20} className="toggle-icon-off" />
                        <span className="toggle-lbl">Inactive (Hidden from Dropdowns)</span>
                      </>
                    )}
                  </button>
                </div>
              </div>

              <div className="modal-footer">
                <button
                  type="button"
                  className="btn btn-secondary"
                  onClick={() => setShowEditModal(false)}
                  disabled={editLoading}
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  className="btn btn-primary"
                  disabled={editLoading || !editName}
                >
                  {editLoading ? (
                    <>
                      <RefreshCw size={15} className="spin-icon" />
                      <span>Saving Changes...</span>
                    </>
                  ) : (
                    <span>Save Changes</span>
                  )}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* DELETE CONFIRMATION MODAL */}
      {showDeleteModal && targetTask && (
        <div className="modal-backdrop" onClick={() => setShowDeleteModal(false)}>
          <div className="modal-dialog tax-modal modal-danger" onClick={(e) => e.stopPropagation()}>
            <div className="modal-header">
              <div className="modal-title-wrap">
                <div className="modal-icon-badge danger" style={{ background: 'rgba(239, 68, 68, 0.15)', color: '#ef4444' }}>
                  <Trash2 size={18} />
                </div>
                <div>
                  <h2 className="modal-title">Delete Custom Task Type</h2>
                  <p className="modal-subtitle">Permanent taxonomy removal</p>
                </div>
              </div>
              <button
                type="button"
                className="modal-close-btn"
                onClick={() => setShowDeleteModal(false)}
              >
                <X size={18} />
              </button>
            </div>

            <div className="modal-body">
              {modalError && (
                <div className="alert-banner alert-error" style={{ marginBottom: '1rem' }}>
                  <AlertTriangle size={16} />
                  <span>{modalError}</span>
                </div>
              )}

              <p style={{ fontSize: '0.95rem', lineHeight: 1.6, color: 'var(--text-secondary)' }}>
                Are you sure you want to permanently delete custom task type{' '}
                <strong style={{ color: 'var(--text-primary)' }}>{targetTask.name}</strong> (<code>{targetTask.slug}</code>)?
              </p>

              <div className="danger-notice-box" style={{ marginTop: '1rem' }}>
                <Info size={18} style={{ flexShrink: 0 }} />
                <span>
                  The backend will verify that no active models or datasets currently depend on this task slug.
                  If any exist, deletion will be blocked and deactivation will be recommended instead.
                </span>
              </div>
            </div>

            <div className="modal-footer">
              <button
                type="button"
                className="btn btn-secondary"
                onClick={() => setShowDeleteModal(false)}
                disabled={deleteLoading}
              >
                Cancel
              </button>
              <button
                type="button"
                className="btn btn-danger"
                onClick={handleDeleteSubmit}
                disabled={deleteLoading}
                style={{
                  background: '#ef4444',
                  color: '#ffffff',
                  border: 'none',
                  padding: '0.55rem 1.1rem',
                  borderRadius: '6px',
                  fontWeight: 600,
                  cursor: 'pointer',
                  display: 'inline-flex',
                  alignItems: 'center',
                  gap: '0.4rem',
                }}
              >
                {deleteLoading ? (
                  <>
                    <RefreshCw size={15} className="spin-icon" />
                    <span>Deleting...</span>
                  </>
                ) : (
                  <span>Confirm Delete</span>
                )}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Scoped CSS styling for TaskTaxonomiesManager */}
      <style>{`
        .taxonomies-manager-container {
          display: flex;
          flex-direction: column;
          gap: 1.5rem;
          animation: fadeIn 0.25s ease-in-out;
        }

        .users-stats-grid {
          display: grid;
          grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
          gap: 1rem;
          width: 100%;
        }

        .stat-card {
          background: rgba(15, 23, 42, 0.6);
          backdrop-filter: blur(16px);
          border: 1px solid var(--border-subtle, rgba(255, 255, 255, 0.08));
          border-radius: 12px;
          padding: 1.15rem 1.25rem;
          display: flex;
          align-items: center;
          gap: 1rem;
          min-height: 86px;
          box-sizing: border-box;
          transition: border-color var(--transition-fast, 0.15s ease);
        }

        .stat-icon-wrapper {
          width: 44px;
          height: 44px;
          border-radius: 10px;
          display: flex;
          align-items: center;
          justify-content: center;
          flex-shrink: 0;
        }

        .cyan-bg { background: rgba(6, 182, 212, 0.12); border: 1px solid rgba(6, 182, 212, 0.25); }
        .purple-bg { background: rgba(168, 85, 247, 0.12); border: 1px solid rgba(168, 85, 247, 0.25); }
        .blue-bg { background: rgba(59, 130, 246, 0.12); border: 1px solid rgba(59, 130, 246, 0.25); }
        .emerald-bg { background: rgba(16, 185, 129, 0.12); border: 1px solid rgba(16, 185, 129, 0.25); }
        .amber-bg { background: rgba(245, 158, 11, 0.12); border: 1px solid rgba(245, 158, 11, 0.25); }

        .text-cyan { color: var(--accent-cyan, #06b6d4); }
        .text-purple { color: var(--accent-purple, #a855f7); }
        .text-blue { color: var(--accent-blue, #3b82f6); }
        .text-emerald { color: var(--accent-emerald, #10b981); }
        .text-amber { color: #f59e0b; }

        .stat-content {
          display: flex;
          flex-direction: column;
        }

        .stat-label {
          font-size: 0.75rem;
          color: var(--text-muted, #94a3b8);
          font-weight: 500;
          text-transform: uppercase;
          letter-spacing: 0.04em;
        }

        .stat-val {
          font-size: 1.45rem;
          font-weight: 700;
          color: var(--text-primary, #f8fafc);
          font-family: var(--font-display, inherit);
          line-height: 1.2;
        }

        .tax-cat-pills-row {
          display: flex;
          flex-wrap: wrap;
          gap: 0.5rem;
          align-items: center;
          padding: 0.85rem 1.15rem;
          background: rgba(15, 23, 42, 0.45);
          border: 1px solid var(--border-subtle, rgba(255, 255, 255, 0.08));
          border-radius: 10px;
          box-sizing: border-box;
          width: 100%;
        }

        .tax-cat-pill {
          background: rgba(255, 255, 255, 0.05);
          border: 1px solid rgba(255, 255, 255, 0.1);
          color: var(--text-secondary, #94a3b8);
          font-size: 0.82rem;
          font-weight: 500;
          padding: 0.35rem 0.8rem;
          border-radius: 20px;
          cursor: pointer;
          transition: all 0.2s ease;
          display: inline-flex;
          align-items: center;
        }

        .tax-cat-pill:hover {
          color: var(--text-primary, #f8fafc);
          border-color: rgba(255, 255, 255, 0.2);
        }

        .tax-cat-pill.active {
          background: var(--primary-color, #0284c7);
          color: #ffffff;
          border-color: var(--primary-color, #0284c7);
        }

        .tax-search-icon {
          position: absolute;
          left: 0.75rem;
          color: var(--text-secondary, #94a3b8);
          pointer-events: none;
        }

        .tax-search-input {
          padding: 0.45rem 2rem 0.45rem 2.2rem;
          border-radius: 6px;
          border: 1px solid var(--border-color, rgba(255, 255, 255, 0.12));
          background: var(--input-bg, #0f172a);
          color: var(--text-primary, #f8fafc);
          font-size: 0.85rem;
          width: 240px;
          transition: border-color 0.2s ease;
        }

        .tax-search-input:focus {
          outline: none;
          border-color: var(--primary-color, #38bdf8);
        }

        .tax-clear-search-btn {
          position: absolute;
          right: 0.6rem;
          background: none;
          border: none;
          color: var(--text-secondary, #94a3b8);
          cursor: pointer;
          display: flex;
          align-items: center;
          justify-content: center;
        }

        .tax-table-wrapper {
          background: var(--card-bg, #1e293b);
          border: 1px solid var(--border-color, rgba(255, 255, 255, 0.08));
          border-radius: 10px;
          overflow: hidden;
          box-shadow: 0 4px 12px rgba(0, 0, 0, 0.05);
        }

        .tax-table {
          width: 100%;
          border-collapse: collapse;
          text-align: left;
          font-size: 0.875rem;
        }

        .tax-table th {
          padding: 0.85rem 1.1rem;
          background: rgba(0, 0, 0, 0.15);
          color: var(--text-secondary, #94a3b8);
          font-weight: 600;
          font-size: 0.78rem;
          text-transform: uppercase;
          letter-spacing: 0.05em;
          border-bottom: 1px solid var(--border-color, rgba(255, 255, 255, 0.08));
        }

        .tax-table td {
          padding: 0.85rem 1.1rem;
          border-bottom: 1px solid var(--border-color, rgba(255, 255, 255, 0.05));
          vertical-align: middle;
        }

        .tax-table tr:hover {
          background: rgba(255, 255, 255, 0.02);
        }

        .tax-row-inactive {
          opacity: 0.65;
        }

        .tax-table-icon {
          display: inline-flex;
          align-items: center;
          justify-content: center;
          width: 32px;
          height: 32px;
          border-radius: 6px;
        }

        .tax-name-cell {
          display: flex;
          flex-direction: column;
          gap: 0.2rem;
        }

        .tax-primary-name {
          font-weight: 600;
          color: var(--text-primary, #f8fafc);
        }

        .tax-slug-badge code {
          font-family: 'JetBrains Mono', monospace;
          font-size: 0.76rem;
          color: var(--text-secondary, #94a3b8);
          background: rgba(255, 255, 255, 0.04);
          padding: 0.1rem 0.35rem;
          border-radius: 4px;
        }

        .tax-cat-badge {
          display: inline-block;
          font-size: 0.75rem;
          font-weight: 600;
          padding: 0.2rem 0.65rem;
          border-radius: 12px;
          border: 1px solid transparent;
          white-space: nowrap;
        }

        .tax-desc-text {
          color: var(--text-secondary, #94a3b8);
          font-size: 0.82rem;
          display: -webkit-box;
          -webkit-line-clamp: 2;
          -webkit-box-orient: vertical;
          overflow: hidden;
        }

        .badge-system-builtin {
          display: inline-flex;
          align-items: center;
          justify-content: center;
          gap: 0.35rem;
          font-size: 0.74rem;
          font-weight: 600;
          color: #38bdf8;
          background: rgba(56, 189, 248, 0.12);
          border: 1px solid rgba(56, 189, 248, 0.25);
          padding: 0.22rem 0.65rem;
          border-radius: 6px;
          white-space: nowrap;
          flex-shrink: 0;
          line-height: 1.2;
        }

        .badge-custom-task {
          display: inline-flex;
          align-items: center;
          justify-content: center;
          gap: 0.35rem;
          font-size: 0.74rem;
          font-weight: 600;
          color: #ec4899;
          background: rgba(236, 72, 153, 0.12);
          border: 1px solid rgba(236, 72, 153, 0.25);
          padding: 0.22rem 0.65rem;
          border-radius: 6px;
          white-space: nowrap;
          flex-shrink: 0;
          line-height: 1.2;
        }

        .tax-toggle-btn {
          display: inline-flex;
          align-items: center;
          gap: 0.35rem;
          background: none;
          border: none;
          cursor: pointer;
          padding: 0.2rem 0.4rem;
          border-radius: 6px;
          transition: background 0.2s ease;
        }

        .tax-toggle-btn:hover {
          background: rgba(255, 255, 255, 0.06);
        }

        .tax-toggle-btn.active .toggle-icon-on {
          color: #10b981;
        }

        .tax-toggle-btn.active .toggle-lbl {
          color: #10b981;
          font-size: 0.78rem;
          font-weight: 600;
        }

        .tax-toggle-btn.inactive .toggle-icon-off {
          color: #64748b;
        }

        .tax-toggle-btn.inactive .toggle-lbl {
          color: #64748b;
          font-size: 0.78rem;
          font-weight: 500;
        }

        .tax-action-btns {
          display: flex;
          align-items: center;
          justify-content: flex-end;
          gap: 0.4rem;
        }

        .tax-btn-icon-action {
          display: inline-flex;
          align-items: center;
          justify-content: center;
          width: 30px;
          height: 30px;
          border-radius: 6px;
          border: 1px solid var(--border-color, rgba(255, 255, 255, 0.1));
          background: rgba(255, 255, 255, 0.04);
          color: var(--text-secondary, #94a3b8);
          cursor: pointer;
          transition: all 0.15s ease;
        }

        .tax-btn-icon-action:hover:not(:disabled) {
          color: #38bdf8;
          border-color: #38bdf8;
          background: rgba(56, 189, 248, 0.1);
        }

        .tax-btn-icon-action.delete:hover:not(:disabled) {
          color: #ef4444;
          border-color: #ef4444;
          background: rgba(239, 68, 68, 0.1);
        }

        .tax-btn-icon-action.disabled {
          opacity: 0.3;
          cursor: not-allowed;
        }

        .tax-loading-state,
        .tax-empty-state {
          display: flex;
          flex-direction: column;
          align-items: center;
          justify-content: center;
          padding: 3rem 1.5rem;
          color: var(--text-secondary, #94a3b8);
        }

        .tax-empty-icon {
          color: var(--text-secondary, #64748b);
          margin-bottom: 0.75rem;
          opacity: 0.5;
        }

        .tax-empty-state h3 {
          font-size: 1.1rem;
          font-weight: 600;
          color: var(--text-primary, #f8fafc);
          margin-bottom: 0.35rem;
        }

        .tax-empty-state p {
          font-size: 0.85rem;
          max-width: 420px;
          text-align: center;
        }

        /* -------------------------------------------------------------------------
           Modal Dialog & Backdrop (Fixed Screen Overlay)
           ------------------------------------------------------------------------- */
        .modal-backdrop {
          position: fixed;
          top: 0;
          left: 0;
          right: 0;
          bottom: 0;
          width: 100vw;
          height: 100vh;
          background: rgba(0, 0, 0, 0.75);
          backdrop-filter: blur(8px);
          -webkit-backdrop-filter: blur(8px);
          z-index: 10000;
          display: flex;
          align-items: center;
          justify-content: center;
          padding: 1.25rem;
          overflow-y: auto;
          box-sizing: border-box;
        }

        .modal-dialog.tax-modal {
          width: 100%;
          max-width: 560px;
          max-height: min(92vh, 800px);
          display: flex;
          flex-direction: column;
          background: var(--bg-surface-elevated, #1e293b);
          border: 1px solid var(--border-medium, rgba(255, 255, 255, 0.12));
          border-radius: 14px;
          padding: 1.4rem 1.6rem;
          box-shadow: 0 20px 50px rgba(0, 0, 0, 0.55), 0 0 35px rgba(6, 182, 212, 0.15);
          animation: taxModalFade 150ms ease-out;
          overflow: hidden;
          box-sizing: border-box;
          margin: auto;
          position: relative;
        }

        .modal-dialog.tax-modal.modal-danger {
          border-color: rgba(244, 63, 94, 0.4);
          box-shadow: 0 20px 50px rgba(0, 0, 0, 0.55), 0 0 35px rgba(244, 63, 94, 0.15);
        }

        @keyframes taxModalFade {
          from {
            opacity: 0;
            transform: scale(0.96) translateY(-8px);
          }
          to {
            opacity: 1;
            transform: scale(1) translateY(0);
          }
        }

        .tax-modal .modal-header {
          display: flex;
          align-items: flex-start;
          justify-content: space-between;
          margin-bottom: 0.85rem;
          padding-bottom: 0.75rem;
          border-bottom: 1px solid var(--border-subtle, rgba(255, 255, 255, 0.08));
          flex-shrink: 0;
        }

        .tax-modal .modal-title-wrap {
          display: flex;
          align-items: center;
          gap: 0.75rem;
        }

        .tax-modal .modal-icon-badge {
          width: 38px;
          height: 38px;
          border-radius: 8px;
          background: rgba(6, 182, 212, 0.15);
          border: 1px solid rgba(6, 182, 212, 0.3);
          color: #38bdf8;
          display: flex;
          align-items: center;
          justify-content: center;
          flex-shrink: 0;
        }

        .tax-modal .modal-icon-badge.danger {
          background: rgba(244, 63, 94, 0.15);
          border-color: rgba(244, 63, 94, 0.3);
          color: #f43f5e;
        }

        .tax-modal .modal-title {
          font-size: 1.15rem;
          font-weight: 700;
          color: var(--text-primary, #f8fafc);
          margin: 0;
        }

        .tax-modal .modal-subtitle {
          font-size: 0.75rem;
          color: var(--text-muted, #94a3b8);
          margin: 0.15rem 0 0;
        }

        .tax-modal .modal-close-btn {
          background: transparent;
          border: 1px solid transparent;
          border-radius: 8px;
          color: var(--text-muted, #94a3b8);
          cursor: pointer;
          width: 32px;
          height: 32px;
          display: inline-flex;
          align-items: center;
          justify-content: center;
          padding: 0;
          transition: all 0.2s cubic-bezier(0.4, 0, 0.2, 1);
        }

        .tax-modal .modal-close-btn:hover {
          background: rgba(14, 165, 233, 0.16);
          border: 1px solid rgba(56, 189, 248, 0.5);
          color: #38bdf8;
          box-shadow: 0 0 10px rgba(14, 165, 233, 0.28);
        }

        .tax-modal form {
          display: flex;
          flex-direction: column;
          flex: 1;
          min-height: 0;
          overflow: hidden;
        }

        .tax-modal .modal-body {
          display: flex;
          flex-direction: column;
          gap: 0.9rem;
          flex: 1;
          min-height: 0;
          overflow-y: auto;
          padding-right: 0.4rem;
        }

        .tax-modal .modal-body::-webkit-scrollbar {
          width: 5px;
        }
        .tax-modal .modal-body::-webkit-scrollbar-track {
          background: transparent;
        }
        .tax-modal .modal-body::-webkit-scrollbar-thumb {
          background: rgba(255, 255, 255, 0.15);
          border-radius: 9999px;
        }

        .tax-modal .form-group {
          display: flex;
          flex-direction: column;
          gap: 0.35rem;
        }

        .tax-modal .form-label {
          font-size: 0.78rem;
          font-weight: 600;
          color: var(--text-secondary, #94a3b8);
          display: flex;
          align-items: center;
          gap: 0.25rem;
        }

        .tax-modal .required-star {
          color: #f43f5e;
        }

        .tax-modal .input-field,
        .tax-modal .select-field,
        .tax-modal .textarea-field {
          width: 100%;
          padding: 0.55rem 0.75rem;
          background: var(--bg-surface, rgba(10, 15, 28, 0.8));
          border: 1px solid var(--border-medium, rgba(255, 255, 255, 0.15));
          border-radius: 8px;
          color: var(--text-primary, #f8fafc);
          font-size: 0.85rem;
          outline: none;
          box-sizing: border-box;
          transition: all 0.2s ease;
        }

        .tax-modal .input-field:focus,
        .tax-modal .select-field:focus,
        .tax-modal .textarea-field:focus {
          border-color: #38bdf8;
          box-shadow: 0 0 0 2px rgba(6, 182, 212, 0.15);
        }

        .tax-modal .field-hint {
          font-size: 0.72rem;
          color: var(--text-muted, #64748b);
          line-height: 1.35;
        }

        .tax-modal .danger-notice-box {
          display: flex;
          align-items: flex-start;
          gap: 0.75rem;
          padding: 0.85rem 1rem;
          border-radius: 8px;
          background: rgba(244, 63, 94, 0.1);
          border: 1px solid rgba(244, 63, 94, 0.3);
          color: #fecdd3;
          font-size: 0.82rem;
          line-height: 1.45;
        }

        .tax-modal .icon-grid-picker {
          display: grid;
          grid-template-columns: repeat(7, 1fr);
          gap: 0.45rem;
          background: var(--bg-surface, rgba(10, 15, 28, 0.6));
          border: 1px solid var(--border-medium, rgba(255, 255, 255, 0.12));
          border-radius: 8px;
          padding: 0.55rem;
          box-sizing: border-box;
        }

        .tax-modal .icon-grid-btn {
          display: flex;
          align-items: center;
          justify-content: center;
          height: 36px;
          border-radius: 7px;
          background: rgba(255, 255, 255, 0.04);
          border: 1px solid rgba(255, 255, 255, 0.08);
          color: var(--text-secondary, #94a3b8);
          cursor: pointer;
          transition: all 0.18s cubic-bezier(0.4, 0, 0.2, 1);
          padding: 0;
        }

        .tax-modal .icon-grid-btn:hover {
          background: rgba(56, 189, 248, 0.14);
          border-color: rgba(56, 189, 248, 0.45);
          color: #38bdf8;
          transform: translateY(-1px);
        }

        .tax-modal .icon-grid-btn.active {
          background: rgba(14, 165, 233, 0.22);
          border-color: #38bdf8;
          color: #38bdf8;
          box-shadow: 0 0 10px rgba(56, 189, 248, 0.35);
        }

        .tax-modal .selected-icon-caption {
          font-size: 0.74rem;
          color: var(--text-muted, #94a3b8);
        }

        .tax-modal .selected-icon-caption strong {
          color: #38bdf8;
          font-weight: 600;
        }

        .tax-modal .modal-footer {
          display: flex;
          align-items: center;
          justify-content: flex-end;
          gap: 0.75rem;
          margin-top: auto;
          padding-top: 0.85rem;
          flex-shrink: 0;
          border-top: 1px solid var(--border-subtle, rgba(255, 255, 255, 0.08));
        }

        /* Light Theme Overrides */
        [data-theme="light"] .tax-stat-card,
        [data-theme="light"] .tax-cat-pills-row,
        [data-theme="light"] .tax-controls-bar,
        [data-theme="light"] .tax-table-wrapper {
          background: #ffffff !important;
          border-color: #e2e8f0 !important;
          box-shadow: 0 2px 8px rgba(0, 0, 0, 0.04) !important;
        }

        [data-theme="light"] .tax-table th {
          background: #f8fafc !important;
          color: #64748b !important;
          border-bottom-color: #e2e8f0 !important;
        }

        [data-theme="light"] .tax-table td {
          border-bottom-color: #f1f5f9 !important;
        }

        [data-theme="light"] .tax-table tr:hover {
          background: #f8fafc !important;
        }

        [data-theme="light"] .tax-cat-pill {
          background: #f1f5f9 !important;
          border-color: #cbd5e1 !important;
          color: #475569 !important;
        }

        [data-theme="light"] .tax-search-input {
          background: #ffffff !important;
          border-color: #cbd5e1 !important;
          color: #0f172a !important;
        }

        [data-theme="light"] .tax-primary-name {
          color: #0f172a !important;
        }

        [data-theme="light"] .tax-slug-badge code {
          background: #f1f5f9 !important;
          color: #334155 !important;
        }

        [data-theme="light"] .badge-system-builtin {
          background: #e0f2fe !important;
          border-color: #bae6fd !important;
          color: #0284c7 !important;
        }

        [data-theme="light"] .badge-custom-task {
          background: #fdf2f8 !important;
          border-color: #fbcfe8 !important;
          color: #db2777 !important;
        }

        [data-theme="light"] .tax-btn-icon-action {
          background: #ffffff !important;
          border-color: #cbd5e1 !important;
          color: #64748b !important;
        }

        /* Light Theme Modal Overrides */
        [data-theme="light"] .tax-modal.modal-dialog {
          background: #ffffff !important;
          border: 1px solid #cbd5e1 !important;
          box-shadow: 0 20px 50px rgba(0, 0, 0, 0.15) !important;
        }

        [data-theme="light"] .tax-modal .modal-title {
          color: #0f172a !important;
        }

        [data-theme="light"] .tax-modal .modal-subtitle {
          color: #64748b !important;
        }

        [data-theme="light"] .tax-modal .form-label {
          color: #334155 !important;
        }

        [data-theme="light"] .tax-modal .field-hint {
          color: #64748b !important;
        }

        [data-theme="light"] .tax-modal .input-field,
        [data-theme="light"] .tax-modal .select-field,
        [data-theme="light"] .tax-modal .textarea-field {
          background: #ffffff !important;
          border: 1px solid #cbd5e1 !important;
          color: #0f172a !important;
        }

        [data-theme="light"] .tax-modal .input-field:focus,
        [data-theme="light"] .tax-modal .select-field:focus,
        [data-theme="light"] .tax-modal .textarea-field:focus {
          border-color: #0284c7 !important;
          box-shadow: 0 0 0 3px rgba(2, 132, 199, 0.15) !important;
        }

        [data-theme="light"] .tax-modal .modal-header,
        [data-theme="light"] .tax-modal .modal-footer {
          border-color: #e2e8f0 !important;
        }

        [data-theme="light"] .tax-modal .modal-close-btn:hover {
          background: #dff2fe !important;
          border: 1px solid #7cd2fc !important;
          color: #0284c7 !important;
        }

        [data-theme="light"] .tax-modal .modal-body::-webkit-scrollbar-thumb {
          background: #cbd5e1 !important;
        }

        [data-theme="light"] .tax-modal .danger-notice-box {
          background: #fff1f2 !important;
          border-color: #fecdd3 !important;
          color: #be123c !important;
        }

        [data-theme="light"] .tax-modal .icon-grid-picker {
          background: #f8fafc !important;
          border-color: #cbd5e1 !important;
        }

        [data-theme="light"] .tax-modal .icon-grid-btn {
          background: #ffffff !important;
          border-color: #e2e8f0 !important;
          color: #64748b !important;
        }

        [data-theme="light"] .tax-modal .icon-grid-btn:hover {
          background: #e0f2fe !important;
          border-color: #7dd3fc !important;
          color: #0284c7 !important;
        }

        [data-theme="light"] .tax-modal .icon-grid-btn.active {
          background: #e0f2fe !important;
          border-color: #0284c7 !important;
          color: #0284c7 !important;
          box-shadow: 0 0 8px rgba(2, 132, 199, 0.25) !important;
        }

        [data-theme="light"] .tax-modal .selected-icon-caption strong {
          color: #0284c7 !important;
        }
      `}</style>
    </div>
  );
};
