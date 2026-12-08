import { useState, useEffect, useMemo } from 'react';
import type { FormEvent } from 'react';
import {
  Activity,
  Search,
  SlidersHorizontal,
  Grid,
  List,
  Cpu,
  Zap,
  ArrowRight,
  GitBranch,
  X,
  Play,
  Terminal,
  RotateCcw,
  Plus,
  Server,
  Layers,
  Code2,
} from 'lucide-react';
import type { TrainingRun, TrainingRunCreatePayload, RunStatus } from '../types';
import { useCalendar } from '../context/CalendarContext';
import { api } from '../services/api';
import { TrainingScriptModal } from '../components/TrainingScriptModal';

interface TrainingRunsPageProps {
  onSelectRun: (run: TrainingRun) => void;
  externalSearch?: string;
}

export interface HardwareClusterOption {
  id: string;
  name: string;
  gpu_type: string;
  gpu_count: number;
  node_count: number;
  cluster_name: string;
  vram_per_gpu_gb?: number;
  interconnect?: string;
}

export const DEFAULT_HARDWARE_CLUSTERS: HardwareClusterOption[] = [
  {
    id: 'cluster-h100-32',
    name: '32x NVIDIA H100 SXM5 (4 Nodes)',
    gpu_type: 'NVIDIA H100 SXM5 80GB',
    gpu_count: 32,
    node_count: 4,
    cluster_name: 'tehran-dc1-compute',
    vram_per_gpu_gb: 80,
    interconnect: 'InfiniBand NDR 400Gbps',
  },
  {
    id: 'cluster-a100-8',
    name: '8x NVIDIA A100 80GB (1 Node)',
    gpu_type: 'NVIDIA A100-SXM4-80GB',
    gpu_count: 8,
    node_count: 1,
    cluster_name: 'tehran-dc2-compute',
    vram_per_gpu_gb: 80,
    interconnect: 'NVLink 600GB/s',
  },
  {
    id: 'cluster-l40s-16',
    name: '16x NVIDIA L40S 48GB (2 Nodes)',
    gpu_type: 'NVIDIA L40S 48GB',
    gpu_count: 16,
    node_count: 2,
    cluster_name: 'tehran-dc2-compute',
    vram_per_gpu_gb: 48,
    interconnect: 'RoCE v2 100Gbps',
  },
];


