import { useState, useEffect, useMemo, useCallback } from 'react';
import type { FormEvent, DragEvent, ChangeEvent } from 'react';
import { useParams, useNavigate, useLocation } from 'react-router-dom';
import {
  ArrowLeft,
  GitBranch,
  Database,
  History,
  Copy,
  Check,
  Plus,
  Lock,
  Layers,
  FileCode,
  ShieldCheck,
  X,
  CheckCircle2,
  FolderTree,
  FileSpreadsheet,
  Clock,
  Sparkles,
  Code2,
  FileText,
  GitCommit,
  GitFork,
  Download,
  Eye,
  UploadCloud,
  RefreshCw,
  Search,
  Cpu,
} from 'lucide-react';
import type {
  Dataset,
  DatasetLifecycleState,
  DatasetVersion,
  DatasetVersionLakeFSCreatePayload,
  DatasetVersionCreatePayload,
  DatasetPreviewResponse,
  LakeFSBranch,
  LakeFSCreateBranchPayload,
  LakeFSObject,
  Model,
} from '../types';
import { api } from '../services/api';
import { TrainingScriptModal } from '../components/TrainingScriptModal';

interface DatasetDetailPageProps {
  dataset?: Dataset;
  onBack?: () => void;
  onDatasetUpdated?: (updated: Dataset) => void;
}

