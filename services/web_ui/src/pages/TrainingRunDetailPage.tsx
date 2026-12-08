import { useState, useEffect, useCallback } from 'react';
import type { FormEvent } from 'react';
import { useParams, useNavigate, useLocation } from 'react-router-dom';
import {
  ArrowLeft,
  Activity,
  GitBranch,
  Cpu,
  Server,
  Clock,
  Terminal,
  Copy,
  Check,
  CheckCircle,
  XCircle,
  FileCode,
  Layers,
  Sliders,
  X,
  Plus,
  Zap,
  CheckCircle2,
  HardDrive,
  Target,
  TrendingUp,
  RefreshCw,
  Download,
  ExternalLink,
  Sparkles,
  RotateCcw,
  Play,
  ChevronDown,
  Network,
  Code2,
} from 'lucide-react';
import type { TrainingRun, RunStatus, Model, ModelVersion } from '../types';
import { api } from '../services/api';
import { LineageGraph } from '../components/LineageGraph';
import { TrainingScriptModal } from '../components/TrainingScriptModal';

interface TrainingRunDetailPageProps {
  run?: TrainingRun;
  onBack?: () => void;
  onRunUpdated?: (updated: TrainingRun) => void;
}

export function TrainingRunDetailPage({
  run,
  onBack,
  onRunUpdated,
}: TrainingRunDetailPageProps) {
  const { id } = useParams<{ id: string }>();
  const location = useLocation();
  const navigate = useNavigate();
  const locationRun = (location.state as { run?: TrainingRun } | undefined)?.run;
  const initialRun = run || (locationRun && (!id || locationRun.id === id) ? locationRun : null);

  const [currentRun, setCurrentRun] = useState<TrainingRun | null>(initialRun);
  const [loading, setLoading] = useState<boolean>(!initialRun && Boolean(id));
  const [loadError, setLoadError] = useState<string | null>(null);

  const [activeTab, setActiveTab] = useState<'metrics' | 'hardware' | 'config' | 'lineage'>('metrics');
  const [copiedKey, setCopiedKey] = useState<string | null>(null);
  const [hoveredLossIndex, setHoveredLossIndex] = useState<number | null>(null);
  const [hoveredAccIndex, setHoveredAccIndex] = useState<number | null>(null);

  // Curve layout mode: 'dual' (both side by side) | 'loss-only' | 'accuracy-only'
  const [curveLayout, setCurveLayout] = useState<'dual' | 'loss-only' | 'accuracy-only'>('dual');

  // Live telemetry polling state
  const [isPollingLive, setIsPollingLive] = useState<boolean>(false);
  const [lastRefreshedAt, setLastRefreshedAt] = useState<Date>(new Date());

  // Training Script Generator modal state
  const [isTrainingScriptModalOpen, setIsTrainingScriptModalOpen] = useState(false);

  // Log metric modal
  const [isMetricModalOpen, setIsMetricModalOpen] = useState(false);
  const [newStep, setNewStep] = useState<number>(
    (initialRun?.metrics?.current_step || 0) + 100
  );
  const [newLoss, setNewLoss] = useState<number>(
    Math.max(0.05, Number(((initialRun?.metrics?.current_loss || 1.5) - 0.05).toFixed(3)))
  );
  const [newValLoss, setNewValLoss] = useState<number>(
    Math.max(0.08, Number(((initialRun?.metrics?.val_loss || 1.6) - 0.04).toFixed(3)))
  );
  const [newAccuracy, setNewAccuracy] = useState<number>(
    Math.min(0.99, Number(((initialRun?.metrics?.current_accuracy || 0.65) + 0.03).toFixed(3)))
  );
  const [newValAccuracy, setNewValAccuracy] = useState<number>(
    Math.min(0.98, Number(((initialRun?.metrics?.val_accuracy || 0.62) + 0.02).toFixed(3)))
  );
  const [isSubmitting, setIsSubmitting] = useState(false);

  // Model & Checkpoint export states
  const [outputVersions, setOutputVersions] = useState<{ model: Model; version: ModelVersion }[]>([]);
  const [associatedVersion, setAssociatedVersion] = useState<ModelVersion | null>(null);
  const [associatedModel, setAssociatedModel] = useState<Model | null>(null);
  const [isDownloading, setIsDownloading] = useState<boolean>(false);

  // Temporary mock data generator state
  const [isGeneratingMock, setIsGeneratingMock] = useState<boolean>(false);
  const [mockMenuOpen, setMockMenuOpen] = useState<boolean>(false);
  const [mockToast, setMockToast] = useState<string | null>(null);

  // Initial load
  useEffect(() => {
    if (!id) return;
    if (!currentRun) {
      setLoadError(null);
      api.getTrainingRun(id)
        .then((r) => {
          if (r) {
            setCurrentRun(r);
            setNewStep((r.metrics?.current_step || 0) + 100);
            setNewLoss(Math.max(0.05, Number(((r.metrics?.current_loss || 1.5) - 0.05).toFixed(3))));
            setNewValLoss(Math.max(0.08, Number(((r.metrics?.val_loss || 1.6) - 0.04).toFixed(3))));
            if (r.metrics?.current_accuracy !== undefined) {
              setNewAccuracy(Math.min(0.99, Number((Number(r.metrics.current_accuracy) + 0.02).toFixed(3))));
            }
          } else {
            setLoadError(`Training run "${id}" not found.`);
          }
        })
        .catch((err) => {
          setLoadError(err?.message || 'Failed to load training run.');
        })
        .finally(() => setLoading(false));
    }
  }, [id, currentRun]);

  // Live auto-polling every 3 seconds if run is RUNNING (for external training workers)
  useEffect(() => {
    if (!id || !currentRun || currentRun.status !== 'RUNNING') {
      setIsPollingLive(false);
      return;
    }

    setIsPollingLive(true);
    const interval = setInterval(async () => {
      try {
        const freshRun = await api.getTrainingRun(id);
        if (freshRun) {
          setCurrentRun(freshRun);
          setLastRefreshedAt(new Date());
          onRunUpdated?.(freshRun);
          if (freshRun.status !== 'RUNNING') {
            setIsPollingLive(false);
          }
        }
      } catch (err) {
        console.warn('Telemetry polling error:', err);
      }
    }, 3000);

    return () => clearInterval(interval);
  }, [id, currentRun?.status, onRunUpdated]);

  const refreshAssociatedModel = useCallback(async (runId: string) => {
    try {
      const models = await api.getModels();
      const matched: { model: Model; version: ModelVersion }[] = [];
      for (const m of models) {
        const detailed = await api.getModel(m.id);
        const foundVersions = detailed?.versions?.filter(
          (v) => v.training_run_id === runId
        ) || [];
        for (const fv of foundVersions) {
          matched.push({ model: detailed!, version: fv });
        }
      }
      setOutputVersions(matched);
      if (matched.length > 0) {
        setAssociatedVersion((prev) => {
          if (prev && matched.some((item) => item.version.id === prev.id)) {
            return prev;
          }
          return matched[0].version;
        });
        setAssociatedModel((prev) => {
          if (prev && matched.some((item) => item.model.id === prev.id)) {
            return prev;
          }
          return matched[0].model;
        });
      } else {
        setAssociatedVersion(null);
        setAssociatedModel(null);
      }
    } catch {
      // ignore
    }
  }, []);

  // Check for associated model & version in catalog
  useEffect(() => {
    if (currentRun?.id) {
      refreshAssociatedModel(currentRun.id);
    }
  }, [currentRun?.id, currentRun?.status, refreshAssociatedModel]);

  const handleBack = () => {
    if (onBack) {
      onBack();
    } else {
      navigate('/runs');
    }
  };

  if (loading) {
    return (
      <div className="training-detail-page" style={{ padding: '4rem 2rem', textAlign: 'center' }}>
        <div style={{ display: 'inline-block', width: 36, height: 36, border: '3px solid rgba(255,255,255,0.1)', borderTopColor: 'var(--accent-blue)', borderRadius: '50%', animation: 'spin 1s linear infinite' }} />
        <p style={{ marginTop: '1rem', color: 'var(--text-secondary)' }}>Loading training run details...</p>
      </div>
    );
  }

  if (loadError || !currentRun) {
    return (
      <div className="training-detail-page" style={{ padding: '4rem 2rem', textAlign: 'center' }}>
        <h3 style={{ color: 'var(--accent-red, #ef4444)', marginBottom: '0.8rem', fontSize: '1.25rem' }}>Training Run Not Found</h3>
        <p style={{ color: 'var(--text-secondary)', marginBottom: '1.5rem' }}>{loadError || 'The requested training run could not be found or access is restricted.'}</p>
        <button className="btn btn-secondary" onClick={handleBack}>
          <ArrowLeft size={16} />
          <span>Back to Training Runs</span>
        </button>
      </div>
    );
  }

  const handleCopy = (text: string, key: string) => {
    navigator.clipboard.writeText(text);
    setCopiedKey(key);
    setTimeout(() => setCopiedKey(null), 2000);
  };

  const handleStatusChange = async (newStatus: RunStatus) => {
    const updated = await api.updateRunStatus(currentRun.id, newStatus);
    setCurrentRun(updated);
    onRunUpdated?.(updated);
  };

  const handleLogMetricSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setIsSubmitting(true);
    try {
      const updated = await api.logRunMetrics(
        currentRun.id,
        {
          loss: Number(newLoss),
          val_loss: Number(newValLoss),
          accuracy: Number(newAccuracy),
          val_accuracy: Number(newValAccuracy),
          val_perplexity: Number(Math.exp(newValLoss).toFixed(2)),
          tokens_per_sec: currentRun.metrics.tokens_per_sec || 3500,
        },
        Number(newStep)
      );
      setCurrentRun(updated);
      onRunUpdated?.(updated);
      setIsMetricModalOpen(false);
      setNewStep((prev) => prev + 100);
      setNewLoss((prev) => Math.max(0.05, Number((prev - 0.04).toFixed(3))));
      setNewValLoss((prev) => Math.max(0.08, Number((prev - 0.03).toFixed(3))));
      setNewAccuracy((prev) => Math.min(0.99, Number((prev + 0.02).toFixed(3))));
      setNewValAccuracy((prev) => Math.min(0.98, Number((prev + 0.015).toFixed(3))));
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleGenerateMock = async (options?: { status?: RunStatus; resetEmpty?: boolean }) => {
    if (!currentRun) return;
    setIsGeneratingMock(true);
    setMockMenuOpen(false);
    try {
      const updated = await api.generateMockRunData(currentRun.id, options);
      setCurrentRun(updated);
      onRunUpdated?.(updated);
      setNewStep((updated.metrics?.current_step || 0) + 100);
      setNewLoss(Math.max(0.05, Number(((updated.metrics?.current_loss || 0.4) - 0.02).toFixed(3))));
      setNewValLoss(Math.max(0.08, Number(((updated.metrics?.val_loss || 0.45) - 0.02).toFixed(3))));
      if (updated.metrics?.current_accuracy !== undefined) {
        setNewAccuracy(Math.min(0.99, Number((Number(updated.metrics.current_accuracy) + 0.01).toFixed(3))));
      }
      if (options?.resetEmpty) {
        setAssociatedVersion(null);
        setAssociatedModel(null);
        setMockToast('Training run metrics reset to empty state.');
      } else {
        await refreshAssociatedModel(updated.id);
        setMockToast('Mock telemetry and convergence curves successfully generated!');
      }
      setTimeout(() => setMockToast(null), 4000);
    } catch (err: any) {
      setMockToast(`Error generating mock data: ${err?.message || 'Unknown error'}`);
      setTimeout(() => setMockToast(null), 4000);
    } finally {
      setIsGeneratingMock(false);
    }
  };

  const handleDownloadRunCheckpoint = async () => {
    if (!associatedVersion) return;
    try {
      setIsDownloading(true);
      const res = await api.getModelDownloadUrl(associatedVersion.id);
      if (res.download_url && res.download_url.startsWith('http')) {
        const a = document.createElement('a');
        a.href = res.download_url;
        a.download = res.filename || `${currentRun?.run_name || 'model'}.safetensors`;
        document.body.appendChild(a);
        a.click();
        document.body.removeChild(a);
      } else {
        const blob = new Blob(
          [
            JSON.stringify(
              {
                registry: 'ProvenanceHub Official Model Catalog',
                model_name: associatedModel?.name || currentRun?.base_model_name || 'model',
                version_tag: associatedVersion.version_tag || '1.0.0',
                storage_uri: associatedVersion.storage_uri,
                training_run_id: currentRun?.id,
                weights_checksum_sha256: associatedVersion.weights_checksum_sha256,
                exported_at: new Date().toISOString(),
                download_commands: {
                  aws_s3: `aws s3 cp ${associatedVersion.storage_uri} ./weights/`,
                  s3_cli: `aws s3 cp ${associatedVersion.storage_uri} ./weights/`,
                },
              },
              null,
              2
            ),
          ],
          { type: 'application/json' }
        );
        const url = URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = url;
        a.download = `${associatedModel?.name || currentRun?.run_name || 'model'}-artifact.json`;
        document.body.appendChild(a);
        a.click();
        document.body.removeChild(a);
        URL.revokeObjectURL(url);
      }
    } catch (e) {
      console.error('Download failed', e);
    } finally {
      setIsDownloading(false);
    }
  };

  const history = currentRun.metrics.history || [];

  // SVG Chart Dimensions & Calculations
  const chartWidth = 560;
  const chartHeight = 220;
  const paddingLeft = 46;
  const paddingRight = 24;
  const paddingTop = 18;
  const paddingBottom = 32;

  const innerWidth = chartWidth - paddingLeft - paddingRight;
  const innerHeight = chartHeight - paddingTop - paddingBottom;

  // Helper functions to gracefully resolve loss and accuracy with aliases & fallbacks
  const getLossValue = (pt: any): number | undefined => {
    if (pt.loss !== undefined && pt.loss !== null) return Number(pt.loss);
    if (pt.train_loss !== undefined && pt.train_loss !== null) return Number(pt.train_loss);
    return undefined;
  };

  const getValLossValue = (pt: any): number | undefined => {
    if (pt.val_loss !== undefined && pt.val_loss !== null) return Number(pt.val_loss);
    if (pt.eval_loss !== undefined && pt.eval_loss !== null) return Number(pt.eval_loss);
    return undefined;
  };

  const getAccValue = (pt: any): number | undefined => {
    if (pt.accuracy !== undefined && pt.accuracy !== null) return Number(pt.accuracy);
    if (pt.train_accuracy !== undefined && pt.train_accuracy !== null) return Number(pt.train_accuracy);
    if (pt.acc !== undefined && pt.acc !== null) return Number(pt.acc);
    if (pt.cer !== undefined && pt.cer !== null) return Math.max(0, Math.min(1.0, 1.0 - Number(pt.cer)));
    return undefined;
  };

  const getValAccValue = (pt: any): number | undefined => {
    if (pt.val_accuracy !== undefined && pt.val_accuracy !== null) return Number(pt.val_accuracy);
    if (pt.eval_accuracy !== undefined && pt.eval_accuracy !== null) return Number(pt.eval_accuracy);
    if (pt.val_acc !== undefined && pt.val_acc !== null) return Number(pt.val_acc);
    if (pt.wer !== undefined && pt.wer !== null) return Math.max(0, Math.min(1.0, 1.0 - Number(pt.wer)));
    return undefined;
  };

  const lossHistory = history.filter((h) => getLossValue(h) !== undefined);
  const minLoss = 0;
  const maxLoss = lossHistory.length > 0
    ? Math.max(...lossHistory.map((h) => getLossValue(h) || 0), 1.0) * 1.15
    : 5.0;
  const minStep = history.length > 0 ? history[0].step : 0;
  const maxStep = history.length > 0 ? Math.max(...history.map((h) => h.step), 1) : 10000;

  const getX = (step: number) => {
    if (maxStep === minStep) return paddingLeft;
    return paddingLeft + ((step - minStep) / (maxStep - minStep)) * innerWidth;
  };

  const getY = (loss: number) => {
    if (maxLoss === minLoss) return paddingTop + innerHeight;
    return paddingTop + innerHeight - ((loss - minLoss) / (maxLoss - minLoss)) * innerHeight;
  };

  // Build SVG Path for training loss
  const lossPath = lossHistory
    .map((pt, i) => `${i === 0 ? 'M' : 'L'} ${getX(pt.step).toFixed(1)} ${getY(getLossValue(pt) || 0).toFixed(1)}`)
    .join(' ');

  // Build Area Path for training loss fill
  const lossAreaPath =
    lossHistory.length > 0
      ? `${lossPath} L ${getX(lossHistory[lossHistory.length - 1].step).toFixed(1)} ${(paddingTop + innerHeight).toFixed(1)} L ${getX(lossHistory[0].step).toFixed(1)} ${(paddingTop + innerHeight).toFixed(1)} Z`
      : '';

  // Build SVG Path for validation loss
  const valHistory = history.filter((h) => getValLossValue(h) !== undefined);
  const valLossPath = valHistory
    .map((pt, i) => `${i === 0 ? 'M' : 'L'} ${getX(pt.step).toFixed(1)} ${getY(getValLossValue(pt) || 0).toFixed(1)}`)
    .join(' ');

  // Build SVG Path for Accuracy (0.0 to 1.0)
  const getYAcc = (acc: number) => {
    const clamped = Math.max(0, Math.min(1.0, acc));
    return paddingTop + innerHeight - clamped * innerHeight;
  };

  const accHistory = history.filter((h) => getAccValue(h) !== undefined);
  const accPath = accHistory
    .map((pt, i) => `${i === 0 ? 'M' : 'L'} ${getX(pt.step).toFixed(1)} ${getYAcc(getAccValue(pt) || 0).toFixed(1)}`)
    .join(' ');

  const accAreaPath =
    accHistory.length > 0
      ? `${accPath} L ${getX(accHistory[accHistory.length - 1].step).toFixed(1)} ${(paddingTop + innerHeight).toFixed(1)} L ${getX(accHistory[0].step).toFixed(1)} ${(paddingTop + innerHeight).toFixed(1)} Z`
      : '';

  const valAccHistory = history.filter((h) => getValAccValue(h) !== undefined);
  const valAccPath = valAccHistory
    .map((pt, i) => `${i === 0 ? 'M' : 'L'} ${getX(pt.step).toFixed(1)} ${getYAcc(getValAccValue(pt) || 0).toFixed(1)}`)
    .join(' ');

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

  const currentStep = currentRun.metrics.current_step || 0;
  const totalSteps = currentRun.metrics.total_steps || 1;
  const progressPct = Math.min(100, Math.round((currentStep / totalSteps) * 100));

  return (
    <div className="training-detail-page" style={{ display: 'flex', flexDirection: 'column', gap: '1.5rem' }}>
      {/* 1. Top Breadcrumb */}
      <div className="detail-breadcrumb" style={{ display: 'flex', alignItems: 'center', gap: '0.75rem' }}>
        <button className="breadcrumb-back-btn" onClick={handleBack} id="btn-back-to-runs">
          <ArrowLeft size={16} />
          <span>Back to Training Runs</span>
        </button>
        <span className="breadcrumb-separator" style={{ color: '#475569' }}>/</span>
        <span className="breadcrumb-current" style={{ fontWeight: 700, color: '#38bdf8' }}>
          {currentRun.run_name}
        </span>
      </div>

      {/* 2. Symmetrical Two-Column Header Card */}
      <div className="detail-header-card glass-panel" style={{ padding: '2rem' }}>
        <div style={{ display: 'grid', gridTemplateColumns: '1fr auto', gap: '2.5rem', alignItems: 'start' }}>
          {/* Left Column: Run Metadata & Identity */}
          <div style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: '0.6rem', flexWrap: 'wrap' }}>
              <span className={`badge ${getStatusBadgeClass(currentRun.status)}`}>
                {currentRun.status}
              </span>
              {isPollingLive && (
                <span
                  className="badge"
                  style={{
                    background: 'rgba(16, 185, 129, 0.15)',
                    border: '1px solid rgba(16, 185, 129, 0.4)',
                    color: '#34d399',
                    display: 'inline-flex',
                    alignItems: 'center',
                    gap: '0.4rem',
                    fontWeight: 600,
                    fontSize: '0.72rem',
                  }}
                  title={`Streaming telemetry live (updated ${lastRefreshedAt.toLocaleTimeString()})`}
                >
                  <RefreshCw size={11} style={{ animation: 'spin 3s linear infinite' }} />
                  <span>LIVE STREAMING</span>
                </span>
              )}
              <span className="hardware-chip">
                <Cpu size={12} />
                <span>
                  {currentRun.hardware_info.gpu_count}x {currentRun.hardware_info.gpu_type}
                </span>
              </span>
              <span className="badge badge-lakefs">
                <GitBranch size={12} />
                <span>{currentRun.git_branch || 'main'}</span>
              </span>
              <span className="mlflow-chip">
                <Terminal size={12} />
                <span>MLflow: {currentRun.mlflow_run_id || 'mlflow-run'}</span>
                <button
                  className="btn-icon"
                  style={{ width: '18px', height: '18px', padding: 0 }}
                  onClick={() => handleCopy(currentRun.mlflow_run_id || '', 'mlflow')}
                  title="Copy MLflow Run ID"
                >
                  {copiedKey === 'mlflow' ? <Check size={11} className="text-emerald" /> : <Copy size={11} />}
                </button>
              </span>
              <span className="tag-pill" style={{ display: 'inline-flex', alignItems: 'center', gap: '0.35rem' }}>
                <span>Commit:</span>
                <code style={{ color: '#a5b4fc' }}>{currentRun.git_commit_hash.slice(0, 8)}</code>
                <button
                  className="btn-icon"
                  style={{ width: '18px', height: '18px', padding: 0 }}
                  onClick={() => handleCopy(currentRun.git_commit_hash, 'git')}
                  title="Copy Git Commit"
                >
                  {copiedKey === 'git' ? <Check size={11} className="text-emerald" /> : <Copy size={11} />}
                </button>
              </span>
            </div>

            <h1 style={{ fontSize: '2rem', fontWeight: 800, color: 'var(--text-primary)', margin: 0, letterSpacing: '-0.02em' }}>
              {currentRun.run_name}
            </h1>

            <div style={{ color: 'var(--text-secondary)', fontSize: '0.95rem', display: 'flex', alignItems: 'center', gap: '0.75rem', flexWrap: 'wrap' }}>
              <span>
                Base Model:{' '}
                <strong style={{ color: 'var(--text-primary)' }}>
                  {currentRun.base_model_name || 'Scratch Pretraining'}
                </strong>
              </span>
              <span style={{ color: 'var(--text-muted)' }}>•</span>
              <span>
                Input Dataset:{' '}
                <strong style={{ color: 'var(--accent-cyan, #0284c7)' }}>
                  {currentRun.dataset_name || 'None'} ({currentRun.dataset_version_tag || 'v1.0'})
                </strong>
              </span>
              <span style={{ color: 'var(--text-muted)' }}>•</span>
              <span>
                Cluster:{' '}
                <strong style={{ color: 'var(--text-primary)' }}>
                  {currentRun.hardware_info.cluster_name || 'tehran-dc1-compute'}
                </strong>
              </span>
            </div>
          </div>

          {/* Right Column: Actions & Quick Telemetry Grid */}
          <div style={{ display: 'flex', flexDirection: 'column', gap: '1.25rem', minWidth: '320px' }}>
            <div style={{ display: 'flex', flexDirection: 'column', gap: '0.6rem' }}>
              {/* Temporary Fake Data Generator Button */}
              <div
                style={{
                  display: 'flex',
                  alignItems: 'stretch',
                  background: 'linear-gradient(135deg, rgba(147, 51, 234, 0.12) 0%, rgba(79, 70, 229, 0.12) 100%)',
                  border: '1px dashed rgba(168, 85, 247, 0.5)',
                  borderRadius: 'var(--radius-md)',
                  padding: '0.35rem',
                  position: 'relative',
                  gap: '0.35rem',
                }}
              >
                <button
                  type="button"
                  className="btn"
                  onClick={() => handleGenerateMock({ status: 'RUNNING' })}
                  disabled={isGeneratingMock}
                  id="btn-generate-fake-data"
                  style={{
                    flex: 1,
                    background: 'linear-gradient(135deg, #7e22ce 0%, #4338ca 100%)',
                    border: 'none',
                    color: '#ffffff',
                    fontWeight: 700,
                    fontSize: '0.84rem',
                    padding: '0.55rem 0.85rem',
                    justifyContent: 'center',
                    boxShadow: '0 2px 10px rgba(126, 34, 206, 0.35)',
                    cursor: isGeneratingMock ? 'not-allowed' : 'pointer',
                    display: 'flex',
                    alignItems: 'center',
                    gap: '0.45rem',
                  }}
                  title="Generate simulated training metrics and curves for this run"
                >
                  <Sparkles size={16} style={{ animation: isGeneratingMock ? 'spin 1s linear infinite' : undefined }} />
                  <span>{isGeneratingMock ? 'Generating Data...' : 'Generate Mock Data'}</span>
                  <span
                    style={{
                      fontSize: '0.68rem',
                      background: 'rgba(255, 255, 255, 0.22)',
                      padding: '0.1rem 0.4rem',
                      borderRadius: '4px',
                      fontWeight: 700,
                      letterSpacing: '0.04em',
                    }}
                  >
                    MOCK
                  </span>
                </button>

                <button
                  type="button"
                  className="btn"
                  onClick={() => setMockMenuOpen((prev) => !prev)}
                  disabled={isGeneratingMock}
                  id="btn-fake-data-options"
                  style={{
                    background: 'rgba(126, 34, 206, 0.25)',
                    border: '1px solid rgba(168, 85, 247, 0.4)',
                    color: '#e9d5ff',
                    padding: '0 0.55rem',
                    borderRadius: 'var(--radius-sm)',
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'center',
                    cursor: 'pointer',
                  }}
                  title="Simulation options"
                >
                  <ChevronDown
                    size={15}
                    style={{ transform: mockMenuOpen ? 'rotate(180deg)' : 'none', transition: 'transform 0.2s' }}
                  />
                </button>

                {/* Options Dropdown Menu */}
                {mockMenuOpen && (
                  <div
                    style={{
                      position: 'absolute',
                      top: 'calc(100% + 6px)',
                      left: 0,
                      right: 0,
                      background: '#0f172a',
                      border: '1px solid rgba(168, 85, 247, 0.4)',
                      borderRadius: 'var(--radius-md)',
                      padding: '0.5rem',
                      boxShadow: '0 10px 30px rgba(0, 0, 0, 0.75)',
                      zIndex: 100,
                      display: 'flex',
                      flexDirection: 'column',
                      gap: '0.35rem',
                    }}
                  >
                    <button
                      type="button"
                      onClick={() => handleGenerateMock({ status: 'RUNNING' })}
                      style={{
                        display: 'flex',
                        alignItems: 'center',
                        gap: '0.5rem',
                        padding: '0.5rem 0.75rem',
                        background: 'transparent',
                        border: 'none',
                        color: '#38bdf8',
                        borderRadius: 'var(--radius-sm)',
                        fontSize: '0.8rem',
                        cursor: 'pointer',
                        textAlign: 'left',
                        fontWeight: 600,
                        transition: 'background 0.15s',
                      }}
                      onMouseEnter={(e) => (e.currentTarget.style.background = 'rgba(56, 189, 248, 0.12)')}
                      onMouseLeave={(e) => (e.currentTarget.style.background = 'transparent')}
                    >
                      <Play size={14} />
                      <span>Active Run (RUNNING - 80% Progress)</span>
                    </button>

                    <button
                      type="button"
                      onClick={() => handleGenerateMock({ status: 'COMPLETED' })}
                      style={{
                        display: 'flex',
                        alignItems: 'center',
                        gap: '0.5rem',
                        padding: '0.5rem 0.75rem',
                        background: 'transparent',
                        border: 'none',
                        color: '#34d399',
                        borderRadius: 'var(--radius-sm)',
                        fontSize: '0.8rem',
                        cursor: 'pointer',
                        textAlign: 'left',
                        fontWeight: 600,
                        transition: 'background 0.15s',
                      }}
                      onMouseEnter={(e) => (e.currentTarget.style.background = 'rgba(52, 211, 153, 0.12)')}
                      onMouseLeave={(e) => (e.currentTarget.style.background = 'transparent')}
                    >
                      <CheckCircle size={14} />
                      <span>Completed Run (COMPLETED - 100%)</span>
                    </button>

                    <div style={{ height: '1px', background: 'rgba(255, 255, 255, 0.1)', margin: '0.2rem 0' }} />

                    <button
                      type="button"
                      onClick={() => handleGenerateMock({ resetEmpty: true })}
                      style={{
                        display: 'flex',
                        alignItems: 'center',
                        gap: '0.5rem',
                        padding: '0.5rem 0.75rem',
                        background: 'transparent',
                        border: 'none',
                        color: '#f87171',
                        borderRadius: 'var(--radius-sm)',
                        fontSize: '0.8rem',
                        cursor: 'pointer',
                        textAlign: 'left',
                        fontWeight: 500,
                        transition: 'background 0.15s',
                      }}
                      onMouseEnter={(e) => (e.currentTarget.style.background = 'rgba(239, 68, 68, 0.12)')}
                      onMouseLeave={(e) => (e.currentTarget.style.background = 'transparent')}
                    >
                      <RotateCcw size={14} />
                      <span>Reset to Empty State (PENDING)</span>
                    </button>
                  </div>
                )}
              </div>

              {/* Generate / View Training Script */}
              <button
                type="button"
                className="btn btn-secondary btn-generate-training-script"
                onClick={() => setIsTrainingScriptModalOpen(true)}
                id="btn-run-generate-training-script"
                style={{
                  width: '100%',
                  justifyContent: 'center',
                  fontSize: '0.82rem',
                  padding: '0.55rem 0.75rem',
                  display: 'flex',
                  alignItems: 'center',
                  gap: '0.45rem',
                }}
                title="Generate or view reproducible Python training script for this run"
              >
                <Code2 size={15} />
                <span>Generate Training Script</span>
              </button>

              {currentRun.status === 'RUNNING' && (
                <>
                  <button
                    className="btn btn-primary"
                    onClick={() => setIsMetricModalOpen(true)}
                    id="btn-log-metrics"
                    style={{ width: '100%', justifyContent: 'center' }}
                  >
                    <Plus size={16} />
                    <span>Log Metric Step</span>
                  </button>
                  <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '0.5rem' }}>
                    <button
                      className="btn btn-secondary"
                      onClick={() => handleStatusChange('COMPLETED')}
                      style={{ color: '#34d399', fontSize: '0.82rem', padding: '0.55rem', justifyContent: 'center' }}
                      id="btn-complete-run"
                    >
                      <CheckCircle size={15} />
                      <span>Mark Completed</span>
                    </button>
                    <button
                      className="btn btn-secondary"
                      onClick={() => handleStatusChange('KILLED')}
                      style={{ color: '#fb7185', fontSize: '0.82rem', padding: '0.55rem', justifyContent: 'center' }}
                      id="btn-terminate-run"
                    >
                      <XCircle size={15} />
                      <span>Terminate Run</span>
                    </button>
                  </div>
                </>
              )}
              {currentRun.status === 'COMPLETED' && (
                <div style={{ display: 'flex', flexDirection: 'column', gap: '0.6rem' }}>
                  <div
                    style={{
                      display: 'flex',
                      alignItems: 'center',
                      justifyContent: 'center',
                      gap: '0.5rem',
                      padding: '0.65rem 0.75rem',
                      background: 'rgba(16, 185, 129, 0.12)',
                      border: '1px solid rgba(16, 185, 129, 0.3)',
                      borderRadius: 'var(--radius-md)',
                      color: '#34d399',
                      fontWeight: 700,
                      fontSize: '0.82rem',
                    }}
                  >
                    <CheckCircle size={15} />
                    <span>TRAINING COMPLETED</span>
                  </div>

                  <button
                    className="btn btn-primary"
                    onClick={handleDownloadRunCheckpoint}
                    disabled={isDownloading}
                    id="btn-download-run-weights"
                    style={{
                      width: '100%',
                      justifyContent: 'center',
                      background: 'linear-gradient(135deg, #10b981 0%, #059669 100%)',
                      border: '1px solid #34d399',
                      color: '#ffffff',
                      fontWeight: 600,
                      fontSize: '0.82rem',
                      padding: '0.6rem 0.75rem',
                      boxShadow: '0 4px 12px rgba(16, 185, 129, 0.25)',
                    }}
                  >
                    <Download size={15} />
                    <span>{isDownloading ? 'Generating Link...' : 'Download Model Weights (.safetensors)'}</span>
                  </button>

                  {associatedModel && (
                    <button
                      className="btn btn-secondary"
                      onClick={() => navigate(`/models/${associatedModel.id}`)}
                      id="btn-view-in-catalog"
                      style={{
                        width: '100%',
                        justifyContent: 'center',
                        fontSize: '0.8rem',
                        padding: '0.5rem 0.75rem',
                        color: '#38bdf8',
                        borderColor: 'rgba(56, 189, 248, 0.3)',
                      }}
                    >
                      <ExternalLink size={14} />
                      <span>View in Model Catalog</span>
                    </button>
                  )}
                </div>
              )}
              {currentRun.status === 'FAILED' && (
                <div
                  style={{
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'center',
                    gap: '0.5rem',
                    padding: '0.75rem',
                    background: 'rgba(239, 68, 68, 0.12)',
                    border: '1px solid rgba(239, 68, 68, 0.3)',
                    borderRadius: 'var(--radius-md)',
                    color: '#f87171',
                    fontWeight: 700,
                    fontSize: '0.85rem',
                  }}
                >
                  <XCircle size={16} />
                  <span>FAILED — INSPECT WORKER LOGS</span>
                </div>
              )}
            </div>

            {/* Quick Metrics Bar (Symmetrical 4-grid) */}
            <div className="training-quick-metrics">
              <div>
                <div className="metric-title" style={{ fontSize: '0.7rem', color: 'var(--text-secondary)', textTransform: 'uppercase', fontWeight: 600 }}>
                  Step Progress
                </div>
                <div style={{ fontSize: '1.15rem', fontWeight: 700, color: '#0284c7', fontFamily: 'var(--font-mono)' }}>
                  {progressPct}%
                </div>
                <div style={{ fontSize: '0.72rem', color: 'var(--text-secondary)', fontFamily: 'var(--font-mono)' }}>
                  {currentStep.toLocaleString()} / {totalSteps.toLocaleString()}
                </div>
              </div>
              <div>
                <div className="metric-title" style={{ fontSize: '0.7rem', color: 'var(--text-secondary)', textTransform: 'uppercase', fontWeight: 600 }}>
                  Loss (Train / Val)
                </div>
                <div style={{ fontSize: '1.15rem', fontWeight: 700, color: '#0891b2', fontFamily: 'var(--font-mono)' }}>
                  {currentRun.metrics.current_loss !== undefined
                    ? Number(currentRun.metrics.current_loss).toFixed(3)
                    : '—'}
                  {currentRun.metrics.val_loss !== undefined && (
                    <span style={{ fontSize: '0.78rem', color: '#c084fc', marginLeft: '0.35rem' }}>
                      / {Number(currentRun.metrics.val_loss).toFixed(3)}
                    </span>
                  )}
                </div>
              </div>
              <div>
                <div className="metric-title" style={{ fontSize: '0.7rem', color: 'var(--text-secondary)', textTransform: 'uppercase', fontWeight: 600 }}>
                  Accuracy (Train / Val)
                </div>
                <div style={{ fontSize: '1.15rem', fontWeight: 700, color: '#059669', fontFamily: 'var(--font-mono)' }}>
                  {currentRun.metrics.current_accuracy !== undefined
                    ? `${(Number(currentRun.metrics.current_accuracy) * 100).toFixed(1)}%`
                    : '—'}
                  {currentRun.metrics.val_accuracy !== undefined && (
                    <span style={{ fontSize: '0.78rem', color: '#d97706', marginLeft: '0.35rem' }}>
                      / {(Number(currentRun.metrics.val_accuracy) * 100).toFixed(1)}%
                    </span>
                  )}
                </div>
              </div>
              <div>
                <div className="metric-title" style={{ fontSize: '0.7rem', color: 'var(--text-secondary)', textTransform: 'uppercase', fontWeight: 600 }}>
                  Runtime
                </div>
                <div style={{ fontSize: '1.1rem', fontWeight: 700, color: 'var(--text-primary)', fontFamily: 'var(--font-mono)' }}>
                  <Clock size={13} style={{ display: 'inline', marginRight: 4, verticalAlign: 'middle' }} />
                  {currentRun.status === 'COMPLETED' ? '48h 00m' : '14h 22m'}
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>

      {/* 3. Navigation Tabs Bar */}
      <div className="tabs-header-bar">
        <button
          className={`tab-item ${activeTab === 'metrics' ? 'active' : ''}`}
          onClick={() => setActiveTab('metrics')}
          id="tab-btn-run-metrics"
        >
          <Activity size={16} />
          <span>Metrics, Loss & Accuracy Curves</span>
        </button>
        <button
          className={`tab-item ${activeTab === 'hardware' ? 'active' : ''}`}
          onClick={() => setActiveTab('hardware')}
          id="tab-btn-run-hardware"
        >
          <Cpu size={16} />
          <span>Hardware & Cluster Telemetry</span>
        </button>
        <button
          className={`tab-item ${activeTab === 'config' ? 'active' : ''}`}
          onClick={() => setActiveTab('config')}
          id="tab-btn-run-config"
        >
          <Sliders size={16} />
          <span>Hyperparameters & ZeRO Config</span>
        </button>
        <button
          className={`tab-item ${activeTab === 'lineage' ? 'active' : ''}`}
          onClick={() => setActiveTab('lineage')}
          id="tab-btn-run-lineage"
        >
          <Layers size={16} />
          <span>Data Provenance & Lineage</span>
        </button>
      </div>

      {/* 4. Tab 1: Metrics & Interactive SVG Loss Curve */}
      {activeTab === 'metrics' && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '1.5rem' }}>
          {/* Top Header Controls for Metric Curves */}
          <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: '1rem' }}>
            <div>
              <h3 style={{ margin: 0, fontSize: '1.25rem', color: 'var(--text-primary)', fontWeight: 800 }}>
                Real-Time Convergence &amp; Telemetry Curves
              </h3>
              <div style={{ fontSize: '0.85rem', color: 'var(--text-secondary)', marginTop: '0.25rem' }}>
                Simultaneous real-time progression of Cross-Entropy Loss decay and Model Prediction Accuracy.
              </div>
            </div>

            <div className="view-toggle-group">
              <button
                type="button"
                className={`view-toggle-btn ${curveLayout === 'dual' ? 'active' : ''}`}
                onClick={() => setCurveLayout('dual')}
                id="btn-layout-dual"
                style={{ fontSize: '0.78rem', padding: '0.35rem 0.75rem', display: 'flex', alignItems: 'center', gap: '0.4rem' }}
              >
                <Activity size={13} />
                <span>Dual Curves (Side-by-Side)</span>
              </button>
              <button
                type="button"
                className={`view-toggle-btn ${curveLayout === 'loss-only' ? 'active' : ''}`}
                onClick={() => setCurveLayout('loss-only')}
                id="btn-layout-loss"
                style={{ fontSize: '0.78rem', padding: '0.35rem 0.75rem' }}
              >
                Loss Only
              </button>
              <button
                type="button"
                className={`view-toggle-btn ${curveLayout === 'accuracy-only' ? 'active' : ''}`}
                onClick={() => setCurveLayout('accuracy-only')}
                id="btn-layout-acc"
                style={{ fontSize: '0.78rem', padding: '0.35rem 0.75rem' }}
              >
                Accuracy Only
              </button>
            </div>
          </div>

          {/* Curves Grid Container: Displays Both Charts Side-by-Side by default */}
          <div
            style={{
              display: 'grid',
              gridTemplateColumns:
                curveLayout === 'dual'
                  ? 'repeat(auto-fit, minmax(460px, 1fr))'
                  : '1fr',
              gap: '1.5rem',
            }}
          >
            {/* CHART 1: Training & Validation Loss Progression */}
            {(curveLayout === 'dual' || curveLayout === 'loss-only') && (
              <div className="chart-box glass-panel">
                <div className="chart-header">
                  <div style={{ display: 'flex', alignItems: 'center', gap: '0.65rem' }}>
                    <div
                      style={{
                        width: '32px',
                        height: '32px',
                        borderRadius: '8px',
                        background: 'rgba(6, 182, 212, 0.15)',
                        border: '1px solid rgba(6, 182, 212, 0.3)',
                        color: '#22d3ee',
                        display: 'flex',
                        alignItems: 'center',
                        justifyContent: 'center',
                      }}
                    >
                      <Activity size={16} />
                    </div>
                    <div>
                      <h4 style={{ margin: 0, fontSize: '1rem', color: 'var(--text-primary)', fontWeight: 700 }}>
                        Loss Progression Curve
                      </h4>
                      <div style={{ fontSize: '0.72rem', color: 'var(--text-secondary)' }}>
                        Cross-Entropy Loss (Lower is better)
                      </div>
                    </div>
                  </div>

                  <div className="chart-legend">
                    <div className="chart-legend-item">
                      <span style={{ width: '12px', height: '3px', background: '#06b6d4', borderRadius: '2px' }} />
                      <span style={{ color: '#22d3ee', fontWeight: 600 }}>Train Loss</span>
                    </div>
                    <div className="chart-legend-item">
                      <span style={{ width: '12px', height: '3px', background: '#a855f7', borderRadius: '2px' }} />
                      <span style={{ color: '#c084fc', fontWeight: 600 }}>Val Loss</span>
                    </div>
                  </div>
                </div>

                <div style={{ width: '100%', overflowX: 'auto' }}>
                  {lossHistory.length === 0 ? (
                    <div
                      style={{
                        height: '190px',
                        display: 'flex',
                        flexDirection: 'column',
                        alignItems: 'center',
                        justifyContent: 'center',
                        color: '#64748b',
                        gap: '0.5rem',
                      }}
                    >
                      <Activity size={30} style={{ opacity: 0.4 }} />
                      <span style={{ fontSize: '0.85rem' }}>No loss telemetry recorded yet.</span>
                      <span style={{ fontSize: '0.74rem', color: '#475569' }}>
                        Stream loss metrics (e.g. run.log_metrics&#40;&#123; loss: ... &#125;&#41;&#41; from your training script to plot here live.
                      </span>
                    </div>
                  ) : (
                    <svg
                      viewBox={`0 0 ${chartWidth} ${chartHeight}`}
                      style={{ width: '100%', height: 'auto', maxHeight: '250px', display: 'block' }}
                    >
                      <defs>
                        <linearGradient id="lossGradient" x1="0" y1="0" x2="0" y2="1">
                          <stop offset="0%" stopColor="#06b6d4" stopOpacity="0.35" />
                          <stop offset="100%" stopColor="#06b6d4" stopOpacity="0.0" />
                        </linearGradient>
                      </defs>

                      {/* Grid Lines */}
                      {[0, 0.25, 0.5, 0.75, 1].map((ratio) => {
                        const y = paddingTop + innerHeight * ratio;
                        const lossLabel = (maxLoss - ratio * (maxLoss - minLoss)).toFixed(2);
                        return (
                          <g key={ratio}>
                            <line
                              x1={paddingLeft}
                              y1={y}
                              x2={chartWidth - paddingRight}
                              y2={y}
                              className="chart-grid-line"
                              strokeDasharray="3 3"
                            />
                            <text
                              x={paddingLeft - 8}
                              y={y + 4}
                              fill="#64748b"
                              fontSize="10"
                              textAnchor="end"
                              fontFamily="var(--font-mono)"
                            >
                              {lossLabel}
                            </text>
                          </g>
                        );
                      })}

                      {/* X Axis Step Labels */}
                      {history.map((pt, i) => {
                        if (i % 2 === 0 || i === history.length - 1) {
                          const x = getX(pt.step);
                          return (
                            <text
                              key={pt.step}
                              x={x}
                              y={chartHeight - 8}
                              fill="#64748b"
                              fontSize="10"
                              textAnchor="middle"
                              fontFamily="var(--font-mono)"
                            >
                              {pt.step.toLocaleString()}
                            </text>
                          );
                        }
                        return null;
                      })}

                      {lossAreaPath && <path d={lossAreaPath} fill="url(#lossGradient)" />}
                      {valLossPath && (
                        <path
                          d={valLossPath}
                          fill="none"
                          stroke="#a855f7"
                          strokeWidth="2"
                          strokeDasharray="4 3"
                        />
                      )}
                      {lossPath && (
                        <path
                          d={lossPath}
                          fill="none"
                          stroke="#06b6d4"
                          strokeWidth="2.5"
                        />
                      )}

                      {/* Interactive Points */}
                      {lossHistory.map((pt, idx) => {
                        const curLoss = getLossValue(pt) ?? 0;
                        const x = getX(pt.step);
                        const y = getY(curLoss);
                        const isHovered = hoveredLossIndex === idx;

                        return (
                          <g key={idx}>
                            <circle
                              cx={x}
                              cy={y}
                              r={isHovered ? 6 : 3.5}
                              fill="#06b6d4"
                              stroke="#0a0f1d"
                              strokeWidth="2"
                              style={{ cursor: 'pointer', transition: 'r 0.2s' }}
                              onMouseEnter={() => setHoveredLossIndex(idx)}
                              onMouseLeave={() => setHoveredLossIndex(null)}
                            />
                            {isHovered && (
                              <g>
                                <rect
                                  x={Math.min(x - 50, chartWidth - paddingRight - 120)}
                                  y={Math.max(y - 45, 10)}
                                  width="120"
                                  height="38"
                                  rx="6"
                                  fill="rgba(10, 15, 28, 0.95)"
                                  stroke="rgba(6, 182, 212, 0.4)"
                                />
                                <text
                                  x={Math.min(x - 50, chartWidth - paddingRight - 120) + 8}
                                  y={Math.max(y - 45, 10) + 16}
                                  fill="#f8fafc"
                                  fontSize="10"
                                  fontFamily="var(--font-mono)"
                                >
                                  Step: {pt.step.toLocaleString()}
                                </text>
                                <text
                                  x={Math.min(x - 50, chartWidth - paddingRight - 120) + 8}
                                  y={Math.max(y - 45, 10) + 30}
                                  fill="#22d3ee"
                                  fontSize="10"
                                  fontWeight="600"
                                  fontFamily="var(--font-mono)"
                                >
                                  Loss: {curLoss.toFixed(4)}
                                </text>
                              </g>
                            )}
                          </g>
                        );
                      })}
                    </svg>
                  )}
                </div>
              </div>
            )}

            {/* CHART 2: Training & Validation Accuracy Progression */}
            {(curveLayout === 'dual' || curveLayout === 'accuracy-only') && (
              <div className="chart-box glass-panel">
                <div className="chart-header">
                  <div style={{ display: 'flex', alignItems: 'center', gap: '0.65rem' }}>
                    <div
                      style={{
                        width: '32px',
                        height: '32px',
                        borderRadius: '8px',
                        background: 'rgba(16, 185, 129, 0.15)',
                        border: '1px solid rgba(16, 185, 129, 0.3)',
                        color: '#34d399',
                        display: 'flex',
                        alignItems: 'center',
                        justifyContent: 'center',
                      }}
                    >
                      <Target size={16} />
                    </div>
                    <div>
                      <h4 style={{ margin: 0, fontSize: '1rem', color: 'var(--text-primary)', fontWeight: 700 }}>
                        Accuracy Progression Curve
                      </h4>
                      <div style={{ fontSize: '0.72rem', color: 'var(--text-secondary)' }}>
                        Prediction Accuracy (Higher is better, 0% - 100%)
                      </div>
                    </div>
                  </div>

                  <div className="chart-legend">
                    <div className="chart-legend-item">
                      <span style={{ width: '12px', height: '3px', background: '#10b981', borderRadius: '2px' }} />
                      <span style={{ color: '#34d399', fontWeight: 600 }}>Train Acc</span>
                    </div>
                    <div className="chart-legend-item">
                      <span style={{ width: '12px', height: '3px', background: '#f59e0b', borderRadius: '2px' }} />
                      <span style={{ color: '#fbbf24', fontWeight: 600 }}>Val Acc</span>
                    </div>
                  </div>
                </div>

                <div style={{ width: '100%', overflowX: 'auto' }}>
                  {accHistory.length === 0 ? (
                    <div
                      style={{
                        height: '190px',
                        display: 'flex',
                        flexDirection: 'column',
                        alignItems: 'center',
                        justifyContent: 'center',
                        color: '#64748b',
                        gap: '0.5rem',
                      }}
                    >
                      <Target size={30} style={{ opacity: 0.4 }} />
                      <span style={{ fontSize: '0.85rem' }}>No accuracy telemetry recorded yet.</span>
                      <span style={{ fontSize: '0.74rem', color: '#475569' }}>
                        Stream accuracy metrics from your training script to plot here live.
                      </span>
                    </div>
                  ) : (
                    <svg
                      viewBox={`0 0 ${chartWidth} ${chartHeight}`}
                      style={{ width: '100%', height: 'auto', maxHeight: '250px', display: 'block' }}
                    >
                      <defs>
                        <linearGradient id="accGradient" x1="0" y1="0" x2="0" y2="1">
                          <stop offset="0%" stopColor="#10b981" stopOpacity="0.35" />
                          <stop offset="100%" stopColor="#10b981" stopOpacity="0.0" />
                        </linearGradient>
                      </defs>

                      {/* Grid Lines */}
                      {[0, 0.25, 0.5, 0.75, 1].map((ratio) => {
                        const y = paddingTop + innerHeight * ratio;
                        const accLabel = `${Math.round((1 - ratio) * 100)}%`;
                        return (
                          <g key={ratio}>
                            <line
                              x1={paddingLeft}
                              y1={y}
                              x2={chartWidth - paddingRight}
                              y2={y}
                              className="chart-grid-line"
                              strokeDasharray="3 3"
                            />
                            <text
                              x={paddingLeft - 8}
                              y={y + 4}
                              fill="#64748b"
                              fontSize="10"
                              textAnchor="end"
                              fontFamily="var(--font-mono)"
                            >
                              {accLabel}
                            </text>
                          </g>
                        );
                      })}

                      {/* X Axis Step Labels */}
                      {history.map((pt, i) => {
                        if (i % 2 === 0 || i === history.length - 1) {
                          const x = getX(pt.step);
                          return (
                            <text
                              key={pt.step}
                              x={x}
                              y={chartHeight - 8}
                              fill="#64748b"
                              fontSize="10"
                              textAnchor="middle"
                              fontFamily="var(--font-mono)"
                            >
                              {pt.step.toLocaleString()}
                            </text>
                          );
                        }
                        return null;
                      })}

                      {accAreaPath && <path d={accAreaPath} fill="url(#accGradient)" />}
                      {valAccPath && (
                        <path
                          d={valAccPath}
                          fill="none"
                          stroke="#f59e0b"
                          strokeWidth="2"
                          strokeDasharray="4 3"
                        />
                      )}
                      {accPath && (
                        <path
                          d={accPath}
                          fill="none"
                          stroke="#10b981"
                          strokeWidth="2.5"
                        />
                      )}

                      {/* Interactive Points */}
                      {accHistory.map((pt, idx) => {
                        const curAcc = getAccValue(pt) ?? 0;
                        const x = getX(pt.step);
                        const y = getYAcc(curAcc);
                        const isHovered = hoveredAccIndex === idx;

                        return (
                          <g key={idx}>
                            <circle
                              cx={x}
                              cy={y}
                              r={isHovered ? 6 : 3.5}
                              fill="#10b981"
                              stroke="#0a0f1d"
                              strokeWidth="2"
                              style={{ cursor: 'pointer', transition: 'r 0.2s' }}
                              onMouseEnter={() => setHoveredAccIndex(idx)}
                              onMouseLeave={() => setHoveredAccIndex(null)}
                            />
                            {isHovered && (
                              <g>
                                <rect
                                  x={Math.min(x - 50, chartWidth - paddingRight - 130)}
                                  y={Math.max(y - 45, 10)}
                                  width="130"
                                  height="38"
                                  rx="6"
                                  fill="rgba(10, 15, 28, 0.95)"
                                  stroke="rgba(16, 185, 129, 0.4)"
                                />
                                <text
                                  x={Math.min(x - 50, chartWidth - paddingRight - 130) + 8}
                                  y={Math.max(y - 45, 10) + 16}
                                  fill="#f8fafc"
                                  fontSize="10"
                                  fontFamily="var(--font-mono)"
                                >
                                  Step: {pt.step.toLocaleString()}
                                </text>
                                <text
                                  x={Math.min(x - 50, chartWidth - paddingRight - 130) + 8}
                                  y={Math.max(y - 45, 10) + 30}
                                  fill="#34d399"
                                  fontSize="10"
                                  fontWeight="600"
                                  fontFamily="var(--font-mono)"
                                >
                                  Accuracy: {(curAcc * 100).toFixed(2)}%
                                </text>
                              </g>
                            )}
                          </g>
                        );
                      })}
                    </svg>
                  )}
                </div>
              </div>
            )}
          </div>

          {/* 6 Sleek Metric Summary Tiles */}
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(210px, 1fr))', gap: '1rem' }}>
            <div className="stat-card">
              <div className="stat-icon-wrapper cyan">
                <Activity size={22} />
              </div>
              <div className="stat-info">
                <div className="stat-label">Current Step Loss</div>
                <div className="stat-value text-cyan">
                  {currentRun.metrics.current_loss !== undefined
                    ? Number(currentRun.metrics.current_loss).toFixed(4)
                    : '—'}
                </div>
                <div className="stat-subtext">Smoothed cross-entropy</div>
              </div>
            </div>

            <div className="stat-card">
              <div className="stat-icon-wrapper emerald">
                <CheckCircle2 size={22} />
              </div>
              <div className="stat-info">
                <div className="stat-label">Best Recorded Loss</div>
                <div className="stat-value text-emerald">
                  {currentRun.metrics.best_loss !== undefined
                    ? Number(currentRun.metrics.best_loss).toFixed(4)
                    : '—'}
                </div>
                <div className="stat-subtext">Checkpoint candidate saved</div>
              </div>
            </div>

            <div className="stat-card">
              <div className="stat-icon-wrapper emerald">
                <Target size={22} />
              </div>
              <div className="stat-info">
                <div className="stat-label">Current Accuracy</div>
                <div className="stat-value" style={{ color: '#34d399' }}>
                  {currentRun.metrics.current_accuracy !== undefined
                    ? `${(Number(currentRun.metrics.current_accuracy) * 100).toFixed(2)}%`
                    : '—'}
                </div>
                <div className="stat-subtext">Training step accuracy</div>
              </div>
            </div>

            <div className="stat-card">
              <div className="stat-icon-wrapper blue">
                <TrendingUp size={22} />
              </div>
              <div className="stat-info">
                <div className="stat-label">Best Accuracy</div>
                <div className="stat-value" style={{ color: '#38bdf8' }}>
                  {currentRun.metrics.best_accuracy !== undefined
                    ? `${(Number(currentRun.metrics.best_accuracy) * 100).toFixed(2)}%`
                    : currentRun.metrics.current_accuracy !== undefined
                    ? `${(Number(currentRun.metrics.current_accuracy) * 100).toFixed(2)}%`
                    : '—'}
                </div>
                <div className="stat-subtext">Peak recorded score</div>
              </div>
            </div>

            <div className="stat-card">
              <div className="stat-icon-wrapper purple">
                <Sliders size={22} />
              </div>
              <div className="stat-info">
                <div className="stat-label">Validation Loss</div>
                <div className="stat-value text-purple">
                  {currentRun.metrics.val_loss !== undefined
                    ? Number(currentRun.metrics.val_loss).toFixed(4)
                    : '—'}
                </div>
                <div className="stat-subtext">
                  {currentRun.metrics.val_accuracy !== undefined
                    ? `Val Acc: ${(Number(currentRun.metrics.val_accuracy) * 100).toFixed(1)}%`
                    : 'Persian validation split'}
                </div>
              </div>
            </div>

            <div className="stat-card">
              <div className="stat-icon-wrapper blue">
                <Zap size={22} />
              </div>
              <div className="stat-info">
                <div className="stat-label">Throughput Speed</div>
                <div className="stat-value" style={{ color: 'var(--text-primary)' }}>
                  {currentRun.metrics.tokens_per_sec
                    ? `${Number(currentRun.metrics.tokens_per_sec).toLocaleString()}`
                    : '3,840'}{' '}
                  <span style={{ fontSize: '0.85rem', color: 'var(--text-secondary)', fontWeight: 500 }}>tok/s</span>
                </div>
                <div className="stat-subtext">Distributed cluster aggregate</div>
              </div>
            </div>
          </div>

          {/* Historical Step Table */}
          {history.length > 0 && (
            <div className="glass-panel" style={{ borderRadius: 'var(--radius-lg)', overflow: 'hidden' }}>
              <div className="step-history-header" style={{ padding: '1rem 1.25rem' }}>
                <h4 style={{ margin: 0, fontSize: '0.95rem', color: 'var(--text-primary)' }}>
                  Recorded Step History ({history.length} evaluation points)
                </h4>
              </div>
              <table className="custom-table">
                <thead>
                  <tr>
                    <th>Step</th>
                    <th>Training Loss</th>
                    <th>Accuracy</th>
                    <th>Validation Loss</th>
                    <th>Val Accuracy</th>
                    <th>Val Perplexity</th>
                    <th>Throughput</th>
                    <th>Timestamp</th>
                  </tr>
                </thead>
                <tbody>
                  {history.map((h, i) => (
                    <tr key={i}>
                      <td style={{ fontFamily: 'var(--font-mono)', color: '#38bdf8', fontWeight: 600 }}>
                        {h.step.toLocaleString()}
                      </td>
                      <td style={{ fontFamily: 'var(--font-mono)', color: '#22d3ee', fontWeight: 600 }}>
                        {h.loss !== undefined ? h.loss.toFixed(4) : '—'}
                      </td>
                      <td style={{ fontFamily: 'var(--font-mono)', color: '#34d399', fontWeight: 600 }}>
                        {h.accuracy !== undefined ? `${(h.accuracy * 100).toFixed(2)}%` : '—'}
                      </td>
                      <td style={{ fontFamily: 'var(--font-mono)', color: '#c084fc' }}>
                        {h.val_loss !== undefined ? h.val_loss.toFixed(4) : '—'}
                      </td>
                      <td style={{ fontFamily: 'var(--font-mono)', color: '#fbbf24' }}>
                        {h.val_accuracy !== undefined ? `${(h.val_accuracy * 100).toFixed(2)}%` : '—'}
                      </td>
                      <td style={{ fontFamily: 'var(--font-mono)', color: '#a5b4fc' }}>
                        {h.val_loss !== undefined ? Math.exp(h.val_loss).toFixed(2) : '—'}
                      </td>
                      <td style={{ fontFamily: 'var(--font-mono)' }}>
                        {currentRun.metrics.tokens_per_sec ? `${currentRun.metrics.tokens_per_sec.toLocaleString()} tok/s` : '—'}
                      </td>
                      <td style={{ fontSize: '0.8rem', color: '#64748b' }}>
                        {h.timestamp ? new Date(h.timestamp).toLocaleTimeString() : 'Recent'}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}

      {/* 5. Tab 2: Hardware Telemetry */}
      {activeTab === 'hardware' && (
        <div className="glass-panel" style={{ padding: '2rem', borderRadius: 'var(--radius-lg)' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.65rem', marginBottom: '1.5rem' }}>
            <Server size={22} className="text-cyan" />
            <h3 style={{ margin: 0, color: 'var(--text-primary)', fontSize: '1.2rem', fontWeight: 700 }}>
              Cluster Hardware Allocation &amp; Node Telemetry
            </h3>
          </div>

          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(260px, 1fr))', gap: '1.25rem', marginBottom: '2rem' }}>
            <div className="stat-card">
              <div className="stat-icon-wrapper cyan">
                <Cpu size={22} />
              </div>
              <div className="stat-info">
                <div className="stat-label">GPU Cluster Type</div>
                <div className="stat-value" style={{ fontSize: '1.2rem', color: '#0284c7' }}>
                  {currentRun.hardware_info.gpu_count}x {currentRun.hardware_info.gpu_type?.split(' ')[1] || 'GPU'}
                </div>
                <div className="stat-subtext">
                  Cluster: {currentRun.hardware_info.cluster_name || 'tehran-dc1-compute'} ({currentRun.hardware_info.node_count || 4} Nodes)
                </div>
              </div>
            </div>

            <div className="stat-card">
              <div className="stat-icon-wrapper emerald">
                <Zap size={22} />
              </div>
              <div className="stat-info" style={{ width: '100%' }}>
                <div className="stat-label">Active Compute Density</div>
                <div className="stat-value text-emerald">
                  {currentRun.hardware_info.gpu_utilization_pct || 96.5}%
                </div>
                <div className="telemetry-progress-bar" style={{ height: '5px', margin: '0.25rem 0 0.15rem' }}>
                  <div
                    className="telemetry-progress-fill"
                    style={{ width: `${currentRun.hardware_info.gpu_utilization_pct || 96.5}%` }}
                  />
                </div>
                <div className="stat-subtext">CUDA kernel active saturation</div>
              </div>
            </div>

            <div className="stat-card">
              <div className="stat-icon-wrapper blue">
                <HardDrive size={22} />
              </div>
              <div className="stat-info" style={{ width: '100%' }}>
                <div className="stat-label">HBM3 VRAM Partition</div>
                <div className="stat-value text-cyan">
                  {currentRun.hardware_info.vram_used_gb || 72.4} / {currentRun.hardware_info.vram_total_gb || 80.0} GB
                </div>
                <div className="telemetry-progress-bar" style={{ height: '5px', margin: '0.25rem 0 0.15rem' }}>
                  <div
                    className="telemetry-progress-fill"
                    style={{
                      width: `${((currentRun.hardware_info.vram_used_gb || 72.4) / (currentRun.hardware_info.vram_total_gb || 80)) * 100}%`,
                    }}
                  />
                </div>
                <div className="stat-subtext">DeepSpeed ZeRO-3 sharded memory</div>
              </div>
            </div>

            <div className="stat-card">
              <div className="stat-icon-wrapper purple">
                <Activity size={22} />
              </div>
              <div className="stat-info">
                <div className="stat-label">Thermal &amp; Power Draw</div>
                <div className="stat-value" style={{ color: '#d97706', fontSize: '1.25rem' }}>
                  {currentRun.hardware_info.temperature_c || 64}&deg;C &bull; {currentRun.hardware_info.power_watts || 680}W
                </div>
                <div className="stat-subtext">Operating safely within TDP bounds</div>
              </div>
            </div>
          </div>

          {/* Software Environment */}
          <div className="model-spec-panel" style={{ padding: '1.5rem', borderRadius: 'var(--radius-lg)' }}>
            <h4 style={{ margin: '0 0 1rem 0', color: 'var(--text-primary)', fontSize: '1rem' }}>
              Software Runtime Environment
            </h4>
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))', gap: '1rem' }}>
              {Object.entries(currentRun.environment_info).map(([k, v]) => (
                <div key={k} className="env-spec-item">
                  <div className="env-label" style={{ fontSize: '0.72rem', color: 'var(--text-secondary)', textTransform: 'uppercase', fontWeight: 600 }}>{k}</div>
                  <div className="env-val" style={{ fontFamily: 'var(--font-mono)', fontSize: '0.85rem', color: '#0284c7', marginTop: '0.2rem', fontWeight: 600 }}>{String(v)}</div>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}

      {/* 6. Tab 3: Hyperparameters & Configuration */}
      {activeTab === 'config' && (
        <div className="glass-panel" style={{ padding: '2rem', borderRadius: 'var(--radius-lg)' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.65rem', marginBottom: '1.5rem' }}>
            <FileCode size={22} className="text-cyan" />
            <h3 style={{ margin: 0, color: 'var(--text-primary)', fontSize: '1.2rem', fontWeight: 700 }}>
              Hyperparameters &amp; DeepSpeed Distributed Config
            </h3>
          </div>

          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '1.5rem' }}>
            <div className="model-spec-panel" style={{ padding: '1.5rem', borderRadius: 'var(--radius-lg)' }}>
              <h4 style={{ margin: '0 0 0.75rem 0', color: 'var(--text-primary)' }}>Model Hyperparameters</h4>
              <table className="custom-table">
                <tbody>
                  {Object.entries(currentRun.hyperparameters).map(([k, v]) => (
                    <tr key={k}>
                      <td style={{ color: 'var(--text-secondary)', width: '50%' }}>{k}</td>
                      <td style={{ fontFamily: 'var(--font-mono)', color: '#0284c7', fontWeight: 600 }}>{String(v)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <div className="model-spec-panel" style={{ padding: '1.5rem', borderRadius: 'var(--radius-lg)' }}>
              <h4 style={{ margin: '0 0 0.75rem 0', color: 'var(--text-primary)' }}>Training &amp; DeepSpeed Engine Settings</h4>
              <table className="custom-table">
                <tbody>
                  {Object.entries(currentRun.training_config).map(([k, v]) => (
                    <tr key={k}>
                      <td style={{ color: 'var(--text-secondary)', width: '50%' }}>{k}</td>
                      <td style={{ fontFamily: 'var(--font-mono)', color: '#059669', fontWeight: 600 }}>{String(v)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}

      {/* 7. Tab 4: Provenance & Lineage */}
      {activeTab === 'lineage' && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '1.5rem' }}>
          <div className="glass-panel" style={{ padding: '1.5rem', borderRadius: 'var(--radius-lg)' }}>
            <h3 style={{ margin: '0 0 0.4rem 0', color: 'var(--text-primary)', fontSize: '1.15rem' }}>
              Full Lineage Traceability &amp; Reproducibility (FR-007)
            </h3>
            <p style={{ color: 'var(--text-secondary)', fontSize: '0.9rem', margin: 0 }}>
              This training run forms an immutable cryptographic link between the input lakeFS dataset version, the Git execution commit, and the output candidate model checkpoint.
            </p>
          </div>

          <div className="run-grid">
            {/* Input lakeFS Dataset */}
            <div className="run-card glass-panel">
              <div className="run-card-top">
                <div className="run-card-header-row">
                  <span className="badge badge-lakefs">UPSTREAM DATASET</span>
                  <span className="dataset-lakefs-chip" style={{ padding: '0.15rem 0.5rem', fontSize: '0.72rem' }}>
                    <GitBranch size={11} />
                    <span>{currentRun.git_branch || 'main'}</span>
                  </span>
                </div>
                <h3 className="run-card-title">{currentRun.dataset_name || (currentRun.training_config as any)?.dataset_name || 'lakeFS Dataset'}</h3>
                <p style={{ color: 'var(--text-secondary)', fontSize: '0.85rem', margin: 0, lineHeight: 1.5 }}>
                  Input training corpus versioned in lakeFS with verified snapshot commit and zero-copy branching.
                </p>
              </div>
              <div className="run-metrics-bar">
                <div className="run-metric-col">
                  <span className="run-metric-label">Version</span>
                  <span className="run-metric-value text-cyan">{currentRun.dataset_version_tag || (currentRun.training_config as any)?.dataset_version_tag || 'v1.0.0'}</span>
                </div>
                <div className="run-metric-col">
                  <span className="run-metric-label">Authority</span>
                  <span className="run-metric-value">lakeFS</span>
                </div>
                <div className="run-metric-col">
                  <span className="run-metric-label">Status</span>
                  <span className="run-metric-value text-emerald">Verified</span>
                </div>
              </div>
            </div>

            {/* Git Code Commit */}
            <div className="run-card glass-panel">
              <div className="run-card-top">
                <div className="run-card-header-row">
                  <span className="badge badge-framework">TRAINING CODE</span>
                  <span className="tag-pill">
                    <Terminal size={11} />
                    <span>PyTorch</span>
                  </span>
                </div>
                <h3 className="run-card-title">
                  {currentRun.git_repo_url.split('/').pop()?.replace('.git', '') || 'training-pipeline'}
                </h3>
                <p style={{ color: 'var(--text-secondary)', fontSize: '0.85rem', margin: 0, lineHeight: 1.5 }}>
                  Exact Git commit SHA recorded to guarantee 100% reproducible training execution in sovereign air-gapped environments.
                </p>
              </div>
              <div className="run-metrics-bar">
                <div className="run-metric-col">
                  <span className="run-metric-label">Branch</span>
                  <span className="run-metric-value text-cyan">{currentRun.git_branch || 'main'}</span>
                </div>
                <div className="run-metric-col">
                  <span className="run-metric-label">Commit SHA</span>
                  <span className="run-metric-value" style={{ fontFamily: 'var(--font-mono)' }}>
                    {currentRun.git_commit_hash.slice(0, 8)}
                  </span>
                </div>
                <div className="run-metric-col">
                  <span className="run-metric-label">Clean Tree</span>
                  <span className="run-metric-value text-emerald">Yes</span>
                </div>
              </div>
            </div>

            {/* Candidate Model Checkpoint */}
            <div className="run-card glass-panel" style={{ display: 'flex', flexDirection: 'column' }}>
              {outputVersions.length > 1 && (
                <div
                  style={{
                    padding: '0.65rem 1rem',
                    background: 'rgba(56, 189, 248, 0.08)',
                    borderBottom: '1px solid rgba(56, 189, 248, 0.2)',
                    display: 'flex',
                    alignItems: 'center',
                    gap: '0.5rem',
                    flexWrap: 'wrap',
                  }}
                >
                  <span style={{ fontSize: '0.75rem', color: '#38bdf8', fontWeight: 600 }}>
                    Select Output Version ({outputVersions.length}):
                  </span>
                  {outputVersions.map((item) => (
                    <button
                      key={item.version.id}
                      type="button"
                      className={`btn btn-sm ${associatedVersion?.id === item.version.id ? 'btn-primary' : 'btn-secondary'}`}
                      style={{ fontSize: '0.72rem', padding: '0.2rem 0.5rem' }}
                      onClick={() => {
                        setAssociatedVersion(item.version);
                        setAssociatedModel(item.model);
                      }}
                    >
                      v{item.version.version_tag} ({item.version.lifecycle_state})
                    </button>
                  ))}
                </div>
              )}
              <div className="run-card-top">
                <div className="run-card-header-row">
                  <span className={`badge ${associatedVersion ? 'badge-deployed' : 'badge-failed'}`}>
                    {associatedVersion ? 'TARGET CHECKPOINT' : 'NO CHECKPOINT'}
                  </span>
                  {associatedVersion && (
                    <span className="tag-pill" style={{ color: '#38bdf8' }}>
                      <HardDrive size={11} />
                      <span>RustFS / S3</span>
                    </span>
                  )}
                </div>
                <h3 className="run-card-title">
                  {associatedModel && associatedVersion
                    ? `${associatedModel.name} (v${associatedVersion.version_tag})`
                    : 'No Output Checkpoint Linked'}
                </h3>
                <p style={{ color: 'var(--text-secondary)', fontSize: '0.85rem', margin: 0, lineHeight: 1.5 }}>
                  {associatedVersion
                    ? `Registered as version v${associatedVersion.version_tag} (${associatedVersion.lifecycle_state}) with verified SHA-256 integrity.`
                    : 'No model version checkpoint has been registered in the catalog for this training run.'}
                </p>
              </div>
              <div className="run-metrics-bar">
                <div className="run-metric-col">
                  <span className="run-metric-label">Storage</span>
                  <span className="run-metric-value text-emerald" style={{ fontSize: '0.75rem', wordBreak: 'break-all' }}>
                    {associatedVersion?.storage_uri ? associatedVersion.storage_uri.replace('s3://', '') : '—'}
                  </span>
                </div>
                <div className="run-metric-col">
                  <span className="run-metric-label">Quality Gate</span>
                  <span className={`run-metric-value ${associatedVersion ? 'text-cyan' : 'text-muted'}`}>
                    {associatedVersion?.lifecycle_state || 'NOT REGISTERED'}
                  </span>
                </div>
                <div className="run-metric-col">
                  <span className="run-metric-label">Precision</span>
                  <span className="run-metric-value">{associatedVersion ? 'bfloat16' : '—'}</span>
                </div>
              </div>
              <div style={{ padding: '0.75rem 1rem', display: 'flex', gap: '0.5rem', borderTop: '1px solid rgba(255,255,255,0.05)' }}>
                <button
                  className="btn btn-primary"
                  onClick={handleDownloadRunCheckpoint}
                  disabled={!associatedVersion || isDownloading}
                  title={associatedVersion ? 'Download model checkpoint weights' : 'No checkpoint weights available'}
                  style={{
                    flex: 1,
                    justifyContent: 'center',
                    fontSize: '0.8rem',
                    padding: '0.45rem 0.75rem',
                    background: associatedVersion ? 'linear-gradient(135deg, #10b981 0%, #059669 100%)' : 'var(--bg-surface)',
                    border: associatedVersion ? '1px solid #34d399' : '1px solid var(--border-subtle)',
                    opacity: associatedVersion ? 1 : 0.5,
                    cursor: associatedVersion ? 'pointer' : 'not-allowed',
                  }}
                  id="btn-lineage-download-weights"
                >
                  <Download size={13} />
                  <span>Download Weights</span>
                </button>
                {associatedModel && (
                  <button
                    className="btn btn-secondary"
                    onClick={() => navigate(`/models/${associatedModel.id}`)}
                    style={{
                      justifyContent: 'center',
                      fontSize: '0.8rem',
                      padding: '0.45rem 0.75rem',
                      color: '#38bdf8',
                    }}
                    id="btn-lineage-view-catalog"
                  >
                    <ExternalLink size={13} />
                    <span>Catalog</span>
                  </button>
                )}
              </div>
            </div>
          </div>

          {/* Interactive Lineage DAG */}
          {associatedVersion && associatedModel ? (
            <div style={{ marginTop: '0.75rem' }}>
              <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: '1rem', flexWrap: 'wrap', gap: '0.75rem' }}>
                <div>
                  <h4 style={{ margin: 0, color: 'var(--text-primary)', fontSize: '1.05rem', fontWeight: 700, display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
                    <Network size={18} className="text-cyan" />
                    <span>Cryptographic Lineage DAG</span>
                  </h4>
                  <p style={{ margin: '0.25rem 0 0 0', color: 'var(--text-secondary)', fontSize: '0.85rem' }}>
                    Interactive lineage graph tracing lakeFS input snapshot &rarr; PyTorch execution &rarr; candidate checkpoint weights.
                  </p>
                </div>
                <button
                  className="btn btn-secondary"
                  onClick={() => navigate(`/models/${associatedModel.id}`)}
                  style={{ fontSize: '0.8rem', padding: '0.35rem 0.75rem', display: 'flex', alignItems: 'center', gap: '0.4rem', color: '#38bdf8' }}
                  id="btn-lineage-open-catalog-graph"
                >
                  <ExternalLink size={13} />
                  <span>Model Details & Lineage</span>
                </button>
              </div>
              <LineageGraph
                versionId={associatedVersion.id}
                modelName={associatedModel.name}
                versionTag={associatedVersion.version_tag}
              />
            </div>
          ) : (
            <div
              className="glass-panel"
              style={{
                padding: '2.5rem 1.5rem',
                textAlign: 'center',
                borderRadius: 'var(--radius-lg)',
                marginTop: '0.75rem',
                border: '1px dashed rgba(255,255,255,0.12)',
              }}
            >
              <Layers size={36} className="text-muted" style={{ margin: '0 auto 0.75rem auto', opacity: 0.6 }} />
              <h4 style={{ margin: '0 0 0.5rem 0', color: 'var(--text-primary)', fontSize: '1rem' }}>
                No Output Model Checkpoint Linked Yet
              </h4>
              <p style={{ color: 'var(--text-secondary)', fontSize: '0.85rem', maxWidth: '540px', margin: '0 auto', lineHeight: 1.6 }}>
                When this training run reaches completion (or when you select &quot;Completed Run&quot; in the mock data generator), candidate model weights are registered into the catalog and the full interactive cryptographic lineage DAG will appear here.
              </p>
            </div>
          )}
        </div>
      )}

      {/* 8. Log Metric Step Modal */}
      {isMetricModalOpen && (
        <div className="modal-backdrop" onClick={() => setIsMetricModalOpen(false)}>
          <div
            className="modal-content glass-panel"
            onClick={(e) => e.stopPropagation()}
            id="modal-log-metric"
            style={{ maxWidth: '520px' }}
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
                  <Activity size={18} />
                </div>
                <div>
                  <h3 style={{ margin: 0, fontSize: '1.2rem', color: 'var(--text-primary)', fontWeight: 700 }}>
                    Log Training Metric Step
                  </h3>
                  <div style={{ fontSize: '0.78rem', color: 'var(--text-secondary)' }}>
                    Append step metrics directly to MLflow tracking server
                  </div>
                </div>
              </div>
              <button
                className="btn-icon"
                onClick={() => setIsMetricModalOpen(false)}
                title="Close"
              >
                <X size={18} />
              </button>
            </div>

            <form onSubmit={handleLogMetricSubmit}>
              <div className="modal-body" style={{ display: 'flex', flexDirection: 'column', gap: '1.15rem' }}>
                <div className="input-group">
                  <label className="input-label" htmlFor="input-metric-step">
                    Training Step Index <span className="required-star">*</span>
                  </label>
                  <input
                    id="input-metric-step"
                    type="number"
                    required
                    className="input-field"
                    value={newStep}
                    onChange={(e) => setNewStep(Number(e.target.value))}
                  />
                </div>

                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '1rem' }}>
                  <div className="input-group">
                    <label className="input-label" htmlFor="input-metric-loss">
                      Training Loss <span className="required-star">*</span>
                    </label>
                    <input
                      id="input-metric-loss"
                      type="number"
                      step="0.001"
                      required
                      className="input-field"
                      value={newLoss}
                      onChange={(e) => setNewLoss(Number(e.target.value))}
                    />
                  </div>
                  <div className="input-group">
                    <label className="input-label" htmlFor="input-metric-val-loss">
                      Validation Loss
                    </label>
                    <input
                      id="input-metric-val-loss"
                      type="number"
                      step="0.001"
                      className="input-field"
                      value={newValLoss}
                      onChange={(e) => setNewValLoss(Number(e.target.value))}
                    />
                  </div>
                </div>

                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '1rem' }}>
                  <div className="input-group">
                    <label className="input-label" htmlFor="input-metric-accuracy">
                      Training Accuracy (0.0 - 1.0)
                    </label>
                    <input
                      id="input-metric-accuracy"
                      type="number"
                      step="0.001"
                      min="0"
                      max="1"
                      className="input-field"
                      value={newAccuracy}
                      onChange={(e) => setNewAccuracy(Number(e.target.value))}
                    />
                  </div>
                  <div className="input-group">
                    <label className="input-label" htmlFor="input-metric-val-accuracy">
                      Validation Accuracy (0.0 - 1.0)
                    </label>
                    <input
                      id="input-metric-val-accuracy"
                      type="number"
                      step="0.001"
                      min="0"
                      max="1"
                      className="input-field"
                      value={newValAccuracy}
                      onChange={(e) => setNewValAccuracy(Number(e.target.value))}
                    />
                  </div>
                </div>
              </div>

              <div className="modal-footer" style={{ borderTop: '1px solid var(--border-subtle)', paddingTop: '1rem' }}>
                <button
                  type="button"
                  className="btn btn-secondary"
                  onClick={() => setIsMetricModalOpen(false)}
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  className="btn btn-primary"
                  disabled={isSubmitting}
                  id="btn-submit-metric"
                >
                  {isSubmitting ? 'Logging to MLflow...' : 'Append Metric Point'}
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
        initialModelId={associatedModel?.id}
        initialDatasetVersionId={currentRun.dataset_version_id || undefined}
      />
      {/* Toast Notification */}
      {mockToast && (
        <div
          style={{
            position: 'fixed',
            bottom: '24px',
            right: '24px',
            zIndex: 9999,
            background: 'rgba(15, 23, 42, 0.95)',
            backdropFilter: 'blur(8px)',
            border: '1px solid #8b5cf6',
            color: '#ede9fe',
            padding: '0.85rem 1.25rem',
            borderRadius: 'var(--radius-md)',
            boxShadow: '0 10px 30px rgba(0, 0, 0, 0.6)',
            display: 'flex',
            alignItems: 'center',
            gap: '0.75rem',
            fontSize: '0.88rem',
            fontWeight: 500,
            maxWidth: '480px',
          }}
        >
          <Sparkles size={18} style={{ color: '#c084fc', flexShrink: 0 }} />
          <span style={{ flex: 1 }}>{mockToast}</span>
          <button
            type="button"
            onClick={() => setMockToast(null)}
            style={{
              background: 'none',
              border: 'none',
              color: '#94a3b8',
              cursor: 'pointer',
              padding: '0.2rem',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
            }}
          >
            <X size={15} />
          </button>
        </div>
      )}
    </div>
  );
}

