import React, { useState, useEffect, useMemo, useRef } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  FolderKanban,
  FolderPlus,
  Building2,
  Cpu,
  Database,
  Shield,
  Copy,
  Check,
  Search,
  ExternalLink,
  ChevronRight,
  RotateCcw,
  SlidersHorizontal,
  Grid,
  List,
  Layers,
  Sparkles,
  Plus,
  X,
  Users,
  Pencil,
  Share2,
} from 'lucide-react';
import { api } from '../services/api';
import type { Project, Team, Model, Dataset, ProjectShare, TeamMember } from '../types';
import { useCalendar } from '../context/CalendarContext';
import { CreateProjectModal } from '../components/CreateProjectModal';
import { CreateTeamModal } from '../components/CreateTeamModal';
import { EditProjectModal } from '../components/EditProjectModal';

interface ProjectsPageProps {
  externalSearch?: string;
}

type NavTabType = 'Main' | 'Assets' | 'Governance';
type AssetFilterType = 'ALL' | 'MODELS' | 'DATASETS' | 'BOTH' | 'EMPTY';


export const ProjectsPage: React.FC<ProjectsPageProps> = ({ externalSearch }) => {
  const navigate = useNavigate();
  const { getRelativeTime } = useCalendar();

  const [projects, setProjects] = useState<Project[]>([]);
  const [teams, setTeams] = useState<Team[]>([]);
  const [models, setModels] = useState<Model[]>([]);
  const [datasets, setDatasets] = useState<Dataset[]>([]);
  const [loading, setLoading] = useState(true);

  // Layout & Navigation State
  const [activeNavTab, setActiveNavTab] = useState<NavTabType>('Main');
  const [viewMode, setViewMode] = useState<'grid' | 'table'>('grid');
  const [sortBy, setSortBy] = useState<'recent' | 'name' | 'models' | 'datasets'>('recent');
  const [isMobileSidebarOpen, setIsMobileSidebarOpen] = useState(false);

  // Filters State
  const [internalSearch, setInternalSearch] = useState('');
  const [selectedTeam, setSelectedTeam] = useState<string>('ALL');
  const [selectedAssetFilter, setSelectedAssetFilter] = useState<AssetFilterType>('ALL');
  const [selectedGovernanceTag, setSelectedGovernanceTag] = useState<string | null>(null);

  // Modal & Inspector State
  const [isCreateModalOpen, setIsCreateModalOpen] = useState(false);
  const [isCreateTeamModalOpen, setIsCreateTeamModalOpen] = useState(false);
  const [copiedKey, setCopiedKey] = useState<string | null>(null);
  const [activeInspectorProject, setActiveInspectorProject] = useState<Project | null>(null);

  // Dedicated Project Settings & Edit Modal State
  const [editingProject, setEditingProject] = useState<Project | null>(null);
  const [inspectorShares, setInspectorShares] = useState<ProjectShare[]>([]);
  const [loadingShares, setLoadingShares] = useState(false);
  const [inspectorTeamMembers, setInspectorTeamMembers] = useState<TeamMember[]>([]);
  const [loadingMembers, setLoadingMembers] = useState(false);

  useEffect(() => {
    if (activeInspectorProject) {
      setLoadingShares(true);
      api
        .getProjectShares(activeInspectorProject.id)
        .then(setInspectorShares)
        .catch(() => setInspectorShares([]))
        .finally(() => setLoadingShares(false));

      setLoadingMembers(true);
      api
        .getTeamMembers(activeInspectorProject.team_id)
        .then(setInspectorTeamMembers)
        .catch(() => setInspectorTeamMembers([]))
        .finally(() => setLoadingMembers(false));
    } else {
      setInspectorShares([]);
      setInspectorTeamMembers([]);
    }
  }, [activeInspectorProject]);

  const handleProjectUpdated = (updated: Project) => {
    setProjects((prev) => prev.map((p) => (p.id === updated.id ? updated : p)));
    if (activeInspectorProject?.id === updated.id) {
      setActiveInspectorProject(updated);
    }
  };

  const handleProjectDeleted = (deletedId: string) => {
    setProjects((prev) => prev.filter((p) => p.id !== deletedId));
    if (activeInspectorProject?.id === deletedId) {
      setActiveInspectorProject(null);
    }
    if (editingProject?.id === deletedId) {
      setEditingProject(null);
    }
  };



  const searchInputRef = useRef<HTMLInputElement>(null);

  const loadAllData = async () => {
    setLoading(true);
    try {
      const [projList, teamList, modelList, datasetList] = await Promise.all([
        api.getProjects(),
        api.getTeams(),
        api.getModels(),
        api.getDatasets(),
      ]);
      setProjects(projList);
      setTeams(teamList);
      setModels(modelList);
      setDatasets(datasetList);
    } catch (err) {
      console.warn('Failed to load projects data', err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadAllData();
  }, []);

  const handleCopy = (text: string, key: string, e?: React.MouseEvent) => {
    if (e) e.stopPropagation();
    navigator.clipboard.writeText(text);
    setCopiedKey(key);
    setTimeout(() => setCopiedKey(null), 2000);
  };

  // Map team ID to team name
  const teamMap = useMemo(() => {
    const map = new Map<string, string>();
    teams.forEach((t) => map.set(t.id, t.name));
    return map;
  }, [teams]);

  // Group models and datasets by project_id
  const modelsByProject = useMemo(() => {
    const map = new Map<string, Model[]>();
    models.forEach((m) => {
      const list = map.get(m.project_id) || [];
      list.push(m);
      map.set(m.project_id, list);
    });
    return map;
  }, [models]);

  const datasetsByProject = useMemo(() => {
    const map = new Map<string, Dataset[]>();
    datasets.forEach((d) => {
      const list = map.get(d.project_id) || [];
      list.push(d);
      map.set(d.project_id, list);
    });
    return map;
  }, [datasets]);

  // Effective active search term
  const activeSearch = (externalSearch || internalSearch).trim().toLowerCase();

  // Filtered and sorted projects
  const filteredProjects = useMemo(() => {
    return projects
      .filter((p) => {
        // 1. Search Query
        if (activeSearch) {
          const tName = (teamMap.get(p.team_id) || '').toLowerCase();
          const pName = p.name.toLowerCase();
          const pDesc = (p.description || '').toLowerCase();
          const pId = p.id.toLowerCase();
          if (
            !pName.includes(activeSearch) &&
            !pDesc.includes(activeSearch) &&
            !pId.includes(activeSearch) &&
            !tName.includes(activeSearch)
          ) {
            return false;
          }
        }

        // 2. Team Filter
        if (selectedTeam !== 'ALL' && p.team_id !== selectedTeam) {
          return false;
        }

        // 3. Asset Composition Filter
        const pModels = modelsByProject.get(p.id) || [];
        const pDatasets = datasetsByProject.get(p.id) || [];
        if (selectedAssetFilter === 'MODELS' && pModels.length === 0) return false;
        if (selectedAssetFilter === 'DATASETS' && pDatasets.length === 0) return false;
        if (selectedAssetFilter === 'BOTH' && (pModels.length === 0 || pDatasets.length === 0)) return false;
        if (selectedAssetFilter === 'EMPTY' && (pModels.length > 0 || pDatasets.length > 0)) return false;

        // 4. Governance Tag Filter
        if (selectedGovernanceTag) {
          if (selectedGovernanceTag === 'multi-asset' && (pModels.length === 0 || pDatasets.length === 0)) {
            return false;
          }
        }

        return true;
      })
      .sort((a, b) => {
        if (sortBy === 'name') return a.name.localeCompare(b.name);
        if (sortBy === 'models') {
          const countA = (modelsByProject.get(a.id) || []).length;
          const countB = (modelsByProject.get(b.id) || []).length;
          return countB - countA;
        }
        if (sortBy === 'datasets') {
          const countA = (datasetsByProject.get(a.id) || []).length;
          const countB = (datasetsByProject.get(b.id) || []).length;
          return countB - countA;
        }
        return new Date(b.created_at).getTime() - new Date(a.created_at).getTime();
      });
  }, [
    projects,
    activeSearch,
    selectedTeam,
    selectedAssetFilter,
    selectedGovernanceTag,
    sortBy,
    teamMap,
    modelsByProject,
    datasetsByProject,
  ]);

  // Active filters count for badges
  const activeFiltersCount = useMemo(() => {
    let count = 0;
    if (selectedTeam !== 'ALL') count++;
    if (selectedAssetFilter !== 'ALL') count++;
    if (selectedGovernanceTag) count++;
    if (internalSearch.trim()) count++;
    return count;
  }, [selectedTeam, selectedAssetFilter, selectedGovernanceTag, internalSearch]);

  const resetAllFilters = () => {
    setInternalSearch('');
    setSelectedTeam('ALL');
    setSelectedAssetFilter('ALL');
    setSelectedGovernanceTag(null);
  };

  const scrollToSection = (sectionId: string) => {
    const el = document.getElementById(sectionId);
    if (el) el.scrollIntoView({ behavior: 'smooth', block: 'start' });
  };

  const scrollToTop = () => {
    const el = document.getElementById('hf-projects-sidebar-scroll-area');
    if (el) el.scrollTo({ top: 0, behavior: 'smooth' });
  };

  return (
    <div className="hf-projects-catalog-page">
      {/* Authentic HF 2-Column Catalog Container */}
      <div className="hf-catalog-container">
        {/* ================================================================= */}
        {/* LEFT AUTHENTIC HUGGING FACE SIDEBAR                              */}
        {/* ================================================================= */}
        <aside className={`hf-sidebar ${isMobileSidebarOpen ? 'open' : ''}`}>
          {/* Pinned Non-Clipping Top Category Tabs Bar */}
          <div className="hf-sidebar-top-tabs-bar">
            <div className="hf-top-tabs">
              {(['Main', 'Assets', 'Governance'] as const).map((tab) => (
                <button
                  key={tab}
                  className={`hf-tab-btn ${activeNavTab === tab ? 'active' : ''}`}
                  onClick={() => {
                    setActiveNavTab(tab);
                    if (tab === 'Main') scrollToTop();
                    else if (tab === 'Assets') scrollToSection('section-proj-assets');
                    else if (tab === 'Governance') scrollToSection('section-proj-governance');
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
          <div className="hf-sidebar-scroll-area" id="hf-projects-sidebar-scroll-area">
            {/* Section 1: Teams Filter */}
            <div className="hf-section" id="section-proj-teams">
              <div className="hf-section-header">
                <span className="hf-section-title">Parent Teams</span>
                <div style={{ display: 'flex', alignItems: 'center', gap: '0.35rem' }}>
                  {selectedTeam !== 'ALL' && (
                    <button
                      className="hf-btn-reset"
                      onClick={() => setSelectedTeam('ALL')}
                      title="Reset Team Filter"
                    >
                      <RotateCcw size={12} />
                      <span>Reset</span>
                    </button>
                  )}
                  <button
                    type="button"
                    className="hf-btn-new-team-pill"
                    onClick={() => setIsCreateTeamModalOpen(true)}
                    title="Define a new organizational team"
                  >
                    <Plus size={11} />
                    <span>New</span>
                  </button>
                  <button
                    type="button"
                    className="hf-btn-manage-teams-pill"
                    onClick={() => navigate('/teams')}
                    title="Manage organizational teams and members in dedicated workspace"
                    id="btn-sidebar-manage-teams"
                  >
                    <span>Manage</span>
                  </button>
                </div>
              </div>
              <div className="hf-pills-wrap">
                <button
                  className={`hf-pill ${selectedTeam === 'ALL' ? 'selected' : ''}`}
                  onClick={() => setSelectedTeam('ALL')}
                >
                  <Building2 size={13} className="hf-pill-symbol" />
                  <span className="hf-pill-label">All Teams ({teams.length})</span>
                  {selectedTeam === 'ALL' && activeFiltersCount > 0 && <span className="hf-pill-x">✕</span>}
                </button>

                {teams.map((t) => {
                  const isSelected = selectedTeam === t.id;
                  const count = projects.filter((p) => p.team_id === t.id).length;
                  return (
                    <button
                      key={t.id}
                      className={`hf-pill ${isSelected ? 'selected' : ''}`}
                      onClick={() => setSelectedTeam(isSelected ? 'ALL' : t.id)}
                      id={`pill-team-${t.name.toLowerCase()}`}
                    >
                      <span className="hf-pill-symbol">🏢</span>
                      <span className="hf-pill-label">{t.name}</span>
                      <span className="hf-pill-count">{count}</span>
                      {isSelected && <span className="hf-pill-x">✕</span>}
                    </button>
                  );
                })}
              </div>
            </div>

            {/* Section 2: Asset Composition Filter */}
            <div className="hf-section" id="section-proj-assets">
              <div className="hf-section-header">
                <span className="hf-section-title">Asset Composition</span>
                {selectedAssetFilter !== 'ALL' && (
                  <button
                    className="hf-btn-reset"
                    onClick={() => setSelectedAssetFilter('ALL')}
                    title="Reset Asset Filter"
                  >
                    <RotateCcw size={12} />
                    <span>Reset</span>
                  </button>
                )}
              </div>
              <div className="hf-pills-wrap">
                {[
                  { id: 'ALL', label: 'All Boundaries', icon: FolderKanban },
                  { id: 'MODELS', label: 'Has Models', icon: Cpu },
                  { id: 'DATASETS', label: 'Has Datasets', icon: Database },
                  { id: 'BOTH', label: 'Multi-Asset (Both)', icon: Layers },
                  { id: 'EMPTY', label: 'Empty Boundaries', icon: Sparkles },
                ].map((item) => {
                  const isSelected = selectedAssetFilter === item.id;
                  const Icon = item.icon;
                  return (
                    <button
                      key={item.id}
                      className={`hf-pill ${isSelected ? 'selected' : ''}`}
                      onClick={() => setSelectedAssetFilter(item.id as AssetFilterType)}
                    >
                      <Icon size={13} className="hf-pill-symbol" />
                      <span className="hf-pill-label">{item.label}</span>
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
          {/* Authentic HF Projects Header matching Models & Datasets */}
          <div className="hf-projects-header">
            <div className="hf-projects-header-left">
              <div className="hf-projects-title-group">
                <h1 className="hf-projects-title">Projects</h1>
                <span className="hf-projects-count">
                  {(activeFiltersCount > 0 ? filteredProjects.length : projects.length).toLocaleString()}
                </span>
              </div>

              <div className="hf-filter-by-name-wrap">
                <Search size={14} className="hf-filter-search-icon" />
                <input
                  ref={searchInputRef}
                  type="text"
                  placeholder="Filter by name"
                  value={internalSearch}
                  onChange={(e) => setInternalSearch(e.target.value)}
                  className="hf-filter-by-name-input"
                  id="input-filter-projects-by-name"
                />
                {internalSearch && (
                  <button
                    type="button"
                    className="hf-search-clear"
                    onClick={() => setInternalSearch('')}
                    title="Clear search"
                  >
                    <X size={12} />
                  </button>
                )}
              </div>
            </div>

            <div className="hf-projects-header-right">
              {/* Sort dropdown */}
              <div className="hf-sort-wrap">
                <select
                  className="hf-sort-select"
                  value={sortBy}
                  onChange={(e) => setSortBy(e.target.value as any)}
                  id="select-sort-projects"
                >
                  <option value="recent">⇅ Sort: Recently Created</option>
                  <option value="name">⇅ Sort: Alphabetical (A-Z)</option>
                  <option value="models">⇅ Sort: Most Models</option>
                  <option value="datasets">⇅ Sort: Most Datasets</option>
                </select>
              </div>

              {/* View Mode Toggle (Grid / Table) */}
              <div className="view-mode-toggle">
                <button
                  className={`btn-icon ${viewMode === 'grid' ? 'active' : ''}`}
                  onClick={() => setViewMode('grid')}
                  title="Grid view"
                  id="btn-view-grid"
                >
                  <Grid size={15} />
                </button>
                <button
                  className={`btn-icon ${viewMode === 'table' ? 'active' : ''}`}
                  onClick={() => setViewMode('table')}
                  title="Table view"
                  id="btn-view-table"
                >
                  <List size={15} />
                </button>
              </div>

              {/* Mobile Sidebar Toggle */}
              <button
                className="mobile-sidebar-toggle"
                onClick={() => setIsMobileSidebarOpen(!isMobileSidebarOpen)}
                title="Filters"
                id="btn-toggle-mobile-sidebar"
              >
                <SlidersHorizontal size={14} />
                <span>Filters</span>
              </button>

              {/* Add Project Button (Unified Pill Shape & Royal Blue Theme) */}
              <button
                type="button"
                className="btn btn-primary hf-btn-add-project"
                onClick={() => setIsCreateModalOpen(true)}
                id="btn-create-project-catalog"
              >
                <Plus size={15} />
                <span>Add Project</span>
              </button>
            </div>
          </div>

          {/* Active Filters Ribbon */}
          {activeFiltersCount > 0 && (
            <div className="hf-active-filters-bar">
              {selectedTeam !== 'ALL' && (
                <span className="active-filter-badge">
                  <span>Team: {teamMap.get(selectedTeam) || selectedTeam}</span>
                  <button onClick={() => setSelectedTeam('ALL')}>✕</button>
                </span>
              )}

              {selectedAssetFilter !== 'ALL' && (
                <span className="active-filter-badge">
                  <span>Assets: {selectedAssetFilter}</span>
                  <button onClick={() => setSelectedAssetFilter('ALL')}>✕</button>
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

          {/* Original Cards Grid / Table View */}
          {loading ? (
            <div className="loading-state-container">
              <div className="loading-spinner"></div>
              <p>Querying sovereign project catalog &amp; isolation boundaries...</p>
            </div>
          ) : filteredProjects.length === 0 ? (
            <div className="empty-catalog-state glass-panel">
              <FolderKanban size={44} className="empty-icon" />
              {projects.length === 0 ? (
                <>
                  <h3>No project boundaries created yet</h3>
                  <p>Create your first isolated multi-tenant boundary to organize models and datasets.</p>
                  <button
                    className="btn btn-primary"
                    onClick={() => setIsCreateModalOpen(true)}
                    style={{ marginTop: '0.8rem' }}
                  >
                    <FolderPlus size={15} />
                    <span>Create First Project Boundary</span>
                  </button>
                </>
              ) : (
                <>
                  <h3>No project boundaries matching criteria</h3>
                  <p>Try resetting team filters or widening your search query.</p>
                  <button className="btn btn-secondary" onClick={resetAllFilters}>
                    Reset All Filters
                  </button>
                </>
              )}
            </div>
          ) : viewMode === 'grid' ? (
            <div className="hf-models-grid">
              {filteredProjects.map((proj) => {
                const projModels = modelsByProject.get(proj.id) || [];
                const projDatasets = datasetsByProject.get(proj.id) || [];
                const teamName = teamMap.get(proj.team_id) || 'Platform Engineering';
                const displayName = `${teamName.toLowerCase().replace(/\s+/g, '-')}/${proj.name}`;
                const relativeTime = getRelativeTime(proj.created_at);

                return (
                  <div
                    key={proj.id}
                    className="hf-model-card hf-project-card"
                    onClick={() => setActiveInspectorProject(proj)}
                    id={`project-card-${proj.id}`}
                  >
                    {/* Top Row: Avatar + Name + Status */}
                    <div className="hf-card-top-row">
                      <div className="hf-card-avatar" style={{ background: 'linear-gradient(135deg, #0284c7, #6366f1)' }}>
                        <FolderKanban size={13} color="#ffffff" />
                      </div>
                      <span className="hf-card-model-name" title={displayName}>
                        {displayName}
                      </span>
                      <span className="badge badge-airgap-pill" style={{ marginLeft: 'auto' }}>
                        <Shield size={10} style={{ marginRight: 3 }} />
                        Air-Gapped
                      </span>
                    </div>

                    {/* Description snippet */}
                    <p className="hf-project-desc" dir="auto">
                      {proj.description || 'Core governance boundary isolating AI models, lakeFS data commits, and MLflow runs.'}
                    </p>

                    {/* Bottom Row: Metadata & Metrics */}
                    <div className="hf-card-bottom-row">
                      {/* Team */}
                      <span className="hf-card-meta-task">
                        <Building2 size={12} color="#94a3b8" />
                        <span>{teamName}</span>
                      </span>

                      <span className="hf-meta-sep">•</span>

                      {/* Models count */}
                      <span className="hf-card-meta-metric" title="Models in this project boundary">
                        <Cpu size={12} className="text-cyan" />
                        <span>{projModels.length} models</span>
                      </span>

                      <span className="hf-meta-sep">•</span>

                      {/* Datasets count */}
                      <span className="hf-card-meta-metric" title="Datasets in this project boundary">
                        <Database size={12} className="text-emerald" />
                        <span>{projDatasets.length} datasets</span>
                      </span>

                      <span className="hf-meta-sep">•</span>

                      {/* Relative Created time */}
                      <span className="hf-card-meta-time">
                        {relativeTime}
                      </span>

                      {/* Action buttons */}
                      <div style={{ marginLeft: 'auto', display: 'flex', alignItems: 'center', gap: '0.35rem' }}>
                        <button
                          type="button"
                          className="btn-icon-tiny"
                          onClick={(e) => {
                            e.stopPropagation();
                            setEditingProject(proj);
                          }}
                          title="Edit project settings"
                        >
                          <Pencil size={12} />
                        </button>
                        <button
                          type="button"
                          className="btn-icon-tiny"
                          onClick={(e) => handleCopy(proj.id, `copy-${proj.id}`, e)}
                          title="Copy project UUID"
                        >
                          {copiedKey === `copy-${proj.id}` ? (
                            <Check size={12} className="text-emerald" />
                          ) : (
                            <Copy size={12} />
                          )}
                        </button>
                      </div>
                    </div>
                  </div>
                );
              })}
            </div>
          ) : (
            /* Table View matching Models and Datasets */
            <div className="hf-models-table-view glass-panel">
              <table className="hf-models-table">
                <thead>
                  <tr>
                    <th>Project Name &amp; Workspace</th>
                    <th>Parent Team</th>
                    <th>Governed Models</th>
                    <th>Governed Datasets</th>
                    <th>Boundary UUID</th>
                    <th>Created</th>
                    <th style={{ textAlign: 'right' }}>Action</th>
                  </tr>
                </thead>
                <tbody>
                  {filteredProjects.map((proj) => {
                    const projModels = modelsByProject.get(proj.id) || [];
                    const projDatasets = datasetsByProject.get(proj.id) || [];
                    const teamName = teamMap.get(proj.team_id) || 'Platform Engineering';

                    return (
                      <tr
                        key={proj.id}
                        onClick={() => setActiveInspectorProject(proj)}
                        style={{ cursor: 'pointer' }}
                      >
                        <td>
                          <div style={{ display: 'flex', alignItems: 'center', gap: '0.65rem' }}>
                            <div className="hf-card-avatar" style={{ background: 'linear-gradient(135deg, #0284c7, #6366f1)' }}>
                              <FolderKanban size={13} color="#ffffff" />
                            </div>
                            <div>
                              <div style={{ fontWeight: 600, color: '#f8fafc', fontSize: '0.88rem' }}>
                                {proj.name}
                              </div>
                              <div style={{ fontSize: '0.74rem', color: '#64748b' }}>
                                {proj.description?.slice(0, 45) || 'Isolation boundary'}...
                              </div>
                            </div>
                          </div>
                        </td>
                        <td>
                          <div style={{ display: 'flex', alignItems: 'center', gap: '0.35rem', color: '#cbd5e1', fontSize: '0.82rem' }}>
                            <Building2 size={13} color="#94a3b8" />
                            <span>{teamName}</span>
                          </div>
                        </td>
                        <td>
                          <span className="table-stat-item" style={{ color: '#38bdf8' }}>
                            <Cpu size={13} />
                            <span>{projModels.length}</span>
                          </span>
                        </td>
                        <td>
                          <span className="table-stat-item" style={{ color: '#34d399' }}>
                            <Database size={13} />
                            <span>{projDatasets.length}</span>
                          </span>
                        </td>
                        <td>
                          <div className="code-copy-inline">
                            <code className="font-mono" style={{ fontSize: '0.75rem', color: '#94a3b8' }}>
                              {proj.id.slice(0, 8)}...{proj.id.slice(-4)}
                            </code>
                            <button
                              type="button"
                              className="btn-icon-tiny"
                              onClick={(e) => handleCopy(proj.id, `tbl-${proj.id}`, e)}
                              title="Copy UUID"
                            >
                              {copiedKey === `tbl-${proj.id}` ? (
                                <Check size={12} className="text-emerald" />
                              ) : (
                                <Copy size={12} />
                              )}
                            </button>
                          </div>
                        </td>
                        <td style={{ fontSize: '0.8rem', color: '#94a3b8' }}>
                          {getRelativeTime(proj.created_at)}
                        </td>
                        <td style={{ textAlign: 'right' }}>
                          <div style={{ display: 'flex', justifyContent: 'flex-end', alignItems: 'center', gap: '0.4rem' }}>
                            <button
                              type="button"
                              className="btn btn-secondary btn-sm"
                              onClick={(e) => {
                                e.stopPropagation();
                                setEditingProject(proj);
                              }}
                              title="Edit project settings"
                              style={{ display: 'flex', alignItems: 'center', gap: '0.35rem', fontSize: '0.75rem', padding: '0.35rem 0.65rem' }}
                            >
                              <Pencil size={12} />
                              <span>Edit</span>
                            </button>
                            <button
                              className="btn btn-secondary table-inspect-btn"
                              onClick={(e) => {
                                e.stopPropagation();
                                setActiveInspectorProject(proj);
                              }}
                            >
                              <span>Inspect</span>
                              <ChevronRight size={13} />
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

      {/* Quick Inspector Modal for Project */}
      {activeInspectorProject && (
        <div className="modal-backdrop" onClick={() => setActiveInspectorProject(null)}>
          <div
            className="modal-content glass-panel"
            onClick={(e) => e.stopPropagation()}
            style={{ maxWidth: '640px', width: '95%' }}
          >
            <div className="modal-header">
              <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem' }}>
                <div
                  style={{
                    width: '38px',
                    height: '38px',
                    borderRadius: '10px',
                    background: 'rgba(56, 189, 248, 0.15)',
                    border: '1px solid rgba(56, 189, 248, 0.3)',
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'center',
                    color: '#38bdf8',
                  }}
                >
                  <FolderKanban size={20} />
                </div>
                <div>
                  <h3 style={{ margin: 0, fontSize: '1.15rem', color: 'var(--text-primary)', fontWeight: 700 }}>
                    {activeInspectorProject.name}
                  </h3>
                  <p style={{ margin: '0.15rem 0 0 0', fontSize: '0.78rem', color: 'var(--text-secondary)' }}>
                    Team: {teamMap.get(activeInspectorProject.team_id) || 'Platform Engineering'}
                  </p>
                </div>
              </div>
              <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
                <button
                  type="button"
                  className="btn btn-secondary btn-sm"
                  onClick={() => {
                    const target = activeInspectorProject;
                    setActiveInspectorProject(null);
                    setEditingProject(target);
                  }}
                  style={{ display: 'flex', alignItems: 'center', gap: '0.35rem', fontSize: '0.75rem', padding: '0.35rem 0.65rem' }}
                  title="Edit project settings"
                >
                  <Pencil size={12} />
                  <span>Edit Settings</span>
                </button>
                <button
                  type="button"
                  className="btn-icon"
                  onClick={() => setActiveInspectorProject(null)}
                >
                  ✕
                </button>
              </div>
            </div>

            <div className="modal-body" style={{ display: 'flex', flexDirection: 'column', gap: '1.15rem', padding: '1.25rem', maxHeight: '75vh', overflowY: 'auto' }}>
              {/* Description & Overview */}
              <div className="project-inspector-tile" style={{ padding: '0.9rem', borderRadius: '8px' }}>
                <span style={{ fontSize: '0.7rem', color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.05em', fontWeight: 700, display: 'block', marginBottom: '0.35rem' }}>
                  Project Description
                </span>
                <p style={{ margin: 0, fontSize: '0.85rem', color: 'var(--text-secondary)', lineHeight: 1.6 }}>
                  {activeInspectorProject.description || 'Core multi-tenant project boundary isolating AI models and datasets.'}
                </p>
              </div>

              {/* Ownership & Multi-Team Sharing Cards */}
              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '0.75rem' }}>
                {/* Primary Owner Team Card */}
                <div className="project-inspector-tile" style={{ padding: '0.85rem', borderRadius: '8px', display: 'flex', flexDirection: 'column', justifyContent: 'space-between' }}>
                  <div>
                    <span style={{ fontSize: '0.7rem', color: 'var(--text-muted)', display: 'block', textTransform: 'uppercase', letterSpacing: '0.05em', fontWeight: 600, marginBottom: '0.25rem' }}>
                      Primary Owner Team
                    </span>
                    <div style={{ display: 'flex', alignItems: 'center', gap: '0.45rem' }}>
                      <Building2 size={15} color="#0284c7" />
                      <span style={{ fontSize: '0.88rem', fontWeight: 600, color: 'var(--text-primary)' }}>
                        {teamMap.get(activeInspectorProject.team_id) || 'Platform Engineering'}
                      </span>
                    </div>
                  </div>
                  <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginTop: '0.35rem' }}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: '0.35rem' }}>
                      <Users size={12} color="var(--text-muted)" />
                      <span style={{ fontSize: '0.74rem', color: 'var(--text-muted)' }}>
                        {loadingMembers ? 'Loading...' : `${inspectorTeamMembers.length} Members`}
                      </span>
                    </div>
                    <button
                      type="button"
                      onClick={() => {
                        setActiveInspectorProject(null);
                        navigate('/teams');
                      }}
                      title="Manage organizational teams and members in Teams page"
                      style={{
                        background: 'none',
                        border: 'none',
                        padding: 0,
                        color: '#0284c7',
                        fontSize: '0.72rem',
                        fontWeight: 600,
                        cursor: 'pointer',
                        display: 'inline-flex',
                        alignItems: 'center',
                        gap: '2px',
                      }}
                    >
                      <span>Manage</span>
                      <ExternalLink size={10} />
                    </button>
                  </div>
                </div>

                {/* Cross-Team Sharing / Collaborating Teams Card */}
                <div className="project-inspector-tile" style={{ padding: '0.85rem', borderRadius: '8px', display: 'flex', flexDirection: 'column', justifyContent: 'space-between' }}>
                  <div>
                    <span style={{ fontSize: '0.7rem', color: 'var(--text-muted)', display: 'block', textTransform: 'uppercase', letterSpacing: '0.05em', fontWeight: 600, marginBottom: '0.25rem' }}>
                      Cross-Team Sharing
                    </span>
                    <div style={{ display: 'flex', alignItems: 'center', gap: '0.45rem' }}>
                      <Share2 size={15} color="#0284c7" />
                      <span style={{ fontSize: '0.88rem', fontWeight: 600, color: 'var(--text-primary)' }}>
                        {loadingShares ? '...' : `${inspectorShares.length} External Teams`}
                      </span>
                    </div>
                  </div>
                  <div style={{ marginTop: '0.35rem' }}>
                    <span style={{ fontSize: '0.74rem', color: inspectorShares.length === 0 ? '#10b981' : 'var(--text-muted)', fontWeight: 500 }}>
                      {inspectorShares.length === 0 ? '✓ Private & Isolated Boundary' : `${inspectorShares.length} teams collaborating`}
                    </span>
                  </div>
                </div>
              </div>

              {/* Collaborating Teams List Preview */}
              {inspectorShares.length > 0 && (
                <div className="project-inspector-tile" style={{ padding: '0.85rem', borderRadius: '8px' }}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '0.5rem' }}>
                    <span style={{ fontSize: '0.72rem', color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.05em', fontWeight: 700 }}>
                      Shared Access Permissions
                    </span>
                    <button
                      type="button"
                      onClick={() => {
                        const target = activeInspectorProject;
                        setActiveInspectorProject(null);
                        setEditingProject(target);
                      }}
                      style={{ background: 'transparent', border: 'none', color: '#0284c7', fontSize: '0.75rem', cursor: 'pointer', display: 'flex', alignItems: 'center', gap: '0.25rem' }}
                    >
                      <Pencil size={11} /> Manage
                    </button>
                  </div>
                  <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.45rem' }}>
                    {inspectorShares.map((s) => (
                      <span
                        key={s.team_id}
                        style={{
                          display: 'inline-flex',
                          alignItems: 'center',
                          gap: '0.35rem',
                          padding: '0.25rem 0.55rem',
                          borderRadius: '6px',
                          background: 'var(--bg-canvas)',
                          border: '1px solid var(--border-subtle)',
                          fontSize: '0.76rem',
                          color: 'var(--text-primary)',
                        }}
                      >
                        <Building2 size={12} color="var(--text-muted)" />
                        <span>{s.team_name || teamMap.get(s.team_id) || s.team_id}</span>
                        <span
                          style={{
                            fontSize: '0.68rem',
                            fontWeight: 700,
                            padding: '0.1rem 0.35rem',
                            borderRadius: '4px',
                            background:
                              s.permission === 'admin'
                                ? 'rgba(192, 132, 252, 0.2)'
                                : s.permission === 'contributor'
                                ? 'rgba(52, 211, 153, 0.2)'
                                : 'rgba(56, 189, 248, 0.2)',
                            color:
                              s.permission === 'admin'
                                ? '#9333ea'
                                : s.permission === 'contributor'
                                ? '#059669'
                                : '#0284c7',
                          }}
                        >
                          {s.permission}
                        </span>
                      </span>
                    ))}
                  </div>
                </div>
              )}

              {/* UUID */}
              <div className="project-inspector-tile" style={{ padding: '0.75rem', borderRadius: '8px' }}>
                <span style={{ fontSize: '0.72rem', color: 'var(--text-muted)', display: 'block', marginBottom: '0.2rem', fontWeight: 600 }}>PROJECT UUID</span>
                <div className="code-copy-inline">
                  <code style={{ fontSize: '0.78rem', color: '#0284c7' }}>{activeInspectorProject.id}</code>
                  <button
                    type="button"
                    className="btn-icon-tiny"
                    onClick={(e) => handleCopy(activeInspectorProject.id, 'modal-id', e)}
                    title="Copy UUID"
                  >
                    {copiedKey === 'modal-id' ? <Check size={12} className="text-emerald" /> : <Copy size={12} />}
                  </button>
                </div>
              </div>

              {/* Models inside this boundary */}
              <div>
                <span style={{ fontSize: '0.75rem', color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.05em', fontWeight: 700, display: 'block', marginBottom: '0.45rem' }}>
                  Models in this Boundary ({(modelsByProject.get(activeInspectorProject.id) || []).length})
                </span>
                <div style={{ display: 'flex', flexDirection: 'column', gap: '0.35rem', maxHeight: '140px', overflowY: 'auto' }}>
                  {(modelsByProject.get(activeInspectorProject.id) || []).length === 0 ? (
                    <div style={{ fontSize: '0.78rem', color: 'var(--text-muted)', fontStyle: 'italic', textAlign: 'center', padding: '0.75rem 0' }}>
                      No models registered in this project yet.
                    </div>
                  ) : (
                    (modelsByProject.get(activeInspectorProject.id) || []).map((m) => (
                      <div
                        key={m.id}
                        className="project-inspector-item"
                        onClick={() => navigate(`/models/${m.id}`)}
                        style={{
                          display: 'flex',
                          justifyContent: 'space-between',
                          alignItems: 'center',
                          padding: '0.45rem 0.75rem',
                          borderRadius: '6px',
                          cursor: 'pointer',
                        }}
                      >
                        <div style={{ display: 'flex', alignItems: 'center', gap: '0.45rem' }}>
                          <Cpu size={13} color="#0284c7" />
                          <span style={{ fontSize: '0.82rem', fontWeight: 600, color: 'var(--text-primary)' }}>{m.name}</span>
                          <span style={{ fontSize: '0.72rem', color: 'var(--text-muted)' }}>({m.framework})</span>
                        </div>
                        <ExternalLink size={12} color="var(--text-muted)" />
                      </div>
                    ))
                  )}
                </div>
              </div>

              {/* Datasets inside this boundary */}
              <div>
                <span style={{ fontSize: '0.75rem', color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.05em', fontWeight: 700, display: 'block', marginBottom: '0.45rem' }}>
                  Datasets in this Boundary ({(datasetsByProject.get(activeInspectorProject.id) || []).length})
                </span>
                <div style={{ display: 'flex', flexDirection: 'column', gap: '0.35rem', maxHeight: '140px', overflowY: 'auto' }}>
                  {(datasetsByProject.get(activeInspectorProject.id) || []).length === 0 ? (
                    <div style={{ fontSize: '0.78rem', color: 'var(--text-muted)', fontStyle: 'italic', textAlign: 'center', padding: '0.75rem 0' }}>
                      No datasets registered in this project yet.
                    </div>
                  ) : (
                    (datasetsByProject.get(activeInspectorProject.id) || []).map((d) => (
                      <div
                        key={d.id}
                        className="project-inspector-item"
                        onClick={() => navigate(`/datasets/${d.id}`)}
                        style={{
                          display: 'flex',
                          justifyContent: 'space-between',
                          alignItems: 'center',
                          padding: '0.45rem 0.75rem',
                          borderRadius: '6px',
                          cursor: 'pointer',
                        }}
                      >
                        <div style={{ display: 'flex', alignItems: 'center', gap: '0.45rem' }}>
                          <Database size={13} color="#059669" />
                          <span style={{ fontSize: '0.82rem', fontWeight: 600, color: 'var(--text-primary)' }}>{d.name}</span>
                          <span style={{ fontSize: '0.72rem', color: 'var(--text-muted)' }}>({d.format})</span>
                        </div>
                        <ExternalLink size={12} color="var(--text-muted)" />
                      </div>
                    ))
                  )}
                </div>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* GUI Project Boundary Creator Modal */}
      <CreateProjectModal
        isOpen={isCreateModalOpen}
        onClose={() => setIsCreateModalOpen(false)}
        onProjectCreated={(newProj) => {
          setProjects((prev) => [newProj, ...prev]);
        }}
      />

      {/* GUI Team Creator Modal */}
      <CreateTeamModal
        isOpen={isCreateTeamModalOpen}
        onClose={() => setIsCreateTeamModalOpen(false)}
        onTeamCreated={(newTeam) => {
          setTeams((prev) => {
            if (prev.some((t) => t.id === newTeam.id)) return prev;
            return [...prev, newTeam];
          });
          setSelectedTeam(newTeam.id);
        }}
      />

      {/* GUI Dedicated Project Settings & Multi-Team Edit Modal */}
      <EditProjectModal
        isOpen={Boolean(editingProject)}
        onClose={() => setEditingProject(null)}
        project={editingProject}
        teams={teams}
        onProjectUpdated={handleProjectUpdated}
        onProjectDeleted={handleProjectDeleted}
      />

      {/* =================================================================== */}
      {/* AUTHENTIC HUGGING FACE EMBEDDED STYLES                              */}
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

        /* Authentic Hugging Face Sidebar Styling */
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

        .hf-btn-new-team-pill {
          background: rgba(56, 189, 248, 0.1);
          border: 1px solid rgba(56, 189, 248, 0.25);
          color: #38bdf8;
          font-size: 0.68rem;
          font-weight: 600;
          cursor: pointer;
          display: inline-flex;
          align-items: center;
          gap: 0.2rem;
          padding: 0.15rem 0.4rem;
          border-radius: 4px;
          transition: all 0.15s ease;
        }

        .hf-btn-new-team-pill:hover {
          background: rgba(56, 189, 248, 0.2);
          border-color: #38bdf8;
          color: #38bdf8;
        }

        .hf-btn-manage-teams-pill {
          background: rgba(255, 255, 255, 0.05);
          border: 1px solid rgba(255, 255, 255, 0.15);
          color: #cbd5e1;
          font-size: 0.68rem;
          font-weight: 500;
          cursor: pointer;
          display: inline-flex;
          align-items: center;
          padding: 0.15rem 0.45rem;
          border-radius: 4px;
          transition: all 0.15s ease;
        }

        .hf-btn-manage-teams-pill:hover {
          background: rgba(255, 255, 255, 0.12);
          border-color: rgba(255, 255, 255, 0.3);
          color: #ffffff;
        }

        [data-theme="light"] .hf-btn-new-team-pill {
          background: #f0f9ff !important;
          border-color: #bae6fd !important;
          color: #0284c7 !important;
        }

        [data-theme="light"] .hf-btn-new-team-pill:hover {
          background: #dff2fe !important;
          border-color: #0284c7 !important;
          color: #0284c7 !important;
          box-shadow: 0 1px 4px rgba(2, 132, 199, 0.15) !important;
        }

        [data-theme="light"] .hf-btn-new-team-pill svg,
        [data-theme="light"] .hf-btn-new-team-pill:hover svg {
          stroke: #0284c7 !important;
          color: #0284c7 !important;
        }

        [data-theme="light"] .hf-btn-manage-teams-pill {
          background: #f1f5f9 !important;
          border-color: #e2e8f0 !important;
          color: #475569 !important;
        }

        [data-theme="light"] .hf-btn-manage-teams-pill:hover {
          background: #e2e8f0 !important;
          border-color: #cbd5e1 !important;
          color: #0f172a !important;
        }

        [data-theme="light"] .hf-btn-reset {
          color: #64748b !important;
        }

        [data-theme="light"] .hf-btn-reset:hover {
          color: #0284c7 !important;
          background: rgba(2, 132, 199, 0.08) !important;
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

        /* Add Project Button (Unified Pill Shape & Royal Blue Theme) */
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
        }

        .badge-airgap-pill {
          background: rgba(16, 185, 129, 0.12);
          border: 1px solid rgba(16, 185, 129, 0.3);
          color: #34d399;
          font-size: 0.68rem;
          padding: 0.1rem 0.4rem;
          border-radius: 4px;
          display: inline-flex;
          align-items: center;
          font-weight: 600;
        }

        .hf-project-desc {
          margin: 0;
          font-size: 0.82rem;
          color: #94a3b8;
          line-height: 1.45;
          display: -webkit-box;
          -webkit-line-clamp: 2;
          -webkit-box-orient: vertical;
          overflow: hidden;
          min-height: 2.4rem;
        }

        .hf-card-bottom-row {
          display: flex;
          align-items: center;
          gap: 0.45rem;
          font-size: 0.75rem;
          color: #64748b;
          border-top: 1px solid rgba(255, 255, 255, 0.05);
          padding-top: 0.55rem;
          margin-top: 0.15rem;
          flex-wrap: wrap;
        }

        .hf-card-meta-task {
          display: flex;
          align-items: center;
          gap: 0.3rem;
          color: #cbd5e1;
        }

        .hf-meta-sep {
          color: #475569;
          font-size: 0.65rem;
        }

        .hf-card-meta-metric {
          display: flex;
          align-items: center;
          gap: 0.3rem;
          color: #cbd5e1;
        }

        .hf-card-meta-time {
          color: #64748b;
        }

        /* Table View */
        .hf-models-table-view {
          padding: 0;
          overflow: hidden;
          border-radius: 10px;
        }

        .hf-models-table {
          width: 100%;
          border-collapse: collapse;
          font-size: 0.85rem;
        }

        .hf-models-table th {
          background: rgba(15, 23, 42, 0.8);
          padding: 0.75rem 1rem;
          text-align: left;
          font-size: 0.75rem;
          font-weight: 600;
          color: #64748b;
          text-transform: uppercase;
          letter-spacing: 0.04em;
          border-bottom: 1px solid rgba(255, 255, 255, 0.08);
        }

        .hf-models-table td {
          padding: 0.85rem 1rem;
          border-bottom: 1px solid rgba(255, 255, 255, 0.05);
          vertical-align: middle;
        }

        .hf-models-table tr:hover td {
          background: rgba(56, 189, 248, 0.04);
        }

        .table-stat-item {
          display: inline-flex;
          align-items: center;
          gap: 0.35rem;
          font-weight: 600;
          font-size: 0.82rem;
        }

        .table-inspect-btn {
          padding: 0.25rem 0.65rem;
          font-size: 0.75rem;
          display: inline-flex;
          align-items: center;
          gap: 0.25rem;
        }

        /* Loading & Empty States */
        .loading-state-container, .empty-catalog-state {
          padding: 4rem 2rem;
          display: flex;
          flex-direction: column;
          align-items: center;
          justify-content: center;
          gap: 0.85rem;
          text-align: center;
          color: #94a3b8;
        }

        .loading-spinner {
          width: 32px;
          height: 32px;
          border: 3px solid rgba(56, 189, 248, 0.2);
          border-top-color: #38bdf8;
          border-radius: 50%;
          animation: spin 0.8s linear infinite;
        }

        @keyframes spin {
          to { transform: rotate(360deg); }
        }

        .empty-icon {
          color: #475569;
          margin-bottom: 0.25rem;
        }
      `}</style>
    </div>
  );
};