export function TrainingRunsPage({
  onSelectRun,
  externalSearch = '',
}: TrainingRunsPageProps) {
  const { getRelativeTime } = useCalendar();
  const [runs, setRuns] = useState<TrainingRun[]>([]);
  const [loading, setLoading] = useState(true);

  // Filters matching ProjectsPage
  const [internalSearch, setInternalSearch] = useState('');
  const activeSearch = externalSearch || internalSearch;
  const [selectedStatus, setSelectedStatus] = useState<string>('ALL');
  const [selectedHardware, setSelectedHardware] = useState<string>('ALL');
  const [selectedStrategy, setSelectedStrategy] = useState<string>('ALL');
  const [sortBy, setSortBy] = useState<'recent' | 'name' | 'loss' | 'accuracy' | 'steps'>('recent');
  const [viewMode, setViewMode] = useState<'grid' | 'table'>('grid');

  // Sidebar navigation tabs & mobile state
  const [activeNavTab, setActiveNavTab] = useState<'Main' | 'Status' | 'Hardware' | 'Strategy'>('Main');
  const [isMobileSidebarOpen, setIsMobileSidebarOpen] = useState(false);

  // Launch Run Modal State
  const [isLaunchModalOpen, setIsLaunchModalOpen] = useState(false);
  // Training Script Generator Modal State
  const [isTrainingScriptModalOpen, setIsTrainingScriptModalOpen] = useState(false);
  const [formData, setFormData] = useState<TrainingRunCreatePayload>({
    run_name: '',
    git_repo_url: 'https://git.provenancehub.local/nlp/training-pipeline.git',
    git_commit_hash: 'a7f93c12d45890e1b234567890abcdef12345678',
    git_branch: 'main',
    training_config: {
      precision: 'bfloat16',
      deepspeed: 'ZeRO-3',
    },
    hyperparameters: {
      learning_rate: 2e-4,
      batch_size: 256,
      sequence_length: 8192,
    },
    hardware_info: {
      gpu_type: 'NVIDIA H100 SXM5 80GB',
      gpu_count: 32,
      node_count: 4,
      cluster_name: 'tehran-dc1-compute',
    },
  });
  const [isSubmitting, setIsSubmitting] = useState(false);

  // Custom Hardware Clusters State (Persisted in localStorage)
  const [hardwareClusters, setHardwareClusters] = useState<HardwareClusterOption[]>(() => {
    try {
      const saved = localStorage.getItem('sovereign_custom_hardware_clusters');
      if (saved) {
        const parsed = JSON.parse(saved);
        if (Array.isArray(parsed) && parsed.length > 0) {
          return [...DEFAULT_HARDWARE_CLUSTERS, ...parsed];
        }
      }
    } catch {
      // fallback
    }
    return DEFAULT_HARDWARE_CLUSTERS;
  });

  // Add Custom Cluster Modal State
  const [isAddClusterModalOpen, setIsAddClusterModalOpen] = useState(false);
  const [newClusterData, setNewClusterData] = useState({
    cluster_name: '',
    gpu_model: 'NVIDIA H200 SXM5 141GB',
    custom_gpu_model: '',
    gpu_count: 8,
    node_count: 1,
    vram_per_gpu_gb: 141,
    interconnect: 'InfiniBand NDR 400Gbps',
  });

  const handleCreateCluster = (e: FormEvent) => {
    e.preventDefault();
    const gpuModel =
      newClusterData.gpu_model === 'OTHER'
        ? (newClusterData.custom_gpu_model.trim() || 'Custom Accelerator')
        : newClusterData.gpu_model;

    const clusterName =
      newClusterData.cluster_name.trim() || `cluster-${Date.now().toString(36)}`;
    const displayName = `${newClusterData.gpu_count}x ${gpuModel} (${newClusterData.node_count} ${
      newClusterData.node_count > 1 ? 'Nodes' : 'Node'
    }) - ${clusterName}`;

    const newCluster: HardwareClusterOption = {
      id: `cluster-custom-${Date.now()}`,
      name: displayName,
      gpu_type: gpuModel,
      gpu_count: Number(newClusterData.gpu_count) || 8,
      node_count: Number(newClusterData.node_count) || 1,
      cluster_name: clusterName,
      vram_per_gpu_gb: Number(newClusterData.vram_per_gpu_gb) || 80,
      interconnect: newClusterData.interconnect,
    };

    const updated = [...hardwareClusters, newCluster];
    setHardwareClusters(updated);
    try {
      const customsOnly = updated.filter((c) => c.id.startsWith('cluster-custom-'));
      localStorage.setItem('sovereign_custom_hardware_clusters', JSON.stringify(customsOnly));
    } catch {
      // ignore
    }

    // Immediately select the newly created cluster in the run form
    setFormData((prev) => ({
      ...prev,
      hardware_info: {
        gpu_type: newCluster.gpu_type,
        gpu_count: newCluster.gpu_count,
        node_count: newCluster.node_count,
        cluster_name: newCluster.cluster_name,
      },
    }));

    setIsAddClusterModalOpen(false);
    setNewClusterData({
      cluster_name: '',
      gpu_model: 'NVIDIA H200 SXM5 141GB',
      custom_gpu_model: '',
      gpu_count: 8,
      node_count: 1,
      vram_per_gpu_gb: 141,
      interconnect: 'InfiniBand NDR 400Gbps',
    });
  };

  // Dynamic hardware filter list for sidebar
  const hardwareFilterList = useMemo(() => {
    const list = [
      { id: 'ALL', label: 'All Hardware', count: runs.length },
      { id: 'H100', label: 'NVIDIA H100', count: runs.filter((r) => (r.hardware_info?.gpu_type || '').includes('H100')).length },
      { id: 'A100', label: 'NVIDIA A100', count: runs.filter((r) => (r.hardware_info?.gpu_type || '').includes('A100')).length },
      { id: 'L40S', label: 'NVIDIA L40S', count: runs.filter((r) => (r.hardware_info?.gpu_type || '').includes('L40S')).length },
    ];
    const existingKeys = new Set(['ALL', 'H100', 'A100', 'L40S']);
    hardwareClusters.forEach((c) => {
      const key = c.gpu_type.split(' ')[1] || c.gpu_type;
      if (!existingKeys.has(key)) {
        existingKeys.add(key);
        list.push({
          id: key,
          label: c.gpu_type,
          count: runs.filter((r) => (r.hardware_info?.gpu_type || '').includes(key)).length,
        });
      }
    });
    return list;
  }, [runs, hardwareClusters]);

  const loadData = async () => {
    setLoading(true);
    try {
      const runList = await api.getTrainingRuns();
      setRuns(runList);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    let isMounted = true;
    api.getTrainingRuns().then((runList) => {
      if (isMounted) {
        setRuns(runList);
        setLoading(false);
      }
    });
    return () => {
      isMounted = false;
    };
  }, []);

  const handleLaunchSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (!formData.run_name) return;

    setIsSubmitting(true);
    try {
      await api.createTrainingRun(formData);
      setIsLaunchModalOpen(false);
      setFormData({
        run_name: '',
        git_repo_url: 'https://git.provenancehub.local/nlp/training-pipeline.git',
        git_commit_hash: 'a7f93c12d45890e1b234567890abcdef12345678',
        git_branch: 'main',
        training_config: {
          precision: 'bfloat16',
          deepspeed: 'ZeRO-3',
        },
        hyperparameters: {
          learning_rate: 2e-4,
          batch_size: 256,
          sequence_length: 8192,
        },
        hardware_info: {
          gpu_type: 'NVIDIA H100 SXM5 80GB',
          gpu_count: 32,
          node_count: 4,
          cluster_name: 'tehran-dc1-compute',
        },
      });
      await loadData();
    } finally {
      setIsSubmitting(false);
    }
  };

  const getStatusBadgeClass = (status: RunStatus): string => {
    switch (status) {
      case 'RUNNING':
        return 'badge-status-running';
      case 'COMPLETED':
        return 'badge-status-completed';
      case 'FAILED':
        return 'badge-status-failed';
      case 'PENDING':
        return 'badge-status-pending';
      case 'KILLED':
        return 'badge-status-killed';
      default:
        return 'badge-framework';
    }
  };

  const filteredRuns = useMemo(() => {
    return runs.filter((r) => {
      const q = activeSearch.toLowerCase().trim();
      const matchesSearch =
        !q ||
        r.run_name.toLowerCase().includes(q) ||
        (r.base_model_name || '').toLowerCase().includes(q) ||
        (r.dataset_name || '').toLowerCase().includes(q) ||
        r.git_commit_hash.toLowerCase().includes(q) ||
        (r.mlflow_run_id || '').toLowerCase().includes(q);

      const matchesStatus =
        selectedStatus === 'ALL' || r.status === selectedStatus;

      const matchesHardware =
        selectedHardware === 'ALL' ||
        (r.hardware_info.gpu_type || '').includes(selectedHardware);

      const matchesStrategy =
        selectedStrategy === 'ALL' ||
        JSON.stringify(r.training_config || {}).toLowerCase().includes(selectedStrategy.toLowerCase());

      return matchesSearch && matchesStatus && matchesHardware && matchesStrategy;
    });
  }, [runs, activeSearch, selectedStatus, selectedHardware, selectedStrategy]);

  const sortedRuns = useMemo(() => {
    return [...filteredRuns].sort((a, b) => {
      if (sortBy === 'name') {
        return a.run_name.localeCompare(b.run_name);
      }
      if (sortBy === 'loss') {
        const lossA = a.metrics?.current_loss ?? 9999;
        const lossB = b.metrics?.current_loss ?? 9999;
        return Number(lossA) - Number(lossB);
      }
      if (sortBy === 'accuracy') {
        const accA = a.metrics?.current_accuracy ?? 0;
        const accB = b.metrics?.current_accuracy ?? 0;
        return Number(accB) - Number(accA);
      }
      if (sortBy === 'steps') {
        const stepA = a.metrics?.current_step ?? 0;
        const stepB = b.metrics?.current_step ?? 0;
        return Number(stepB) - Number(stepA);
      }
      // default: recent
      const dateA = new Date(a.started_at || a.created_at).getTime();
      const dateB = new Date(b.started_at || b.created_at).getTime();
      return dateB - dateA;
    });
  }, [filteredRuns, sortBy]);

  const activeFiltersCount = useMemo(() => {
    let count = 0;
    if (selectedStatus !== 'ALL') count++;
    if (selectedHardware !== 'ALL') count++;
    if (selectedStrategy !== 'ALL') count++;
    if (internalSearch) count++;
    return count;
  }, [selectedStatus, selectedHardware, selectedStrategy, internalSearch]);

  const resetAllFilters = () => {
    setInternalSearch('');
    setSelectedStatus('ALL');
    setSelectedHardware('ALL');
    setSelectedStrategy('ALL');
  };

  const scrollToSection = (sectionId: string) => {
    const el = document.getElementById(sectionId);
    if (el) el.scrollIntoView({ behavior: 'smooth', block: 'start' });
  };

  const scrollToTop = () => {
    const el = document.getElementById('hf-runs-sidebar-scroll-area');
    if (el) el.scrollTo({ top: 0, behavior: 'smooth' });
  };

  return (
    <div className="hf-projects-catalog-page">
      {/* 2-Column Catalog Container matching ProjectsPage */}
      <div className="hf-catalog-container">
        {/* ================================================================= */}
        {/* LEFT AUTHENTIC HUGGING FACE SIDEBAR                              */}
        {/* ================================================================= */}
        <aside className={`hf-sidebar ${isMobileSidebarOpen ? 'open' : ''}`}>
          {/* Pinned Top Category Tabs Bar */}
          <div className="hf-sidebar-top-tabs-bar">
            <div className="hf-top-tabs">
              {(['Main', 'Status', 'Hardware', 'Strategy'] as const).map((tab) => (
                <button
                  key={tab}
                  className={`hf-tab-btn ${activeNavTab === tab ? 'active' : ''}`}
                  onClick={() => {
                    setActiveNavTab(tab);
                    if (tab === 'Main') scrollToTop();
                    else if (tab === 'Status') scrollToSection('section-run-status');
                    else if (tab === 'Hardware') scrollToSection('section-run-hardware');
                    else if (tab === 'Strategy') scrollToSection('section-run-strategy');
                  }}
                  id={`hf-tab-${tab.toLowerCase()}`}
                >
                  <span>{tab}</span>
                  {tab === 'Main' && activeFiltersCount > 0 && (
                    <span className="hf-tab-badge">{activeFiltersCount}</span>
                  )}
                </button>
              ))}
            </div>
          </div>

          {/* Scrollable Sidebar Body with Facet Sections */}
          <div className="hf-sidebar-scroll-area" id="hf-runs-sidebar-scroll-area">
            {/* Section 1: Lifecycle Status */}
            <div className="hf-section" id="section-run-status">
              <div className="hf-section-header">
                <span className="hf-section-title">Lifecycle Status</span>
                {selectedStatus !== 'ALL' && (
                  <button
                    className="hf-btn-reset"
                    onClick={() => setSelectedStatus('ALL')}
                    title="Reset Status Filter"
                  >
                    <RotateCcw size={12} />
                    <span>Reset</span>
                  </button>
                )}
              </div>
              <div className="hf-pills-wrap">
                <button
                  className={`hf-pill ${selectedStatus === 'ALL' ? 'selected' : ''}`}
                  onClick={() => setSelectedStatus('ALL')}
                >
                  <Activity size={13} className="hf-pill-symbol" />
                  <span className="hf-pill-label">All Runs</span>
                  <span className="hf-pill-count">{runs.length}</span>
                  {selectedStatus === 'ALL' && activeFiltersCount > 0 && <span className="hf-pill-x">✕</span>}
                </button>

                {[
                  { id: 'RUNNING', label: 'Running', dotColor: '#10b981', count: runs.filter((r) => r.status === 'RUNNING').length },
                  { id: 'COMPLETED', label: 'Completed', dotColor: '#38bdf8', count: runs.filter((r) => r.status === 'COMPLETED').length },
                  { id: 'FAILED', label: 'Failed', dotColor: '#ef4444', count: runs.filter((r) => r.status === 'FAILED').length },
                  { id: 'PENDING', label: 'Pending', dotColor: '#f59e0b', count: runs.filter((r) => r.status === 'PENDING').length },
                  { id: 'KILLED', label: 'Killed', dotColor: '#94a3b8', count: runs.filter((r) => r.status === 'KILLED').length },
                ].map((st) => {
                  const isSelected = selectedStatus === st.id;
                  return (
                    <button
                      key={st.id}
                      className={`hf-pill ${isSelected ? 'selected' : ''}`}
                      onClick={() => setSelectedStatus(isSelected ? 'ALL' : st.id)}
                      id={`pill-status-${st.id.toLowerCase()}`}
                    >
                      <span
                        style={{
                          width: '7px',
                          height: '7px',
                          borderRadius: '50%',
                          background: st.dotColor,
                          boxShadow: st.id === 'RUNNING' ? `0 0 6px ${st.dotColor}` : 'none',
                        }}
                      />
                      <span className="hf-pill-label">{st.label}</span>
                      <span className="hf-pill-count">{st.count}</span>
                      {isSelected && <span className="hf-pill-x">✕</span>}
                    </button>
                  );
                })}
              </div>
            </div>

            {/* Section 2: Compute & Hardware */}
            <div className="hf-section" id="section-run-hardware">
              <div className="hf-section-header">
                <span className="hf-section-title">Hardware Accelerators</span>
                {selectedHardware !== 'ALL' && (
                  <button
                    className="hf-btn-reset"
                    onClick={() => setSelectedHardware('ALL')}
                    title="Reset Hardware Filter"
                  >
                    <RotateCcw size={12} />
                    <span>Reset</span>
                  </button>
                )}
              </div>
              <div className="hf-pills-wrap">
                {hardwareFilterList.map((item) => {
                  const isSelected = selectedHardware === item.id;
                  return (
                    <button
                      key={item.id}
                      className={`hf-pill ${isSelected ? 'selected' : ''}`}
                      onClick={() => setSelectedHardware(isSelected ? 'ALL' : item.id)}
                      id={`pill-hw-${item.id.toLowerCase()}`}
                    >
                      <Cpu size={13} className="hf-pill-symbol" />
                      <span className="hf-pill-label">{item.label}</span>
                      <span className="hf-pill-count">{item.count}</span>
                      {isSelected && <span className="hf-pill-x">✕</span>}
                    </button>
                  );
                })}
              </div>
            </div>

            {/* Section 3: Distributed Strategy */}
            <div className="hf-section" id="section-run-strategy">
              <div className="hf-section-header">
                <span className="hf-section-title">Distributed Strategy</span>
                {selectedStrategy !== 'ALL' && (
                  <button
                    className="hf-btn-reset"
                    onClick={() => setSelectedStrategy('ALL')}
                    title="Reset Strategy Filter"
                  >
                    <RotateCcw size={12} />
                    <span>Reset</span>
                  </button>
                )}
              </div>
              <div className="hf-pills-wrap">
                {[
                  { id: 'ALL', label: 'All Strategies', icon: Layers },
                  { id: 'DDP', label: 'PyTorch DDP', icon: Zap },
                  { id: 'ZeRO-3', label: 'DeepSpeed ZeRO-3', icon: Server },
                  { id: 'FSDP', label: 'PyTorch FSDP', icon: Cpu },
                ].map((item) => {
                  const isSelected = selectedStrategy === item.id;
                  const Icon = item.icon;
                  const count =
                    item.id === 'ALL'
                      ? runs.length
                      : runs.filter((r) =>
                          JSON.stringify(r.training_config || {})
                            .toLowerCase()
                            .includes(item.id.toLowerCase())
                        ).length;

                  return (
                    <button
                      key={item.id}
                      className={`hf-pill ${isSelected ? 'selected' : ''}`}
                      onClick={() => setSelectedStrategy(isSelected ? 'ALL' : item.id)}
                      id={`pill-strategy-${item.id.toLowerCase()}`}
                    >
                      <Icon size={13} className="hf-pill-symbol" />
                      <span className="hf-pill-label">{item.label}</span>
                      <span className="hf-pill-count">{count}</span>
                      {isSelected && <span className="hf-pill-x">✕</span>}
                    </button>
                  );
                })}
              </div>
            </div>
          </div>
        </aside>

        {/* ================================================================= */}
        {/* RIGHT MAIN CONTENT AREA                                           */}
        {/* ================================================================= */}
        <main className="hf-main-content">
          {/* Authentic Header matching ProjectsPage */}
          <div className="hf-projects-header">
            <div className="hf-projects-header-left">
              <div className="hf-projects-title-group">
                <h1 className="hf-projects-title">Training</h1>
                <span className="hf-projects-count">
                  {(activeFiltersCount > 0 ? filteredRuns.length : runs.length).toLocaleString()}
                </span>
              </div>

              {/* Filter By Name Search Input */}
              <div className="hf-filter-by-name-wrap">
                <Search size={14} className="hf-filter-search-icon" />
                <input
                  type="text"
                  className="hf-filter-by-name-input"
                  placeholder="Filter by run name..."
                  value={internalSearch}
                  onChange={(e) => setInternalSearch(e.target.value)}
                  id="input-filter-runs-hf"
                />
                {internalSearch && (
                  <button
                    className="hf-search-clear"
                    onClick={() => setInternalSearch('')}
                    title="Clear filter"
                  >
                    <X size={12} />
                  </button>
                )}
              </div>
            </div>

            <div className="hf-projects-header-right">
              {/* Sort Dropdown */}
              <div className="hf-sort-wrap">
                <select
                  className="hf-sort-select"
                  value={sortBy}
                  onChange={(e) => setSortBy(e.target.value as any)}
                  id="select-sort-runs"
                >
                  <option value="recent">⇅ Sort: Recently Started</option>
                  <option value="name">⇅ Sort: Alphabetical (A-Z)</option>
                  <option value="loss">⇅ Sort: Best Loss</option>
                  <option value="accuracy">⇅ Sort: Highest Accuracy</option>
                  <option value="steps">⇅ Sort: Most Steps</option>
                </select>
              </div>

              {/* View Mode Toggle (Grid / Table) */}
              <div className="view-mode-toggle">
                <button
                  className={`btn-icon ${viewMode === 'grid' ? 'active' : ''}`}
                  onClick={() => setViewMode('grid')}
                  title="Grid view"
                  id="btn-runs-view-grid"
                >
                  <Grid size={15} />
                </button>
                <button
                  className={`btn-icon ${viewMode === 'table' ? 'active' : ''}`}
                  onClick={() => setViewMode('table')}
                  title="Table view"
                  id="btn-runs-view-table"
                >
                  <List size={15} />
                </button>
              </div>

              {/* Mobile Sidebar Toggle */}
              <button
                className="mobile-sidebar-toggle"
                onClick={() => setIsMobileSidebarOpen(!isMobileSidebarOpen)}
                title="Filters"
                id="btn-toggle-mobile-sidebar-runs"
              >
                <SlidersHorizontal size={14} />
                <span>Filters</span>
              </button>

              {/* Generate Training Script Button */}
              <button
                type="button"
                className="btn btn-secondary btn-generate-training-script hf-btn-script"
                onClick={() => setIsTrainingScriptModalOpen(true)}
                id="btn-generate-training-script-runs"
                title="Generate automated Python training script linked with MLflow telemetry"
              >
                <Code2 size={15} />
                <span>Generate Training Script</span>
              </button>

              {/* Launch Run Button matching ProjectsPage Primary Button */}
              <button
                type="button"
                className="btn btn-primary hf-btn-add-project"
                onClick={() => setIsLaunchModalOpen(true)}
                id="btn-launch-run-catalog"
              >
                <Plus size={15} />
                <span>Launch Run</span>
              </button>
            </div>
          </div>

          {/* Active Filters Ribbon */}
          {activeFiltersCount > 0 && (
            <div className="hf-active-filters-bar">
              {selectedStatus !== 'ALL' && (
                <span className="active-filter-badge">
                  <span>Status: {selectedStatus}</span>
                  <button onClick={() => setSelectedStatus('ALL')}>✕</button>
                </span>
              )}

              {selectedHardware !== 'ALL' && (
                <span className="active-filter-badge">
                  <span>Hardware: {selectedHardware}</span>
                  <button onClick={() => setSelectedHardware('ALL')}>✕</button>
                </span>
              )}

              {selectedStrategy !== 'ALL' && (
                <span className="active-filter-badge">
                  <span>Strategy: {selectedStrategy}</span>
                  <button onClick={() => setSelectedStrategy('ALL')}>✕</button>
                </span>
              )}

              {internalSearch && (
                <span className="active-filter-badge">
                  <span>Search: "{internalSearch}"</span>
                  <button onClick={() => setInternalSearch('')}>✕</button>
                </span>
              )}

              <button className="btn-clear-all" onClick={resetAllFilters}>
                Clear all
              </button>
            </div>
          )}

          {/* Content Area: Grid / Table View */}
          {loading ? (
            <div className="loading-state-container">
              <div className="loading-spinner"></div>
              <p>Polling sovereign MLflow experiment tracking registry &amp; cluster nodes...</p>
            </div>
          ) : sortedRuns.length === 0 ? (
            <div className="empty-catalog-state glass-panel">
              <Activity size={44} className="empty-icon" />
              {runs.length === 0 ? (
                <>
                  <h3>No training runs registered yet</h3>
                  <p>Launch your first distributed PyTorch training run across sovereign GPU compute nodes or generate an automated training script.</p>
                  <div style={{ display: 'flex', gap: '0.75rem', marginTop: '0.8rem', flexWrap: 'wrap', justifyContent: 'center' }}>
                    <button
                      type="button"
                      className="btn btn-secondary btn-generate-training-script"
                      onClick={() => setIsTrainingScriptModalOpen(true)}
                      id="btn-empty-generate-training-script"
                      style={{ display: 'inline-flex', alignItems: 'center', gap: '0.45rem' }}
                    >
                      <Code2 size={15} />
                      <span>Generate Training Script</span>
                    </button>
                    <button
                      type="button"
                      className="btn btn-primary"
                      onClick={() => setIsLaunchModalOpen(true)}
                      id="btn-empty-launch-run"
                      style={{ display: 'inline-flex', alignItems: 'center', gap: '0.45rem' }}
                    >
                      <Play size={15} />
                      <span>Launch First Training Run</span>
                    </button>
                  </div>
                </>
              ) : (
                <>
                  <h3>No training runs matching criteria</h3>
                  <p>Try resetting status and hardware filters or widening your search query.</p>
                  <button className="btn btn-secondary" onClick={resetAllFilters}>
                    Reset All Filters
                  </button>
                </>
              )}
            </div>
          ) : viewMode === 'grid' ? (
            <div className="hf-models-grid">
              {sortedRuns.map((run) => {
                const currentStep = run.metrics.current_step || 0;
                const totalSteps = run.metrics.total_steps || 1;
                const progressPct = Math.min(100, Math.round((currentStep / totalSteps) * 100));
                const relativeTime = getRelativeTime(run.started_at || run.created_at);

                return (
                  <div
                    key={run.id}
                    className="hf-model-card hf-project-card"
                    onClick={() => onSelectRun(run)}
                    id={`training-run-card-${run.id}`}
                  >
                    {/* Top Row: Avatar + Name + Status */}
                    <div className="hf-card-top-row">
                      <div
                        className="hf-card-avatar"
                        style={{
                          background:
                            run.status === 'RUNNING'
                              ? 'linear-gradient(135deg, #10b981, #06b6d4)'
                              : run.status === 'COMPLETED'
                              ? 'linear-gradient(135deg, #0284c7, #6366f1)'
                              : 'linear-gradient(135deg, #64748b, #475569)',
                        }}
                      >
                        <Activity size={13} color="#ffffff" />
                      </div>
                      <span className="hf-card-model-name" title={run.run_name}>
                        {run.run_name}
                      </span>
                      <span className={`badge ${getStatusBadgeClass(run.status)}`} style={{ marginLeft: 'auto', fontSize: '0.72rem' }}>
                        {run.status}
                      </span>
                    </div>

                    {/* Lineage & Model Snippet */}
                    <p className="hf-project-desc" style={{ fontSize: '0.82rem', color: 'var(--text-secondary)', margin: '0.2rem 0' }}>
                      <strong style={{ color: 'var(--text-primary)' }}>Base:</strong> {run.base_model_name || 'Pretrain'}
                      <span style={{ margin: '0 0.4rem', color: 'var(--text-muted)' }}>•</span>
                      <strong style={{ color: '#0284c7' }}>Dataset:</strong> {run.dataset_name || 'lakeFS'} ({run.dataset_version_tag || 'v1.0'})
                    </p>

                    {/* Convergence Telemetry Strip */}
                    <div
                      className="training-telemetry-strip"
                      style={{
                        padding: '0.55rem 0.75rem',
                        borderRadius: '8px',
                        display: 'flex',
                        flexDirection: 'column',
                        gap: '0.35rem',
                      }}
                    >
                      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', fontSize: '0.75rem' }}>
                        <span className="telemetry-label" style={{ color: 'var(--text-secondary)' }}>Step Progress:</span>
                        <span className="telemetry-val-step" style={{ fontFamily: 'var(--font-mono)', fontWeight: 600 }}>
                          {currentStep.toLocaleString()} / {totalSteps.toLocaleString()} ({progressPct}%)
                        </span>
                      </div>

                      <div className="telemetry-progress-track" style={{ height: '4px', borderRadius: '9999px', overflow: 'hidden' }}>
                        <div
                          style={{
                            width: `${progressPct}%`,
                            height: '100%',
                            background: run.status === 'COMPLETED' ? '#10b981' : 'linear-gradient(90deg, #0284c7, #38bdf8)',
                            borderRadius: '9999px',
                            transition: 'width 0.3s ease',
                          }}
                        />
                      </div>

                      <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem', fontSize: '0.75rem', marginTop: '0.1rem', color: 'var(--text-secondary)' }}>
                        <span>
                          Loss: <strong className="telemetry-val-loss" style={{ fontFamily: 'var(--font-mono)' }}>{run.metrics.current_loss !== undefined ? Number(run.metrics.current_loss).toFixed(3) : '—'}</strong>
                        </span>
                        <span>•</span>
                        <span>
                          Acc: <strong className="telemetry-val-acc" style={{ fontFamily: 'var(--font-mono)' }}>{run.metrics.current_accuracy !== undefined ? `${(Number(run.metrics.current_accuracy) * 100).toFixed(1)}%` : '—'}</strong>
                        </span>
                        {run.metrics.tokens_per_sec && (
                          <>
                            <span>•</span>
                            <span className="telemetry-label" style={{ color: 'var(--text-secondary)' }}>{Number(run.metrics.tokens_per_sec).toLocaleString()} tok/s</span>
                          </>
                        )}
                      </div>
                    </div>

                    {/* Bottom Row: Metadata & Metrics */}
                    <div
                      className="hf-card-bottom-row"
                      style={{
                        marginTop: 'auto',
                        paddingTop: '0.5rem',
                        borderTop: '1px solid var(--border-color)',
                        display: 'flex',
                        alignItems: 'center',
                        gap: '0.5rem',
                        fontSize: '0.75rem',
                        color: 'var(--text-secondary)',
                      }}
                    >
                      <span style={{ display: 'inline-flex', alignItems: 'center', gap: '0.3rem' }}>
                        <Cpu size={12} className="text-cyan" />
                        <span>{run.hardware_info.gpu_count}x {run.hardware_info.gpu_type?.split(' ')[1] || 'GPU'}</span>
                      </span>

                      <span className="hf-meta-sep">•</span>

                      <span style={{ display: 'inline-flex', alignItems: 'center', gap: '0.3rem' }}>
                        <code className="commit-badge-chip">
                          {run.git_commit_hash.slice(0, 7)}
                        </code>
                      </span>

                      <span className="hf-meta-sep">•</span>

                      <span className="hf-card-meta-time">
                        {relativeTime}
                      </span>

                      <div style={{ marginLeft: 'auto', display: 'flex', alignItems: 'center', gap: '0.3rem', color: '#38bdf8', fontWeight: 500, fontSize: '0.75rem' }}>
                        <span>Inspect</span>
                        <ArrowRight size={13} />
                      </div>
                    </div>
                  </div>
                );
              })}
            </div>
          ) : (
            /* Table View matching ProjectsPage style */
            <div className="glass-panel" style={{ overflowX: 'auto', borderRadius: '10px', border: '1px solid rgba(255, 255, 255, 0.08)' }}>
              <table className="custom-table" style={{ width: '100%', borderCollapse: 'collapse' }}>
                <thead>
                  <tr>
                    <th>Run Name & MLflow ID</th>
                    <th>Status</th>
                    <th>Base Model</th>
                    <th>lakeFS Dataset</th>
                    <th>Hardware Cluster</th>
                    <th>Step Progress</th>
                    <th>Loss</th>
                    <th>Accuracy</th>
                    <th>Commit</th>
                    <th style={{ textAlign: 'right' }}>Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {sortedRuns.map((run) => {
                    const currentStep = run.metrics.current_step || 0;
                    const totalSteps = run.metrics.total_steps || 1;
                    const progressPct = Math.min(100, Math.round((currentStep / totalSteps) * 100));

                    return (
                      <tr
                        key={run.id}
                        onClick={() => onSelectRun(run)}
                        style={{ cursor: 'pointer' }}
                        id={`run-row-${run.id}`}
                      >
                        <td>
                          <div style={{ fontWeight: 600, color: 'var(--text-primary)' }}>
                            {run.run_name}
                          </div>
                          <div style={{ fontSize: '0.75rem', color: '#c084fc', fontFamily: 'var(--font-mono)' }}>
                            {run.mlflow_run_id || 'mlflow-run-auto'}
                          </div>
                        </td>
                        <td>
                          <span className={`badge ${getStatusBadgeClass(run.status)}`}>
                            {run.status}
                          </span>
                        </td>
                        <td style={{ fontWeight: 500, color: 'var(--text-primary)' }}>
                          {run.base_model_name || 'Pretrain'}
                        </td>
                        <td>
                          {run.dataset_name ? (
                            <span className="dataset-lakefs-chip" style={{ padding: '0.15rem 0.5rem', fontSize: '0.75rem' }}>
                              <GitBranch size={11} />
                              <span>{run.dataset_name}</span>
                            </span>
                          ) : (
                            <span style={{ color: 'var(--text-muted)' }}>—</span>
                          )}
                        </td>
                        <td style={{ fontSize: '0.82rem', color: 'var(--text-secondary)' }}>
                          {run.hardware_info.gpu_count}x {run.hardware_info.gpu_type?.split(' ')[1] || 'GPU'}
                        </td>
                        <td>
                          <div style={{ fontFamily: 'var(--font-mono)', fontSize: '0.8rem', color: '#0284c7' }}>
                            {currentStep.toLocaleString()} / {totalSteps.toLocaleString()} ({progressPct}%)
                          </div>
                          <div className="telemetry-progress-bar" style={{ height: '4px', marginTop: '0.3rem' }}>
                            <div
                              className="telemetry-progress-fill"
                              style={{ width: `${progressPct}%` }}
                            />
                          </div>
                        </td>
                        <td style={{ fontFamily: 'var(--font-mono)', fontWeight: 700, color: '#0891b2' }}>
                          {run.metrics.current_loss !== undefined
                            ? Number(run.metrics.current_loss).toFixed(3)
                            : '—'}
                        </td>
                        <td style={{ fontFamily: 'var(--font-mono)', fontWeight: 700, color: '#059669' }}>
                          {run.metrics.current_accuracy !== undefined
                            ? `${(Number(run.metrics.current_accuracy) * 100).toFixed(1)}%`
                            : '—'}
                        </td>
                        <td>
                          <code className="commit-badge-chip">
                            {run.git_commit_hash.slice(0, 7)}
                          </code>
                        </td>
                        <td style={{ textAlign: 'right' }}>
                          <button className="btn btn-secondary" style={{ padding: '0.35rem 0.75rem' }}>
                            <span>Inspect</span>
                            <ArrowRight size={13} />
                          </button>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </main>
      </div>

      {/* Launch Training Run Modal */}
      {isLaunchModalOpen && (
        <div className="modal-backdrop" onClick={() => setIsLaunchModalOpen(false)}>
          <div
            className="modal-content glass-panel"
            onClick={(e) => e.stopPropagation()}
            id="modal-launch-run"
            style={{ maxWidth: '640px' }}
          >
            <div className="modal-header">
              <div style={{ display: 'flex', alignItems: 'center', gap: '0.65rem' }}>
                <div
                  style={{
                    width: '36px',
                    height: '36px',
                    borderRadius: '10px',
                    background: 'rgba(6, 182, 212, 0.15)',
                    border: '1px solid rgba(6, 182, 212, 0.35)',
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'center',
                    color: '#22d3ee',
                  }}
                >
                  <Terminal size={18} />
                </div>
                <div>
                  <h3 style={{ margin: 0, fontSize: '1.2rem', color: 'var(--text-primary)', fontWeight: 700 }}>
                    Launch Sovereign Training Run
                  </h3>
                  <div style={{ fontSize: '0.78rem', color: 'var(--text-muted)' }}>
                    Initialize distributed PyTorch job on sovereign compute cluster
                  </div>
                </div>
              </div>
              <button
                className="btn-icon"
                onClick={() => setIsLaunchModalOpen(false)}
                title="Close"
              >
                <X size={18} />
              </button>
            </div>

            <form onSubmit={handleLaunchSubmit}>
              <div className="modal-body" style={{ display: 'flex', flexDirection: 'column', gap: '1.15rem' }}>
                <div className="input-group">
                  <label className="input-label" htmlFor="input-run-name">
                    Run / Experiment Name <span className="required-star">*</span>
                  </label>
                  <input
                    id="input-run-name"
                    type="text"
                    required
                    className="input-field"
                    placeholder="e.g. Dorren-Persian-7B-Epoch4-ZeRO3"
                    value={formData.run_name}
                    onChange={(e) =>
                      setFormData({ ...formData, run_name: e.target.value })
                    }
                  />
                </div>

                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '1rem' }}>
                  <div className="input-group">
                    <label className="input-label" htmlFor="input-git-repo">
                      Git Repository URL <span className="required-star">*</span>
                    </label>
                    <input
                      id="input-git-repo"
                      type="text"
                      required
                      className="input-field"
                      value={formData.git_repo_url}
                      onChange={(e) =>
                        setFormData({ ...formData, git_repo_url: e.target.value })
                      }
                    />
                  </div>
                  <div className="input-group">
                    <label className="input-label" htmlFor="input-git-commit">
                      Git Commit SHA-1 <span className="required-star">*</span>
                    </label>
                    <input
                      id="input-git-commit"
                      type="text"
                      required
                      className="input-field"
                      value={formData.git_commit_hash}
                      onChange={(e) =>
                        setFormData({ ...formData, git_commit_hash: e.target.value })
                      }
                    />
                  </div>
                </div>

                <div className="input-group">
                  <label className="input-label" htmlFor="select-gpu-type">
                    Target GPU Hardware Cluster <span className="required-star">*</span>
                  </label>
                  <div style={{ display: 'flex', gap: '0.65rem', alignItems: 'center' }}>
                    <select
                      id="select-gpu-type"
                      className="select-field"
                      style={{ flex: 1, height: '38px' }}
                      value={
                        hardwareClusters.find(
                          (c) =>
                            c.gpu_type === formData.hardware_info?.gpu_type &&
                            c.cluster_name === formData.hardware_info?.cluster_name
                        )?.id ||
                        hardwareClusters.find(
                          (c) => c.gpu_type === formData.hardware_info?.gpu_type
                        )?.id ||
                        hardwareClusters[0]?.id
                      }
                      onChange={(e) => {
                        if (e.target.value === '__ADD_NEW__') {
                          setIsAddClusterModalOpen(true);
                          return;
                        }
                        const selected = hardwareClusters.find((c) => c.id === e.target.value);
                        if (selected) {
                          setFormData({
                            ...formData,
                            hardware_info: {
                              gpu_type: selected.gpu_type,
                              gpu_count: selected.gpu_count,
                              node_count: selected.node_count,
                              cluster_name: selected.cluster_name,
                            },
                          });
                        }
                      }}
                    >
                      {hardwareClusters.map((cluster) => (
                        <option key={cluster.id} value={cluster.id}>
                          {cluster.name}
                        </option>
                      ))}
                      <option value="__ADD_NEW__">+ Define New Hardware Cluster...</option>
                    </select>

                    <button
                      type="button"
                      className="btn-cluster-new"
                      onClick={() => setIsAddClusterModalOpen(true)}
                      title="Register or introduce a new GPU hardware cluster"
                      id="btn-open-add-cluster-modal"
                    >
                      <Plus size={13} />
                      <span>New Cluster</span>
                    </button>
                  </div>
                </div>

                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '1rem' }}>
                  <div className="input-group">
                    <label className="input-label" htmlFor="input-learning-rate">
                      Learning Rate
                    </label>
                    <input
                      id="input-learning-rate"
                      type="text"
                      className="input-field"
                      value={String(formData.hyperparameters?.learning_rate || '2e-4')}
                      onChange={(e) =>
                        setFormData({
                          ...formData,
                          hyperparameters: {
                            ...formData.hyperparameters,
                            learning_rate: Number(e.target.value) || 2e-4,
                          },
                        })
                      }
                    />
                  </div>
                  <div className="input-group">
                    <label className="input-label" htmlFor="input-batch-size">
                      Global Batch Size
                    </label>
                    <input
                      id="input-batch-size"
                      type="number"
                      min={1}
                      className="input-field"
                      value={Number(formData.hyperparameters?.batch_size) || 256}
                      onChange={(e) =>
                        setFormData({
                          ...formData,
                          hyperparameters: {
                            ...formData.hyperparameters,
                            batch_size: Number(e.target.value) || 256,
                          },
                        })
                      }
                    />
                  </div>
                </div>
              </div>

              <div className="modal-footer" style={{ borderTop: '1px solid var(--border-subtle)', paddingTop: '1rem' }}>
                <button
                  type="button"
                  className="btn btn-secondary"
                  onClick={() => setIsLaunchModalOpen(false)}
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  className="btn btn-primary"
                  disabled={isSubmitting || !formData.run_name}
                  id="btn-submit-launch-run"
                >
                  {isSubmitting ? 'Initializing MLflow Run...' : 'Launch Run'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* =================================================================== */}
      {/* ADD / DEFINE CUSTOM HARDWARE CLUSTER MODAL                          */}
      {/* =================================================================== */}
      {isAddClusterModalOpen && (
        <div
          className="modal-backdrop"
          style={{ zIndex: 10050 }}
          onClick={() => setIsAddClusterModalOpen(false)}
        >
          <div
            className="modal-content glass-panel"
            style={{ maxWidth: '580px', width: '100%', boxShadow: '0 20px 50px rgba(0,0,0,0.5)' }}
            onClick={(e) => e.stopPropagation()}
            id="modal-register-cluster"
          >
            <div className="modal-header">
              <div style={{ display: 'flex', alignItems: 'center', gap: '0.65rem' }}>
                <Server size={20} className="text-cyan" />
                <div>
                  <h3 style={{ margin: 0, fontSize: '1.15rem', color: 'var(--text-primary)' }}>
                    Register Hardware Cluster
                  </h3>
                  <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)', marginTop: '0.15rem' }}>
                    Define a custom GPU accelerator node configuration for training
                  </div>
                </div>
              </div>
              <button
                type="button"
                className="btn-icon"
                onClick={() => setIsAddClusterModalOpen(false)}
                title="Close"
              >
                <X size={18} />
              </button>
            </div>

            <form onSubmit={handleCreateCluster}>
              <div className="modal-body" style={{ display: 'flex', flexDirection: 'column', gap: '1.15rem', padding: '1.35rem' }}>
                <div className="input-group">
                  <label className="input-label" htmlFor="input-cluster-name">
                    Cluster Name / Identifier <span className="required-star">*</span>
                  </label>
                  <input
                    id="input-cluster-name"
                    type="text"
                    required
                    className="input-field"
                    placeholder="e.g. tehran-dc3-h200 or isfahan-hpc-ai"
                    value={newClusterData.cluster_name}
                    onChange={(e) =>
                      setNewClusterData({ ...newClusterData, cluster_name: e.target.value })
                    }
                  />
                  <span style={{ fontSize: '0.72rem', color: 'var(--text-muted)', marginTop: '0.2rem' }}>
                    Unique hostname or datacenter cluster identifier used in the job scheduler.
                  </span>
                </div>

                <div className="input-group">
                  <label className="input-label" htmlFor="select-cluster-gpu-model">
                    GPU Accelerator Architecture <span className="required-star">*</span>
                  </label>
                  <select
                    id="select-cluster-gpu-model"
                    className="select-field"
                    style={{ width: '100%' }}
                    value={newClusterData.gpu_model}
                    onChange={(e) => {
                      const val = e.target.value;
                      let defaultVram = 80;
                      if (val.includes('141GB') || val.includes('H200')) defaultVram = 141;
                      else if (val.includes('192GB') || val.includes('B200') || val.includes('MI300X')) defaultVram = 192;
                      else if (val.includes('480GB') || val.includes('GH200')) defaultVram = 480;
                      else if (val.includes('48GB') || val.includes('L40S')) defaultVram = 48;
                      else if (val.includes('24GB') || val.includes('4090')) defaultVram = 24;

                      setNewClusterData({
                        ...newClusterData,
                        gpu_model: val,
                        vram_per_gpu_gb: defaultVram,
                      });
                    }}
                  >
                    <option value="NVIDIA H200 SXM5 141GB">NVIDIA H200 SXM5 141GB (Hopper Enhanced)</option>
                    <option value="NVIDIA B200 Blackwell 192GB">NVIDIA B200 Blackwell 192GB (Next-Gen)</option>
                    <option value="NVIDIA GH200 Grace Hopper 480GB">NVIDIA GH200 Grace Hopper Superchip 480GB</option>
                    <option value="NVIDIA H100 SXM5 80GB">NVIDIA H100 SXM5 80GB (Hopper)</option>
                    <option value="NVIDIA A100 SXM4 80GB">NVIDIA A100 SXM4 80GB (Ampere)</option>
                    <option value="NVIDIA L40S 48GB">NVIDIA L40S 48GB (Ada Lovelace)</option>
                    <option value="NVIDIA RTX 4090 24GB">NVIDIA RTX 4090 24GB (Workstation Cluster)</option>
                    <option value="AMD Instinct MI300X 192GB">AMD Instinct MI300X 192GB (CDNA 3)</option>
                    <option value="OTHER">Other / Custom Accelerator Architecture...</option>
                  </select>
                </div>

                {newClusterData.gpu_model === 'OTHER' && (
                  <div className="input-group">
                    <label className="input-label" htmlFor="input-custom-gpu-model">
                      Custom GPU Model Name <span className="required-star">*</span>
                    </label>
                    <input
                      id="input-custom-gpu-model"
                      type="text"
                      required
                      className="input-field"
                      placeholder="e.g. Intel Gaudi 3 or Custom ASIC TPU"
                      value={newClusterData.custom_gpu_model}
                      onChange={(e) =>
                        setNewClusterData({ ...newClusterData, custom_gpu_model: e.target.value })
                      }
                    />
                  </div>
                )}

                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr 1fr', gap: '0.85rem' }}>
                  <div className="input-group">
                    <label className="input-label" htmlFor="input-gpu-count">
                      Total GPUs <span className="required-star">*</span>
                    </label>
                    <select
                      id="input-gpu-count"
                      className="select-field"
                      style={{ width: '100%' }}
                      value={newClusterData.gpu_count}
                      onChange={(e) =>
                        setNewClusterData({ ...newClusterData, gpu_count: Number(e.target.value) || 8 })
                      }
                    >
                      <option value={1}>1 GPU</option>
                      <option value={2}>2 GPUs</option>
                      <option value={4}>4 GPUs</option>
                      <option value={8}>8 GPUs</option>
                      <option value={16}>16 GPUs</option>
                      <option value={32}>32 GPUs</option>
                      <option value={64}>64 GPUs</option>
                      <option value={128}>128 GPUs</option>
                      <option value={256}>256 GPUs</option>
                    </select>
                  </div>

                  <div className="input-group">
                    <label className="input-label" htmlFor="input-node-count">
                      Nodes <span className="required-star">*</span>
                    </label>
                    <select
                      id="input-node-count"
                      className="select-field"
                      style={{ width: '100%' }}
                      value={newClusterData.node_count}
                      onChange={(e) =>
                        setNewClusterData({ ...newClusterData, node_count: Number(e.target.value) || 1 })
                      }
                    >
                      <option value={1}>1 Node</option>
                      <option value={2}>2 Nodes</option>
                      <option value={4}>4 Nodes</option>
                      <option value={8}>8 Nodes</option>
                      <option value={16}>16 Nodes</option>
                      <option value={32}>32 Nodes</option>
                    </select>
                  </div>

                  <div className="input-group">
                    <label className="input-label" htmlFor="input-vram-per-gpu">
                      VRAM / GPU (GB)
                    </label>
                    <input
                      id="input-vram-per-gpu"
                      type="number"
                      min={8}
                      max={1024}
                      className="input-field"
                      value={newClusterData.vram_per_gpu_gb}
                      onChange={(e) =>
                        setNewClusterData({
                          ...newClusterData,
                          vram_per_gpu_gb: Number(e.target.value) || 80,
                        })
                      }
                    />
                  </div>
                </div>

                <div className="input-group">
                  <label className="input-label" htmlFor="select-interconnect">
                    Interconnect &amp; Fabric Topology
                  </label>
                  <select
                    id="select-interconnect"
                    className="select-field"
                    style={{ width: '100%' }}
                    value={newClusterData.interconnect}
                    onChange={(e) =>
                      setNewClusterData({ ...newClusterData, interconnect: e.target.value })
                    }
                  >
                    <option value="InfiniBand NDR 400Gbps">InfiniBand NDR 400Gbps (Non-Blocking Fat-Tree)</option>
                    <option value="InfiniBand HDR 200Gbps">InfiniBand HDR 200Gbps (Fat-Tree)</option>
                    <option value="NVLink 900GB/s (Intra-Node) + RoCE v2 400G">NVLink 900GB/s + RoCE v2 400G</option>
                    <option value="RoCE v2 100Gbps (Converged Ethernet)">RoCE v2 100Gbps (Converged Ethernet)</option>
                    <option value="Standard 10GbE / PCIe 4.0">Standard 10GbE / PCIe 4.0 (Dev/Test)</option>
                  </select>
                </div>

                {/* Live Specification Summary Card */}
                <div
                  style={{
                    padding: '0.85rem 1rem',
                    background: 'rgba(56, 189, 248, 0.08)',
                    border: '1px solid rgba(56, 189, 248, 0.25)',
                    borderRadius: '8px',
                    display: 'flex',
                    flexDirection: 'column',
                    gap: '0.35rem',
                  }}
                >
                  <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', fontWeight: 600, fontSize: '0.84rem', color: 'var(--text-primary)' }}>
                    <Zap size={14} className="text-cyan" />
                    <span>Configuration Preview:</span>
                  </div>
                  <div style={{ fontSize: '0.78rem', color: 'var(--text-secondary)' }}>
                    <strong>
                      {newClusterData.gpu_count}x{' '}
                      {newClusterData.gpu_model === 'OTHER'
                        ? newClusterData.custom_gpu_model || 'Custom GPU'
                        : newClusterData.gpu_model}
                    </strong>{' '}
                    across {newClusterData.node_count} {newClusterData.node_count > 1 ? 'Nodes' : 'Node'} • Total VRAM:{' '}
                    <strong>{newClusterData.gpu_count * newClusterData.vram_per_gpu_gb} GB</strong> •{' '}
                    {newClusterData.interconnect}
                  </div>
                </div>
              </div>

              <div className="modal-footer" style={{ borderTop: '1px solid var(--border-subtle)', padding: '1rem 1.35rem', display: 'flex', justifyContent: 'flex-end', gap: '0.75rem' }}>
                <button
                  type="button"
                  className="btn btn-secondary"
                  onClick={() => setIsAddClusterModalOpen(false)}
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  className="btn btn-primary"
                  id="btn-confirm-add-cluster"
                >
                  Register &amp; Select Cluster
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* =================================================================== */}
      {/* TRAINING SCRIPT GENERATOR MODAL                                     */}
      {/* =================================================================== */}
      <TrainingScriptModal
        isOpen={isTrainingScriptModalOpen}
        onClose={() => setIsTrainingScriptModalOpen(false)}
      />

      {/* =================================================================== */}
      {/* AUTHENTIC EMBEDDED STYLES MATCHING PROJECTS PAGE                    */}
      {/* =================================================================== */}
      <style>{`
        .hf-projects-catalog-page {
          display: flex;
          flex-direction: column;
          gap: 1rem;
          width: 100%;
          min-width: 0;
        }

        /* 2-Column Catalog Container */
        .hf-catalog-container {
          display: grid;
          grid-template-columns: 295px minmax(0, 1fr);
          gap: 1.25rem;
          align-items: start;
          width: 100%;
          min-width: 0;
        }

        @media (max-width: 1100px) {
          .hf-catalog-container {
            grid-template-columns: 1fr;
          }
        }

        /* Sidebar Styling */
        .hf-sidebar {
          background: #0b0f19;
          border: 1px solid rgba(255, 255, 255, 0.08);
          border-radius: 12px;
          display: flex;
          flex-direction: column;
          position: sticky;
          top: 1.5rem;
          max-height: calc(100vh - 3rem);
          overflow: hidden;
          box-shadow: 0 4px 20px rgba(0, 0, 0, 0.25);
        }

        .hf-sidebar-top-tabs-bar {
          background: #0d1322;
          border-bottom: 1px solid rgba(255, 255, 255, 0.08);
          padding: 0.65rem 0.6rem;
          flex-shrink: 0;
          z-index: 10;
        }

        .hf-top-tabs {
          display: flex;
          align-items: center;
          justify-content: space-between;
          gap: 0.2rem;
          width: 100%;
        }

        .hf-tab-btn {
          background: transparent;
          border: none;
          color: #94a3b8;
          font-size: 0.72rem;
          font-weight: 500;
          padding: 0.28rem 0.45rem;
          border-radius: 6px;
          cursor: pointer;
          display: flex;
          align-items: center;
          gap: 0.25rem;
          white-space: nowrap;
          transition: all 0.15s ease;
        }

        .hf-tab-btn:hover {
          color: #ffffff;
          background: rgba(255, 255, 255, 0.07);
        }

        .hf-tab-btn.active {
          background: rgba(255, 255, 255, 0.14);
          color: #ffffff;
          font-weight: 600;
        }

        .hf-tab-badge {
          background: #1e293b;
          color: #38bdf8;
          font-size: 0.62rem;
          font-weight: 700;
          width: 15px;
          height: 15px;
          border-radius: 50%;
          display: flex;
          align-items: center;
          justify-content: center;
          border: 1px solid rgba(56, 189, 248, 0.35);
        }

        .hf-sidebar-scroll-area {
          flex: 1;
          overflow-y: auto;
          padding: 1rem 0.9rem 2rem 0.9rem;
          display: flex;
          flex-direction: column;
          gap: 1.35rem;
          scroll-behavior: smooth;
          scrollbar-width: thin;
          scrollbar-color: rgba(255, 255, 255, 0.15) transparent;
        }

        .hf-sidebar-scroll-area::-webkit-scrollbar {
          width: 5px;
        }
        .hf-sidebar-scroll-area::-webkit-scrollbar-thumb {
          background: rgba(255, 255, 255, 0.15);
          border-radius: 4px;
        }

        .hf-section {
          display: flex;
          flex-direction: column;
          gap: 0.65rem;
        }

        .hf-section-header {
          display: flex;
          align-items: center;
          justify-content: space-between;
        }

        .hf-section-title {
          font-size: 0.82rem;
          font-weight: 600;
          color: #94a3b8;
          letter-spacing: -0.01em;
        }

        .hf-btn-reset {
          background: transparent;
          border: none;
          color: #64748b;
          font-size: 0.72rem;
          display: flex;
          align-items: center;
          gap: 0.3rem;
          cursor: pointer;
          padding: 0.15rem 0.35rem;
          border-radius: 4px;
          transition: all 0.15s ease;
        }

        .hf-btn-reset:hover {
          color: #38bdf8;
          background: rgba(56, 189, 248, 0.1);
        }

        .hf-pills-wrap {
          display: flex;
          flex-wrap: wrap;
          gap: 0.4rem;
        }

        .hf-pill {
          background: #141c2b;
          border: 1px solid rgba(255, 255, 255, 0.08);
          color: #cbd5e1;
          font-size: 0.75rem;
          font-weight: 500;
          padding: 0.32rem 0.6rem;
          border-radius: 6px;
          cursor: pointer;
          display: inline-flex;
          align-items: center;
          gap: 0.4rem;
          transition: all 0.15s ease;
          line-height: 1.2;
          user-select: none;
        }

        .hf-pill:hover {
          background: #1e293b;
          border-color: rgba(255, 255, 255, 0.18);
          color: #ffffff;
          transform: translateY(-1px);
        }

        :root:not([data-theme="light"]) .hf-pill.selected {
          background: #ffffff !important;
          color: #0b0f19 !important;
          border-color: #ffffff !important;
          font-weight: 600 !important;
          box-shadow: 0 2px 8px rgba(0, 0, 0, 0.35);
          transform: translateY(-1px);
        }

        :root:not([data-theme="light"]) .hf-pill.selected span,
        :root:not([data-theme="light"]) .hf-pill.selected svg {
          color: #0b0f19 !important;
          stroke: #0b0f19 !important;
        }

        .hf-pill-count {
          font-size: 0.68rem;
          background: rgba(255, 255, 255, 0.08);
          padding: 0.1rem 0.35rem;
          border-radius: 4px;
          color: #94a3b8;
        }

        .hf-pill.selected .hf-pill-count {
          background: rgba(0, 0, 0, 0.12);
          color: #0b0f19;
        }

        .hf-pill-x {
          font-size: 0.75rem;
          font-weight: 800;
          color: #0b0f19 !important;
          margin-left: 0.2rem;
          display: inline-flex;
          align-items: center;
          justify-content: center;
          border-radius: 50%;
          width: 14px;
          height: 14px;
        }

        /* Main Content Styling */
        .hf-main-content {
          display: flex;
          flex-direction: column;
          gap: 1.15rem;
          min-width: 0;
        }

        .hf-projects-header {
          display: flex;
          align-items: center;
          justify-content: space-between;
          gap: 1rem;
          flex-wrap: wrap;
          padding: 0.2rem 0;
        }

        .hf-projects-header-left {
          display: flex;
          align-items: center;
          gap: 1.25rem;
          flex-wrap: wrap;
        }

        .hf-projects-title-group {
          display: flex;
          align-items: baseline;
          gap: 0.55rem;
        }

        .hf-projects-title {
          font-size: 1.35rem;
          font-weight: 700;
          color: #ffffff;
          margin: 0;
          line-height: 1;
          letter-spacing: -0.02em;
        }

        .hf-projects-count {
          font-size: 1.15rem;
          font-weight: 400;
          color: #64748b;
          line-height: 1;
        }

        .hf-filter-by-name-wrap {
          position: relative;
          display: flex;
          align-items: center;
        }

        .hf-filter-search-icon {
          position: absolute;
          left: 0.8rem;
          color: #64748b;
          pointer-events: none;
        }

        .hf-filter-by-name-input {
          background: #0f172a;
          border: 1px solid rgba(255, 255, 255, 0.12);
          border-radius: 9999px;
          padding: 0.38rem 1.8rem 0.38rem 2.2rem;
          color: #ffffff;
          font-size: 0.78rem;
          width: 170px;
          outline: none;
          transition: all 0.15s ease;
        }

        .hf-filter-by-name-input:focus {
          width: 220px;
          border-color: #38bdf8;
          background: #131d33;
          box-shadow: 0 0 0 2px rgba(56, 189, 248, 0.15);
        }

        .hf-search-clear {
          position: absolute;
          right: 0.6rem;
          background: transparent;
          border: none;
          color: #64748b;
          display: flex;
          align-items: center;
          justify-content: center;
          cursor: pointer;
          padding: 2px;
          border-radius: 50%;
        }

        .hf-search-clear:hover {
          color: #ffffff;
          background: rgba(255, 255, 255, 0.1);
        }

        .hf-projects-header-right {
          display: flex;
          align-items: center;
          gap: 0.6rem;
          flex-wrap: wrap;
        }

        .hf-sort-wrap {
          display: flex;
          align-items: center;
        }

        .hf-sort-select {
          height: 36px;
          padding: 0 0.85rem;
          border-radius: 9999px;
          border: 1px solid rgba(255, 255, 255, 0.12);
          background: #0d1322;
          color: #cbd5e1;
          font-size: 0.8rem;
          font-weight: 500;
          cursor: pointer;
          outline: none;
          transition: all 0.15s ease;
        }

        .hf-sort-select:hover {
          border-color: rgba(255, 255, 255, 0.24);
          color: #ffffff;
        }

        .hf-sort-select:focus {
          border-color: #3b82f6;
        }

        .hf-sort-select option {
          background: #0b0f19;
          color: #f8fafc;
        }

        .view-mode-toggle {
          display: flex;
          align-items: center;
          background: #0d1322;
          border: 1px solid rgba(255, 255, 255, 0.12);
          border-radius: 8px;
          padding: 2px;
        }

        .view-mode-toggle .btn-icon {
          width: 32px;
          height: 30px;
          border: none;
          background: transparent;
          color: #64748b;
          border-radius: 6px;
          cursor: pointer;
          display: flex;
          align-items: center;
          justify-content: center;
          transition: all 0.15s ease;
        }

        .view-mode-toggle .btn-icon:hover {
          color: #cbd5e1;
          background: rgba(255, 255, 255, 0.05);
        }

        .view-mode-toggle .btn-icon.active {
          background: #1e293b;
          color: #38bdf8;
        }

        .mobile-sidebar-toggle {
          display: none;
          height: 36px;
          padding: 0 0.85rem;
          border-radius: 9999px;
          border: 1px solid rgba(255, 255, 255, 0.12);
          background: #0d1322;
          color: #94a3b8;
          font-size: 0.8rem;
          font-weight: 500;
          align-items: center;
          gap: 0.4rem;
          cursor: pointer;
        }

        @media (max-width: 1100px) {
          .mobile-sidebar-toggle {
            display: inline-flex;
          }
        }

        /* Launch Run Button (Unified Pill Shape & Royal Blue Theme) */
        .hf-btn-add-project {
          height: 36px;
          padding: 0 1rem;
          border-radius: 9999px;
          background: #2563eb !important;
          color: #ffffff !important;
          font-size: 0.82rem;
          font-weight: 600;
          display: inline-flex;
          align-items: center;
          gap: 0.4rem;
          border: none;
          cursor: pointer;
          transition: all 0.15s ease;
          white-space: nowrap;
          box-shadow: 0 2px 8px rgba(37, 99, 235, 0.35);
        }

        .hf-btn-add-project:hover {
          background: #1d4ed8 !important;
          transform: translateY(-1px);
          box-shadow: 0 4px 12px rgba(37, 99, 235, 0.45);
        }

        /* Generate Training Script Button in Runs Header */
        .hf-btn-script {
          height: 36px;
          padding: 0 1rem;
          border-radius: 9999px;
          background: rgba(56, 189, 248, 0.12) !important;
          border: 1px solid rgba(56, 189, 248, 0.35) !important;
          color: #38bdf8 !important;
          font-size: 0.82rem;
          font-weight: 600;
          display: inline-flex;
          align-items: center;
          gap: 0.45rem;
          cursor: pointer;
          transition: all 0.15s ease;
          white-space: nowrap;
        }

        .hf-btn-script:hover {
          background: rgba(56, 189, 248, 0.22) !important;
          border-color: rgba(56, 189, 248, 0.55) !important;
          transform: translateY(-1px);
        }

        /* Active Filters Bar */
        .hf-active-filters-bar {
          display: flex;
          align-items: center;
          gap: 0.5rem;
          flex-wrap: wrap;
          padding: 0.25rem 0;
        }

        .active-filter-badge {
          background: rgba(56, 189, 248, 0.12);
          border: 1px solid rgba(56, 189, 248, 0.28);
          color: #38bdf8;
          font-size: 0.75rem;
          padding: 0.2rem 0.5rem;
          border-radius: 6px;
          display: inline-flex;
          align-items: center;
          gap: 0.35rem;
        }

        .active-filter-badge button {
          background: transparent;
          border: none;
          color: #38bdf8;
          font-size: 0.72rem;
          cursor: pointer;
          padding: 0;
        }

        .btn-clear-all {
          background: transparent;
          border: none;
          color: #94a3b8;
          font-size: 0.75rem;
          cursor: pointer;
          text-decoration: underline;
        }

        .btn-clear-all:hover {
          color: #f1f5f9;
        }

        /* Grid View: Cards Layout matching Models & Datasets */
        .hf-models-grid {
          display: grid;
          grid-template-columns: repeat(auto-fill, minmax(360px, 1fr));
          gap: 0.85rem;
        }

        .hf-model-card {
          background: #0b0f19;
          border: 1px solid rgba(255, 255, 255, 0.08);
          border-radius: 10px;
          padding: 0.95rem 1.15rem;
          display: flex;
          flex-direction: column;
          gap: 0.55rem;
          cursor: pointer;
          transition: all 0.15s ease;
          position: relative;
        }

        .hf-model-card:hover {
          border-color: rgba(56, 189, 248, 0.4);
          background: #0e1424;
          transform: translateY(-1.5px);
          box-shadow: 0 6px 20px rgba(0, 0, 0, 0.35);
        }

        .hf-card-top-row {
          display: flex;
          align-items: center;
          gap: 0.55rem;
        }

        .hf-card-avatar {
          width: 22px;
          height: 22px;
          border-radius: 6px;
          display: flex;
          align-items: center;
          justify-content: center;
          flex-shrink: 0;
        }

        .hf-card-model-name {
          font-size: 0.92rem;
          font-weight: 600;
          color: #f1f5f9;
          white-space: nowrap;
          overflow: hidden;
          text-overflow: ellipsis;
          max-width: 210px;
        }

        .hf-project-desc {
          margin: 0;
          font-size: 0.8rem;
          color: #94a3b8;
          line-height: 1.45;
          display: -webkit-box;
          -webkit-line-clamp: 2;
          -webkit-box-orient: vertical;
          overflow: hidden;
        }

        .hf-card-bottom-row {
          display: flex;
          align-items: center;
          gap: 0.4rem;
          flex-wrap: wrap;
        }

        .hf-meta-sep {
          color: #475569;
          font-size: 0.65rem;
        }

        .hf-card-meta-time {
          font-size: 0.72rem;
          color: #64748b;
        }

        /* Loading & Empty States */
        .loading-state-container, .empty-catalog-state {
          display: flex;
          flex-direction: column;
          align-items: center;
          justify-content: center;
          padding: 4rem 2rem;
          gap: 1rem;
          text-align: center;
          color: var(--text-muted);
          font-size: 0.85rem;
        }

        .empty-icon {
          color: var(--text-muted);
          margin-bottom: 0.25rem;
        }

        .loading-spinner {
          width: 32px;
          height: 32px;
          border: 3px solid rgba(255, 255, 255, 0.1);
          border-top-color: #38bdf8;
          border-radius: 50%;
          animation: spin 0.8s linear infinite;
        }

        @keyframes spin {
          to {
            transform: rotate(360deg);
          }
        }
      `}</style>
    </div>
  );
}
