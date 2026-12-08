import { useLocation, useNavigate } from 'react-router-dom';
import {
  Layers,
  GitBranch,
  Database,
  Activity,
  CheckCircle,
  FileText,
  Server,
} from 'lucide-react';

export type NavTab = 'models' | 'datasets' | 'runs' | 'approvals' | 'audit';

interface SidebarProps {
  activeTab?: NavTab;
  onTabSelect?: (tab: NavTab) => void;
  selectedModelId?: string | null;
  onClearSelectedModel?: () => void;
  selectedDatasetId?: string | null;
  onClearSelectedDataset?: () => void;
  selectedRunId?: string | null;
  onClearSelectedRun?: () => void;
}

export function Sidebar({
  onTabSelect,
  selectedModelId,
  onClearSelectedModel,
  selectedDatasetId,
  onClearSelectedDataset,
  selectedRunId,
  onClearSelectedRun,
}: SidebarProps) {
  const location = useLocation();
  const navigate = useNavigate();

  const pathname = location.pathname;
  const isModelDetail = pathname.startsWith('/models/') && pathname.length > 8;
  const isModels = pathname.startsWith('/models') || pathname === '/';

  const isDatasetDetail = pathname.startsWith('/datasets/') && pathname.length > 10;
  const isDatasets = pathname.startsWith('/datasets');

  const isRunDetail = pathname.startsWith('/runs/') && pathname.length > 6;
  const isRuns = pathname.startsWith('/runs');

  const isApprovals = pathname.startsWith('/approvals');
  const isAudit = pathname.startsWith('/audit');

  const handleNav = (path: string, tab: NavTab, clearFn?: () => void) => {
    navigate(path);
    if (onTabSelect) onTabSelect(tab);
    if (clearFn) clearFn();
  };

  return (
    <aside className="sidebar-container">
      <div className="sidebar-section-title">PLATFORM MODULES</div>

      <nav className="sidebar-nav">
        <button
          className={`sidebar-nav-item ${isModels && !isModelDetail ? 'active' : ''}`}
          onClick={() => handleNav('/models', 'models', onClearSelectedModel)}
        >
          <Layers size={18} className="nav-icon" />
          <span className="nav-label">Model</span>
        </button>

        {(isModelDetail || selectedModelId) && (
          <div className="sidebar-subnav-group">
            <div className="subnav-indicator-line" />
            <div className="subnav-active-model">
              <GitBranch size={15} className="subnav-icon" />
              <span className="subnav-text">Lineage & Details</span>
            </div>
          </div>
        )}

        <button
          className={`sidebar-nav-item ${isDatasets && !isDatasetDetail ? 'active' : ''}`}
          onClick={() => handleNav('/datasets', 'datasets', onClearSelectedDataset)}
        >
          <Database size={18} className="nav-icon" />
          <span className="nav-label">Datasets</span>
        </button>

        {(isDatasetDetail || (selectedDatasetId && isDatasets)) && (
          <div className="sidebar-subnav-group">
            <div className="subnav-indicator-line" />
            <div className="subnav-active-model">
              <GitBranch size={15} className="subnav-icon" />
              <span className="subnav-text">Versions & lakeFS</span>
            </div>
          </div>
        )}

        <button
          className={`sidebar-nav-item ${isRuns && !isRunDetail ? 'active' : ''}`}
          onClick={() => handleNav('/runs', 'runs', onClearSelectedRun)}
        >
          <Activity size={18} className="nav-icon" />
          <span className="nav-label">Training</span>
        </button>

        {(isRunDetail || (selectedRunId && isRuns)) && (
          <div className="sidebar-subnav-group">
            <div className="subnav-indicator-line" />
            <div className="subnav-active-model">
              <Activity size={15} className="subnav-icon" />
              <span className="subnav-text">Telemetry & Loss</span>
            </div>
          </div>
        )}

        <button
          className={`sidebar-nav-item ${isApprovals ? 'active' : ''}`}
          onClick={() => handleNav('/approvals', 'approvals')}
        >
          <CheckCircle size={18} className="nav-icon" />
          <span className="nav-label">Gate</span>
        </button>


        <button
          className={`sidebar-nav-item ${isAudit ? 'active' : ''}`}
          onClick={() => handleNav('/audit', 'audit')}
        >
          <FileText size={18} className="nav-icon" />
          <span className="nav-label">Audit</span>
        </button>
      </nav>

      <div className="sidebar-footer">
        <div className="cluster-health-card glass-panel">
          <div className="health-header">
            <Server size={14} className="health-icon" />
            <span className="health-title">Cluster Services</span>
            <span className="health-dot" />
          </div>
          <div className="health-metrics">
            <div className="health-item">
              <span className="health-label">API Gateway</span>
              <span className="health-value text-emerald">ONLINE (8336)</span>
            </div>
            <div className="health-item">
              <span className="health-label">PostgreSQL 16</span>
              <span className="health-value text-emerald">READY (5432)</span>
            </div>
            <div className="health-item">
              <span className="health-label">RustFS / S3 Object Store</span>
              <span className="health-value text-emerald">HEALTHY (9000)</span>
            </div>
            <div className="health-item">
              <span className="health-label">lakeFS & MLflow</span>
              <span className="health-value text-cyan">ACTIVE</span>
            </div>
          </div>
        </div>
      </div>

      <style>{`
        .sidebar-container {
          width: 260px;
          min-width: 260px;
          background: rgba(10, 14, 24, 0.7);
          backdrop-filter: blur(20px);
          -webkit-backdrop-filter: blur(20px);
          border-right: 1px solid var(--border-subtle);
          display: flex;
          flex-direction: column;
          padding: 1.5rem 1rem;
          height: calc(100vh - 61px);
          position: sticky;
          top: 61px;
        }

        .sidebar-section-title {
          font-size: 0.65rem;
          font-weight: 700;
          letter-spacing: 0.12em;
          color: var(--text-muted);
          padding: 0 0.75rem 0.75rem;
        }

        .sidebar-nav {
          display: flex;
          flex-direction: column;
          gap: 0.35rem;
          flex: 1;
        }

        .sidebar-nav-item {
          display: flex;
          align-items: center;
          gap: 0.75rem;
          padding: 0.65rem 0.85rem;
          border-radius: 9px;
          background: transparent;
          border: 1px solid transparent;
          color: var(--text-secondary);
          font-size: 0.85rem;
          font-weight: 500;
          cursor: pointer;
          transition: all var(--transition-fast);
          text-align: left;
          width: 100%;
        }

        .sidebar-nav-item:hover {
          background: rgba(255, 255, 255, 0.04);
          color: var(--text-primary);
          border-color: var(--border-subtle);
        }

        .sidebar-nav-item.active {
          background: linear-gradient(90deg, rgba(6, 182, 212, 0.15), rgba(6, 182, 212, 0.04));
          border-color: rgba(6, 182, 212, 0.35);
          color: #ffffff;
          box-shadow: 0 0 15px rgba(6, 182, 212, 0.15);
        }

        .sidebar-nav-item.active .nav-icon {
          color: var(--accent-cyan);
        }

        .nav-label {
          flex: 1;
        }

        .nav-badge-count {
          padding: 0.1rem 0.45rem;
          border-radius: 9999px;
          background: rgba(6, 182, 212, 0.2);
          color: var(--accent-cyan);
          font-size: 0.7rem;
          font-weight: 600;
        }

        .nav-chip-phase {
          font-size: 0.62rem;
          font-weight: 600;
          padding: 0.1rem 0.4rem;
          border-radius: 4px;
          background: rgba(255, 255, 255, 0.05);
          color: var(--text-muted);
        }

        .nav-chip-live {
          font-size: 0.62rem;
          font-weight: 600;
          padding: 0.1rem 0.4rem;
          border-radius: 4px;
          background: rgba(16, 185, 129, 0.15);
          color: #34d399;
        }

        .nav-chip-done {
          font-size: 0.62rem;
          font-weight: 600;
          padding: 0.1rem 0.4rem;
          border-radius: 4px;
          background: rgba(99, 102, 241, 0.15);
          color: #a5b4fc;
        }

        .sidebar-subnav-group {
          display: flex;
          align-items: center;
          gap: 0.5rem;
          padding-left: 1.5rem;
          margin-top: -0.1rem;
          margin-bottom: 0.3rem;
        }

        .subnav-active-model {
          display: flex;
          align-items: center;
          gap: 0.45rem;
          padding: 0.4rem 0.75rem;
          border-radius: 6px;
          background: rgba(6, 182, 212, 0.08);
          border: 1px solid rgba(6, 182, 212, 0.25);
          color: var(--accent-cyan);
          font-size: 0.75rem;
          font-weight: 600;
          width: 100%;
        }

        .sidebar-footer {
          margin-top: auto;
          padding-top: 1rem;
        }

        .cluster-health-card {
          padding: 0.85rem;
          font-size: 0.75rem;
        }

        .health-header {
          display: flex;
          align-items: center;
          gap: 0.45rem;
          margin-bottom: 0.6rem;
          font-weight: 600;
          color: var(--text-secondary);
        }

        .health-title {
          flex: 1;
          font-size: 0.72rem;
          text-transform: uppercase;
          letter-spacing: 0.05em;
        }

        .health-dot {
          width: 6px;
          height: 6px;
          border-radius: 50%;
          background: #10b981;
          box-shadow: 0 0 6px #10b981;
        }

        .health-metrics {
          display: flex;
          flex-direction: column;
          gap: 0.35rem;
        }

        .health-item {
          display: flex;
          justify-content: space-between;
          font-size: 0.68rem;
        }

        .health-label {
          color: var(--text-muted);
        }

        .text-emerald {
          color: #34d399;
          font-weight: 600;
          font-family: var(--font-mono);
        }

        .text-cyan {
          color: #22d3ee;
          font-weight: 600;
          font-family: var(--font-mono);
        }
      `}</style>
    </aside>
  );
};
