import { useState, useEffect, useMemo } from 'react';
import type { FormEvent } from 'react';
import {
  ShieldCheck,
  CheckCircle,
  XCircle,
  Search,
  Grid,
  List,
  Rocket,
  Globe,
  FileCheck2,
  X,
  RotateCcw,
  SlidersHorizontal,
  ArrowRight,
  Layers,
  Sparkles,
  Code2,
} from 'lucide-react';
import { EvaluationScriptModal } from '../components/EvaluationScriptModal';
import type {
  Approval,
  ApprovalDecision,
  Evaluation,
  ModelLifecycleState,
} from '../types';
import { api } from '../services/api';
import { useCalendar } from '../context/CalendarContext';

interface ApprovalGovernancePageProps {
  externalSearch?: string;
  onSelectModel?: (modelId: string) => void;
}


export function ApprovalGovernancePage({
  externalSearch = '',
  onSelectModel,
}: ApprovalGovernancePageProps) {
  const { getRelativeTime } = useCalendar();
  const [approvals, setApprovals] = useState<Approval[]>([]);
  const [loading, setLoading] = useState(true);

  // Filters matching TrainingRunsPage & ProjectsPage
  const [internalSearch, setInternalSearch] = useState('');
  const activeSearch = externalSearch || internalSearch;
  const [selectedDecision, setSelectedDecision] = useState<string>('ALL');
  const [selectedStage, setSelectedStage] = useState<string>('ALL');
  const [selectedBenchmark, setSelectedBenchmark] = useState<string>('ALL');
  const [sortBy, setSortBy] = useState<'recent' | 'name' | 'accuracy' | 'decision'>('recent');
  const [viewMode, setViewMode] = useState<'grid' | 'table'>('table');

  // Sidebar navigation tabs & mobile state
  const [activeNavTab, setActiveNavTab] = useState<'Main' | 'Decision' | 'Stage' | 'Benchmark'>('Main');
  const [isMobileSidebarOpen, setIsMobileSidebarOpen] = useState(false);

  // Drawer & Modals state
  const [selectedApprovalForDrawer, setSelectedApprovalForDrawer] = useState<Approval | null>(null);
  const [isDecideModalOpen, setIsDecideModalOpen] = useState(false);
  const [decidingApproval, setDecidingApproval] = useState<Approval | null>(null);
  const [decisionChoice, setDecisionChoice] = useState<ApprovalDecision>('APPROVED');
  const [decisionNotes, setDecisionNotes] = useState('');

  const [isPromoteModalOpen, setIsPromoteModalOpen] = useState(false);
  const [promotingApproval, setPromotingApproval] = useState<Approval | null>(null);
  const [promoteStage, setPromoteStage] = useState<ModelLifecycleState>('DEPLOYED');
  const [promoteNotes, setPromoteNotes] = useState('');

  const [isEvalScriptModalOpen, setIsEvalScriptModalOpen] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);

  const loadData = async () => {
    setLoading(true);
    try {
      const apprs = await api.getApprovals();
      setApprovals(apprs);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    let isMounted = true;
    api.getApprovals().then((apprs) => {
      if (isMounted) {
        setApprovals(apprs);
        setLoading(false);
      }
    });
    return () => {
      isMounted = false;
    };
  }, []);

  // Decide approval
  const handleDecideSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (!decidingApproval) return;
    setIsSubmitting(true);
    try {
      await api.decideApproval(decidingApproval.id, {
        decision: decisionChoice,
        notes: decisionNotes || (decisionChoice === 'APPROVED' ? 'Compliant with enterprise quality standards.' : 'Failed governance benchmark criteria.'),
      });
      setIsDecideModalOpen(false);
      setDecidingApproval(null);
      setDecisionNotes('');
      await loadData();
    } finally {
      setIsSubmitting(false);
    }
  };

  // Promote model
  const handlePromoteSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (!promotingApproval) return;
    setIsSubmitting(true);
    try {
      await api.promoteModel(promotingApproval.model_version_id, {
        to_stage: promoteStage,
        notes: promoteNotes || `Promoted to ${promoteStage} environment.`,
      });
      setIsPromoteModalOpen(false);
      setPromotingApproval(null);
      setPromoteNotes('');
      await loadData();
    } finally {
      setIsSubmitting(false);
    }
  };

  // Filtering
  const filteredApprovals = useMemo(() => {
    return approvals.filter((appr) => {
      // 1. Text Search
      if (activeSearch.trim()) {
        const query = activeSearch.toLowerCase();
        const matchesName = (appr.model_name || '').toLowerCase().includes(query);
        const matchesVer = (appr.version_tag || '').toLowerCase().includes(query);
        const matchesReq = (appr.requested_by_name || '').toLowerCase().includes(query);
        const matchesAppr = (appr.approver_name || '').toLowerCase().includes(query);
        const matchesProject = (appr.project_name || '').toLowerCase().includes(query);
        const matchesNotes = (appr.decision_notes || '').toLowerCase().includes(query);
        if (!matchesName && !matchesVer && !matchesReq && !matchesAppr && !matchesNotes && !matchesProject) {
          return false;
        }
      }

      // 2. Decision Filter
      if (selectedDecision !== 'ALL') {
        if (appr.decision !== selectedDecision) return false;
      }

      // 3. Stage Filter
      if (selectedStage !== 'ALL') {
        if (selectedStage === 'EVALUATED') {
          if (appr.current_lifecycle_state !== 'EVALUATED' && appr.current_lifecycle_state !== 'PENDING_APPROVAL') return false;
        } else {
          if (appr.current_lifecycle_state !== selectedStage) return false;
        }
      }

      // 4. Benchmark Filter
      if (selectedBenchmark !== 'ALL') {
        const hasBenchmark = (appr.evaluations || []).some(
          (ev) => ev.eval_type === selectedBenchmark
        );
        if (!hasBenchmark) return false;
      }

      return true;
    });
  }, [approvals, activeSearch, selectedDecision, selectedStage, selectedBenchmark]);

  // Sorting
  const sortedApprovals = useMemo(() => {
    return [...filteredApprovals].sort((a, b) => {
      if (sortBy === 'name') {
        return (a.model_name || '').localeCompare(b.model_name || '');
      }
      if (sortBy === 'accuracy') {
        const accA = a.evaluations?.[0]?.metrics?.accuracy ?? 0;
        const accB = b.evaluations?.[0]?.metrics?.accuracy ?? 0;
        return Number(accB) - Number(accA);
      }
      if (sortBy === 'decision') {
        return a.decision.localeCompare(b.decision);
      }
      // default: recent
      const dateA = new Date(a.created_at).getTime();
      const dateB = new Date(b.created_at).getTime();
      return dateB - dateA;
    });
  }, [filteredApprovals, sortBy]);

  const activeFiltersCount = useMemo(() => {
    let count = 0;
    if (selectedDecision !== 'ALL') count++;
    if (selectedStage !== 'ALL') count++;
    if (selectedBenchmark !== 'ALL') count++;
    if (internalSearch) count++;
    return count;
  }, [selectedDecision, selectedStage, selectedBenchmark, internalSearch]);

  const resetAllFilters = () => {
    setInternalSearch('');
    setSelectedDecision('ALL');
    setSelectedStage('ALL');
    setSelectedBenchmark('ALL');
  };

  const scrollToSection = (sectionId: string) => {
    const el = document.getElementById(sectionId);
    if (el) el.scrollIntoView({ behavior: 'smooth', block: 'start' });
  };

  const scrollToTop = () => {
    const el = document.getElementById('hf-gate-sidebar-scroll-area');
    if (el) el.scrollTo({ top: 0, behavior: 'smooth' });
  };

  const getStageClass = (state?: ModelLifecycleState): string => {
    switch (state) {
      case 'APPROVED':
        return 'badge-decision-approved';
      case 'PENDING_APPROVAL':
        return 'badge-decision-pending';
      case 'REJECTED':
        return 'badge-decision-rejected';
      case 'RELEASED':
      case 'DEPLOYED':
        return 'badge-status-completed';
      default:
        return 'badge-status-pending';
    }
  };

  // Extract unique benchmark types from loaded data
  const availableBenchmarks = useMemo(() => {
    const set = new Set<string>();
    for (const a of approvals) {
      for (const ev of a.evaluations || []) {
        if (ev.eval_type) set.add(ev.eval_type);
      }
    }
    if (set.size === 0) {
      set.add('national-persian-ocr-benchmark');
    }
    return Array.from(set);
  }, [approvals]);

  return (
    <div className="hf-projects-catalog-page">
      {/* 2-Column Catalog Container matching TrainingRunsPage & ProjectsPage */}
      <div className="hf-catalog-container">
        {/* ================================================================= */}
        {/* LEFT AUTHENTIC HUGGING FACE SIDEBAR                              */}
        {/* ================================================================= */}
        <aside className={`hf-sidebar ${isMobileSidebarOpen ? 'open' : ''}`}>
          {/* Pinned Top Category Tabs Bar */}
          <div className="hf-sidebar-top-tabs-bar">
            <div className="hf-top-tabs">
              {(['Main', 'Decision', 'Stage', 'Benchmark'] as const).map((tab) => (
                <button
                  key={tab}
                  className={`hf-tab-btn ${activeNavTab === tab ? 'active' : ''}`}
                  onClick={() => {
                    setActiveNavTab(tab);
                    if (tab === 'Main') scrollToTop();
                    else if (tab === 'Decision') scrollToSection('section-gate-decision');
                    else if (tab === 'Stage') scrollToSection('section-gate-stage');
                    else if (tab === 'Benchmark') scrollToSection('section-gate-benchmark');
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
          <div className="hf-sidebar-scroll-area" id="hf-gate-sidebar-scroll-area">
            {/* Section 1: Governance Decision */}
            <div className="hf-section" id="section-gate-decision">
              <div className="hf-section-header">
                <span className="hf-section-title">Governance Decision</span>
                {selectedDecision !== 'ALL' && (
                  <button
                    className="hf-btn-reset"
                    onClick={() => setSelectedDecision('ALL')}
                    title="Reset Decision Filter"
                  >
                    <RotateCcw size={12} />
                    <span>Reset</span>
                  </button>
                )}
              </div>
              <div className="hf-pills-wrap">
                <button
                  className={`hf-pill ${selectedDecision === 'ALL' ? 'selected' : ''}`}
                  onClick={() => setSelectedDecision('ALL')}
                >
                  <ShieldCheck size={13} className="hf-pill-symbol" />
                  <span className="hf-pill-label">All Gates</span>
                  <span className="hf-pill-count">{approvals.length}</span>
                  {selectedDecision === 'ALL' && activeFiltersCount > 0 && <span className="hf-pill-x">✕</span>}
                </button>

                {[
                  {
                    id: 'PENDING',
                    label: 'Pending Review',
                    dotColor: '#f59e0b',
                    count: approvals.filter((a) => a.decision === 'PENDING').length,
                  },
                  {
                    id: 'APPROVED',
                    label: 'Approved Compliant',
                    dotColor: '#10b981',
                    count: approvals.filter((a) => a.decision === 'APPROVED').length,
                  },
                  {
                    id: 'REJECTED',
                    label: 'Rejected / Blocked',
                    dotColor: '#ef4444',
                    count: approvals.filter((a) => a.decision === 'REJECTED').length,
                  },
                ].map((st) => {
                  const isSelected = selectedDecision === st.id;
                  return (
                    <button
                      key={st.id}
                      className={`hf-pill ${isSelected ? 'selected' : ''}`}
                      onClick={() => setSelectedDecision(isSelected ? 'ALL' : st.id)}
                      id={`pill-decision-${st.id.toLowerCase()}`}
                    >
                      <span
                        style={{
                          width: '7px',
                          height: '7px',
                          borderRadius: '50%',
                          background: st.dotColor,
                          boxShadow: st.id === 'PENDING' ? `0 0 6px ${st.dotColor}` : 'none',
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

            {/* Section 2: Lifecycle Target Stage */}
            <div className="hf-section" id="section-gate-stage">
              <div className="hf-section-header">
                <span className="hf-section-title">Lifecycle Stage</span>
                {selectedStage !== 'ALL' && (
                  <button
                    className="hf-btn-reset"
                    onClick={() => setSelectedStage('ALL')}
                    title="Reset Stage Filter"
                  >
                    <RotateCcw size={12} />
                    <span>Reset</span>
                  </button>
                )}
              </div>
              <div className="hf-pills-wrap">
                <button
                  className={`hf-pill ${selectedStage === 'ALL' ? 'selected' : ''}`}
                  onClick={() => setSelectedStage('ALL')}
                >
                  <Layers size={13} className="hf-pill-symbol" />
                  <span className="hf-pill-label">All Stages</span>
                  <span className="hf-pill-count">{approvals.length}</span>
                  {selectedStage === 'ALL' && activeFiltersCount > 0 && <span className="hf-pill-x">✕</span>}
                </button>

                {[
                  { id: 'EVALUATED', label: 'Evaluated', dotColor: '#38bdf8' },
                  { id: 'APPROVED', label: 'Approved', dotColor: '#34d399' },
                  { id: 'RELEASED', label: 'Released', dotColor: '#818cf8' },
                  { id: 'DEPLOYED', label: 'Deployed', dotColor: '#a855f7' },
                ].map((item) => {
                  const count = approvals.filter((a) =>
                    item.id === 'EVALUATED'
                      ? a.current_lifecycle_state === 'EVALUATED' || a.current_lifecycle_state === 'PENDING_APPROVAL'
                      : a.current_lifecycle_state === item.id
                  ).length;
                  const isSelected = selectedStage === item.id;
                  return (
                    <button
                      key={item.id}
                      className={`hf-pill ${isSelected ? 'selected' : ''}`}
                      onClick={() => setSelectedStage(isSelected ? 'ALL' : item.id)}
                      id={`pill-stage-${item.id.toLowerCase()}`}
                    >
                      <span
                        style={{
                          width: '7px',
                          height: '7px',
                          borderRadius: '50%',
                          background: item.dotColor,
                        }}
                      />
                      <span className="hf-pill-label">{item.label}</span>
                      <span className="hf-pill-count">{count}</span>
                      {isSelected && <span className="hf-pill-x">✕</span>}
                    </button>
                  );
                })}
              </div>
            </div>

            {/* Section 3: Benchmark Category */}
            <div className="hf-section" id="section-gate-benchmark">
              <div className="hf-section-header">
                <span className="hf-section-title">Benchmark Category</span>
                {selectedBenchmark !== 'ALL' && (
                  <button
                    className="hf-btn-reset"
                    onClick={() => setSelectedBenchmark('ALL')}
                    title="Reset Benchmark Filter"
                  >
                    <RotateCcw size={12} />
                    <span>Reset</span>
                  </button>
                )}
              </div>
              <div className="hf-pills-wrap">
                <button
                  className={`hf-pill ${selectedBenchmark === 'ALL' ? 'selected' : ''}`}
                  onClick={() => setSelectedBenchmark('ALL')}
                >
                  <FileCheck2 size={13} className="hf-pill-symbol" />
                  <span className="hf-pill-label">All Benchmarks</span>
                  <span className="hf-pill-count">{approvals.length}</span>
                  {selectedBenchmark === 'ALL' && activeFiltersCount > 0 && <span className="hf-pill-x">✕</span>}
                </button>

                {availableBenchmarks.map((bName) => {
                  const count = approvals.filter((a) =>
                    (a.evaluations || []).some((e) => e.eval_type === bName)
                  ).length;
                  const isSelected = selectedBenchmark === bName;
                  const displayName = bName
                    .replace(/-/g, ' ')
                    .replace(/\b\w/g, (l) => l.toUpperCase());

                  return (
                    <button
                      key={bName}
                      className={`hf-pill ${isSelected ? 'selected' : ''}`}
                      onClick={() => setSelectedBenchmark(isSelected ? 'ALL' : bName)}
                    >
                      <Sparkles size={12} className="hf-pill-symbol text-cyan" />
                      <span className="hf-pill-label" title={bName}>{displayName}</span>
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
          {/* Authentic Header matching TrainingRunsPage & ProjectsPage */}
          <div className="hf-projects-header">
            <div className="hf-projects-header-left">
              <div className="hf-projects-title-group">
                <h1 className="hf-projects-title">Gate</h1>
                <span className="hf-projects-count">
                  {(activeFiltersCount > 0 ? filteredApprovals.length : approvals.length).toLocaleString()}
                </span>
              </div>

              {/* Filter By Name Search Input */}
              <div className="hf-filter-by-name-wrap">
                <Search size={14} className="hf-filter-search-icon" />
                <input
                  type="text"
                  className="hf-filter-by-name-input"
                  placeholder="Filter by model or requester..."
                  value={internalSearch}
                  onChange={(e) => setInternalSearch(e.target.value)}
                  id="input-filter-approvals-hf"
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
                  id="select-sort-approvals"
                >
                  <option value="recent">⇅ Sort: Recently Requested</option>
                  <option value="name">⇅ Sort: Model Name (A-Z)</option>
                  <option value="accuracy">⇅ Sort: Highest Accuracy</option>
                  <option value="decision">⇅ Sort: Governance Decision</option>
                </select>
              </div>

              {/* View Mode Toggle (Grid / Table) */}
              <div className="view-mode-toggle">
                <button
                  className={`btn-icon ${viewMode === 'grid' ? 'active' : ''}`}
                  onClick={() => setViewMode('grid')}
                  title="Grid view"
                  id="btn-approvals-view-grid"
                >
                  <Grid size={15} />
                </button>
                <button
                  className={`btn-icon ${viewMode === 'table' ? 'active' : ''}`}
                  onClick={() => setViewMode('table')}
                  title="Table view"
                  id="btn-approvals-view-table"
                >
                  <List size={15} />
                </button>
              </div>

              {/* Mobile Sidebar Toggle */}
              <button
                className="mobile-sidebar-toggle"
                onClick={() => setIsMobileSidebarOpen(!isMobileSidebarOpen)}
                title="Filters"
                id="btn-toggle-mobile-sidebar-gate"
              >
                <SlidersHorizontal size={14} />
                <span>Filters</span>
              </button>

              {/* Code Snippets Button */}
              <button
                type="button"
                className="btn btn-secondary"
                style={{
                  height: '36px',
                  borderRadius: '9999px',
                  padding: '0 0.95rem',
                  fontSize: '0.8rem',
                  display: 'inline-flex',
                  alignItems: 'center',
                  gap: '0.4rem',
                  cursor: 'pointer',
                }}
                onClick={() => setIsEvalScriptModalOpen(true)}
                id="btn-eval-script-modal"
              >
                <Code2 size={15} style={{ color: '#38bdf8' }} />
                <span>Code Snippets</span>
              </button>
            </div>
          </div>

          {/* Active Filters Ribbon */}
          {activeFiltersCount > 0 && (
            <div className="hf-active-filters-bar">
              {selectedDecision !== 'ALL' && (
                <span className="active-filter-badge">
                  <span>Decision: {selectedDecision}</span>
                  <button onClick={() => setSelectedDecision('ALL')}>✕</button>
                </span>
              )}

              {selectedStage !== 'ALL' && (
                <span className="active-filter-badge">
                  <span>Stage: {selectedStage}</span>
                  <button onClick={() => setSelectedStage('ALL')}>✕</button>
                </span>
              )}

              {selectedBenchmark !== 'ALL' && (
                <span className="active-filter-badge">
                  <span>Benchmark: {selectedBenchmark}</span>
                  <button onClick={() => setSelectedBenchmark('ALL')}>✕</button>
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
              <p>Synchronizing enterprise quality gate &amp; governance records...</p>
            </div>
          ) : sortedApprovals.length === 0 ? (
            <div className="empty-catalog-state glass-panel">
              <ShieldCheck size={44} className="empty-icon" />
              {approvals.length === 0 ? (
                <>
                  <h3>No quality gate records registered yet</h3>
                  <p>Run your automated benchmark suite and submit your model for enterprise governance compliance.</p>
                  <button
                    className="btn btn-secondary"
                    onClick={() => setIsEvalScriptModalOpen(true)}
                    style={{ marginTop: '0.8rem', display: 'inline-flex', alignItems: 'center', gap: '0.4rem' }}
                  >
                    <Code2 size={15} style={{ color: '#38bdf8' }} />
                    <span>View Evaluation Code Snippets</span>
                  </button>
                </>
              ) : (
                <>
                  <h3>No quality gate records matching criteria</h3>
                  <p>Try resetting decision and lifecycle filters or widening your search query.</p>
                  <button className="btn btn-secondary" onClick={resetAllFilters}>
                    Reset All Filters
                  </button>
                </>
              )}
            </div>
          ) : viewMode === 'grid' ? (
            <div className="hf-models-grid">
              {sortedApprovals.map((appr) => {
                const firstEval = appr.evaluations && appr.evaluations[0];
                const isEvaluatedPassed = firstEval ? firstEval.status === 'PASSED' : false;
                const relativeTime = getRelativeTime(appr.created_at);

                return (
                  <div
                    key={appr.id}
                    className="hf-model-card hf-project-card"
                    id={`approval-card-${appr.id}`}
                    onClick={() => setSelectedApprovalForDrawer(appr)}
                    style={{ cursor: 'pointer' }}
                  >
                    {/* Top Row: Avatar + Name + Badges */}
                    <div className="hf-card-top-row">
                      <div
                        className="hf-card-avatar"
                        style={{
                          background:
                            appr.decision === 'APPROVED'
                              ? 'linear-gradient(135deg, #10b981, #06b6d4)'
                              : appr.decision === 'REJECTED'
                              ? 'linear-gradient(135deg, #ef4444, #f43f5e)'
                              : 'linear-gradient(135deg, #f59e0b, #eab308)',
                          boxShadow:
                            appr.decision === 'APPROVED'
                              ? '0 0 10px rgba(16, 185, 129, 0.35)'
                              : appr.decision === 'REJECTED'
                              ? '0 0 10px rgba(239, 68, 68, 0.35)'
                              : '0 0 10px rgba(245, 158, 11, 0.35)',
                        }}
                      >
                        <ShieldCheck size={14} color="#ffffff" />
                      </div>

                      <div style={{ display: 'flex', alignItems: 'center', gap: '0.45rem', overflow: 'hidden' }}>
                        <span
                          className="hf-card-model-name"
                          title={appr.model_name}
                          onClick={(e) => {
                            if (appr.model_id) {
                              e.stopPropagation();
                              onSelectModel?.(appr.model_id);
                            }
                          }}
                        >
                          {appr.model_name}
                        </span>
                        <span
                          style={{
                            fontFamily: 'var(--font-mono)',
                            fontSize: '0.7rem',
                            background: 'rgba(56, 189, 248, 0.1)',
                            color: '#38bdf8',
                            padding: '0.1rem 0.4rem',
                            borderRadius: '4px',
                            border: '1px solid rgba(56, 189, 248, 0.25)',
                            fontWeight: 600,
                            flexShrink: 0,
                          }}
                        >
                          v{appr.version_tag?.replace(/^v/, '')}
                        </span>
                      </div>

                      <div style={{ marginLeft: 'auto', display: 'flex', gap: '0.35rem', alignItems: 'center', flexShrink: 0 }}>
                        <span className={`badge ${getStageClass(appr.current_lifecycle_state)}`} style={{ fontSize: '0.7rem' }}>
                          {appr.current_lifecycle_state || 'PENDING'}
                        </span>
                        <span
                          className={`badge ${
                            appr.decision === 'APPROVED'
                              ? 'badge-decision-approved'
                              : appr.decision === 'REJECTED'
                              ? 'badge-decision-rejected'
                              : 'badge-decision-pending'
                          }`}
                          style={{ fontSize: '0.7rem' }}
                        >
                          {appr.decision}
                        </span>
                      </div>
                    </div>

                    {/* Subtitle Lineage */}
                    <p className="hf-project-desc" style={{ fontSize: '0.8rem', color: 'var(--text-secondary)', margin: '0.15rem 0' }}>
                      {appr.project_name && (
                        <>
                          <strong style={{ color: '#818cf8' }}>Project:</strong> {appr.project_name}
                          <span style={{ margin: '0 0.4rem', color: 'var(--text-muted)' }}>•</span>
                        </>
                      )}
                      <strong style={{ color: 'var(--text-primary)' }}>Framework:</strong> {appr.framework || 'PyTorch'}
                      <span style={{ margin: '0 0.4rem', color: 'var(--text-muted)' }}>•</span>
                      <strong style={{ color: '#0284c7' }}>Benchmark:</strong>{' '}
                      {firstEval?.eval_type?.replace(/-/g, ' ') || 'Evaluation Suite'}
                    </p>

                    {/* Unified Benchmark & Compliance Telemetry Strip */}
                    <div
                      className="approval-telemetry-strip"
                      style={{
                        padding: '0.55rem 0.75rem',
                        borderRadius: '8px',
                        display: 'flex',
                        flexDirection: 'column',
                        gap: '0.35rem',
                      }}
                    >
                      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', fontSize: '0.75rem' }}>
                        <span style={{ color: 'var(--text-secondary)', display: 'flex', alignItems: 'center', gap: '0.35rem' }}>
                          <ShieldCheck size={13} style={{ color: isEvaluatedPassed ? '#10b981' : '#f59e0b' }} />
                          <span>Benchmark Quality Gate:</span>
                        </span>
                        <span
                          style={{
                            fontSize: '0.72rem',
                            fontWeight: 700,
                            color: isEvaluatedPassed ? '#059669' : '#d97706',
                            display: 'inline-flex',
                            alignItems: 'center',
                            gap: '0.25rem',
                          }}
                        >
                          {firstEval ? firstEval.status : 'PENDING'}
                        </span>
                      </div>

                      {/* Metric values row */}
                      <div style={{ display: 'flex', alignItems: 'center', gap: '0.65rem', fontSize: '0.75rem', flexWrap: 'wrap' }}>
                        {firstEval && firstEval.metrics ? (
                          <>
                            {firstEval.metrics.accuracy !== undefined && (
                              <span>
                                Acc: <strong style={{ color: '#059669', fontFamily: 'var(--font-mono)' }}>{(Number(firstEval.metrics.accuracy) * 100).toFixed(1)}%</strong>
                              </span>
                            )}
                            {firstEval.metrics.f1_score !== undefined && (
                              <>
                                <span style={{ color: 'var(--border-strong)' }}>•</span>
                                <span>
                                  F1: <strong style={{ color: '#0284c7', fontFamily: 'var(--font-mono)' }}>{(Number(firstEval.metrics.f1_score) * 100).toFixed(1)}%</strong>
                                </span>
                              </>
                            )}
                            {firstEval.metrics.safety_score !== undefined && (
                              <>
                                <span style={{ color: 'var(--border-strong)' }}>•</span>
                                <span>
                                  Safety: <strong style={{ color: '#059669', fontFamily: 'var(--font-mono)' }}>{(Number(firstEval.metrics.safety_score) * 100).toFixed(1)}%</strong>
                                </span>
                              </>
                            )}
                            {firstEval.metrics.cer !== undefined && (
                              <>
                                <span style={{ color: 'var(--border-strong)' }}>•</span>
                                <span>
                                  CER: <strong style={{ color: '#0284c7', fontFamily: 'var(--font-mono)' }}>{(Number(firstEval.metrics.cer) * 100).toFixed(2)}%</strong>
                                </span>
                              </>
                            )}
                            {firstEval.metrics.wer !== undefined && (
                              <>
                                <span style={{ color: 'var(--border-strong)' }}>•</span>
                                <span>
                                  WER: <strong style={{ color: '#0284c7', fontFamily: 'var(--font-mono)' }}>{(Number(firstEval.metrics.wer) * 100).toFixed(2)}%</strong>
                                </span>
                              </>
                            )}
                            {firstEval.metrics.perplexity !== undefined && (
                              <>
                                <span style={{ color: 'var(--border-strong)' }}>•</span>
                                <span>
                                  PPL: <strong style={{ color: '#6366f1', fontFamily: 'var(--font-mono)' }}>{Number(firstEval.metrics.perplexity).toFixed(2)}</strong>
                                </span>
                              </>
                            )}
                            {firstEval.metrics.bleu_score !== undefined && (
                              <>
                                <span style={{ color: 'var(--border-strong)' }}>•</span>
                                <span>
                                  BLEU: <strong style={{ color: '#d97706', fontFamily: 'var(--font-mono)' }}>{Number(firstEval.metrics.bleu_score).toFixed(1)}</strong>
                                </span>
                              </>
                            )}
                            {firstEval.metrics.inference_latency_ms !== undefined && (
                              <>
                                <span style={{ color: 'var(--border-strong)' }}>•</span>
                                <span style={{ color: 'var(--text-secondary)' }}>
                                  Latency: <strong style={{ color: 'var(--text-primary)', fontFamily: 'var(--font-mono)' }}>{firstEval.metrics.inference_latency_ms}ms</strong>
                                </span>
                              </>
                            )}
                          </>
                        ) : (
                          <span style={{ color: 'var(--text-muted)' }}>No benchmark metrics recorded yet.</span>
                        )}
                      </div>
                    </div>

                    {/* Review Rationale / Notes Quote */}
                    <div
                      className="approval-rationale-box"
                      style={{
                        fontSize: '0.76rem',
                        lineHeight: 1.45,
                        padding: '0.45rem 0.65rem',
                        borderRadius: '6px',
                        display: 'flex',
                        gap: '0.4rem',
                        alignItems: 'flex-start',
                      }}
                    >
                      <span style={{ color: 'var(--text-muted)', fontSize: '0.85rem', flexShrink: 0 }}>💬</span>
                      <span style={{ overflow: 'hidden', textOverflow: 'ellipsis', display: '-webkit-box', WebkitLineClamp: 2, WebkitBoxOrient: 'vertical' }}>
                        {appr.decision_notes || 'Pending formal review criteria sign-off.'}
                      </span>
                    </div>

                    {/* Bottom Row: Metadata & Actions */}
                    <div
                      className="hf-card-bottom-row"
                      style={{
                        marginTop: 'auto',
                        paddingTop: '0.5rem',
                        borderTop: '1px solid var(--border-subtle)',
                        display: 'flex',
                        alignItems: 'center',
                        justifyContent: 'space-between',
                        fontSize: '0.75rem',
                      }}
                    >
                      <div style={{ display: 'flex', alignItems: 'center', gap: '0.35rem' }}>
                        <span>
                          {appr.decision === 'PENDING' ? 'Requested by' : 'Decided by'}:{' '}
                          <strong style={{ color: 'var(--text-primary)' }}>
                            {appr.decision === 'PENDING'
                              ? appr.requested_by_name?.split(' ')[0] || 'Engineering'
                              : appr.approver_name?.split(' ')[0] || 'Admin'}
                          </strong>
                        </span>
                        <span className="hf-meta-sep">•</span>
                        <span className="hf-card-meta-time">{relativeTime}</span>
                      </div>

                      <div style={{ display: 'flex', gap: '0.4rem', alignItems: 'center' }}>
                        {appr.decision === 'PENDING' && (
                          <button
                            className="btn btn-primary"
                            style={{ padding: '0.3rem 0.7rem', fontSize: '0.74rem', gap: '0.3rem' }}
                            onClick={(e) => {
                              e.stopPropagation();
                              setDecidingApproval(appr);
                              setDecisionChoice('APPROVED');
                              setDecisionNotes('');
                              setIsDecideModalOpen(true);
                            }}
                          >
                            <ShieldCheck size={13} />
                            <span>Decide</span>
                          </button>
                        )}

                        {appr.decision === 'APPROVED' && appr.current_lifecycle_state === 'APPROVED' && (
                          <button
                            className="btn btn-primary"
                            style={{
                              padding: '0.3rem 0.7rem',
                              fontSize: '0.74rem',
                              gap: '0.3rem',
                              background: 'linear-gradient(135deg, #10b981, #06b6d4)',
                            }}
                            onClick={(e) => {
                              e.stopPropagation();
                              setPromotingApproval(appr);
                              setPromoteStage('DEPLOYED');
                              setPromoteNotes('');
                              setIsPromoteModalOpen(true);
                            }}
                          >
                            <Rocket size={13} />
                            <span>Promote</span>
                          </button>
                        )}

                        {(appr.current_lifecycle_state === 'RELEASED' || appr.current_lifecycle_state === 'DEPLOYED') && (
                          <span className="badge badge-status-completed" style={{ gap: '0.25rem', fontSize: '0.68rem' }}>
                            <Globe size={11} />
                            <span>PROMOTED</span>
                          </span>
                        )}

                        {appr.decision === 'REJECTED' && (
                          <span className="badge badge-decision-rejected" style={{ gap: '0.25rem', fontSize: '0.68rem' }}>
                            <XCircle size={11} />
                            <span>BLOCKED</span>
                          </span>
                        )}

                        <div
                          style={{
                            display: 'flex',
                            alignItems: 'center',
                            gap: '0.25rem',
                            color: '#38bdf8',
                            fontWeight: 500,
                            fontSize: '0.74rem',
                            cursor: 'pointer',
                            marginLeft: '0.2rem',
                          }}
                        >
                          <span>Inspect</span>
                          <ArrowRight size={12} />
                        </div>
                      </div>
                    </div>
                  </div>
                );
              })}
            </div>
          ) : (
            /* Table View matching TrainingRunsPage style */
            <div className="glass-panel" style={{ overflowX: 'auto', borderRadius: '10px', border: '1px solid rgba(255, 255, 255, 0.08)' }}>
              <table className="custom-table" style={{ width: '100%', borderCollapse: 'collapse' }}>
                <thead>
                  <tr>
                    <th>Model &amp; Version</th>
                    <th>Stage</th>
                    <th>Evaluation Gate</th>
                    <th>Decision</th>
                    <th>Requester</th>
                    <th>Approver / Date</th>
                    <th style={{ textAlign: 'right' }}>Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {sortedApprovals.map((appr) => {
                    const firstEval = appr.evaluations && appr.evaluations[0];
                    return (
                      <tr key={appr.id}>
                        <td>
                          <div style={{ fontWeight: 600, color: 'var(--text-primary)' }}>{appr.model_name}</div>
                          <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)', fontFamily: 'var(--font-mono)' }}>
                            {appr.project_name ? `${appr.project_name} • ` : ''}{appr.version_tag} • {appr.framework || 'PyTorch'}
                          </div>
                        </td>
                        <td>
                          <span className={`badge ${getStageClass(appr.current_lifecycle_state)}`}>
                            {appr.current_lifecycle_state}
                          </span>
                        </td>
                        <td>
                          {firstEval ? (
                            <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
                              <span className={`badge ${firstEval.status === 'PASSED' ? 'badge-eval-passed' : 'badge-eval-failed'}`}>
                                {firstEval.status}
                              </span>
                              <button
                                className="btn btn-secondary"
                                style={{ padding: '0.2rem 0.5rem', fontSize: '0.72rem' }}
                                onClick={() => setSelectedApprovalForDrawer(appr)}
                              >
                                Details
                              </button>
                            </div>
                          ) : (
                            <span className="badge badge-status-pending">Untested</span>
                          )}
                        </td>
                        <td>
                          <span className={`badge ${
                            appr.decision === 'APPROVED'
                              ? 'badge-decision-approved'
                              : appr.decision === 'REJECTED'
                              ? 'badge-decision-rejected'
                              : 'badge-decision-pending'
                          }`}>
                            {appr.decision}
                          </span>
                        </td>
                        <td>
                          <span style={{ fontSize: '0.8rem', color: 'var(--text-secondary)' }}>{appr.requested_by_name || 'ML Engineer'}</span>
                        </td>
                        <td>
                          {appr.approver_name ? (
                            <div>
                              <div style={{ fontSize: '0.8rem', fontWeight: 500, color: 'var(--text-primary)' }}>{appr.approver_name}</div>
                              <div style={{ fontSize: '0.72rem', color: 'var(--text-muted)' }}>
                                {appr.decided_at?.split('T')[0]}
                              </div>
                            </div>
                          ) : (
                            <span style={{ color: 'var(--text-muted)', fontSize: '0.78rem' }}>Pending</span>
                          )}
                        </td>
                        <td style={{ textAlign: 'right' }}>
                          <div style={{ display: 'inline-flex', gap: '0.4rem', alignItems: 'center' }}>
                            {appr.decision === 'PENDING' && (
                              <button
                                className="btn btn-primary"
                                style={{ padding: '0.25rem 0.65rem', fontSize: '0.75rem' }}
                                onClick={() => {
                                  setDecidingApproval(appr);
                                  setDecisionChoice('APPROVED');
                                  setDecisionNotes('');
                                  setIsDecideModalOpen(true);
                                }}
                              >
                                Decide
                              </button>
                            )}
                            {appr.decision === 'APPROVED' && appr.current_lifecycle_state === 'APPROVED' && (
                              <button
                                className="btn btn-primary"
                                style={{ padding: '0.25rem 0.65rem', fontSize: '0.75rem', background: 'linear-gradient(135deg, #10b981, #06b6d4)' }}
                                onClick={() => {
                                  setPromotingApproval(appr);
                                  setPromoteStage('DEPLOYED');
                                  setPromoteNotes('');
                                  setIsPromoteModalOpen(true);
                                }}
                              >
                                Promote
                              </button>
                            )}
                            <button
                              className="btn btn-secondary"
                              style={{ padding: '0.25rem 0.55rem', fontSize: '0.75rem' }}
                              onClick={() => setSelectedApprovalForDrawer(appr)}
                            >
                              Inspect
                            </button>
                          </div>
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

      {/* =================================================================== */}
      {/* DRAWER: BENCHMARK QUALITY GATE INSPECTION                           */}
      {/* =================================================================== */}
      {selectedApprovalForDrawer && (
        <div className="drawer-backdrop" onClick={() => setSelectedApprovalForDrawer(null)}>
          <div className="drawer-panel glass-panel" onClick={(e) => e.stopPropagation()}>
            <div className="drawer-header">
              <div>
                <div className="drawer-title" style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
                  <ShieldCheck size={20} style={{ color: '#38bdf8' }} />
                  <span>Quality Gate &amp; Compliance Audit</span>
                </div>
                <div style={{ fontSize: '0.78rem', color: '#94a3b8', marginTop: '0.2rem' }}>
                  {selectedApprovalForDrawer.project_name ? `${selectedApprovalForDrawer.project_name} • ` : ''}{selectedApprovalForDrawer.model_name} • {selectedApprovalForDrawer.version_tag}
                </div>
              </div>
              <button className="btn-icon" onClick={() => setSelectedApprovalForDrawer(null)}>
                <X size={18} />
              </button>
            </div>

            <div className="drawer-body" style={{ display: 'flex', flexDirection: 'column', gap: '1.25rem' }}>
              {/* Decision Summary Banner */}
              <div
                className={`decision-summary-banner decision-${selectedApprovalForDrawer.decision?.toLowerCase() || 'pending'}`}
              >
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                  <div className="decision-title" style={{
                    fontWeight: 700,
                    fontSize: '0.9rem',
                  }}>
                    {selectedApprovalForDrawer.decision}
                  </div>
                  <span className={`badge ${getStageClass(selectedApprovalForDrawer.current_lifecycle_state)}`}>
                    Stage: {selectedApprovalForDrawer.current_lifecycle_state}
                  </span>
                </div>
                <p className="decision-summary-notes">
                  {selectedApprovalForDrawer.decision_notes || 'No governance review notes attached.'}
                </p>
              </div>

              {/* Evaluations & Benchmarks */}
              <div>
                <h4 style={{ fontSize: '0.85rem', color: 'var(--text-muted)', fontWeight: 600, textTransform: 'uppercase', letterSpacing: '0.04em', margin: '0 0 0.65rem 0' }}>
                  Automated Quality Benchmark Suite
                </h4>

                {selectedApprovalForDrawer.evaluations && selectedApprovalForDrawer.evaluations.length > 0 ? (
                  selectedApprovalForDrawer.evaluations.map((ev: Evaluation) => (
                    <div
                      key={ev.id}
                      className="drawer-benchmark-card"
                    >
                      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start' }}>
                        <div>
                          <div style={{ fontWeight: 600, color: 'var(--text-primary)', fontSize: '0.88rem' }}>
                            {ev.eval_type}
                          </div>
                          <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)', marginTop: '0.15rem' }}>
                            Benchmark Dataset: <strong style={{ color: 'var(--accent-cyan)' }}>{ev.dataset_name || 'persian-ocr-training-corpus'}</strong> ({ev.dataset_version_tag || 'v1.0.0'})
                          </div>
                        </div>
                        <span className={`badge ${ev.status === 'PASSED' ? 'badge-eval-passed' : 'badge-eval-failed'}`}>
                          {ev.status}
                        </span>
                      </div>

                      {/* Threshold Comparison Table */}
                      <table style={{ width: '100%', fontSize: '0.82rem', borderCollapse: 'collapse', marginTop: '0.75rem' }}>
                        <thead>
                          <tr style={{ color: 'var(--text-muted)', borderBottom: '1px solid var(--border-subtle)' }}>
                            <th style={{ textAlign: 'left', padding: '0.45rem 0' }}>Metric Name</th>
                            <th style={{ textAlign: 'center', padding: '0.45rem 0' }}>Threshold Rule</th>
                            <th style={{ textAlign: 'center', padding: '0.45rem 0' }}>Measured Result</th>
                            <th style={{ textAlign: 'right', padding: '0.45rem 0' }}>Gate Status</th>
                          </tr>
                        </thead>
                        <tbody>
                          {Object.entries(ev.metrics || {}).map(([metricKey, metricVal]) => {
                            const thr = (ev.thresholds || {})[metricKey];
                            let thrText = 'N/A';
                            let isPass = true;

                            if (typeof thr === 'object' && thr !== null) {
                              if ('min' in thr && thr.min !== undefined) {
                                thrText = `≥ ${thr.min}`;
                                if (typeof metricVal === 'number') isPass = metricVal >= thr.min;
                              } else if ('max' in thr && thr.max !== undefined) {
                                thrText = `≤ ${thr.max}`;
                                if (typeof metricVal === 'number') isPass = metricVal <= thr.max;
                              }
                            } else if (typeof thr === 'number') {
                              thrText = `≥ ${thr}`;
                              if (typeof metricVal === 'number') isPass = metricVal >= thr;
                            }

                            return (
                              <tr key={metricKey} style={{ borderBottom: '1px solid var(--border-subtle)' }}>
                                <td style={{ padding: '0.55rem 0', fontWeight: 600, fontFamily: 'var(--font-mono)', color: 'var(--text-primary)' }}>
                                  {metricKey}
                                </td>
                                <td style={{ padding: '0.55rem 0', textAlign: 'center', color: 'var(--text-secondary)' }}>
                                  {thrText}
                                </td>
                                <td style={{ padding: '0.55rem 0', textAlign: 'center', fontWeight: 700, color: 'var(--accent-cyan)', fontFamily: 'var(--font-mono)' }}>
                                  {typeof metricVal === 'number'
                                    ? (metricVal < 1 && metricVal > 0 && (metricKey.includes('acc') || metricKey.includes('cer') || metricKey.includes('wer'))
                                      ? (metricVal * 100).toFixed(2) + '%'
                                      : metricVal.toFixed(2))
                                    : String(metricVal)}
                                </td>
                                <td style={{ padding: '0.55rem 0', textAlign: 'right' }}>
                                  <span className={isPass ? 'threshold-pass-chip' : 'threshold-fail-chip'}>
                                    {isPass ? 'SATISFIED' : 'BREACH'}
                                  </span>
                                </td>
                              </tr>
                            );
                          })}
                        </tbody>
                      </table>
                    </div>
                  ))
                ) : (
                  <p style={{ fontSize: '0.82rem', color: 'var(--text-muted)' }}>No benchmark evaluations attached to this model version.</p>
                )}
              </div>

              {/* Lifecycle Audit Trail */}
              <div>
                <h4 style={{ fontSize: '0.85rem', color: 'var(--text-muted)', fontWeight: 600, textTransform: 'uppercase', letterSpacing: '0.04em', margin: '0 0 0.65rem 0' }}>
                  Governance Audit Trail
                </h4>
                <div style={{ display: 'flex', flexDirection: 'column', gap: '0.65rem' }}>
                  <div style={{ display: 'flex', gap: '0.75rem', alignItems: 'flex-start' }}>
                    <div style={{ width: '10px', height: '10px', borderRadius: '50%', background: '#10b981', marginTop: '0.35rem', flexShrink: 0, boxShadow: '0 0 6px rgba(16, 185, 129, 0.6)' }} />
                    <div style={{ fontSize: '0.82rem' }}>
                      <div style={{ fontWeight: 600, color: 'var(--text-primary)' }}>1. Model Training Completed</div>
                      <div style={{ color: 'var(--text-muted)', fontSize: '0.75rem' }}>Weights committed and registered to sovereign registry</div>
                    </div>
                  </div>

                  <div style={{ display: 'flex', gap: '0.75rem', alignItems: 'flex-start' }}>
                    <div style={{ width: '10px', height: '10px', borderRadius: '50%', background: 'var(--accent-cyan)', marginTop: '0.35rem', flexShrink: 0, boxShadow: '0 0 6px rgba(56, 189, 248, 0.6)' }} />
                    <div style={{ fontSize: '0.82rem' }}>
                      <div style={{ fontWeight: 600, color: 'var(--text-primary)' }}>2. Quality Gate Evaluation Run</div>
                      <div style={{ color: 'var(--text-muted)', fontSize: '0.75rem' }}>Automated test suite completed and threshold rules validated</div>
                    </div>
                  </div>

                  <div style={{ display: 'flex', gap: '0.75rem', alignItems: 'flex-start' }}>
                    <div style={{ width: '10px', height: '10px', borderRadius: '50%', background: '#10b981', marginTop: '0.35rem', flexShrink: 0, boxShadow: '0 0 6px rgba(52, 211, 153, 0.6)' }} />
                    <div style={{ fontSize: '0.82rem' }}>
                      <div style={{ fontWeight: 600, color: 'var(--text-primary)' }}>3. Formal Review Request Submitted</div>
                      <div style={{ color: 'var(--text-muted)', fontSize: '0.75rem' }}>
                        Requested by: {selectedApprovalForDrawer.requested_by_name || 'Engineering Lead'} ({selectedApprovalForDrawer.created_at ? selectedApprovalForDrawer.created_at.split('T')[0] : 'N/A'})
                      </div>
                    </div>
                  </div>

                  {selectedApprovalForDrawer.decision !== 'PENDING' && (
                    <div style={{ display: 'flex', gap: '0.75rem', alignItems: 'flex-start' }}>
                      <div style={{
                        width: '10px',
                        height: '10px',
                        borderRadius: '50%',
                        background: selectedApprovalForDrawer.decision === 'APPROVED' ? '#10b981' : '#ef4444',
                        marginTop: '0.35rem',
                        flexShrink: 0,
                        boxShadow: selectedApprovalForDrawer.decision === 'APPROVED' ? '0 0 6px rgba(52, 211, 153, 0.6)' : '0 0 6px rgba(239, 68, 68, 0.6)',
                      }} />
                      <div style={{ fontSize: '0.82rem' }}>
                        <div style={{ fontWeight: 600, color: selectedApprovalForDrawer.decision === 'APPROVED' ? 'var(--accent-emerald, #10b981)' : 'var(--accent-rose, #ef4444)' }}>
                          4. Authorized Decision: {selectedApprovalForDrawer.decision}
                        </div>
                        <div style={{ color: 'var(--text-muted)', fontSize: '0.75rem' }}>
                          Decided by: {selectedApprovalForDrawer.approver_name} ({selectedApprovalForDrawer.decided_at?.split('T')[0]})
                        </div>
                      </div>
                    </div>
                  )}

                  {(selectedApprovalForDrawer.current_lifecycle_state === 'RELEASED' || selectedApprovalForDrawer.current_lifecycle_state === 'DEPLOYED') && (
                    <div style={{ display: 'flex', gap: '0.75rem', alignItems: 'flex-start' }}>
                      <div style={{ width: '10px', height: '10px', borderRadius: '50%', background: '#6366f1', marginTop: '0.35rem', flexShrink: 0, boxShadow: '0 0 6px rgba(129, 140, 248, 0.6)' }} />
                      <div style={{ fontSize: '0.82rem' }}>
                        <div style={{ fontWeight: 600, color: 'var(--accent-indigo, #6366f1)' }}>5. Promoted to {selectedApprovalForDrawer.current_lifecycle_state}</div>
                        <div style={{ color: 'var(--text-muted)', fontSize: '0.75rem' }}>Official sovereign release checkpoint recorded</div>
                      </div>
                    </div>
                  )}
                </div>
              </div>
            </div>

            <div className="drawer-footer">
              <button
                className="btn btn-secondary"
                style={{ width: '100%' }}
                onClick={() => setSelectedApprovalForDrawer(null)}
              >
                Close Audit Inspection
              </button>
            </div>
          </div>
        </div>
      )}

      {/* =================================================================== */}
      {/* MODAL: DECIDE APPROVAL                                              */}
      {/* =================================================================== */}
      {isDecideModalOpen && decidingApproval && (
        <div className="modal-backdrop" onClick={() => setIsDecideModalOpen(false)}>
          <div
            className="modal-content glass-panel"
            onClick={(e) => e.stopPropagation()}
            style={{ maxWidth: '540px' }}
          >
            <div className="modal-header">
              <div style={{ display: 'flex', alignItems: 'center', gap: '0.65rem' }}>
                <div
                  style={{
                    width: '36px',
                    height: '36px',
                    borderRadius: '10px',
                    background: 'rgba(16, 185, 129, 0.15)',
                    border: '1px solid rgba(16, 185, 129, 0.35)',
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'center',
                    color: '#10b981',
                  }}
                >
                  <ShieldCheck size={18} />
                </div>
                <div>
                  <h3 style={{ margin: 0, fontSize: '1.2rem', color: '#f8fafc', fontWeight: 700 }}>
                    Execute Governance Decision
                  </h3>
                  <div style={{ fontSize: '0.78rem', color: '#94a3b8' }}>
                    {decidingApproval.model_name} • {decidingApproval.version_tag}
                  </div>
                </div>
              </div>
              <button className="btn-icon" onClick={() => setIsDecideModalOpen(false)}>
                <X size={18} />
              </button>
            </div>

            <form onSubmit={handleDecideSubmit}>
              <div className="modal-body" style={{ display: 'flex', flexDirection: 'column', gap: '1.15rem' }}>
                <div className="modal-info-box">
                  <div style={{ fontSize: '0.72rem', color: 'var(--text-muted)', fontWeight: 700, textTransform: 'uppercase' }}>QUALITY BENCHMARK STATUS</div>
                  <div style={{ fontSize: '0.88rem', fontWeight: 600, color: 'var(--accent-emerald, #10b981)', marginTop: '0.2rem', display: 'flex', alignItems: 'center', gap: '0.4rem' }}>
                    <CheckCircle size={15} />
                    <span>Evaluation Thresholds Passed</span>
                  </div>
                  <p style={{ fontSize: '0.78rem', color: 'var(--text-muted)', marginTop: '0.25rem', margin: 0 }}>
                    Automated benchmarks completed with zero threshold violations. Approved release weights will be frozen immutably.
                  </p>
                </div>

                {/* Decision Choice */}
                <div className="input-group">
                  <label className="input-label" style={{ fontWeight: 600 }}>Governance Decision <span className="required-star">*</span></label>
                  <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '0.75rem', marginTop: '0.25rem' }}>
                    <label
                      className={`decision-option-label ${decisionChoice === 'APPROVED' ? 'selected-approved' : ''}`}
                    >
                      <input
                        type="radio"
                        name="decision"
                        value="APPROVED"
                        checked={decisionChoice === 'APPROVED'}
                        onChange={() => setDecisionChoice('APPROVED')}
                      />
                      <div>
                        <div style={{ fontWeight: 700, color: '#10b981', fontSize: '0.85rem' }}>APPROVE RELEASE</div>
                        <div style={{ fontSize: '0.72rem', color: 'var(--text-muted)' }}>Authorize promotion</div>
                      </div>
                    </label>

                    <label
                      className={`decision-option-label ${decisionChoice === 'REJECTED' ? 'selected-rejected' : ''}`}
                    >
                      <input
                        type="radio"
                        name="decision"
                        value="REJECTED"
                        checked={decisionChoice === 'REJECTED'}
                        onChange={() => setDecisionChoice('REJECTED')}
                      />
                      <div>
                        <div style={{ fontWeight: 700, color: '#ef4444', fontSize: '0.85rem' }}>REJECT &amp; BLOCK</div>
                        <div style={{ fontSize: '0.72rem', color: 'var(--text-muted)' }}>Block promotion</div>
                      </div>
                    </label>
                  </div>
                </div>

                <div className="input-group">
                  <label className="input-label" htmlFor="input-decision-notes">Approver Rationale &amp; Notes <span className="required-star">*</span></label>
                  <textarea
                    id="input-decision-notes"
                    className="input-field"
                    rows={3}
                    placeholder="Enter compliance justifications, audit notes, or rejection rationale..."
                    value={decisionNotes}
                    onChange={(e) => setDecisionNotes(e.target.value)}
                    required
                  />
                </div>
              </div>

              <div className="modal-footer" style={{ borderTop: '1px solid var(--border-subtle)', paddingTop: '1rem' }}>
                <button
                  type="button"
                  className="btn btn-secondary"
                  onClick={() => setIsDecideModalOpen(false)}
                  disabled={isSubmitting}
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  className={`btn ${decisionChoice === 'APPROVED' ? 'btn-primary' : 'btn-danger'}`}
                  disabled={isSubmitting}
                >
                  {isSubmitting ? 'Recording Decision...' : `Confirm ${decisionChoice}`}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* =================================================================== */}
      {/* MODAL: PROMOTE TO PRODUCTION                                        */}
      {/* =================================================================== */}
      {isPromoteModalOpen && promotingApproval && (
        <div className="modal-backdrop" onClick={() => setIsPromoteModalOpen(false)}>
          <div
            className="modal-content glass-panel"
            onClick={(e) => e.stopPropagation()}
            style={{ maxWidth: '560px' }}
          >
            <div className="modal-header">
              <div style={{ display: 'flex', alignItems: 'center', gap: '0.65rem' }}>
                <div
                  style={{
                    width: '36px',
                    height: '36px',
                    borderRadius: '10px',
                    background: 'rgba(56, 189, 248, 0.15)',
                    border: '1px solid rgba(56, 189, 248, 0.35)',
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'center',
                    color: '#38bdf8',
                  }}
                >
                  <Rocket size={18} />
                </div>
                <div>
                  <h3 style={{ margin: 0, fontSize: '1.2rem', color: 'var(--text-primary)', fontWeight: 700 }}>
                    Promote Approved Model
                  </h3>
                  <div style={{ fontSize: '0.78rem', color: 'var(--text-muted)' }}>
                    Deploy verified checkpoint to production environment
                  </div>
                </div>
              </div>
              <button className="btn-icon" onClick={() => setIsPromoteModalOpen(false)}>
                <X size={18} />
              </button>
            </div>

            <form onSubmit={handlePromoteSubmit}>
              <div className="modal-body" style={{ display: 'flex', flexDirection: 'column', gap: '1.15rem' }}>
                <div className="modal-info-box">
                  <div style={{ fontSize: '0.72rem', color: 'var(--text-muted)', fontWeight: 700, textTransform: 'uppercase' }}>APPROVED MODEL CANDIDATE</div>
                  <div style={{ fontSize: '1.05rem', fontWeight: 700, color: 'var(--text-primary)', marginTop: '0.2rem' }}>
                    {promotingApproval.model_name}
                  </div>
                  <div style={{ fontSize: '0.82rem', color: 'var(--accent-emerald, #10b981)', fontFamily: 'var(--font-mono)', marginTop: '0.1rem' }}>
                    Version: {promotingApproval.version_tag} • Formally Approved
                  </div>
                </div>

                <div className="input-group">
                  <label className="input-label" htmlFor="select-promote-stage">Target Deployment Stage <span className="required-star">*</span></label>
                  <select
                    id="select-promote-stage"
                    className="select-field"
                    style={{ width: '100%' }}
                    value={promoteStage}
                    onChange={(e) => setPromoteStage(e.target.value as ModelLifecycleState)}
                  >
                    <option value="DEPLOYED">DEPLOYED — Active Sovereign Inference Cluster</option>
                    <option value="RELEASED">RELEASED — Pre-Production Staging Release</option>
                  </select>
                </div>

                <div className="input-group">
                  <label className="input-label" htmlFor="input-promote-notes">Deployment / Release Notes</label>
                  <textarea
                    id="input-promote-notes"
                    className="input-field"
                    rows={3}
                    placeholder="Enter deployment notes, namespace target, or release changelog..."
                    value={promoteNotes}
                    onChange={(e) => setPromoteNotes(e.target.value)}
                  />
                </div>
              </div>

              <div className="modal-footer" style={{ borderTop: '1px solid var(--border-subtle)', paddingTop: '1rem' }}>
                <button
                  type="button"
                  className="btn btn-secondary"
                  onClick={() => setIsPromoteModalOpen(false)}
                  disabled={isSubmitting}
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  className="btn btn-primary"
                  disabled={isSubmitting}
                >
                  {isSubmitting ? 'Promoting Model...' : 'Execute Promotion'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* =================================================================== */}
      {/* CODE SNIPPETS MODAL (EVALUATION & TRAINING PIPELINES)               */}
      {/* =================================================================== */}
      <EvaluationScriptModal
        isOpen={isEvalScriptModalOpen}
        onClose={() => setIsEvalScriptModalOpen(false)}
      />

      {/* =================================================================== */}
      {/* AUTHENTIC EMBEDDED STYLES MATCHING TRAINING RUNS & PROJECTS PAGE    */}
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
          transition: color 0.15s ease;
        }

        .hf-btn-reset:hover {
          color: #f1f5f9;
        }

        .hf-pills-wrap {
          display: flex;
          flex-direction: column;
          gap: 0.25rem;
        }

        .hf-pill {
          display: flex;
          align-items: center;
          gap: 0.5rem;
          padding: 0.4rem 0.6rem;
          background: transparent;
          border: 1px solid transparent;
          border-radius: 7px;
          color: #cbd5e1;
          font-size: 0.78rem;
          cursor: pointer;
          text-align: left;
          width: 100%;
          transition: all 0.15s ease;
        }

        .hf-pill:hover {
          background: rgba(255, 255, 255, 0.05);
          color: #ffffff;
        }

        .hf-pill.selected {
          background: #172033;
          border-color: rgba(56, 189, 248, 0.35);
          color: #38bdf8;
          font-weight: 500;
        }

        .hf-pill-symbol {
          flex-shrink: 0;
          opacity: 0.85;
        }

        .hf-pill-label {
          flex: 1;
          overflow: hidden;
          text-overflow: ellipsis;
          white-space: nowrap;
        }

        .hf-pill-count {
          font-size: 0.7rem;
          color: #64748b;
          font-family: var(--font-mono);
          margin-left: auto;
        }

        .hf-pill.selected .hf-pill-count {
          color: #38bdf8;
        }

        .hf-pill-x {
          font-size: 0.7rem;
          color: #38bdf8;
          margin-left: 0.2rem;
        }

        /* Main Header Area */
        .hf-main-content {
          display: flex;
          flex-direction: column;
          gap: 1rem;
          min-width: 0;
        }

        .hf-projects-header {
          display: flex;
          align-items: center;
          justify-content: space-between;
          gap: 1rem;
          flex-wrap: wrap;
        }

        .hf-projects-header-left {
          display: flex;
          align-items: center;
          gap: 1rem;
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
          display: flex;
          align-items: center;
          position: relative;
          background: #0e1424;
          border: 1px solid rgba(255, 255, 255, 0.1);
          border-radius: 8px;
          padding: 0 0.65rem;
          height: 34px;
          min-width: 220px;
          transition: border-color 0.15s ease;
        }

        .hf-filter-by-name-wrap:focus-within {
          border-color: #38bdf8;
        }

        .hf-filter-search-icon {
          color: #64748b;
          margin-right: 0.45rem;
          flex-shrink: 0;
        }

        .hf-filter-by-name-input {
          background: transparent;
          border: none;
          color: #f1f5f9;
          font-size: 0.82rem;
          width: 100%;
          outline: none;
        }

        .hf-filter-by-name-input::placeholder {
          color: #475569;
        }

        .hf-search-clear {
          background: transparent;
          border: none;
          color: #64748b;
          cursor: pointer;
          display: flex;
          align-items: center;
          padding: 0;
        }

        .hf-search-clear:hover {
          color: #ffffff;
        }

        .hf-projects-header-right {
          display: flex;
          align-items: center;
          gap: 0.65rem;
          flex-wrap: wrap;
        }

        .hf-sort-wrap {
          display: flex;
          align-items: center;
        }

        .hf-sort-select {
          background: #0e1424;
          border: 1px solid rgba(255, 255, 255, 0.1);
          border-radius: 8px;
          color: #cbd5e1;
          font-size: 0.78rem;
          height: 34px;
          padding: 0 0.65rem;
          outline: none;
          cursor: pointer;
        }

        .hf-sort-select:focus {
          border-color: #38bdf8;
        }

        .view-mode-toggle {
          display: flex;
          align-items: center;
          background: #0e1424;
          border: 1px solid rgba(255, 255, 255, 0.1);
          border-radius: 8px;
          padding: 2px;
          height: 34px;
        }

        .view-mode-toggle .btn-icon {
          width: 28px;
          height: 28px;
          border-radius: 6px;
          background: transparent;
          border: none;
          color: #64748b;
          display: flex;
          align-items: center;
          justify-content: center;
          cursor: pointer;
          transition: all 0.15s ease;
        }

        .view-mode-toggle .btn-icon:hover {
          color: #ffffff;
        }

        .view-mode-toggle .btn-icon.active {
          background: rgba(255, 255, 255, 0.12);
          color: #38bdf8;
        }

        .mobile-sidebar-toggle {
          display: none;
          align-items: center;
          gap: 0.4rem;
          background: #0e1424;
          border: 1px solid rgba(255, 255, 255, 0.1);
          border-radius: 8px;
          color: #cbd5e1;
          font-size: 0.78rem;
          height: 34px;
          padding: 0 0.65rem;
          cursor: pointer;
        }

        @media (max-width: 1100px) {
          .mobile-sidebar-toggle {
            display: flex;
          }
        }

        /* Primary Action Button */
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

        /* Grid View: Cards Layout matching Training & Models */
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
          width: 24px;
          height: 24px;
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
          max-width: 190px;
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