export function DatasetDetailPage({
  dataset,
  onBack,
  onDatasetUpdated,
}: DatasetDetailPageProps) {
  const { id } = useParams<{ id: string }>();
  const location = useLocation();
  const navigate = useNavigate();
  const locationDataset = (location.state as { dataset?: Dataset } | undefined)?.dataset;
  const initialDataset = dataset || (locationDataset && (!id || locationDataset.id === id) ? locationDataset : null);

  const [currentDataset, setCurrentDataset] = useState<Dataset | null>(initialDataset);
  const [loading, setLoading] = useState<boolean>(!initialDataset && Boolean(id));
  const [loadError, setLoadError] = useState<string | null>(null);

  const [activeTab, setActiveTab] = useState<'versions' | 'objects' | 'lineage' | 'schema' | 'preview'>('versions');
  const [copiedKey, setCopiedKey] = useState<string | null>(null);

  // Models for synthetic data lineage selection
  const [models, setModels] = useState<Model[]>([]);

  // LakeFS Branches & Active Branch
  const repoName = currentDataset?.lakefs_repo || currentDataset?.versions?.[0]?.lakefs_repo || 'persian-ocr';
  const [branches, setBranches] = useState<LakeFSBranch[]>([]);
  const [selectedBranch, setSelectedBranch] = useState<string>('main');

  // Modals
  const [isLakeFSModalOpen, setIsLakeFSModalOpen] = useState(false);
  const [isStandardModalOpen, setIsStandardModalOpen] = useState(false);
  const [isBranchModalOpen, setIsBranchModalOpen] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [isTrainingScriptModalOpen, setIsTrainingScriptModalOpen] = useState(false);
  const [scriptDatasetVersionId, setScriptDatasetVersionId] = useState<string>('');

  // File Upload & Synthetic Data States
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [isComputingHash, setIsComputingHash] = useState(false);
  const [dragOver, setDragOver] = useState(false);
  const [isSynthetic, setIsSynthetic] = useState(false);
  const [selectedGeneratorModelVersionId, setSelectedGeneratorModelVersionId] = useState<string>('');
  const [showManualS3, setShowManualS3] = useState(false);
  const [downloadingVersionId, setDownloadingVersionId] = useState<string | null>(null);

  // Data Preview States
  const [previewVersionId, setPreviewVersionId] = useState<string>('');
  const [previewData, setPreviewData] = useState<DatasetPreviewResponse | null>(null);
  const [previewLoading, setPreviewLoading] = useState(false);
  const [previewError, setPreviewError] = useState<string | null>(null);
  const [previewSearchQuery, setPreviewSearchQuery] = useState('');
  const [previewViewMode, setPreviewViewMode] = useState<'table' | 'json'>('table');



  // Branch creation form
  const [branchForm, setBranchForm] = useState<LakeFSCreateBranchPayload>({
    name: '',
    source_branch: 'main',
  });

  // LakeFS form state
  const [lakeFSForm, setLakeFSForm] = useState<DatasetVersionLakeFSCreatePayload>({
    lakefs_repo: repoName,
    lakefs_branch: 'main',
    lakefs_commit_id: '',
    version_tag: '',
    description: '',
    record_count: 5000000,
    size_bytes: 4294967296,
  });

  // Standard version form state
  const [standardForm, setStandardForm] = useState<DatasetVersionCreatePayload>({
    version_tag: '',
    storage_uri: `s3://datasets/${currentDataset?.name?.toLowerCase() || ''}/`,
    checksum_sha256: '',
    size_bytes: 104857600,
    record_count: 100000,
  });

  // Available model versions for synthetic data generator selection
  const availableModelVersions = useMemo(() => {
    const list: { id: string; label: string; modelName: string; versionTag: string }[] = [];
    for (const m of models) {
      for (const v of m.versions || []) {
        list.push({
          id: v.id,
          label: `${m.name} (${v.version_tag})`,
          modelName: m.name,
          versionTag: v.version_tag,
        });
      }
    }
    return list;
  }, [models]);

  useEffect(() => {
    api.getModels().then(setModels).catch(() => {});
  }, []);

  useEffect(() => {
    if (!id) return;
    setLoading(!currentDataset);
    setLoadError(null);
    api.getDataset(id)
      .then((ds) => {
        if (ds) {
          setCurrentDataset(ds);
        } else {
          setCurrentDataset(null);
          setLoadError(`Dataset "${id}" was not found (database may have been reset or the record was removed).`);
        }
      })
      .catch((err) => {
        setCurrentDataset(null);
        setLoadError(err?.message || `Dataset "${id}" does not exist.`);
      })
      .finally(() => setLoading(false));
  }, [id]);

  useEffect(() => {
    if (!currentDataset) return;
    let isMounted = true;
    api.getLakeFSBranches(currentDataset.id || repoName).then((list) => {
      if (isMounted) {
        setBranches(list);
        setSelectedBranch((current) => {
          if (list.length > 0 && !list.some((b) => b.name === current)) {
            return list[0].name;
          }
          return current;
        });
      }
    });
    return () => {
      isMounted = false;
    };
  }, [repoName, currentDataset]);

  const loadPreview = useCallback((versionId: string) => {
    if (!versionId) return;
    setPreviewLoading(true);
    setPreviewError(null);
    api.getDatasetPreview(versionId, 25)
      .then((res) => {
        setPreviewData(res);
      })
      .catch((err) => {
        setPreviewError(err?.message || 'Error loading dataset preview.');
      })
      .finally(() => {
        setPreviewLoading(false);
      });
  }, []);

  // Set default preview version if none selected or if active version is not in the list
  useEffect(() => {
    const vers = currentDataset?.versions || [];
    if (vers.length > 0) {
      const valid = vers.some((v) => v.id === previewVersionId);
      if (!previewVersionId || !valid) {
        setPreviewVersionId(vers[0].id);
      }
    }
  }, [currentDataset?.versions, previewVersionId]);

  // Fetch preview when previewVersionId changes
  useEffect(() => {
    if (!previewVersionId) return;
    loadPreview(previewVersionId);
  }, [previewVersionId, loadPreview]);

  const handleBack = () => {
    if (onBack) {
      onBack();
    } else {
      navigate('/datasets');
    }
  };

  if (loading) {
    return (
      <div className="dataset-detail-page" style={{ padding: '4rem 2rem', textAlign: 'center' }}>
        <div style={{ display: 'inline-block', width: 36, height: 36, border: '3px solid rgba(255,255,255,0.1)', borderTopColor: 'var(--accent-blue)', borderRadius: '50%', animation: 'spin 1s linear infinite' }} />
        <p style={{ marginTop: '1rem', color: 'var(--text-secondary)' }}>Loading dataset details...</p>
      </div>
    );
  }

  if (loadError || !currentDataset) {
    return (
      <div className="dataset-detail-page" style={{ padding: '4rem 2rem', textAlign: 'center' }}>
        <h3 style={{ color: 'var(--accent-red, #ef4444)', marginBottom: '0.8rem', fontSize: '1.25rem' }}>Dataset Not Found</h3>
        <p style={{ color: 'var(--text-secondary)', marginBottom: '1.5rem' }}>{loadError || 'The requested dataset could not be found or access is restricted.'}</p>
        <button className="btn btn-secondary" onClick={handleBack}>
          <ArrowLeft size={16} />
          <span>Back to Datasets</span>
        </button>
      </div>
    );
  }

  const handleCopy = (text: string, key: string) => {
    navigator.clipboard.writeText(text);
    setCopiedKey(key);
    setTimeout(() => setCopiedKey(null), 2000);
  };

  const formatNumber = (num: number): string => {
    if (num >= 1_000_000_000) return (num / 1_000_000_000).toFixed(1) + 'B';
    if (num >= 1_000_000) return (num / 1_000_000).toFixed(1) + 'M';
    if (num >= 1_000) return (num / 1_000).toFixed(1) + 'k';
    return num.toLocaleString();
  };

  const formatBytes = (bytes: number): string => {
    if (bytes >= 1024 * 1024 * 1024 * 1024) {
      return (bytes / (1024 * 1024 * 1024 * 1024)).toFixed(1) + ' TB';
    }
    if (bytes >= 1024 * 1024 * 1024) {
      return (bytes / (1024 * 1024 * 1024)).toFixed(1) + ' GB';
    }
    if (bytes >= 1024 * 1024) {
      return (bytes / (1024 * 1024)).toFixed(1) + ' MB';
    }
    return (bytes / 1024).toFixed(1) + ' KB';
  };

  const handleCreateBranchSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (!branchForm.name) return;

    setIsSubmitting(true);
    try {
      const newBranch = await api.createLakeFSBranch(repoName, branchForm);
      setBranches((prev) => [...prev, newBranch]);
      setSelectedBranch(newBranch.name);
      setIsBranchModalOpen(false);
      setBranchForm({ name: '', source_branch: 'main' });
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleLakeFSSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (!lakeFSForm.lakefs_commit_id || !lakeFSForm.version_tag) return;

    setIsSubmitting(true);
    try {
      const newVersion = await api.createDatasetVersionFromLakeFS(
        currentDataset.id,
        {
          ...lakeFSForm,
          lakefs_repo: repoName,
          lakefs_branch: selectedBranch,
        }
      );
      const updated: Dataset = {
        ...currentDataset,
        versions: [newVersion, ...(currentDataset.versions || [])],
      };
      setCurrentDataset(updated);
      onDatasetUpdated?.(updated);
      setIsLakeFSModalOpen(false);
      setPreviewVersionId(newVersion.id);
      loadPreview(newVersion.id);
      setLakeFSForm({
        lakefs_repo: repoName,
        lakefs_branch: selectedBranch,
        lakefs_commit_id: '',
        version_tag: '',
        description: '',
        record_count: 5000000,
        size_bytes: 4294967296,
      });
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleFileSelect = async (file: File) => {
    setSelectedFile(file);
    setIsComputingHash(true);
    try {
      const buffer = await file.arrayBuffer();
      const hashBuffer = await crypto.subtle.digest('SHA-256', buffer);
      const hashArray = Array.from(new Uint8Array(hashBuffer));
      const hashHex = hashArray.map((b) => b.toString(16).padStart(2, '0')).join('');

      const cleanName = currentDataset?.name?.toLowerCase().replace(/\s+/g, '-') || 'dataset';
      const suggestedTag =
        standardForm.version_tag || `v${(currentDataset?.versions?.length || 0) + 1}.0.0`;

      setStandardForm((prev) => ({
        ...prev,
        version_tag: suggestedTag,
        checksum_sha256: hashHex,
        size_bytes: file.size,
        storage_uri: `s3://datasets/${cleanName}/${suggestedTag}/${file.name}`,
      }));
    } catch (err) {
      console.error('Failed calculating SHA-256:', err);
    } finally {
      setIsComputingHash(false);
    }
  };

  const handleDragOver = (e: DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    e.stopPropagation();
    setDragOver(true);
  };

  const handleDragLeave = (e: DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    e.stopPropagation();
    setDragOver(false);
  };

  const handleDrop = (e: DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    e.stopPropagation();
    setDragOver(false);
    if (e.dataTransfer.files && e.dataTransfer.files.length > 0) {
      handleFileSelect(e.dataTransfer.files[0]);
    }
  };

  const handleFileInputChange = (e: ChangeEvent<HTMLInputElement>) => {
    if (e.target.files && e.target.files.length > 0) {
      handleFileSelect(e.target.files[0]);
    }
  };

  const handleDownloadVersion = async (ver: DatasetVersion) => {
    try {
      setDownloadingVersionId(ver.id);
      const res = await api.getDatasetDownloadUrl(ver.id);
      if (res.download_url && res.download_url.startsWith('http')) {
        const a = document.createElement('a');
        a.href = res.download_url;
        a.download = res.filename || `dataset-${ver.version_tag}.jsonl`;
        document.body.appendChild(a);
        a.click();
        document.body.removeChild(a);
      } else {
        // Air-gapped fallback download as JSON artifact summary
        const blob = new Blob(
          [
            JSON.stringify(
              {
                registry: 'ProvenanceHub Artifact Registry',
                dataset_name: currentDataset?.name,
                version_tag: ver.version_tag,
                checksum_sha256: ver.checksum_sha256,
                storage_uri: ver.storage_uri,
                source_model_version_id: ver.source_model_version_id,
                generation_run_id: ver.generation_run_id,
                exported_at: new Date().toISOString(),
                schema: ver.schema_fields || [],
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
        a.download = `${currentDataset?.name || 'dataset'}-${ver.version_tag}-artifact.json`;
        document.body.appendChild(a);
        a.click();
        document.body.removeChild(a);
        URL.revokeObjectURL(url);
      }
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : String(err);
      alert(`Error downloading dataset: ${msg}`);
    } finally {
      setDownloadingVersionId(null);
    }
  };

  const handleStandardSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (!currentDataset) return;
    if (!standardForm.version_tag) return;
    if (!selectedFile && !standardForm.checksum_sha256) return;

    setIsSubmitting(true);
    try {
      let newVersion: DatasetVersion;
      if (selectedFile) {
        newVersion = await api.uploadDatasetDirect(
          currentDataset.id,
          selectedFile,
          standardForm.version_tag,
          isSynthetic ? selectedGeneratorModelVersionId || null : null
        );
      } else {
        newVersion = await api.createDatasetVersion(currentDataset.id, {
          ...standardForm,
          source_model_version_id: isSynthetic ? selectedGeneratorModelVersionId || null : null,
        });
      }
      const updated: Dataset = {
        ...currentDataset,
        versions: [newVersion, ...(currentDataset.versions || [])],
      };
      setCurrentDataset(updated);
      onDatasetUpdated?.(updated);
      setIsStandardModalOpen(false);
      setPreviewVersionId(newVersion.id);
      loadPreview(newVersion.id);
      setSelectedFile(null);
      setIsSynthetic(false);
      setSelectedGeneratorModelVersionId('');
      setStandardForm({
        version_tag: '',
        storage_uri: `s3://datasets/${currentDataset.name.toLowerCase()}/`,
        checksum_sha256: '',
        size_bytes: 104857600,
        record_count: 100000,
      });
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : String(err);
      alert(`Error registering dataset artifact: ${msg}`);
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleStateTransition = async (
    version: DatasetVersion,
    targetState: DatasetLifecycleState
  ) => {
    const res = await api.transitionDatasetVersionState(version.id, targetState);
    const updatedVersions = (currentDataset.versions || []).map((v) =>
      v.id === version.id ? { ...v, lifecycle_state: res.lifecycle_state } : v
    );
    const updated: Dataset = {
      ...currentDataset,
      versions: updatedVersions,
    };
    setCurrentDataset(updated);
    onDatasetUpdated?.(updated);
  };

  const versions = currentDataset.versions || [];
  const latestVersion = versions[0];
  const activeObjects: LakeFSObject[] = latestVersion?.objects || (
    latestVersion ? [
      {
        path: latestVersion.storage_uri?.split('/').slice(3).join('/') || `data/${currentDataset.name.toLowerCase()}-${latestVersion.version_tag}.parquet`,
        physical_address: latestVersion.storage_uri || `s3://datasets/${currentDataset.name.toLowerCase()}/${latestVersion.version_tag}/train.parquet`,
        checksum: latestVersion.checksum_sha256 || 'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855',
        size_bytes: latestVersion.size_bytes || 0,
        mtime: latestVersion.created_at || new Date().toISOString(),
        content_type: latestVersion.storage_uri?.endsWith('.parquet') ? 'application/x-parquet' : 'application/octet-stream',
      }
    ] : []
  );

  const activeSchema = latestVersion?.schema_fields || [];

  const totalRecords = versions.reduce((acc, v) => acc + (v.record_count || 0), 0);
  const totalBytes = versions.reduce((acc, v) => acc + (v.size_bytes || 0), 0);




  return (
    <div className="dataset-detail-page" style={{ display: 'flex', flexDirection: 'column', gap: '1.5rem' }}>
      {/* Top Navigation & Breadcrumb */}
      <div className="detail-breadcrumb" style={{ display: 'flex', alignItems: 'center', gap: '0.75rem' }}>
        <button className="breadcrumb-back-btn" onClick={handleBack} id="btn-back-to-catalog">
          <ArrowLeft size={16} />
          <span>Back to Datasets</span>
        </button>
        <span className="breadcrumb-separator">/</span>
        <span className="breadcrumb-current">{currentDataset.name}</span>
      </div>

      {/* Dataset Header Card with Symmetrical Two-Column Layout */}
      <div className="detail-header-card glass-panel" style={{ padding: '2rem' }}>
        <div className="detail-header-grid">
          {/* Left Column: Metadata & Identity */}
          <div style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: '0.6rem', flexWrap: 'wrap' }}>
              <span className={`badge badge-format-${currentDataset.format.toLowerCase()}`}>
                {currentDataset.format.toUpperCase()}
              </span>
              <span className="dataset-lakefs-chip">
                <GitBranch size={12} />
                <span>{repoName}</span>
                <span style={{ opacity: 0.5 }}>/</span>
                <span>{selectedBranch}</span>
              </span>
              {latestVersion ? (
                <span className={`badge badge-${latestVersion.lifecycle_state.toLowerCase()}`}>
                  {latestVersion.lifecycle_state}
                </span>
              ) : (
                <span
                  className="badge"
                  style={{
                    background: 'rgba(100, 116, 139, 0.2)',
                    color: '#94a3b8',
                    border: '1px solid rgba(100, 116, 139, 0.4)',
                    fontWeight: 700,
                  }}
                >
                  UNVERSIONED
                </span>
              )}
            </div>

            <h1 style={{ fontSize: '2rem', fontWeight: 800, color: 'var(--text-primary)', margin: 0, letterSpacing: '-0.02em' }}>
              {currentDataset.name}
            </h1>

            <div className="dataset-id-row" style={{ display: 'inline-flex', alignItems: 'center', gap: '0.45rem', marginTop: '0.2rem', marginBottom: '0.35rem' }}>
              <span className="dataset-id-label" style={{ fontSize: '0.78rem', color: '#64748b', fontWeight: 600 }}>Dataset ID:</span>
              <code className="dataset-id-code" style={{ fontSize: '0.78rem', padding: '0.15rem 0.45rem', borderRadius: '4px', fontFamily: 'var(--font-mono)' }} title={currentDataset.id}>
                {currentDataset.id}
              </code>
              <button
                type="button"
                className="btn-icon-tiny"
                onClick={() => handleCopy(currentDataset.id, 'dataset-id-header')}
                title="Copy Dataset ID"
                id="btn-copy-dataset-id"
              >
                {copiedKey === 'dataset-id-header' ? <Check size={12} className="text-emerald" /> : <Copy size={12} />}
              </button>
            </div>

            <p className="dataset-description" style={{ fontSize: '0.95rem', lineHeight: '1.6', margin: 0, maxWidth: '720px' }}>
              {currentDataset.description || 'No detailed description registered for this dataset.'}
            </p>

            <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', flexWrap: 'wrap', marginTop: '0.25rem' }}>
              {currentDataset.tags?.map((t) => (
                <span key={t} className="tag-pill">
                  #{t}
                </span>
              ))}
            </div>
          </div>

          {/* Right Column: Unified Actions & Quick Metrics */}
          <div style={{ display: 'flex', flexDirection: 'column', gap: '1.25rem', minWidth: '320px' }}>
            <div style={{ display: 'flex', flexDirection: 'column', gap: '0.5rem' }}>
              <button
                className="btn btn-primary"
                onClick={() => setIsStandardModalOpen(true)}
                id="btn-register-version"
                style={{ width: '100%', justifyContent: 'center', padding: '0.7rem', fontWeight: 700, gap: '0.5rem' }}
              >
                <Plus size={16} />
                <span>Create Dataset Version</span>
              </button>

              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '0.5rem' }}>
                <button
                  className="btn btn-lakefs"
                  onClick={() => setIsBranchModalOpen(true)}
                  id="btn-create-lakefs-branch"
                  style={{ fontSize: '0.82rem', padding: '0.55rem', justifyContent: 'center' }}
                >
                  <GitFork size={15} />
                  <span>New Branch (Zero-Copy)</span>
                </button>
                <button
                  className="btn btn-secondary"
                  onClick={() => setIsLakeFSModalOpen(true)}
                  id="btn-link-external-commit"
                  style={{ fontSize: '0.82rem', padding: '0.55rem', display: 'flex', alignItems: 'center', justifyContent: 'center', gap: '0.4rem' }}
                >
                  <GitCommit size={15} />
                  <span>Link Commit (Advanced)</span>
                </button>
              </div>

              <button
                type="button"
                className="btn btn-secondary btn-generate-training-script"
                onClick={() => {
                  setScriptDatasetVersionId(latestVersion?.id || '');
                  setIsTrainingScriptModalOpen(true);
                }}
                id="btn-generate-training-script-header"
                style={{
                  width: '100%',
                  justifyContent: 'center',
                  padding: '0.6rem',
                  fontSize: '0.84rem',
                  fontWeight: 600,
                  gap: '0.5rem',
                  display: 'flex',
                  alignItems: 'center',
                }}
              >
                <Code2 size={16} />
                <span>Generate Training Script</span>
              </button>
            </div>

            {/* Quick Metrics Bar */}
            <div
              className="dataset-quick-metrics"
              style={{
                display: 'grid',
                gridTemplateColumns: '1fr 1fr',
                gap: '0.75rem',
                padding: '1rem',
                borderRadius: 'var(--radius-md)',
              }}
            >
              <div>
                <div className="quick-metric-label" style={{ fontSize: '0.7rem', textTransform: 'uppercase', fontWeight: 600 }}>
                  Commits / Versions
                </div>
                <div className="quick-metric-val" style={{ fontSize: '1.2rem', fontWeight: 700, fontFamily: 'var(--font-mono)' }}>
                  {versions.length}
                </div>
              </div>
              <div>
                <div className="quick-metric-label" style={{ fontSize: '0.7rem', textTransform: 'uppercase', fontWeight: 600 }}>
                  Total Clean Samples
                </div>
                <div className="quick-metric-val val-cyan" style={{ fontSize: '1.2rem', fontWeight: 700, fontFamily: 'var(--font-mono)' }}>
                  {formatNumber(totalRecords)}
                </div>
              </div>
              <div>
                <div className="quick-metric-label" style={{ fontSize: '0.7rem', textTransform: 'uppercase', fontWeight: 600 }}>
                  Physical Storage
                </div>
                <div className="quick-metric-val" style={{ fontSize: '1.2rem', fontWeight: 700, fontFamily: 'var(--font-mono)' }}>
                  {formatBytes(totalBytes)}
                </div>
              </div>
              <div>
                <div className="quick-metric-label" style={{ fontSize: '0.7rem', textTransform: 'uppercase', fontWeight: 600 }}>
                  Active Head
                </div>
                <div className="quick-metric-val val-emerald" style={{ fontSize: '0.95rem', fontWeight: 700, fontFamily: 'var(--font-mono)' }}>
                  {selectedBranch}
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>

      {/* Navigation Tabs Bar */}
      <div className="tabs-header-bar">
        <button
          className={`tab-item ${activeTab === 'versions' ? 'active' : ''}`}
          onClick={() => setActiveTab('versions')}
          id="tab-btn-versions"
        >
          <History size={16} />
          <span>Versions & Snapshots ({versions.length})</span>
        </button>

        <button
          className={`tab-item ${activeTab === 'objects' ? 'active' : ''}`}
          onClick={() => setActiveTab('objects')}
          id="tab-btn-objects"
        >
          <FolderTree size={16} />
          <span>Object & Partition Explorer ({activeObjects.length})</span>
        </button>

        <button
          className={`tab-item ${activeTab === 'lineage' ? 'active' : ''}`}
          onClick={() => setActiveTab('lineage')}
          id="tab-btn-lineage"
        >
          <Layers size={16} />
          <span>Lineage & Downstream Training</span>
        </button>

        <button
          className={`tab-item ${activeTab === 'schema' ? 'active' : ''}`}
          onClick={() => setActiveTab('schema')}
          id="tab-btn-schema"
        >
          <Code2 size={16} />
          <span>Schema & Compliance</span>
        </button>

        <button
          className={`tab-item ${activeTab === 'preview' ? 'active' : ''}`}
          onClick={() => {
            setActiveTab('preview');
            const targetId = previewVersionId || (versions.length > 0 ? versions[0].id : '');
            if (targetId && (!previewData || (previewData.records || []).length === 0)) {
              if (previewVersionId !== targetId) setPreviewVersionId(targetId);
              loadPreview(targetId);
            }
          }}
          id="tab-btn-preview"
        >
          <FileSpreadsheet size={16} />
          <span>Data Preview</span>
        </button>
      </div>

      {/* TAB 1: lakeFS Branch Switcher & Commit Timeline */}
      {activeTab === 'versions' && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '1.25rem' }}>
          {/* Branch Switcher Bar */}
          <div className="lakefs-branch-bar">
            <div className="lakefs-branch-selector">
              <span style={{ fontSize: '0.85rem', color: '#94a3b8', display: 'flex', alignItems: 'center', gap: '0.4rem' }}>
                <GitBranch size={16} className="text-cyan" />
                <span>Active Branch:</span>
              </span>
              <select
                className="lakefs-branch-select"
                value={selectedBranch}
                onChange={(e) => setSelectedBranch(e.target.value)}
                id="select-lakefs-branch"
              >
                {branches.map((b) => (
                  <option key={b.name} value={b.name}>
                    {b.name} {b.is_default ? '(default)' : ''}
                  </option>
                ))}
              </select>
              <button
                className="btn btn-secondary"
                style={{ padding: '0.35rem 0.75rem', fontSize: '0.8rem' }}
                onClick={() => setIsBranchModalOpen(true)}
              >
                <Plus size={14} />
                <span>New Branch</span>
              </button>
            </div>

            <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem' }}>
              <span className="zero-copy-pill">
                <Sparkles size={12} />
                <span>Zero-Copy Deduplication</span>
              </span>
              <span className="lakefs-repo-target" style={{ fontSize: '0.82rem' }}>
                Target lakeFS repository: <strong>{repoName}</strong>
              </span>
            </div>
          </div>

          {/* Commit Timeline Cards */}
          <div className="lakefs-timeline">
            {versions.map((ver) => {
              const isCopiedCommit = copiedKey === `commit-${ver.id}`;
              const isCopiedSha = copiedKey === `sha-${ver.id}`;
              const isCopiedUri = copiedKey === `uri-${ver.id}`;

              return (
                <div key={ver.id} className="lakefs-timeline-node">
                  <div className="lakefs-node-dot" />

                  <div className="lakefs-commit-card glass-panel" id={`commit-card-${ver.id}`}>
                    {/* Top Row: Commit Message & Version Tag */}
                    <div className="lakefs-commit-top">
                      <div style={{ display: 'flex', flexDirection: 'column', gap: '0.35rem' }}>
                        <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem', flexWrap: 'wrap' }}>
                          <h4 className="lakefs-commit-message">
                            {ver.commit_message || `Snapshot ${ver.version_tag} registered in catalog`}
                          </h4>
                          <span className="badge badge-framework" style={{ fontWeight: 700 }}>
                            {ver.version_tag}
                          </span>
                          <span className={`badge badge-${ver.lifecycle_state.toLowerCase()}`}>
                            {ver.lifecycle_state}
                          </span>
                          {ver.source_model_version_id && (
                            <span
                              className="badge"
                              style={{
                                background: 'rgba(168, 85, 247, 0.15)',
                                color: '#c084fc',
                                border: '1px solid rgba(168, 85, 247, 0.3)',
                                display: 'inline-flex',
                                alignItems: 'center',
                                gap: '0.35rem',
                                fontSize: '0.75rem',
                              }}
                              title={`Generated by AI model (Synthetic ID: ${ver.source_model_version_id})`}
                            >
                              <Cpu size={12} />
                              <span>Synthetic Data</span>
                            </span>
                          )}
                        </div>
                      </div>

                      {/* Immutability & Lock Status */}
                      {ver.is_frozen && (
                        <span
                          title="Cryptographically immutable point-in-time lakeFS snapshot"
                          style={{
                            display: 'inline-flex',
                            alignItems: 'center',
                            gap: '0.35rem',
                            color: '#34d399',
                            fontSize: '0.75rem',
                            fontWeight: 600,
                            padding: '0.2rem 0.5rem',
                            background: 'rgba(16, 185, 129, 0.1)',
                            borderRadius: '4px',
                            border: '1px solid rgba(16, 185, 129, 0.25)',
                          }}
                        >
                          <Lock size={12} />
                          <span>FROZEN</span>
                        </span>
                      )}
                    </div>

                    {/* Meta Row: Author, Time, Hash Pill */}
                    <div className="lakefs-commit-meta">
                      <span className="lakefs-committer">
                        <GitCommit size={14} className="text-cyan" />
                        <span>Committed by {ver.committer || ver.created_by || 'data_engineer'}</span>
                      </span>

                      <span style={{ display: 'inline-flex', alignItems: 'center', gap: '0.35rem' }}>
                        <Clock size={13} />
                        <span>{new Date(ver.created_at).toLocaleString()}</span>
                      </span>

                      {ver.lakefs_commit_id && (
                        <div className="lakefs-hash-pill">
                          <GitBranch size={12} />
                          <span>{ver.lakefs_commit_id.slice(0, 10)}</span>
                          <button
                            className="btn-icon"
                            style={{ padding: '0 2px' }}
                            onClick={() => handleCopy(ver.lakefs_commit_id || '', `commit-${ver.id}`)}
                            title="Copy full commit SHA"
                          >
                            {isCopiedCommit ? <Check size={12} className="text-emerald" /> : <Copy size={12} />}
                          </button>
                        </div>
                      )}

                      <div style={{ display: 'inline-flex', alignItems: 'center', gap: '0.35rem', color: '#64748b' }}>
                        <span>SHA-256:</span>
                        <code style={{ fontSize: '0.75rem', color: '#94a3b8' }}>
                          {ver.checksum_sha256.slice(0, 10)}...
                        </code>
                        <button
                          className="btn-icon"
                          style={{ padding: '0 2px' }}
                          onClick={() => handleCopy(ver.checksum_sha256, `sha-${ver.id}`)}
                          title="Copy SHA-256 checksum"
                        >
                          {isCopiedSha ? <Check size={12} className="text-emerald" /> : <Copy size={12} />}
                        </button>
                      </div>
                    </div>

                    {/* Commit Specs Summary */}
                    <div className="lakefs-commit-specs">
                      <div>
                        <div style={{ fontSize: '0.7rem', color: '#64748b', textTransform: 'uppercase' }}>
                          Verified Records
                        </div>
                        <div style={{ fontSize: '1.05rem', fontWeight: 700, color: '#38bdf8', fontFamily: 'var(--font-mono)' }}>
                          {ver.record_count ? formatNumber(ver.record_count) : '—'}
                        </div>
                      </div>

                      <div>
                        <div style={{ fontSize: '0.7rem', color: '#64748b', textTransform: 'uppercase' }}>
                          Snapshot Volume
                        </div>
                        <div className="spec-val" style={{ fontSize: '1.05rem', fontWeight: 700, fontFamily: 'var(--font-mono)' }}>
                          {formatBytes(ver.size_bytes)}
                        </div>
                      </div>

                      <div>
                        <div style={{ fontSize: '0.7rem', color: '#64748b', textTransform: 'uppercase' }}>
                          Canonical URI
                        </div>
                        <div style={{ display: 'flex', alignItems: 'center', gap: '0.4rem' }}>
                          <span
                            style={{
                              fontFamily: 'var(--font-mono)',
                              fontSize: '0.78rem',
                              color: '#94a3b8',
                              maxWidth: '220px',
                              overflow: 'hidden',
                              textOverflow: 'ellipsis',
                              whiteSpace: 'nowrap',
                            }}
                            title={ver.storage_uri}
                          >
                            {ver.storage_uri}
                          </span>
                          <button
                            className="btn-icon"
                            onClick={() => handleCopy(ver.storage_uri, `uri-${ver.id}`)}
                            title="Copy Canonical URI"
                          >
                            {isCopiedUri ? <Check size={12} className="text-emerald" /> : <Copy size={12} />}
                          </button>
                        </div>
                      </div>
                    </div>

                    {/* Lifecycle Progression & Explorer Trigger */}
                    <div className="lakefs-commit-actions">
                      <div style={{ display: 'inline-flex', alignItems: 'center', gap: '0.5rem' }}>
                        <span style={{ fontSize: '0.75rem', color: '#64748b', textTransform: 'uppercase', fontWeight: 600 }}>
                          Governance State:
                        </span>

                        {ver.lifecycle_state === 'REGISTERED' && (
                          <button
                            className="btn btn-secondary"
                            style={{ padding: '0.3rem 0.8rem', fontSize: '0.78rem' }}
                            onClick={() => handleStateTransition(ver, 'VALIDATED')}
                          >
                            Validate Checksum
                          </button>
                        )}
                        {ver.lifecycle_state === 'VALIDATED' && (
                          <button
                            className="btn btn-secondary"
                            style={{ padding: '0.3rem 0.8rem', fontSize: '0.78rem' }}
                            onClick={() => handleStateTransition(ver, 'APPROVED')}
                          >
                            Grant Governance Approval
                          </button>
                        )}
                        {ver.lifecycle_state === 'APPROVED' && (
                          <button
                            className="btn btn-primary"
                            style={{ padding: '0.3rem 0.8rem', fontSize: '0.78rem' }}
                            onClick={() => handleStateTransition(ver, 'AVAILABLE')}
                          >
                            Publish to Cluster
                          </button>
                        )}
                        {ver.lifecycle_state === 'AVAILABLE' && (
                          <button
                            className="btn btn-secondary"
                            style={{ padding: '0.3rem 0.8rem', fontSize: '0.78rem', color: '#fb7185' }}
                            onClick={() => handleStateTransition(ver, 'DEPRECATED')}
                          >
                            Deprecate Version
                          </button>
                        )}
                        {(ver.lifecycle_state === 'VERSIONED' || ver.lifecycle_state === 'DEPRECATED') && (
                          <span style={{ fontSize: '0.78rem', color: '#64748b', display: 'flex', alignItems: 'center', gap: '0.25rem' }}>
                            <Lock size={12} />
                            <span>Locked Immutable State</span>
                          </span>
                        )}
                      </div>

                      <div style={{ display: 'flex', alignItems: 'center', gap: '0.4rem' }}>
                        <button
                          className="btn btn-secondary"
                          style={{ padding: '0.3rem 0.8rem', fontSize: '0.78rem', display: 'flex', alignItems: 'center', gap: '0.35rem' }}
                          onClick={() => {
                            setPreviewVersionId(ver.id);
                            setActiveTab('preview');
                            loadPreview(ver.id);
                          }}
                          id={`btn-preview-${ver.id}`}
                          title="Preview sample records for this version"
                        >
                          <Eye size={13} className="text-cyan" />
                          <span>Preview</span>
                        </button>

                        <button
                          className="btn btn-secondary"
                          style={{ padding: '0.3rem 0.8rem', fontSize: '0.78rem', display: 'flex', alignItems: 'center', gap: '0.35rem' }}
                          onClick={() => handleDownloadVersion(ver)}
                          disabled={downloadingVersionId === ver.id}
                          id={`btn-download-${ver.id}`}
                          title="Direct download dataset artifact"
                        >
                          <Download size={13} className="text-emerald" />
                          <span>{downloadingVersionId === ver.id ? 'Downloading...' : 'Download'}</span>
                        </button>

                        <button
                          className="btn btn-secondary"
                          style={{ padding: '0.3rem 0.8rem', fontSize: '0.78rem' }}
                          onClick={() => setActiveTab('objects')}
                        >
                          <FolderTree size={14} />
                          <span>Files</span>
                        </button>

                        <button
                          type="button"
                          className="btn btn-secondary"
                          style={{
                            padding: '0.3rem 0.8rem',
                            fontSize: '0.78rem',
                            display: 'flex',
                            alignItems: 'center',
                            gap: '0.35rem',
                            background: 'rgba(56, 189, 248, 0.1)',
                            borderColor: 'rgba(56, 189, 248, 0.3)',
                            color: '#38bdf8',
                          }}
                          onClick={() => {
                            setScriptDatasetVersionId(ver.id);
                            setIsTrainingScriptModalOpen(true);
                          }}
                          id={`btn-train-script-${ver.id}`}
                          title="Generate Python training script linked to this dataset version"
                        >
                          <Code2 size={13} />
                          <span>Train Model</span>
                        </button>
                      </div>
                    </div>
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      )}

      {/* TAB 2: Storage Object & Partition Explorer */}
      {activeTab === 'objects' && (
        <div className="lakefs-explorer-panel">
          <div className="lakefs-explorer-header">
            <div className="lakefs-explorer-path">
              <Database size={16} />
              <span>Storage Namespace:</span>
              <span style={{ color: 'var(--text-primary)' }}>{repoName}</span>
              <span style={{ color: '#475569' }}>/</span>
              <span style={{ color: 'var(--text-secondary)' }}>commit-{latestVersion?.lakefs_commit_id?.slice(0, 8) || 'head'}</span>
              <span style={{ color: '#475569' }}>/</span>
            </div>

            <div style={{ display: 'flex', alignItems: 'center', gap: '1rem', fontSize: '0.82rem', color: 'var(--text-secondary, #94a3b8)' }}>
              <span>Total Objects: <strong style={{ color: 'var(--text-primary)' }}>{activeObjects.length}</strong></span>
              <span>Total Snapshot Size: <strong style={{ color: 'var(--accent-cyan, #0284c7)' }}>{formatBytes(activeObjects.reduce((a, b) => a + b.size_bytes, 0))}</strong></span>
            </div>
          </div>

          <div style={{ overflowX: 'auto' }}>
            {activeObjects.length === 0 ? (
              <div style={{ padding: '3.5rem 2rem', textAlign: 'center', color: 'var(--text-secondary)' }}>
                <Database size={40} style={{ opacity: 0.35, margin: '0 auto 1rem', display: 'block' }} />
                <h4 style={{ color: 'var(--text-primary)', fontSize: '1rem', marginBottom: '0.5rem' }}>No storage objects or partitions yet</h4>
                <p style={{ fontSize: '0.85rem', maxWidth: '440px', margin: '0 auto' }}>
                  This dataset has no versions or data shards uploaded yet. Click <strong>Create Dataset Version</strong> to ingest your first data file.
                </p>
              </div>
            ) : (
              <>
                <div
                  style={{
                    display: 'grid',
                    gridTemplateColumns: '2.5fr 1.2fr 1fr 2fr 1fr',
                    padding: '0.75rem 1.5rem',
                    background: 'var(--bg-surface-elevated, rgba(10, 15, 28, 0.4))',
                    borderBottom: '1px solid var(--border-medium)',
                    fontSize: '0.72rem',
                    fontWeight: 700,
                    textTransform: 'uppercase',
                    color: '#64748b',
                    letterSpacing: '0.05em',
                  }}
                >
                  <div>Object Path</div>
                  <div>Type & Compression</div>
                  <div>File Size</div>
                  <div>Physical Storage Address</div>
                  <div style={{ textAlign: 'right' }}>Actions</div>
                </div>

                {activeObjects.map((obj) => {
                  const isParquet = obj.path.endsWith('.parquet');
                  const isJson = obj.path.endsWith('.json');
                  const isMd = obj.path.endsWith('.md');
                  const isCopied = copiedKey === `obj-${obj.path}`;

                  return (
                    <div key={obj.path} className="lakefs-file-row">
                      <div className="lakefs-file-name">
                        {isParquet && <FileSpreadsheet size={16} className="text-cyan" />}
                        {isJson && <FileCode size={16} className="text-purple" />}
                        {isMd && <FileText size={16} className="text-amber" />}
                        {!isParquet && !isJson && !isMd && <FileText size={16} />}
                        <span>{obj.path}</span>
                      </div>

                      <div style={{ color: '#94a3b8', fontFamily: 'var(--font-mono)', fontSize: '0.78rem' }}>
                        {obj.content_type || 'application/octet-stream'}
                      </div>

                      <div style={{ fontFamily: 'var(--font-mono)', fontWeight: 600, color: 'var(--text-primary)' }}>
                        {formatBytes(obj.size_bytes)}
                      </div>

                      <div
                        style={{
                          fontFamily: 'var(--font-mono)',
                          fontSize: '0.75rem',
                          color: '#64748b',
                          overflow: 'hidden',
                          textOverflow: 'ellipsis',
                          whiteSpace: 'nowrap',
                        }}
                        title={obj.physical_address}
                      >
                        {obj.physical_address}
                      </div>

                      <div style={{ textAlign: 'right' }}>
                        <button
                          className="btn btn-secondary"
                          style={{ padding: '0.25rem 0.6rem', fontSize: '0.75rem' }}
                          onClick={() => handleCopy(obj.physical_address, `obj-${obj.path}`)}
                          title="Copy Physical Storage Path"
                        >
                          {isCopied ? (
                            <>
                              <Check size={12} className="text-emerald" />
                              <span>Copied</span>
                            </>
                          ) : (
                            <>
                              <Copy size={12} />
                              <span>Copy URI</span>
                            </>
                          )}
                        </button>
                      </div>
                    </div>
                  );
                })}
              </>
            )}
          </div>
        </div>
      )}

      {/* TAB 3: Lineage & Training Provenance */}
      {activeTab === 'lineage' && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '1.5rem' }}>
          <div className="glass-panel" style={{ padding: '1.5rem 2rem', borderRadius: 'var(--radius-lg)' }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: '0.6rem', marginBottom: '0.5rem' }}>
              <ShieldCheck size={20} className="text-emerald" />
              <h3 style={{ margin: 0, color: 'var(--text-primary)', fontSize: '1.2rem' }}>
                Reproducible Training Provenance (FR-007, NFR-002)
              </h3>
            </div>
            <p style={{ color: 'var(--text-secondary)', fontSize: '0.9rem', lineHeight: '1.6', margin: 0 }}>
              Every model checkpoint released to sovereign production is pinned to an immutable lakeFS dataset commit hash.
              Zero-copy branching allows experimentation without duplicating physical storage, ensuring complete auditability and reproducibility.
            </p>
          </div>

          {models.length === 0 ? (
            <div className="empty-catalog-state glass-panel" style={{ padding: '2.5rem 1.5rem', textAlign: 'center' }}>
              <ShieldCheck size={40} className="empty-icon text-muted" style={{ margin: '0 auto 0.75rem', opacity: 0.5 }} />
              <h4 style={{ color: 'var(--text-primary)', marginBottom: '0.4rem', fontSize: '1.05rem' }}>No Downstream Models Registered</h4>
              <p style={{ color: 'var(--text-secondary)', fontSize: '0.85rem', maxWidth: '480px', margin: '0 auto' }}>
                No models have been trained or registered against this dataset yet (Database is at Point Zero).
              </p>
            </div>
          ) : (
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(340px, 1fr))', gap: '1.25rem' }}>
              {models.map((m) => {
                const latest = m.versions?.[0];
                return (
                  <div key={m.id} className="glass-panel" style={{ padding: '1.5rem', borderRadius: 'var(--radius-lg)', display: 'flex', flexDirection: 'column', gap: '1rem' }}>
                    <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
                      <span className="badge badge-deployed">{latest?.lifecycle_state || 'TRAINED'}</span>
                      <span className="badge badge-approved">{latest?.version_tag || 'v1.0.0'}</span>
                    </div>
                    <div>
                      <h4 style={{ margin: '0 0 0.25rem 0', color: 'var(--text-primary)', fontSize: '1.1rem' }}>
                        {m.name}
                      </h4>
                      <p style={{ margin: 0, color: 'var(--text-secondary)', fontSize: '0.85rem', lineHeight: '1.5' }}>
                        {m.description || `Sovereign model fine-tuned on ${currentDataset.name}.`}
                      </p>
                    </div>
                    <div className="dataset-metrics-bar">
                      <div className="dataset-metric-col">
                        <span className="dataset-metric-label">Framework</span>
                        <span className="dataset-metric-value text-cyan" style={{ fontSize: '0.8rem' }}>{m.framework || 'PyTorch'}</span>
                      </div>
                      <div className="dataset-metric-col">
                        <span className="dataset-metric-label">Architecture</span>
                        <span className="dataset-metric-value" style={{ fontSize: '0.8rem' }}>{m.architecture_family || m.architecture || 'Transformer'}</span>
                      </div>
                      <div className="dataset-metric-col">
                        <span className="dataset-metric-label">Parameters</span>
                        <span className="dataset-metric-value text-emerald">
                          {latest?.parameters_count ? `${(latest.parameters_count / 1e6).toFixed(0)}M` : 'N/A'}
                        </span>
                      </div>
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>
      )}

      {/* TAB 4: Schema, Compliance & SDK Code Snippets */}
      {activeTab === 'schema' && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '1.5rem' }}>
          {/* Air-Gapped Quality & Compliance Grid */}
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(260px, 1fr))', gap: '1rem' }}>
            <div className="stat-card glass-panel">
              <span className="stat-label">PII &amp; Privacy Filter</span>
              <div
                className="stat-value"
                style={{
                  fontSize: '1.3rem',
                  color: (latestVersion?.metadata as Record<string, any> | undefined)?.pii_passed ? '#34d399' : '#94a3b8',
                  display: 'flex',
                  alignItems: 'center',
                  gap: '0.4rem',
                }}
              >
                {(latestVersion?.metadata as Record<string, any> | undefined)?.pii_passed ? (
                  <CheckCircle2 size={20} />
                ) : (
                  <Clock size={20} />
                )}
                <span>{(latestVersion?.metadata as Record<string, any> | undefined)?.pii_passed ? 'PASSED' : 'NOT SCANNED'}</span>
              </div>
              <div className="stat-subtext">
                {(latestVersion?.metadata as Record<string, any> | undefined)?.pii_passed
                  ? 'Automated PII scanner verified zero exposed sensitive entities'
                  : 'Awaiting pipeline inspection or security scan execution'}
              </div>
            </div>

            <div className="stat-card glass-panel">
              <span className="stat-label">Cryptographic Immutability</span>
              <div
                className="stat-value"
                style={{
                  fontSize: '1.3rem',
                  color: latestVersion?.checksum_sha256 ? '#38bdf8' : latestVersion ? '#94a3b8' : '#64748b',
                  display: 'flex',
                  alignItems: 'center',
                  gap: '0.4rem',
                }}
              >
                <Lock size={18} />
                <span>{latestVersion?.checksum_sha256 ? 'VERIFIED' : latestVersion ? 'ATTACHED' : 'PENDING'}</span>
              </div>
              <div className="stat-subtext">
                {latestVersion?.checksum_sha256
                  ? `Snapshot pinned to SHA-256 (${latestVersion.checksum_sha256.slice(0, 8)}...)`
                  : latestVersion
                  ? 'Version committed under LakeFS metadata tracking'
                  : 'No versions or storage objects recorded yet'}
              </div>
            </div>

            <div className="stat-card glass-panel">
              <span className="stat-label">Storage Optimization</span>
              <div className="stat-value" style={{ fontSize: '1.3rem', color: latestVersion ? '#a855f7' : '#64748b' }}>
                {latestVersion ? 'ZERO-COPY' : '0 B'}
              </div>
              <div className="stat-subtext">
                {latestVersion
                  ? `Physical allocation: ${formatBytes(latestVersion.size_bytes)} (${versions.length} snapshot${versions.length > 1 ? 's' : ''} on ${selectedBranch})`
                  : 'No storage blocks allocated yet'}
              </div>
            </div>
          </div>

          {/* Dataset Schema Specification Table */}
          <div className="glass-panel" style={{ padding: '1.5rem', borderRadius: 'var(--radius-lg)' }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: '0.6rem', marginBottom: '1rem' }}>
              <FileCode size={20} className="text-cyan" />
              <h3 style={{ margin: 0, color: 'var(--text-primary)', fontSize: '1.15rem' }}>
                Dataset Schema Specification &amp; Column Definitions
              </h3>
            </div>

            <div style={{ overflowX: 'auto', borderRadius: 'var(--radius-md)', border: '1px solid var(--border-medium)' }}>
              <table className="dataset-schema-table">
                <thead>
                  <tr>
                    <th>Field Name</th>
                    <th>Data Type</th>
                    <th>Nullable</th>
                    <th>Description</th>
                    <th>Sample Value</th>
                  </tr>
                </thead>
                <tbody>
                  {activeSchema.length === 0 ? (
                    <tr>
                      <td colSpan={5} style={{ textAlign: 'center', padding: '2.5rem', color: '#64748b' }}>
                        No schema fields defined yet. Create a dataset version to infer and display schema fields.
                      </td>
                    </tr>
                  ) : (
                    activeSchema.map((field) => (
                      <tr key={field.name}>
                        <td style={{ fontWeight: 700, color: 'var(--text-primary)', fontFamily: 'var(--font-mono)' }}>
                          {field.name}
                        </td>
                        <td>
                          <span className="schema-type-badge">{field.type}</span>
                        </td>
                        <td>
                          <span style={{ color: field.nullable ? '#fbbf24' : '#64748b', fontSize: '0.78rem' }}>
                            {field.nullable ? 'YES' : 'NO'}
                          </span>
                        </td>
                        <td style={{ color: 'var(--text-secondary)' }}>{field.description}</td>
                        <td style={{ fontFamily: 'var(--font-mono)', fontSize: '0.8rem', color: '#38bdf8' }}>
                          {field.sample_value || '—'}
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}

      {/* TAB 5: Dataset Artifact Record Preview */}
      {activeTab === 'preview' && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '1.25rem' }}>
          {/* Header Controls Bar */}
          <div
            className="glass-panel"
            style={{
              padding: '1rem 1.25rem',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'space-between',
              flexWrap: 'wrap',
              gap: '1rem',
            }}
          >
            {/* Left: Version selector & Badges */}
            <div style={{ display: 'flex', alignItems: 'center', gap: '1rem', flexWrap: 'wrap' }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
                <span style={{ fontSize: '0.82rem', color: 'var(--text-secondary)', fontWeight: 600 }}>
                  Dataset Version:
                </span>
                <select
                  className="select-field"
                  style={{
                    padding: '0.35rem 0.85rem',
                    fontSize: '0.85rem',
                    borderRadius: 'var(--radius-md)',
                  }}
                  value={previewVersionId}
                  onChange={(e) => {
                    const newVerId = e.target.value;
                    setPreviewVersionId(newVerId);
                    loadPreview(newVerId);
                  }}
                  id="select-preview-version"
                >
                  {versions.length === 0 ? (
                    <option value="">No versions registered</option>
                  ) : (
                    versions.map((v) => (
                      <option key={v.id} value={v.id}>
                        {v.version_tag} {v.source_model_version_id ? '(Synthetic)' : ''} — {formatBytes(v.size_bytes)}
                      </option>
                    ))
                  )}
                </select>
              </div>

              {previewData && (
                <>
                  <span
                    className="badge"
                    style={{
                      background: 'rgba(6, 182, 212, 0.12)',
                      color: '#38bdf8',
                      border: '1px solid rgba(6, 182, 212, 0.3)',
                      fontSize: '0.78rem',
                    }}
                  >
                    Format: {previewData.format.toUpperCase()}
                  </span>
                  <span
                    className="badge"
                    style={{
                      background: 'rgba(16, 185, 129, 0.12)',
                      color: '#34d399',
                      border: '1px solid rgba(16, 185, 129, 0.3)',
                      fontSize: '0.78rem',
                    }}
                  >
                    Previewing first {(previewData.records || []).length} records
                  </span>
                </>
              )}
            </div>

            {/* Right: Search, Mode Switch, Refresh, Download */}
            <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem', flexWrap: 'wrap' }}>
              {/* Search input */}
              <div style={{ position: 'relative', minWidth: '220px' }}>
                <Search
                  size={14}
                  style={{
                    position: 'absolute',
                    right: '0.65rem',
                    top: '50%',
                    transform: 'translateY(-50%)',
                    color: '#64748b',
                  }}
                />
                <input
                  type="text"
                  placeholder="Search sample records..."
                  value={previewSearchQuery}
                  onChange={(e) => setPreviewSearchQuery(e.target.value)}
                  className="text-input"
                  style={{
                    padding: '0.35rem 2rem 0.35rem 0.75rem',
                    fontSize: '0.82rem',
                    borderRadius: 'var(--radius-md)',
                    width: '100%',
                  }}
                  id="input-preview-search"
                />
              </div>

              {/* View mode toggle */}
              <div className="segmented-toggle">
                <button
                  type="button"
                  className={`segmented-btn ${previewViewMode === 'table' ? 'active' : ''}`}
                  onClick={() => setPreviewViewMode('table')}
                >
                  Table
                </button>
                <button
                  type="button"
                  className={`segmented-btn ${previewViewMode === 'json' ? 'active' : ''}`}
                  onClick={() => setPreviewViewMode('json')}
                >
                  Raw JSON
                </button>
              </div>

              {/* Refresh button */}
              <button
                type="button"
                className="btn btn-secondary"
                style={{ padding: '0.35rem 0.65rem' }}
                onClick={() => {
                  if (previewVersionId) {
                    loadPreview(previewVersionId);
                  }
                }}
                disabled={previewLoading}
                title="Reload preview"
              >
                <RefreshCw size={14} className={previewLoading ? 'spinning' : ''} />
              </button>

              {/* Download current version */}
              {previewVersionId && (
                <button
                  type="button"
                  className="btn btn-secondary"
                  style={{ padding: '0.35rem 0.8rem', fontSize: '0.8rem', display: 'flex', alignItems: 'center', gap: '0.35rem' }}
                  onClick={() => {
                    const found = versions.find((v) => v.id === previewVersionId);
                    if (found) handleDownloadVersion(found);
                  }}
                  disabled={downloadingVersionId === previewVersionId}
                >
                  <Download size={14} className="text-emerald" />
                  <span>Download Dataset</span>
                </button>
              )}
            </div>
          </div>

          {/* Generator Model Lineage Banner (if synthetic) */}
          {(() => {
            const currentVer = versions.find((v) => v.id === previewVersionId);
            const modelVer = currentVer?.source_model_version_id
              ? availableModelVersions.find((m) => m.id === currentVer.source_model_version_id)
              : null;
            if (!currentVer?.source_model_version_id && !modelVer) return null;

            return (
              <div
                className="synthetic-preview-banner glass-panel"
                style={{
                  padding: '0.85rem 1.25rem',
                  borderRadius: 'var(--radius-md)',
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'space-between',
                  flexWrap: 'wrap',
                  gap: '0.75rem',
                }}
              >
                <div style={{ display: 'flex', alignItems: 'center', gap: '0.65rem' }}>
                  <div
                    style={{
                      width: '32px',
                      height: '32px',
                      borderRadius: '8px',
                      background: 'rgba(168, 85, 247, 0.2)',
                      display: 'flex',
                      alignItems: 'center',
                      justifyContent: 'center',
                      color: 'var(--accent-purple, #a855f7)',
                    }}
                  >
                    <Cpu size={18} />
                  </div>
                  <div>
                    <div style={{ fontSize: '0.88rem', fontWeight: 700, color: 'var(--text-primary)' }}>
                      Synthetic Data Registry
                    </div>
                    <div style={{ fontSize: '0.78rem', color: 'var(--accent-purple, #a855f7)' }}>
                      Generated by model:{' '}
                      <strong style={{ color: 'var(--text-primary)' }}>
                        {modelVer ? modelVer.label : currentVer?.source_model_version_id}
                      </strong>
                    </div>
                  </div>
                </div>

                <button
                  type="button"
                  className="btn btn-secondary"
                  style={{ fontSize: '0.75rem', padding: '0.3rem 0.75rem' }}
                  onClick={() => setActiveTab('lineage')}
                >
                  <Layers size={13} />
                  <span>View Provenance Lineage (DAG)</span>
                </button>
              </div>
            );
          })()}

          {/* Loading & Error States */}
          {previewLoading && (
            <div className="glass-panel" style={{ padding: '3rem', textAlign: 'center' }}>
              <div
                style={{
                  display: 'inline-block',
                  width: 32,
                  height: 32,
                  border: '3px solid rgba(255,255,255,0.1)',
                  borderTopColor: 'var(--accent-cyan)',
                  borderRadius: '50%',
                  animation: 'spin 1s linear infinite',
                }}
              />
              <p style={{ marginTop: '0.85rem', color: '#94a3b8', fontSize: '0.88rem' }}>
                Extracting and validating sample records from storage...
              </p>
            </div>
          )}

          {previewError && !previewLoading && (
            <div
              className="glass-panel"
              style={{
                padding: '1.5rem',
                border: '1px solid rgba(244, 63, 94, 0.3)',
                background: 'rgba(244, 63, 94, 0.08)',
                borderRadius: 'var(--radius-md)',
              }}
            >
              <div style={{ color: '#fb7185', fontWeight: 600, fontSize: '0.9rem' }}>
                {previewError}
              </div>
            </div>
          )}

          {/* Records Display */}
          {!previewLoading && previewData && (
            <>
              {previewViewMode === 'table' ? (
                <div
                  className="glass-panel"
                  style={{
                    overflowX: 'auto',
                    borderRadius: 'var(--radius-md)',
                    border: '1px solid var(--border-medium)',
                  }}
                >
                  {(() => {
                    const recordsList = previewData?.records || [];
                    const filtered = recordsList.filter((rec) => {
                      if (!previewSearchQuery.trim()) return true;
                      const q = previewSearchQuery.toLowerCase();
                      return Object.values(rec).some((v) =>
                        String(v ?? '').toLowerCase().includes(q)
                      );
                    });

                    if (filtered.length === 0) {
                      return (
                        <div style={{ padding: '2.5rem', textAlign: 'center', color: '#94a3b8' }}>
                          No records matching "{previewSearchQuery}" were found.
                        </div>
                      );
                    }

                    return (
                      <table
                        style={{
                          width: '100%',
                          borderCollapse: 'collapse',
                          fontSize: '0.85rem',
                          textAlign: 'left',
                        }}
                      >
                        <thead>
                          <tr
                            style={{
                              background: 'var(--bg-surface-elevated, rgba(10, 15, 28, 0.8))',
                              borderBottom: '1px solid var(--border-medium)',
                            }}
                          >
                            <th
                              style={{
                                padding: '0.85rem 1rem',
                                color: '#64748b',
                                fontWeight: 600,
                                fontSize: '0.72rem',
                                textTransform: 'uppercase',
                                width: '45px',
                              }}
                            >
                              #
                            </th>
                            {previewData.columns.map((col) => (
                              <th
                                key={col}
                                style={{
                                  padding: '0.85rem 1rem',
                                  color: '#38bdf8',
                                  fontWeight: 700,
                                  fontSize: '0.78rem',
                                  fontFamily: 'var(--font-mono)',
                                  letterSpacing: '0.02em',
                                  whiteSpace: 'nowrap',
                                }}
                              >
                                {col}
                              </th>
                            ))}
                          </tr>
                        </thead>
                        <tbody>
                          {filtered.map((row, idx) => (
                            <tr
                              key={idx}
                              style={{
                                borderBottom: '1px solid rgba(255, 255, 255, 0.04)',
                                background:
                                  idx % 2 === 0 ? 'transparent' : 'rgba(255, 255, 255, 0.015)',
                                transition: 'background var(--transition-fast)',
                              }}
                              onMouseEnter={(e) =>
                                (e.currentTarget.style.background = 'rgba(6, 182, 212, 0.05)')
                              }
                              onMouseLeave={(e) =>
                                (e.currentTarget.style.background =
                                  idx % 2 === 0 ? 'transparent' : 'rgba(255, 255, 255, 0.015)')
                              }
                            >
                              <td
                                style={{
                                  padding: '0.75rem 1rem',
                                  color: '#475569',
                                  fontFamily: 'var(--font-mono)',
                                  fontSize: '0.75rem',
                                }}
                              >
                                {idx + 1}
                              </td>
                              {previewData.columns.map((col) => {
                                const val = row[col];
                                const isObject = typeof val === 'object' && val !== null;
                                const valStr = isObject
                                  ? JSON.stringify(val, null, 2)
                                  : String(val ?? '');

                                // Persian language regex check for natural RTL reading
                                const hasPersian = /[\u0600-\u06FF]/.test(valStr);

                                return (
                                  <td
                                    key={col}
                                    dir={hasPersian ? 'rtl' : 'ltr'}
                                    style={{
                                      padding: '0.75rem 1rem',
                                      color: 'var(--text-primary)',
                                      maxWidth: '380px',
                                      wordBreak: 'break-word',
                                      textAlign: hasPersian ? 'right' : 'left',
                                      fontFamily:
                                        isObject || col.includes('id') || col.includes('score')
                                          ? 'var(--font-mono)'
                                          : 'inherit',
                                      fontSize:
                                        isObject || col.includes('id') ? '0.78rem' : '0.85rem',
                                      lineHeight: '1.5',
                                    }}
                                  >
                                    {isObject ? (
                                      <pre
                                        style={{
                                          margin: 0,
                                          background: 'rgba(0, 0, 0, 0.3)',
                                          padding: '0.35rem 0.5rem',
                                          borderRadius: '4px',
                                          overflowX: 'auto',
                                          fontSize: '0.72rem',
                                          color: '#94a3b8',
                                        }}
                                      >
                                        <code>{valStr}</code>
                                      </pre>
                                    ) : col === 'quality_score' && typeof val === 'number' ? (
                                      <span
                                        className="badge"
                                        style={{
                                          background: 'rgba(16, 185, 129, 0.15)',
                                          color: '#34d399',
                                          border: '1px solid rgba(16, 185, 129, 0.3)',
                                          fontWeight: 700,
                                        }}
                                      >
                                        {(val * 100).toFixed(1)}%
                                      </span>
                                    ) : (
                                      valStr
                                    )}
                                  </td>
                                );
                              })}
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    );
                  })()}
                </div>
              ) : (
                /* Raw JSON View */
                <div
                  className="glass-panel"
                  style={{
                    borderRadius: 'var(--radius-md)',
                    overflow: 'hidden',
                    border: '1px solid var(--border-medium)',
                  }}
                >
                  <div
                    style={{
                      padding: '0.75rem 1.25rem',
                      background: 'var(--bg-surface-elevated, rgba(10, 15, 28, 0.7))',
                      borderBottom: '1px solid var(--border-subtle)',
                      display: 'flex',
                      alignItems: 'center',
                      justifyContent: 'space-between',
                    }}
                  >
                    <span style={{ fontSize: '0.8rem', color: 'var(--text-secondary)', fontFamily: 'var(--font-mono)' }}>
                      JSONL Sample Stream ({(previewData.records || []).length} records)
                    </span>
                    <button
                      type="button"
                      className="btn btn-secondary"
                      style={{ padding: '0.25rem 0.65rem', fontSize: '0.75rem' }}
                      onClick={() =>
                        handleCopy(JSON.stringify(previewData.records || [], null, 2), 'preview-json')
                      }
                    >
                      {copiedKey === 'preview-json' ? (
                        <>
                          <Check size={12} className="text-emerald" />
                          <span>Copied!</span>
                        </>
                      ) : (
                        <>
                          <Copy size={12} />
                          <span>Copy JSON</span>
                        </>
                      )}
                    </button>
                  </div>
                  <pre
                    className="data-preview-json-pre"
                    style={{
                      padding: '1.25rem',
                      margin: 0,
                      maxHeight: '520px',
                      overflowY: 'auto',
                      fontSize: '0.8rem',
                      fontFamily: 'var(--font-mono)',
                      lineHeight: '1.6',
                    }}
                  >
                    <code>{JSON.stringify(previewData.records || [], null, 2)}</code>
                  </pre>
                </div>
              )}
            </>
          )}

          {/* Empty / Unloaded state */}
          {!previewLoading && !previewData && !previewError && (
            <div className="glass-panel" style={{ padding: '3.5rem 2rem', textAlign: 'center' }}>
              <div
                style={{
                  width: '48px',
                  height: '48px',
                  borderRadius: '50%',
                  background: 'rgba(56, 189, 248, 0.1)',
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                  margin: '0 auto 1rem auto',
                  color: 'var(--accent-cyan)',
                }}
              >
                <FileSpreadsheet size={24} />
              </div>
              <h4 style={{ color: 'var(--text-primary)', fontSize: '1.05rem', margin: '0 0 0.5rem 0' }}>
                {versions.length === 0
                  ? 'No Dataset Versions Available'
                  : 'Data Preview Ready'}
              </h4>
              <p style={{ color: 'var(--text-secondary)', fontSize: '0.85rem', maxWidth: '420px', margin: '0 auto 1.25rem auto' }}>
                {versions.length === 0
                  ? 'This dataset does not have any registered versions yet. Create a standard version or branch to start previewing data.'
                  : 'Click the button below to extract and preview sample rows from storage.'}
              </p>
              {versions.length > 0 && (
                <button
                  type="button"
                  className="btn btn-primary"
                  style={{ display: 'inline-flex', alignItems: 'center', gap: '0.4rem' }}
                  onClick={() => {
                    const targetId = previewVersionId || versions[0].id;
                    setPreviewVersionId(targetId);
                    loadPreview(targetId);
                  }}
                >
                  <RefreshCw size={14} />
                  <span>Load Data Preview</span>
                </button>
              )}
            </div>
          )}
        </div>
      )}

      {/* Modal 1: Zero-Copy Branch Creation */}
      {isBranchModalOpen && (
        <div className="modal-backdrop" onClick={() => setIsBranchModalOpen(false)}>
          <div
            className="modal-content glass-panel"
            onClick={(e) => e.stopPropagation()}
            id="modal-create-branch"
            style={{ maxWidth: '520px' }}
          >
            <div className="modal-header">
              <div style={{ display: 'flex', alignItems: 'center', gap: '0.6rem' }}>
                <GitFork size={20} className="text-cyan" />
                <h3 style={{ margin: 0, fontSize: '1.2rem', color: 'var(--text-primary)' }}>
                  Create Zero-Copy Branch
                </h3>
              </div>
              <button className="btn-icon" onClick={() => setIsBranchModalOpen(false)}>
                <X size={18} />
              </button>
            </div>

            <form onSubmit={handleCreateBranchSubmit}>
              <div className="modal-body">
                <div style={{ padding: '0.85rem', background: 'rgba(56, 189, 248, 0.08)', borderRadius: 'var(--radius-md)', border: '1px solid rgba(56, 189, 248, 0.25)', fontSize: '0.85rem', color: 'var(--text-secondary)' }}>
                  Zero-copy branching creates an isolated Git branch of this {formatBytes(totalBytes)} dataset instantaneously without copying any physical storage blocks.
                </div>

                <div className="input-group">
                  <label className="input-label" htmlFor="input-new-branch-name">
                    New Branch Name <span className="required-star">*</span>
                  </label>
                  <input
                    id="input-new-branch-name"
                    type="text"
                    required
                    className="text-input"
                    placeholder="e.g. experiment-dedup-v3 or cleaning-pipeline"
                    value={branchForm.name}
                    onChange={(e) => setBranchForm({ ...branchForm, name: e.target.value })}
                  />
                </div>

                <div className="input-group">
                  <label className="input-label" htmlFor="select-source-branch">
                    Source Branch <span className="required-star">*</span>
                  </label>
                  <select
                    id="select-source-branch"
                    className="select-field"
                    value={branchForm.source_branch}
                    onChange={(e) => setBranchForm({ ...branchForm, source_branch: e.target.value })}
                  >
                    {branches.map((b) => (
                      <option key={b.name} value={b.name}>
                        {b.name}
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              <div className="modal-footer">
                <button
                  type="button"
                  className="btn btn-secondary"
                  onClick={() => setIsBranchModalOpen(false)}
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  className="btn btn-primary"
                  disabled={isSubmitting || !branchForm.name}
                  id="btn-submit-branch"
                >
                  {isSubmitting ? 'Creating Branch...' : 'Create Zero-Copy Branch'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Modal 2: Register Version from lakeFS Commit */}
      {isLakeFSModalOpen && (
        <div className="modal-backdrop" onClick={() => setIsLakeFSModalOpen(false)}>
          <div
            className="modal-content glass-panel"
            onClick={(e) => e.stopPropagation()}
            id="modal-register-lakefs-version"
            style={{ maxWidth: '580px' }}
          >
            <div className="modal-header">
              <div style={{ display: 'flex', alignItems: 'center', gap: '0.6rem' }}>
                <GitCommit size={20} className="text-cyan" />
                <h3 style={{ margin: 0, fontSize: '1.2rem', color: 'var(--text-primary)' }}>
                  Register Version from lakeFS Commit
                </h3>
              </div>
              <button className="btn-icon" onClick={() => setIsLakeFSModalOpen(false)}>
                <X size={18} />
              </button>
            </div>

            <form onSubmit={handleLakeFSSubmit}>
              <div className="modal-body">
                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '1rem' }}>
                  <div className="input-group">
                    <label className="input-label" htmlFor="input-lakefs-repo">
                      lakeFS Repository
                    </label>
                    <input
                      id="input-lakefs-repo"
                      type="text"
                      disabled
                      className="text-input"
                      value={repoName}
                    />
                  </div>

                  <div className="input-group">
                    <label className="input-label" htmlFor="input-lakefs-branch">
                      Active Branch
                    </label>
                    <input
                      id="input-lakefs-branch"
                      type="text"
                      disabled
                      className="text-input"
                      value={selectedBranch}
                    />
                  </div>
                </div>

                <div className="input-group">
                  <label className="input-label" htmlFor="input-lakefs-commit">
                    lakeFS Commit Hash <span className="required-star">*</span>
                  </label>
                  <input
                    id="input-lakefs-commit"
                    type="text"
                    required
                    className="text-input"
                    placeholder="e.g. a7f93c12d45890e1b234567890abcdef12345678"
                    value={lakeFSForm.lakefs_commit_id}
                    onChange={(e) =>
                      setLakeFSForm({ ...lakeFSForm, lakefs_commit_id: e.target.value })
                    }
                  />
                </div>

                <div className="input-group">
                  <label className="input-label" htmlFor="input-lakefs-tag">
                    Semantic Version Tag <span className="required-star">*</span>
                  </label>
                  <input
                    id="input-lakefs-tag"
                    type="text"
                    required
                    className="text-input"
                    placeholder="e.g. v2.2.0"
                    value={lakeFSForm.version_tag}
                    onChange={(e) =>
                      setLakeFSForm({ ...lakeFSForm, version_tag: e.target.value })
                    }
                  />
                </div>

                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '1rem' }}>
                  <div className="input-group">
                    <label className="input-label" htmlFor="input-lakefs-records">
                      Clean Records Count
                    </label>
                    <input
                      id="input-lakefs-records"
                      type="number"
                      className="text-input"
                      value={lakeFSForm.record_count || ''}
                      onChange={(e) =>
                        setLakeFSForm({
                          ...lakeFSForm,
                          record_count: Number(e.target.value),
                        })
                      }
                    />
                  </div>
                  <div className="input-group">
                    <label className="input-label" htmlFor="input-lakefs-size">
                      Total Size (Bytes)
                    </label>
                    <input
                      id="input-lakefs-size"
                      type="number"
                      className="text-input"
                      value={lakeFSForm.size_bytes || ''}
                      onChange={(e) =>
                        setLakeFSForm({
                          ...lakeFSForm,
                          size_bytes: Number(e.target.value),
                        })
                      }
                    />
                  </div>
                </div>

                <div className="input-group">
                  <label className="input-label" htmlFor="input-lakefs-desc">
                    Commit Message / Changelog
                  </label>
                  <textarea
                    id="input-lakefs-desc"
                    rows={2}
                    className="textarea-field"
                    placeholder="Describe what data was added or cleaned..."
                    value={lakeFSForm.description || ''}
                    onChange={(e) =>
                      setLakeFSForm({ ...lakeFSForm, description: e.target.value })
                    }
                  />
                </div>
              </div>

              <div className="modal-footer">
                <button
                  type="button"
                  className="btn btn-secondary"
                  onClick={() => setIsLakeFSModalOpen(false)}
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  className="btn btn-primary"
                  disabled={isSubmitting || !lakeFSForm.lakefs_commit_id || !lakeFSForm.version_tag}
                  id="btn-submit-lakefs-version"
                >
                  {isSubmitting ? 'Registering...' : 'Register Commit Version'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Modal 3: Register / Direct Upload Dataset Artifact */}
      {isStandardModalOpen && (
        <div className="modal-backdrop" onClick={() => setIsStandardModalOpen(false)}>
          <div
            className="modal-content glass-panel"
            onClick={(e) => e.stopPropagation()}
            id="modal-register-standard-version"
            style={{ maxWidth: '640px', maxHeight: '90vh', overflowY: 'auto' }}
          >
            <div className="modal-header">
              <div style={{ display: 'flex', alignItems: 'center', gap: '0.6rem' }}>
                <UploadCloud size={20} className="text-cyan" />
                <h3 style={{ margin: 0, fontSize: '1.2rem', color: 'var(--text-primary)' }}>
                  Upload or Register Dataset Artifact Version
                </h3>
              </div>
              <button className="btn-icon" onClick={() => setIsStandardModalOpen(false)}>
                <X size={18} />
              </button>
            </div>

            <form onSubmit={handleStandardSubmit}>
              <div className="modal-body" style={{ display: 'flex', flexDirection: 'column', gap: '1.2rem' }}>
                {/* Drag and Drop Zone */}
                <div>
                  <label className="input-label" style={{ marginBottom: '0.5rem', display: 'block' }}>
                    Dataset Artifact File (Drag & Drop or browse)
                  </label>
                  <div
                    className={`artifact-dropzone ${dragOver ? 'dragover' : ''} ${selectedFile ? 'has-file' : ''}`}
                    onDragOver={handleDragOver}
                    onDragLeave={handleDragLeave}
                    onDrop={handleDrop}
                    onClick={() => document.getElementById('dataset-file-input')?.click()}
                  >
                    <input
                      id="dataset-file-input"
                      type="file"
                      style={{ display: 'none' }}
                      onChange={handleFileInputChange}
                    />

                    {selectedFile ? (
                      <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: '0.5rem' }}>
                        <div
                          style={{
                            width: '42px',
                            height: '42px',
                            borderRadius: '50%',
                            background: 'rgba(16, 185, 129, 0.15)',
                            display: 'flex',
                            alignItems: 'center',
                            justifyContent: 'center',
                            color: '#10b981',
                          }}
                        >
                          <CheckCircle2 size={24} />
                        </div>
                        <div style={{ fontWeight: 700, color: 'var(--text-primary)', fontSize: '0.95rem' }}>
                          {selectedFile.name}
                        </div>
                        <div style={{ fontSize: '0.8rem', color: 'var(--text-secondary)' }}>
                          File size: <strong style={{ color: 'var(--accent-cyan)' }}>{formatBytes(selectedFile.size)}</strong>
                        </div>

                        {isComputingHash ? (
                          <div style={{ fontSize: '0.78rem', color: 'var(--accent-cyan)', display: 'flex', alignItems: 'center', gap: '0.4rem', marginTop: '0.3rem' }}>
                            <div style={{ width: 12, height: 12, border: '2px solid rgba(0,0,0,0.1)', borderTopColor: 'var(--accent-cyan)', borderRadius: '50%', animation: 'spin 1s linear infinite' }} />
                            <span>Computing SHA-256 cryptographic checksum in browser...</span>
                          </div>
                        ) : standardForm.checksum_sha256 ? (
                          <div style={{ fontSize: '0.72rem', color: '#059669', background: 'rgba(16, 185, 129, 0.12)', padding: '0.2rem 0.6rem', borderRadius: '4px', fontFamily: 'var(--font-mono)' }}>
                            SHA-256: {standardForm.checksum_sha256.slice(0, 16)}...{standardForm.checksum_sha256.slice(-8)} (Verified)
                          </div>
                        ) : null}

                        <button
                          type="button"
                          className="btn btn-secondary"
                          style={{ marginTop: '0.5rem', padding: '0.25rem 0.65rem', fontSize: '0.75rem' }}
                          onClick={(e) => {
                            e.stopPropagation();
                            setSelectedFile(null);
                          }}
                        >
                          Change or remove file
                        </button>
                      </div>
                    ) : (
                      <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: '0.5rem' }}>
                        <UploadCloud size={36} className="text-cyan" />
                        <div style={{ fontWeight: 600, color: 'var(--text-primary)', fontSize: '0.92rem' }}>
                          Drag & drop dataset file here, or click to browse
                        </div>
                        <div style={{ fontSize: '0.78rem', color: 'var(--text-secondary)' }}>
                          Supported formats: .jsonl, .csv, .parquet, .tar.gz, .zip
                        </div>
                        <div style={{ fontSize: '0.72rem', color: 'var(--text-muted, #94a3b8)', marginTop: '0.2rem' }}>
                          SHA-256 checksum is calculated automatically and locally in your browser
                        </div>
                      </div>
                    )}
                  </div>
                </div>

                {/* Synthetic Data Provenance Box */}
                <div className={`synthetic-provenance-box ${isSynthetic ? 'active' : ''}`}>
                  <label
                    style={{
                      display: 'flex',
                      alignItems: 'center',
                      gap: '0.6rem',
                      cursor: 'pointer',
                      fontSize: '0.88rem',
                      fontWeight: 600,
                      color: isSynthetic ? 'var(--accent-purple, #a855f7)' : 'var(--text-primary)',
                    }}
                  >
                    <input
                      type="checkbox"
                      checked={isSynthetic}
                      onChange={(e) => setIsSynthetic(e.target.checked)}
                      style={{ accentColor: '#a855f7', width: '16px', height: '16px' }}
                    />
                    <Cpu size={16} />
                    <span>This dataset contains synthetic data (generated by an AI model)</span>
                  </label>

                  {isSynthetic && (
                    <div style={{ marginTop: '0.85rem', display: 'flex', flexDirection: 'column', gap: '0.5rem' }}>
                      <label className="input-label" htmlFor="select-generator-model" style={{ fontSize: '0.8rem' }}>
                        Generator Model Version <span className="required-star">*</span>
                      </label>
                      <select
                        id="select-generator-model"
                        className="select-field"
                        value={selectedGeneratorModelVersionId}
                        onChange={(e) => setSelectedGeneratorModelVersionId(e.target.value)}
                        style={{ width: '100%', fontSize: '0.85rem' }}
                      >
                        <option value="">-- Select Model from Catalog --</option>
                        {availableModelVersions.map((mv) => (
                          <option key={mv.id} value={mv.id}>
                            {mv.label}
                          </option>
                        ))}
                      </select>
                      <span style={{ fontSize: '0.75rem', color: 'var(--text-secondary)' }}>
                        A provenance lineage edge will automatically be registered between the model and this dataset version.
                      </span>
                    </div>
                  )}
                </div>

                {/* Version Tag and Record Count */}
                <div style={{ display: 'grid', gridTemplateColumns: '1.2fr 1fr', gap: '1rem' }}>
                  <div className="input-group">
                    <label className="input-label" htmlFor="input-std-tag">
                      Version Tag <span className="required-star">*</span>
                    </label>
                    <input
                      id="input-std-tag"
                      type="text"
                      required
                      className="text-input"
                      placeholder="e.g. v1.0.0"
                      value={standardForm.version_tag}
                      onChange={(e) =>
                        setStandardForm({ ...standardForm, version_tag: e.target.value })
                      }
                    />
                  </div>

                  <div className="input-group">
                    <label className="input-label" htmlFor="input-std-records">
                      Sample Count
                    </label>
                    <input
                      id="input-std-records"
                      type="number"
                      className="text-input"
                      placeholder="e.g. 50000"
                      value={standardForm.record_count || ''}
                      onChange={(e) =>
                        setStandardForm({
                          ...standardForm,
                          record_count: Number(e.target.value),
                        })
                      }
                    />
                  </div>
                </div>

                {/* Manual S3 / Advanced Settings Toggle */}
                <div>
                  <button
                    type="button"
                    style={{
                      background: 'none',
                      border: 'none',
                      color: 'var(--accent-cyan)',
                      fontSize: '0.78rem',
                      cursor: 'pointer',
                      padding: 0,
                      textDecoration: 'underline',
                    }}
                    onClick={() => setShowManualS3(!showManualS3)}
                  >
                    {showManualS3 ? 'Hide Manual Storage Settings' : 'Configure Storage URI and SHA-256 manually (for pre-staged files)'}
                  </button>

                  {showManualS3 && (
                    <div style={{ marginTop: '0.75rem', display: 'flex', flexDirection: 'column', gap: '0.75rem' }}>
                      <div className="input-group">
                        <label className="input-label" htmlFor="input-std-uri">
                          Storage URI (S3 / Object Store) <span className="required-star">*</span>
                        </label>
                        <input
                          id="input-std-uri"
                          type="text"
                          className="text-input"
                          placeholder="s3://datasets/my-dataset/v1.0.0/data.jsonl"
                          value={standardForm.storage_uri}
                          onChange={(e) =>
                            setStandardForm({ ...standardForm, storage_uri: e.target.value })
                          }
                        />
                      </div>

                      <div className="input-group">
                        <label className="input-label" htmlFor="input-std-sha">
                          SHA-256 Checksum <span className="required-star">*</span>
                        </label>
                        <input
                          id="input-std-sha"
                          type="text"
                          className="text-input"
                          placeholder="64 hex characters"
                          value={standardForm.checksum_sha256}
                          onChange={(e) =>
                            setStandardForm({ ...standardForm, checksum_sha256: e.target.value })
                          }
                        />
                      </div>
                    </div>
                  )}
                </div>
              </div>

              <div className="modal-footer">
                <button
                  type="button"
                  className="btn btn-secondary"
                  onClick={() => setIsStandardModalOpen(false)}
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  className="btn btn-primary"
                  disabled={
                    isSubmitting ||
                    isComputingHash ||
                    !standardForm.version_tag ||
                    (!selectedFile && !standardForm.checksum_sha256)
                  }
                  id="btn-submit-standard-version"
                >
                  {isSubmitting
                    ? 'Processing...'
                    : selectedFile
                    ? 'Upload & Register Version'
                    : 'Register Version in Catalog'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Training & Auto-Registration Script Generator Modal */}
      <TrainingScriptModal
        isOpen={isTrainingScriptModalOpen}
        onClose={() => setIsTrainingScriptModalOpen(false)}
        initialDatasetVersionId={scriptDatasetVersionId}
      />
    </div>
  );
}
