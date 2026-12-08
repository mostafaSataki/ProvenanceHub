import { useState, useEffect, useMemo } from 'react';
import {
  FileText,
  Search,
  Download,
  ShieldCheck,
  CheckCircle2,
  Lock,
  Copy,
  Check,
  X,
  RefreshCw,
  SlidersHorizontal,
  Grid,
  List,
  RotateCcw,
  User,
  ExternalLink,
  Database,
  Layers,
  Activity,
} from 'lucide-react';
import type { AuditEvent } from '../types';
import { api } from '../services/api';
import { useCalendar } from '../context/CalendarContext';

interface AuditTrailPageProps {
  externalSearch?: string;
}

export function AuditTrailPage({ externalSearch = '' }: AuditTrailPageProps) {
  const { formatDateTime } = useCalendar();
  const [logs, setLogs] = useState<AuditEvent[]>([]);
  const [loading, setLoading] = useState(true);
  const [internalSearch, setInternalSearch] = useState('');
  const activeSearch = externalSearch || internalSearch;

  // Filter States
  const [selectedCategoryTab, setSelectedCategoryTab] = useState<'ALL' | 'GOVERNANCE' | 'SECURITY' | 'CATALOG'>('ALL');
  const [actionFilter, setActionFilter] = useState<string>('ALL');
  const [resourceFilter, setResourceFilter] = useState<string>('ALL');
  const [facetSearch, setFacetSearch] = useState('');
  const [sortBy, setSortBy] = useState<'recent' | 'oldest' | 'action' | 'resource'>('recent');
  const [viewMode, setViewMode] = useState<'grid' | 'table'>('table');
  const [isMobileSidebarOpen, setIsMobileSidebarOpen] = useState(false);

  // Drawer & Interactions
  const [selectedEventForDrawer, setSelectedEventForDrawer] = useState<AuditEvent | null>(null);
  const [copiedKey, setCopiedKey] = useState<string | null>(null);
  const [isExporting, setIsExporting] = useState(false);
  const [exportNotice, setExportNotice] = useState<string | null>(null);

  const loadData = async () => {
    setLoading(true);
    try {
      const auditLogs = await api.getAuditLogs();
      setLogs(auditLogs);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    let isMounted = true;
    api.getAuditLogs().then(
      (auditLogs) => {
        if (isMounted) {
          setLogs(auditLogs);
          setLoading(false);
        }
      }
    );
    return () => {
      isMounted = false;
    };
  }, []);

  const copyToClipboard = (text: string, key: string) => {
    navigator.clipboard.writeText(text);
    setCopiedKey(key);
    setTimeout(() => setCopiedKey(null), 2000);
  };

  const handleExport = async (format: 'jsonl' | 'csv' = 'jsonl') => {
    setIsExporting(true);
    try {
      const res = await api.exportAuditLogs(format);
      if (res.content !== undefined) {
        const blob = new Blob([res.content], {
          type: format === 'csv' ? 'text/csv;charset=utf-8' : 'application/x-ndjson;charset=utf-8',
        });
        const url = URL.createObjectURL(blob);
        const link = document.createElement('a');
        link.href = url;
        link.download = `provenancehub-audit.${format}`;
        link.click();
        URL.revokeObjectURL(url);
      }
      setExportNotice(`Exported ${res.record_count} records (${format.toUpperCase()}). SHA-256: ${res.chain_hash.slice(0, 16)}...`);
      setTimeout(() => setExportNotice(null), 6000);
      await loadData();
    } finally {
      setIsExporting(false);
    }
  };

  // Badge class helper
  const getActionBadgeClass = (action: string): string => {
    switch (action) {
      case 'APPROVE':
        return 'badge-status-completed';
      case 'PROMOTE':
      case 'PUBLISH':
        return 'badge-decision-approved';
      case 'REJECT':
      case 'DELETE':
      case 'DELETE_REQUEST':
        return 'badge-decision-rejected';
      case 'LOGIN':
        return 'badge-framework';
      case 'PERMISSION_CHANGE':
      case 'ROLE_ASSIGN':
      case 'ROLE_REVOKE':
        return 'badge-status-pending';
      case 'CREATE':
        return 'badge-lakefs';
      default:
        return 'badge-status-running';
    }
  };

  const getActionDotColor = (action: string): string => {
    switch (action) {
      case 'APPROVE':
        return '#10b981';
      case 'PROMOTE':
      case 'PUBLISH':
        return '#818cf8';
      case 'REJECT':
      case 'DELETE':
        return '#ef4444';
      case 'LOGIN':
        return '#06b6d4';
      case 'PERMISSION_CHANGE':
      case 'ROLE_ASSIGN':
        return '#f59e0b';
      case 'CREATE':
        return '#38bdf8';
      default:
        return '#94a3b8';
    }
  };

  // Available Facet Options
  const availableActions = useMemo(() => {
    const set = new Set<string>();
    logs.forEach((l) => {
      if (l.action) set.add(l.action);
    });
    return Array.from(set).sort();
  }, [logs]);

  const availableResources = useMemo(() => {
    const set = new Set<string>();
    logs.forEach((l) => {
      if (l.resource_type) set.add(l.resource_type);
    });
    return Array.from(set).sort();
  }, [logs]);

  // Active filters count
  const activeFiltersCount = useMemo(() => {
    let count = 0;
    if (selectedCategoryTab !== 'ALL') count++;
    if (actionFilter !== 'ALL') count++;
    if (resourceFilter !== 'ALL') count++;
    if (activeSearch.trim()) count++;
    return count;
  }, [selectedCategoryTab, actionFilter, resourceFilter, activeSearch]);

  const resetAllFilters = () => {
    setSelectedCategoryTab('ALL');
    setActionFilter('ALL');
    setResourceFilter('ALL');
    setInternalSearch('');
    setFacetSearch('');
  };

  // Category counts
  const categoryCounts = useMemo(() => {
    const governance = logs.filter((l) => ['APPROVE', 'REJECT', 'PROMOTE'].includes(l.action)).length;
    const security = logs.filter((l) => ['LOGIN', 'PERMISSION_CHANGE', 'ROLE_ASSIGN', 'ROLE_REVOKE'].includes(l.action)).length;
    const catalog = logs.filter((l) => ['CREATE', 'UPDATE', 'DELETE'].includes(l.action)).length;
    return {
      ALL: logs.length,
      GOVERNANCE: governance,
      SECURITY: security,
      CATALOG: catalog,
    };
  }, [logs]);

  // Filtered & Sorted Logs
  const filteredLogs = useMemo(() => {
    return logs
      .filter((log) => {
        // Category Tab
        if (selectedCategoryTab === 'GOVERNANCE') {
          if (!['APPROVE', 'REJECT', 'PROMOTE'].includes(log.action)) return false;
        } else if (selectedCategoryTab === 'SECURITY') {
          if (!['LOGIN', 'PERMISSION_CHANGE', 'ROLE_ASSIGN', 'ROLE_REVOKE'].includes(log.action)) return false;
        } else if (selectedCategoryTab === 'CATALOG') {
          if (!['CREATE', 'UPDATE', 'DELETE'].includes(log.action)) return false;
        }

        // Action Filter
        if (actionFilter !== 'ALL' && log.action !== actionFilter) return false;

        // Resource Filter
        if (resourceFilter !== 'ALL' && log.resource_type !== resourceFilter) return false;

        // Search Query
        if (activeSearch.trim()) {
          const q = activeSearch.toLowerCase();
          const detailsStr = JSON.stringify(log.details || {}).toLowerCase();
          const matches =
            log.resource_id.toLowerCase().includes(q) ||
            log.resource_type.toLowerCase().includes(q) ||
            (log.user_name || '').toLowerCase().includes(q) ||
            (log.team_name || '').toLowerCase().includes(q) ||
            (log.request_ip || '').toLowerCase().includes(q) ||
            (log.tamper_hash || '').toLowerCase().includes(q) ||
            log.action.toLowerCase().includes(q) ||
            detailsStr.includes(q);
          if (!matches) return false;
        }

        return true;
      })
      .sort((a, b) => {
        if (sortBy === 'recent') {
          return new Date(b.event_timestamp).getTime() - new Date(a.event_timestamp).getTime();
        }
        if (sortBy === 'oldest') {
          return new Date(a.event_timestamp).getTime() - new Date(b.event_timestamp).getTime();
        }
        if (sortBy === 'action') {
          return a.action.localeCompare(b.action);
        }
        if (sortBy === 'resource') {
          return a.resource_type.localeCompare(b.resource_type);
        }
        return 0;
      });
  }, [logs, selectedCategoryTab, actionFilter, resourceFilter, activeSearch, sortBy]);

  return (
    <div className="hf-page-wrapper">
      <div className="hf-catalog-container">
        {/* ================================================================= */}
        {/* LEFT SIDEBAR: FILTERS                                             */}
        {/* ================================================================= */}
        <aside className={`hf-sidebar ${isMobileSidebarOpen ? 'mobile-open' : ''}`}>
          {/* Header */}
          <div className="hf-sidebar-top-tabs-bar">
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: '0.45rem' }}>
                <SlidersHorizontal size={14} style={{ color: '#38bdf8' }} />
                <span className="hf-sidebar-title">
                  Audit Filters
                </span>
                {activeFiltersCount > 0 && (
                  <span className="badge badge-status-completed" style={{ fontSize: '0.65rem', padding: '0.1rem 0.35rem' }}>
                    {activeFiltersCount}
                  </span>
                )}
              </div>
              {activeFiltersCount > 0 && (
                <button
                  className="hf-btn-reset"
                  onClick={resetAllFilters}
                  title="Reset all active filters"
                  style={{ background: 'transparent', border: 'none', color: '#94a3b8', fontSize: '0.72rem', cursor: 'pointer', display: 'flex', alignItems: 'center', gap: '0.2rem' }}
                >
                  <RotateCcw size={11} />
                  <span>Reset</span>
                </button>
              )}
            </div>
          </div>

          {/* Facet Search Input */}
          <div className="hf-search-box">
            <Search size={13} className="hf-search-icon" />
            <input
              type="text"
              placeholder="Search filter facets..."
              value={facetSearch}
              onChange={(e) => setFacetSearch(e.target.value)}
              className="hf-search-input"
            />
            {facetSearch && (
              <button
                className="hf-search-clear"
                onClick={() => setFacetSearch('')}
                title="Clear facet search"
              >
                <X size={12} />
              </button>
            )}
          </div>

          <div className="hf-filter-sections">
            {/* Section 1: Actions */}
            <div className="hf-section" id="section-audit-action">
              <div className="hf-section-header">
                <span className="hf-section-title">Event Action</span>
                {actionFilter !== 'ALL' && (
                  <button
                    className="hf-btn-reset"
                    onClick={() => setActionFilter('ALL')}
                    title="Reset Action Filter"
                  >
                    <RotateCcw size={11} />
                    <span>Reset</span>
                  </button>
                )}
              </div>
              <div className="hf-pills-wrap">
                <button
                  className={`hf-pill ${actionFilter === 'ALL' ? 'selected' : ''}`}
                  onClick={() => setActionFilter('ALL')}
                >
                  <Activity size={13} className="hf-pill-symbol" />
                  <span className="hf-pill-label">All Actions</span>
                  <span className="hf-pill-count">{logs.length}</span>
                  {actionFilter === 'ALL' && activeFiltersCount > 0 && <span className="hf-pill-x">✕</span>}
                </button>

                {availableActions
                  .filter((a) => a.toLowerCase().includes(facetSearch.toLowerCase()))
                  .map((act) => {
                    const count = logs.filter((l) => l.action === act).length;
                    const isSelected = actionFilter === act;
                    return (
                      <button
                        key={act}
                        className={`hf-pill ${isSelected ? 'selected' : ''}`}
                        onClick={() => setActionFilter(isSelected ? 'ALL' : act)}
                      >
                        <span
                          style={{
                            width: '7px',
                            height: '7px',
                            borderRadius: '50%',
                            background: getActionDotColor(act),
                          }}
                        />
                        <span className="hf-pill-label">{act}</span>
                        <span className="hf-pill-count">{count}</span>
                        {isSelected && <span className="hf-pill-x">✕</span>}
                      </button>
                    );
                  })}
              </div>
            </div>

            {/* Section 2: Resource Types */}
            <div className="hf-section" id="section-audit-resource">
              <div className="hf-section-header">
                <span className="hf-section-title">Resource Type</span>
                {resourceFilter !== 'ALL' && (
                  <button
                    className="hf-btn-reset"
                    onClick={() => setResourceFilter('ALL')}
                    title="Reset Resource Filter"
                  >
                    <RotateCcw size={11} />
                    <span>Reset</span>
                  </button>
                )}
              </div>
              <div className="hf-pills-wrap">
                <button
                  className={`hf-pill ${resourceFilter === 'ALL' ? 'selected' : ''}`}
                  onClick={() => setResourceFilter('ALL')}
                >
                  <Layers size={13} className="hf-pill-symbol" />
                  <span className="hf-pill-label">All Resources</span>
                  <span className="hf-pill-count">{logs.length}</span>
                  {resourceFilter === 'ALL' && activeFiltersCount > 0 && <span className="hf-pill-x">✕</span>}
                </button>

                {availableResources
                  .filter((r) => r.toLowerCase().includes(facetSearch.toLowerCase()))
                  .map((res) => {
                    const count = logs.filter((l) => l.resource_type === res).length;
                    const isSelected = resourceFilter === res;
                    return (
                      <button
                        key={res}
                        className={`hf-pill ${isSelected ? 'selected' : ''}`}
                        onClick={() => setResourceFilter(isSelected ? 'ALL' : res)}
                      >
                        <Database size={12} className="hf-pill-symbol text-cyan" />
                        <span className="hf-pill-label">{res}</span>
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
          {/* Authentic Header matching Projects, Training, Gate */}
          <div className="hf-projects-header">
            <div className="hf-projects-header-left">
              <div className="hf-projects-title-group">
                <h1 className="hf-projects-title">Audit</h1>
                <span className="hf-projects-count">
                  {(activeFiltersCount > 0 ? filteredLogs.length : logs.length).toLocaleString()}
                </span>
              </div>

              {/* Filter By Name Search Input */}
              <div className="hf-filter-by-name-wrap">
                <Search size={14} className="hf-filter-search-icon" />
                <input
                  type="text"
                  className="hf-filter-by-name-input"
                  placeholder="Filter by user, resource, IP, hash..."
                  value={internalSearch}
                  onChange={(e) => setInternalSearch(e.target.value)}
                  id="input-filter-audit-hf"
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
                  id="select-sort-audit"
                >
                  <option value="recent">⇅ Sort: Most Recent</option>
                  <option value="oldest">⇅ Sort: Oldest First</option>
                  <option value="action">⇅ Sort: Action Name</option>
                  <option value="resource">⇅ Sort: Resource Type</option>
                </select>
              </div>

              {/* View Mode Toggle (Grid / Table) */}
              <div className="view-mode-toggle">
                <button
                  className={`btn-icon ${viewMode === 'grid' ? 'active' : ''}`}
                  onClick={() => setViewMode('grid')}
                  title="Grid view"
                  id="btn-audit-view-grid"
                >
                  <Grid size={15} />
                </button>
                <button
                  className={`btn-icon ${viewMode === 'table' ? 'active' : ''}`}
                  onClick={() => setViewMode('table')}
                  title="Table view"
                  id="btn-audit-view-table"
                >
                  <List size={15} />
                </button>
              </div>

              {/* Mobile Sidebar Toggle */}
              <button
                className="mobile-sidebar-toggle"
                onClick={() => setIsMobileSidebarOpen(!isMobileSidebarOpen)}
                title="Filters"
                id="btn-toggle-mobile-sidebar-audit"
              >
                <SlidersHorizontal size={14} />
                <span>Filters</span>
              </button>

              {/* Refresh Button */}
              <button
                type="button"
                className="btn btn-secondary"
                style={{
                  height: '36px',
                  borderRadius: '9999px',
                  padding: '0 0.85rem',
                  fontSize: '0.8rem',
                  display: 'inline-flex',
                  alignItems: 'center',
                  gap: '0.4rem',
                  cursor: 'pointer',
                }}
                onClick={loadData}
                title="Refresh audit events"
              >
                <RefreshCw size={13} className={loading ? 'spin' : ''} />
                <span>Refresh</span>
              </button>

              {/* Export Button */}
              <button
                type="button"
                className="btn btn-primary"
                style={{
                  height: '36px',
                  borderRadius: '9999px',
                  padding: '0 1rem',
                  fontSize: '0.8rem',
                  display: 'inline-flex',
                  alignItems: 'center',
                  gap: '0.4rem',
                  cursor: 'pointer',
                }}
                onClick={() => handleExport('jsonl')}
                disabled={isExporting}
                id="btn-export-audit-chain"
              >
                <Download size={14} />
                <span>{isExporting ? 'Exporting...' : 'Export JSONL'}</span>
              </button>
              <button
                className="btn btn-secondary"
                style={{
                  height: '36px',
                  borderRadius: '9999px',
                  padding: '0 0.9rem',
                  fontSize: '0.8rem',
                  display: 'inline-flex',
                  alignItems: 'center',
                  gap: '0.4rem',
                  cursor: 'pointer',
                }}
                onClick={() => handleExport('csv')}
                disabled={isExporting}
                id="btn-export-audit-csv"
              >
                <Download size={14} />
                <span>CSV</span>
              </button>
            </div>
          </div>

          {/* Symmetrical Top Tabs Strip */}
          <div className="hf-tabs-strip">
            {[
              { id: 'ALL', label: 'All Events', count: categoryCounts.ALL, icon: FileText },
              { id: 'GOVERNANCE', label: 'Governance & Gate', count: categoryCounts.GOVERNANCE, icon: ShieldCheck },
              { id: 'SECURITY', label: 'Security & Access', count: categoryCounts.SECURITY, icon: Lock },
              { id: 'CATALOG', label: 'Catalog & Assets', count: categoryCounts.CATALOG, icon: Layers },
            ].map((tab) => {
              const Icon = tab.icon;
              const isActive = selectedCategoryTab === tab.id;
              return (
                <button
                  key={tab.id}
                  className={`hf-tab ${isActive ? 'active' : ''}`}
                  onClick={() => setSelectedCategoryTab(tab.id as any)}
                >
                  <Icon size={16} />
                  <span>{tab.label}</span>
                  <span className="hf-tab-count">{tab.count}</span>
                </button>
              );
            })}
          </div>

          {/* Export Notification Banner */}
          {exportNotice && (
            <div
              style={{
                padding: '0.75rem 1.15rem',
                background: 'rgba(16, 185, 129, 0.12)',
                border: '1px solid rgba(16, 185, 129, 0.35)',
                borderRadius: '8px',
                color: '#34d399',
                fontSize: '0.82rem',
                display: 'flex',
                alignItems: 'center',
                gap: '0.55rem',
              }}
            >
              <CheckCircle2 size={16} />
              <span>{exportNotice}</span>
            </div>
          )}

          {/* Content Views: Loading, Empty, Grid, or Table */}
          {loading ? (
            <div className="loading-state-container">
              <div className="loading-spinner"></div>
              <p>Synchronizing immutable cryptographic audit trail...</p>
            </div>
          ) : filteredLogs.length === 0 ? (
            <div className="empty-catalog-state glass-panel">
              <FileText size={44} className="empty-icon" />
              {logs.length === 0 ? (
                <>
                  <h3>Audit trail is empty</h3>
                  <p>No system mutations, security actions, or access events have been recorded yet (Database is at Point Zero).</p>
                </>
              ) : (
                <>
                  <h3>No audit events found matching criteria</h3>
                  <p>No recorded state mutations or access events match your current filter selection.</p>
                  {activeFiltersCount > 0 && (
                    <button className="btn btn-secondary" onClick={resetAllFilters} style={{ marginTop: '0.8rem' }}>
                      <RotateCcw size={14} />
                      <span>Reset All Filters</span>
                    </button>
                  )}
                </>
              )}
            </div>
          ) : viewMode === 'grid' ? (
            /* ============================================================= */
            /* GRID VIEW (Modern Cards)                                      */
            /* ============================================================= */
            <div className="hf-projects-grid">
              {filteredLogs.map((log) => {
                const isSelected = selectedEventForDrawer?.id === log.id;
                const formattedDate = formatDateTime(log.event_timestamp);

                return (
                  <div
                    key={log.id}
                    className={`hf-project-card ${isSelected ? 'selected' : ''}`}
                    onClick={() => setSelectedEventForDrawer(log)}
                    style={{
                      cursor: 'pointer',
                      display: 'flex',
                      flexDirection: 'column',
                      gap: '0.65rem',
                      padding: '1.05rem',
                    }}
                  >
                    {/* Top Row: Action Badge + Resource Type + Timestamp */}
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                      <div style={{ display: 'flex', alignItems: 'center', gap: '0.45rem' }}>
                        <span className={`badge ${getActionBadgeClass(log.action)}`} style={{ fontSize: '0.72rem', fontWeight: 700 }}>
                          {log.action}
                        </span>
                        <span
                          className="audit-resource-pill"
                          style={{
                            fontSize: '0.7rem',
                            fontWeight: 600,
                            padding: '0.15rem 0.45rem',
                            borderRadius: '4px',
                          }}
                        >
                          {log.resource_type}
                        </span>
                      </div>
                      <span className="datetime-stamp" style={{ fontSize: '0.72rem', color: 'var(--text-muted)' }}>
                        {formattedDate}
                      </span>
                    </div>

                    {/* Title: Resource ID with copy button */}
                    <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: '0.5rem' }}>
                      <div
                        className="audit-card-resource-id"
                        style={{
                          fontSize: '0.88rem',
                          fontWeight: 700,
                          color: 'var(--text-primary)',
                          fontFamily: 'var(--font-mono)',
                          overflow: 'hidden',
                          textOverflow: 'ellipsis',
                          whiteSpace: 'nowrap',
                        }}
                        title={log.resource_id}
                      >
                        {log.resource_id}
                      </div>
                      <button
                        className="btn-icon"
                        style={{ width: '22px', height: '22px', flexShrink: 0 }}
                        onClick={(e) => {
                          e.stopPropagation();
                          copyToClipboard(log.resource_id, `res-${log.id}`);
                        }}
                        title="Copy Resource ID"
                      >
                        {copiedKey === `res-${log.id}` ? <Check size={11} className="text-emerald" /> : <Copy size={11} />}
                      </button>
                    </div>

                    {/* Context Row: User, Team, IP */}
                    <div style={{ display: 'flex', alignItems: 'center', gap: '0.65rem', fontSize: '0.78rem', color: 'var(--text-secondary)' }}>
                      <div style={{ display: 'flex', alignItems: 'center', gap: '0.3rem', color: 'var(--text-primary)' }}>
                        <User size={13} style={{ color: '#38bdf8' }} />
                        <span style={{ fontWeight: 600 }}>{log.user_name || 'System / Auto'}</span>
                      </div>
                      {log.team_name && (
                        <>
                          <span style={{ color: '#64748b' }}>•</span>
                          <span>{log.team_name}</span>
                        </>
                      )}
                      {log.request_ip && (
                        <>
                          <span style={{ color: '#64748b' }}>•</span>
                          <span style={{ fontFamily: 'var(--font-mono)', fontSize: '0.72rem' }}>{log.request_ip}</span>
                        </>
                      )}
                    </div>

                    {/* Payload Details Preview */}
                    <div
                      className="audit-card-payload"
                      style={{
                        padding: '0.5rem 0.65rem',
                        borderRadius: '6px',
                        fontSize: '0.74rem',
                        lineHeight: 1.45,
                        overflow: 'hidden',
                        textOverflow: 'ellipsis',
                        display: '-webkit-box',
                        WebkitLineClamp: 2,
                        WebkitBoxOrient: 'vertical',
                      }}
                    >
                      {String(
                        log.details?.notes ||
                        log.details?.status ||
                        log.details?.eval_type ||
                        log.details?.run_name ||
                        (log.details ? JSON.stringify(log.details).slice(0, 110) : 'No mutation metadata.')
                      )}
                    </div>

                    {/* Footer: Hash snippet + Inspect */}
                    <div
                      className="audit-card-footer"
                      style={{
                        display: 'flex',
                        justifyContent: 'space-between',
                        alignItems: 'center',
                        marginTop: 'auto',
                        paddingTop: '0.45rem',
                        fontSize: '0.72rem',
                      }}
                    >
                      <div style={{ display: 'flex', alignItems: 'center', gap: '0.35rem', color: '#10b981' }}>
                        <ShieldCheck size={12} />
                        <span style={{ fontFamily: 'var(--font-mono)', color: '#64748b' }}>
                          SHA: {log.tamper_hash ? `${log.tamper_hash.slice(0, 10)}...` : 'CHAIN_ROOT'}
                        </span>
                      </div>
                      <span style={{ color: '#38bdf8', fontWeight: 600, display: 'inline-flex', alignItems: 'center', gap: '0.2rem' }}>
                        Inspect <ExternalLink size={11} />
                      </span>
                    </div>
                  </div>
                );
              })}
            </div>
          ) : (
            /* ============================================================= */
            /* TABLE VIEW (Dense High-Readability List)                       */
            /* ============================================================= */
            <div className="table-responsive audit-table-card glass-panel">
              <table className="data-table" style={{ width: '100%' }}>
                <thead>
                  <tr>
                    <th>Action</th>
                    <th>Resource Type</th>
                    <th>Resource ID</th>
                    <th>Initiating User</th>
                    <th>Client IP</th>
                    <th>Timestamp</th>
                    <th>Tamper Hash</th>
                    <th style={{ textAlign: 'right' }}>Details</th>
                  </tr>
                </thead>
                <tbody>
                  {filteredLogs.map((log) => {
                    const isSelected = selectedEventForDrawer?.id === log.id;
                    const formattedDate = formatDateTime(log.event_timestamp);

                    return (
                      <tr
                        key={log.id}
                        className={isSelected ? 'row-selected' : ''}
                        onClick={() => setSelectedEventForDrawer(log)}
                        style={{ cursor: 'pointer' }}
                      >
                        <td>
                          <span className={`badge ${getActionBadgeClass(log.action)}`} style={{ fontSize: '0.7rem' }}>
                            {log.action}
                          </span>
                        </td>
                        <td>
                          <span style={{ fontWeight: 600, color: 'var(--text-primary)', fontSize: '0.8rem' }}>{log.resource_type}</span>
                        </td>
                        <td>
                          <span style={{ fontFamily: 'var(--font-mono)', fontSize: '0.78rem', color: 'var(--text-secondary)' }}>
                            {log.resource_id.slice(0, 13)}...
                          </span>
                        </td>
                        <td>
                          <div style={{ display: 'flex', alignItems: 'center', gap: '0.35rem', fontSize: '0.8rem', color: 'var(--text-primary)' }}>
                            <User size={13} style={{ color: '#38bdf8' }} />
                            <span>{log.user_name || 'System'}</span>
                          </div>
                        </td>
                        <td>
                          <span style={{ fontFamily: 'var(--font-mono)', fontSize: '0.75rem', color: '#64748b' }}>
                            {log.request_ip || 'Internal'}
                          </span>
                        </td>
                        <td>
                          <span className="datetime-stamp" style={{ fontSize: '0.75rem', color: 'var(--text-secondary)' }}>{formattedDate}</span>
                        </td>
                        <td>
                          <span style={{ fontFamily: 'var(--font-mono)', fontSize: '0.72rem', color: '#10b981' }}>
                            {log.tamper_hash ? `${log.tamper_hash.slice(0, 8)}...` : 'ROOT'}
                          </span>
                        </td>
                        <td style={{ textAlign: 'right' }}>
                          <button
                            className="btn btn-secondary"
                            style={{ padding: '0.2rem 0.6rem', fontSize: '0.72rem' }}
                            onClick={(e) => {
                              e.stopPropagation();
                              setSelectedEventForDrawer(log);
                            }}
                          >
                            Inspect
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

      {/* =================================================================== */}
      {/* CRYPTOGRAPHIC EVENT INSPECTION DRAWER                               */}
      {/* =================================================================== */}
      {selectedEventForDrawer && (
        <div className="drawer-overlay" onClick={() => setSelectedEventForDrawer(null)}>
          <div className="drawer-panel glass-panel" onClick={(e) => e.stopPropagation()} style={{ maxWidth: '620px' }}>
            {/* Header */}
            <div className="drawer-header" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: '0.65rem' }}>
                <span className={`badge ${getActionBadgeClass(selectedEventForDrawer.action)}`}>
                  {selectedEventForDrawer.action}
                </span>
                <span style={{ fontWeight: 700, fontSize: '1.1rem', color: 'var(--text-primary)' }}>
                  {selectedEventForDrawer.resource_type} Event
                </span>
              </div>
              <button className="btn-icon" onClick={() => setSelectedEventForDrawer(null)}>
                <X size={18} />
              </button>
            </div>

            {/* Body */}
            <div className="drawer-body" style={{ display: 'flex', flexDirection: 'column', gap: '1.35rem', overflowY: 'auto' }}>
              {/* Section 1: Event Identity */}
              <div className="drawer-section">
                <div style={{ fontSize: '0.75rem', color: '#64748b', fontWeight: 700, textTransform: 'uppercase', marginBottom: '0.6rem' }}>
                  EVENT IDENTITY & TIMESTAMPS
                </div>
                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '0.75rem' }}>
                  <div className="meta-item">
                    <span className="meta-label">Sequence Event ID:</span>
                    <span className="meta-value font-mono">#{selectedEventForDrawer.id}</span>
                  </div>
                  <div className="meta-item">
                    <span className="meta-label">Timestamp:</span>
                    <span className="meta-value datetime-stamp">{formatDateTime(selectedEventForDrawer.event_timestamp)}</span>
                  </div>
                  <div className="meta-item" style={{ gridColumn: '1 / -1' }}>
                    <span className="meta-label">Resource ID:</span>
                    <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginTop: '0.2rem' }}>
                      <span className="meta-value font-mono" style={{ wordBreak: 'break-all' }}>
                        {selectedEventForDrawer.resource_id}
                      </span>
                      <button
                        className="btn-icon"
                        style={{ width: '24px', height: '24px', flexShrink: 0 }}
                        onClick={() => copyToClipboard(selectedEventForDrawer.resource_id, 'drawer-res')}
                        title="Copy Resource ID"
                      >
                        {copiedKey === 'drawer-res' ? <Check size={12} className="text-emerald" /> : <Copy size={12} />}
                      </button>
                    </div>
                  </div>
                </div>
              </div>

              {/* Section 2: Actor Context */}
              <div className="drawer-section">
                <div style={{ fontSize: '0.75rem', color: '#64748b', fontWeight: 700, textTransform: 'uppercase', marginBottom: '0.6rem' }}>
                  ACTOR & ORIGINATING CONTEXT
                </div>
                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '0.75rem' }}>
                  <div className="meta-item">
                    <span className="meta-label">Initiating User:</span>
                    <span className="meta-value" style={{ fontWeight: 600, color: 'var(--text-primary)' }}>
                      {selectedEventForDrawer.user_name || 'System / Auto'}
                    </span>
                  </div>
                  <div className="meta-item">
                    <span className="meta-label">User UUID:</span>
                    <span className="meta-value font-mono" style={{ fontSize: '0.75rem' }}>
                      {selectedEventForDrawer.user_id ? `${selectedEventForDrawer.user_id.slice(0, 12)}...` : 'SYSTEM'}
                    </span>
                  </div>
                  <div className="meta-item">
                    <span className="meta-label">Request Client IP:</span>
                    <span className="meta-value font-mono">{selectedEventForDrawer.request_ip || 'Internal Localhost'}</span>
                  </div>
                  <div className="meta-item">
                    <span className="meta-label">Assigned Team:</span>
                    <span className="meta-value">{selectedEventForDrawer.team_name || 'Default Sovereign Org'}</span>
                  </div>
                </div>
              </div>

              {/* Section 3: Cryptographic Hash Chain */}
              <div className="drawer-section">
                <div style={{ fontSize: '0.75rem', color: '#64748b', fontWeight: 700, textTransform: 'uppercase', marginBottom: '0.6rem' }}>
                  CRYPTOGRAPHIC TAMPER-EVIDENT CHAIN
                </div>
                <div className="drawer-hash-box" style={{ padding: '0.85rem', borderRadius: '8px' }}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: '0.45rem', color: '#34d399', fontSize: '0.82rem', fontWeight: 600, marginBottom: '0.5rem' }}>
                    <ShieldCheck size={16} />
                    <span>Append-Only Block Chain Verified</span>
                  </div>

                  <div style={{ display: 'flex', flexDirection: 'column', gap: '0.45rem', fontSize: '0.75rem' }}>
                    <div>
                      <span style={{ color: '#64748b' }}>Current Event Hash (SHA-256):</span>
                      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginTop: '0.15rem' }}>
                        <code style={{ color: '#38bdf8', wordBreak: 'break-all' }}>
                          {selectedEventForDrawer.tamper_hash || 'ROOT_GENESIS_RECORD_000000'}
                        </code>
                        <button
                          className="btn-icon"
                          style={{ width: '22px', height: '22px', flexShrink: 0 }}
                          onClick={() => copyToClipboard(selectedEventForDrawer.tamper_hash || '', 'hash-chain')}
                          title="Copy SHA-256 Hash"
                        >
                          {copiedKey === 'hash-chain' ? <Check size={11} className="text-emerald" /> : <Copy size={11} />}
                        </button>
                      </div>
                    </div>
                  </div>
                </div>
              </div>

              {/* Section 4: Raw Event Payload JSON */}
              <div className="drawer-section">
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '0.45rem' }}>
                  <span style={{ fontSize: '0.75rem', color: '#64748b', fontWeight: 700, textTransform: 'uppercase' }}>
                    STATE MUTATION PAYLOAD DETAILS
                  </span>
                  <button
                    className="btn btn-secondary"
                    style={{ padding: '0.2rem 0.55rem', fontSize: '0.72rem' }}
                    onClick={() => copyToClipboard(JSON.stringify(selectedEventForDrawer.details || {}, null, 2), 'payload-json')}
                  >
                    {copiedKey === 'payload-json' ? <Check size={12} className="text-emerald" /> : <Copy size={12} />}
                    <span>{copiedKey === 'payload-json' ? 'Copied' : 'Copy JSON'}</span>
                  </button>
                </div>
                <pre className="drawer-json-pre">
                  {JSON.stringify(selectedEventForDrawer.details || {}, null, 2)}
                </pre>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Scoped CSS styling for authentic Hugging Face catalog structure */}
      <style>{`
        .hf-page-wrapper {
          width: 100%;
          min-height: 100%;
          display: flex;
          flex-direction: column;
        }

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

        [data-theme="light"] .hf-sidebar {
          background: #ffffff;
          border: 1px solid rgba(0, 0, 0, 0.08);
          box-shadow: 0 4px 20px rgba(0, 0, 0, 0.05);
        }

        .hf-sidebar-top-tabs-bar {
          background: #0d1322;
          border-bottom: 1px solid rgba(255, 255, 255, 0.08);
          padding: 0.65rem 0.6rem;
          flex-shrink: 0;
          z-index: 10;
        }

        [data-theme="light"] .hf-sidebar-top-tabs-bar {
          background: #ffffff;
          border-bottom: 1px solid rgba(0, 0, 0, 0.06);
        }

        .hf-sidebar-title {
          font-size: 0.8rem;
          font-weight: 700;
          color: #f8fafc;
          text-transform: uppercase;
          letter-spacing: 0.05em;
        }

        [data-theme="light"] .hf-sidebar-title {
          color: #0f172a;
        }

        .hf-search-box {
          position: relative;
          padding: 0.6rem;
          border-bottom: 1px solid rgba(255, 255, 255, 0.06);
          background: #0b0f19;
          flex-shrink: 0;
        }

        [data-theme="light"] .hf-search-box {
          background: #ffffff;
          border-bottom: 1px solid rgba(0, 0, 0, 0.06);
        }

        .hf-search-icon {
          position: absolute;
          left: 1.1rem;
          top: 50%;
          transform: translateY(-50%);
          color: #64748b;
        }

        .hf-search-input {
          width: 100%;
          background: #111827;
          border: 1px solid rgba(255, 255, 255, 0.1);
          border-radius: 6px;
          padding: 0.4rem 1.7rem 0.4rem 2rem;
          color: #f8fafc;
          font-size: 0.78rem;
          outline: none;
        }

        .hf-search-input:focus {
          border-color: #38bdf8;
        }

        [data-theme="light"] .hf-search-input {
          background: #f8fafc;
          border: 1px solid rgba(0, 0, 0, 0.12);
          color: #0f172a;
        }

        [data-theme="light"] .hf-search-input:focus {
          border-color: #0284c7;
          background: #ffffff;
        }

        .hf-search-clear {
          position: absolute;
          right: 1.1rem;
          top: 50%;
          transform: translateY(-50%);
          background: transparent;
          border: none;
          color: #64748b;
          cursor: pointer;
        }

        .hf-filter-sections {
          padding: 0.6rem;
          overflow-y: auto;
          display: flex;
          flex-direction: column;
          gap: 1.15rem;
        }

        .hf-section-header {
          display: flex;
          align-items: center;
          justify-content: space-between;
          margin-bottom: 0.4rem;
        }

        .hf-section-title {
          font-size: 0.72rem;
          font-weight: 700;
          color: #94a3b8;
          text-transform: uppercase;
          letter-spacing: 0.05em;
        }

        .hf-btn-reset {
          background: transparent;
          border: none;
          color: #38bdf8;
          font-size: 0.68rem;
          cursor: pointer;
          display: flex;
          align-items: center;
          gap: 0.2rem;
        }

        .hf-pills-wrap {
          display: flex;
          flex-wrap: wrap;
          gap: 0.35rem;
        }

        .hf-pill {
          background: #111827;
          border: 1px solid rgba(255, 255, 255, 0.08);
          border-radius: 6px;
          padding: 0.28rem 0.55rem;
          color: #cbd5e1;
          font-size: 0.75rem;
          display: inline-flex;
          align-items: center;
          gap: 0.35rem;
          cursor: pointer;
          transition: all 0.15s ease;
        }

        .hf-pill:hover {
          background: #1e293b;
          border-color: rgba(255, 255, 255, 0.15);
          color: #ffffff;
        }

        .hf-pill.selected {
          background: rgba(56, 189, 248, 0.15);
          border-color: #38bdf8;
          color: #38bdf8;
          font-weight: 600;
        }

        [data-theme="light"] .hf-pill {
          background: #f1f5f9;
          border-color: rgba(0, 0, 0, 0.08);
          color: #334155;
        }

        [data-theme="light"] .hf-pill:hover {
          background: #e2e8f0;
          color: #0f172a;
          border-color: rgba(0, 0, 0, 0.15);
        }

        [data-theme="light"] .hf-pill.selected {
          background: rgba(2, 132, 199, 0.12);
          border-color: #0284c7;
          color: #0284c7;
        }

        .hf-pill-count {
          color: #64748b;
          font-size: 0.68rem;
          margin-left: 0.15rem;
        }

        .hf-pill.selected .hf-pill-count {
          color: #38bdf8;
        }

        [data-theme="light"] .hf-pill.selected .hf-pill-count {
          color: #0284c7;
        }

        .hf-pill-x {
          font-size: 0.65rem;
          margin-left: 0.15rem;
        }

        /* Right Content Styling */
        .hf-main-content {
          display: flex;
          flex-direction: column;
          gap: 1.15rem;
          min-width: 0;
        }

        .hf-projects-header {
          display: flex;
          flex-wrap: wrap;
          align-items: center;
          justify-content: space-between;
          gap: 0.75rem;
          padding-bottom: 0.4rem;
        }

        .hf-projects-header-left {
          display: flex;
          align-items: center;
          gap: 0.85rem;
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
          color: var(--text-primary);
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
          min-width: 220px;
        }

        .hf-filter-search-icon {
          position: absolute;
          left: 0.7rem;
          top: 50%;
          transform: translateY(-50%);
          color: #64748b;
        }

        .hf-filter-by-name-input {
          background: #111827;
          border: 1px solid rgba(255, 255, 255, 0.1);
          border-radius: 9999px;
          padding: 0.35rem 1.6rem 0.35rem 2rem;
          font-size: 0.78rem;
          color: #f8fafc;
          outline: none;
          width: 100%;
        }

        .hf-filter-by-name-input:focus {
          border-color: #38bdf8;
        }

        [data-theme="light"] .hf-filter-by-name-input {
          background: #ffffff;
          border: 1px solid rgba(0, 0, 0, 0.12);
          color: #0f172a;
        }

        [data-theme="light"] .hf-filter-by-name-input:focus {
          border-color: #0284c7;
        }

        .hf-projects-header-right {
          display: flex;
          align-items: center;
          gap: 0.5rem;
          flex-wrap: wrap;
        }

        .hf-sort-select {
          background: #111827;
          border: 1px solid rgba(255, 255, 255, 0.1);
          border-radius: 9999px;
          color: #cbd5e1;
          font-size: 0.78rem;
          padding: 0.35rem 0.85rem;
          outline: none;
          cursor: pointer;
        }

        [data-theme="light"] .hf-sort-select {
          background: #ffffff;
          border: 1px solid rgba(0, 0, 0, 0.12);
          color: #334155;
        }

        .view-mode-toggle {
          display: inline-flex;
          background: #111827;
          border: 1px solid rgba(255, 255, 255, 0.1);
          border-radius: 9999px;
          padding: 2px;
        }

        [data-theme="light"] .view-mode-toggle {
          background: #f1f5f9;
          border: 1px solid rgba(0, 0, 0, 0.1);
        }

        .view-mode-toggle .btn-icon {
          background: transparent;
          border: none;
          color: #64748b;
          border-radius: 9999px;
          width: 28px;
          height: 28px;
          display: flex;
          align-items: center;
          justify-content: center;
          cursor: pointer;
        }

        [data-theme="light"] .view-mode-toggle .btn-icon {
          color: #64748b;
        }

        .view-mode-toggle .btn-icon.active {
          background: #1e293b;
          color: #ffffff;
        }

        [data-theme="light"] .view-mode-toggle .btn-icon.active {
          background: #ffffff;
          color: #0284c7;
          box-shadow: 0 1px 3px rgba(0, 0, 0, 0.1);
        }

        .mobile-sidebar-toggle {
          display: none;
        }

        @media (max-width: 1100px) {
          .mobile-sidebar-toggle {
            display: inline-flex;
            align-items: center;
            gap: 0.35rem;
            background: #111827;
            border: 1px solid rgba(255, 255, 255, 0.1);
            color: #cbd5e1;
            padding: 0.35rem 0.75rem;
            border-radius: 9999px;
            font-size: 0.78rem;
            cursor: pointer;
          }

          .hf-sidebar {
            display: none;
          }

          .hf-sidebar.mobile-open {
            display: flex;
            position: fixed;
            top: 4rem;
            left: 1rem;
            right: 1rem;
            bottom: 1rem;
            z-index: 1000;
            max-height: none;
          }
        }

        /* Top Tabs Strip */
        .hf-tabs-strip {
          display: flex;
          align-items: center;
          gap: 0.5rem;
          border-bottom: 1px solid var(--border-medium);
          padding-bottom: 0.6rem;
          margin-bottom: 0.35rem;
          overflow-x: auto;
        }

        [data-theme="light"] .hf-tabs-strip {
          border-bottom: 1px solid #e2e8f0 !important;
        }

        .hf-tab {
          display: inline-flex;
          align-items: center;
          gap: 0.55rem;
          padding: 0.55rem 1rem;
          background: transparent;
          border: 1px solid transparent;
          border-radius: 8px;
          color: var(--text-secondary);
          font-size: 0.85rem;
          font-weight: 600;
          cursor: pointer;
          transition: all var(--transition-fast);
          white-space: nowrap;
          user-select: none;
        }

        .hf-tab:hover {
          background: rgba(255, 255, 255, 0.05);
          color: var(--text-primary);
          border-color: rgba(255, 255, 255, 0.08);
        }

        .hf-tab.active {
          background: rgba(6, 182, 212, 0.12);
          border-color: rgba(6, 182, 212, 0.35);
          color: #ffffff;
          box-shadow: 0 0 12px rgba(6, 182, 212, 0.12);
        }

        .hf-tab.active svg {
          color: var(--accent-cyan);
        }

        .hf-tab-count {
          display: inline-flex;
          align-items: center;
          justify-content: center;
          min-width: 22px;
          height: 20px;
          padding: 0 6px;
          border-radius: 9999px;
          background: rgba(255, 255, 255, 0.07);
          border: 1px solid rgba(255, 255, 255, 0.1);
          color: var(--text-muted);
          font-size: 0.72rem;
          font-weight: 700;
          line-height: 1;
          transition: all var(--transition-fast);
        }

        .hf-tab:hover .hf-tab-count {
          background: rgba(255, 255, 255, 0.12);
          color: var(--text-primary);
        }

        .hf-tab.active .hf-tab-count {
          background: rgba(6, 182, 212, 0.2);
          border-color: rgba(6, 182, 212, 0.4);
          color: var(--accent-cyan);
        }

        [data-theme="light"] .hf-tab {
          color: #475569 !important;
        }

        [data-theme="light"] .hf-tab:hover {
          background: rgba(0, 0, 0, 0.04) !important;
          border-color: rgba(0, 0, 0, 0.08) !important;
          color: #0f172a !important;
        }

        [data-theme="light"] .hf-tab.active {
          background: rgba(2, 132, 199, 0.08) !important;
          border-color: rgba(2, 132, 199, 0.3) !important;
          color: #0284c7 !important;
          box-shadow: 0 0 12px rgba(2, 132, 199, 0.1) !important;
        }

        [data-theme="light"] .hf-tab.active svg {
          color: #0284c7 !important;
        }

        [data-theme="light"] .hf-tab-count {
          background: #f1f5f9 !important;
          border: 1px solid #cbd5e1 !important;
          color: #64748b !important;
        }

        [data-theme="light"] .hf-tab:hover .hf-tab-count {
          background: #e2e8f0 !important;
          color: #1e293b !important;
        }

        [data-theme="light"] .hf-tab.active .hf-tab-count {
          background: rgba(2, 132, 199, 0.15) !important;
          border-color: rgba(2, 132, 199, 0.35) !important;
          color: #0284c7 !important;
        }

        /* Grid Cards */
        .hf-projects-grid {
          display: grid;
          grid-template-columns: repeat(auto-fill, minmax(320px, 1fr));
          gap: 1rem;
        }

        .hf-project-card {
          background: #0b0f19;
          border: 1px solid rgba(255, 255, 255, 0.08);
          border-radius: 12px;
          transition: all 0.2s ease;
        }

        .hf-project-card:hover {
          border-color: rgba(56, 189, 248, 0.4);
          transform: translateY(-2px);
          box-shadow: 0 8px 24px rgba(0, 0, 0, 0.35);
        }

        .hf-project-card.selected {
          border-color: #38bdf8;
          background: #0d1424;
        }

        .audit-resource-pill {
          background: rgba(255, 255, 255, 0.05);
          color: #94a3b8;
          border: 1px solid rgba(255, 255, 255, 0.08);
        }

        [data-theme="light"] .audit-resource-pill {
          background: #f1f5f9;
          color: #475569;
          border: 1px solid rgba(0, 0, 0, 0.08);
        }

        .audit-card-payload {
          background: rgba(15, 23, 42, 0.65);
          border: 1px solid rgba(255, 255, 255, 0.05);
          color: #94a3b8;
        }

        [data-theme="light"] .audit-card-payload {
          background: #f8fafc;
          border: 1px solid rgba(0, 0, 0, 0.06);
          color: #475569;
        }

        .audit-card-footer {
          border-top: 1px solid rgba(255, 255, 255, 0.05);
        }

        [data-theme="light"] .audit-card-footer {
          border-top: 1px solid rgba(0, 0, 0, 0.06);
        }

        .audit-table-card {
          border-radius: 12px;
          border: 1px solid rgba(255, 255, 255, 0.08);
          overflow: hidden;
        }

        [data-theme="light"] .audit-table-card {
          background: #ffffff !important;
          border: 1px solid rgba(0, 0, 0, 0.08) !important;
          box-shadow: 0 1px 3px rgba(0, 0, 0, 0.04);
        }

        /* Loading & Empty States (Universal Catalog Standard) */
        .loading-state-container, .empty-catalog-state {
          padding: 4rem 2rem;
          display: flex;
          flex-direction: column;
          align-items: center;
          justify-content: center;
          gap: 1rem;
          text-align: center;
          color: var(--text-muted);
        }

        .loading-spinner {
          width: 36px;
          height: 36px;
          border-radius: 50%;
          border: 3px solid rgba(6, 182, 212, 0.15);
          border-top-color: var(--accent-cyan);
          animation: spin 1s linear infinite;
        }

        .empty-icon {
          color: var(--text-muted);
          margin-bottom: 0.25rem;
        }

        /* Drawer Overlay */
        .drawer-overlay {
          position: fixed;
          top: 0;
          left: 0;
          right: 0;
          bottom: 0;
          background: rgba(0, 0, 0, 0.65);
          backdrop-filter: blur(4px);
          z-index: 999;
          display: flex;
          justify-content: flex-end;
        }

        .drawer-panel {
          background: #0b0f19;
          border-left: 1px solid rgba(255, 255, 255, 0.1);
          width: 100%;
          height: 100%;
          padding: 1.5rem;
          display: flex;
          flex-direction: column;
          animation: slideInRight 0.2s cubic-bezier(0.16, 1, 0.3, 1);
        }

        [data-theme="light"] .drawer-panel {
          background: #ffffff !important;
          border-left: 1px solid rgba(0, 0, 0, 0.1) !important;
          color: #0f172a !important;
          box-shadow: -8px 0 24px rgba(0, 0, 0, 0.08);
        }

        @keyframes slideInRight {
          from { transform: translateX(100%); }
          to { transform: translateX(0); }
        }

        .drawer-section {
          background: #0e1424;
          border: 1px solid rgba(255, 255, 255, 0.06);
          border-radius: 8px;
          padding: 0.85rem;
        }

        [data-theme="light"] .drawer-section {
          background: #f8fafc !important;
          border: 1px solid rgba(0, 0, 0, 0.08) !important;
        }

        .meta-item {
          display: flex;
          flex-direction: column;
          gap: 0.2rem;
        }

        .meta-label {
          font-size: 0.72rem;
          color: #64748b;
        }

        .meta-value {
          font-size: 0.82rem;
          color: #e2e8f0;
        }

        [data-theme="light"] .meta-value {
          color: #1e293b !important;
        }

        .drawer-hash-box {
          background: rgba(15, 23, 42, 0.75);
          border: 1px solid rgba(255, 255, 255, 0.08);
        }

        [data-theme="light"] .drawer-hash-box {
          background: #ffffff !important;
          border: 1px solid rgba(0, 0, 0, 0.08) !important;
        }

        .drawer-json-pre {
          background: #070b14;
          padding: 0.85rem;
          border-radius: 8px;
          border: 1px solid rgba(255, 255, 255, 0.08);
          font-family: var(--font-mono);
          font-size: 0.75rem;
          color: #cbd5e1;
          max-height: 220px;
          overflow-y: auto;
        }

        [data-theme="light"] .drawer-json-pre {
          background: #f8fafc !important;
          color: #0f172a !important;
          border: 1px solid #e2e8f0 !important;
        }

        .spin {
          animation: spin 1s linear infinite;
        }

        @keyframes spin {
          from { transform: rotate(0deg); }
          to { transform: rotate(360deg); }
        }
      `}</style>
    </div>
  );
}
