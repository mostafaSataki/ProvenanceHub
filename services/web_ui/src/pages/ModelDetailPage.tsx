import { useState, useEffect } from 'react';
import { useParams, useNavigate, useLocation } from 'react-router-dom';
import {
  ArrowLeft,
  Cpu,
  GitBranch,
  History,
  FileCode,
  Plus,
  Copy,
  Check,
  Layers,
  X,
  Database,
  RefreshCw,
  AlertCircle,
  ShieldCheck,
  Loader2,
  PlayCircle,
  Link2,
  GitCommit,
  UploadCloud,
  CheckCircle2,
  ExternalLink,
  FolderKanban,
  FolderPlus,
  Info,
  Shield,
  Building2,
  Code2,
  Terminal,
  Download,
  Edit2,
  Send,
  FileText,
} from 'lucide-react';
import type { Model, ModelVersion, ModelVersionCreatePayload, TrainingRun, Project, Team, Approval, Evaluation } from '../types';
import { LineageGraph } from '../components/LineageGraph';
import { StorageBrowserModal, type StorageSelection } from '../components/StorageBrowserModal';
import { CreateProjectModal } from '../components/CreateProjectModal';
import { TrainingScriptModal } from '../components/TrainingScriptModal';
import { EditArchitectureModal } from '../components/EditArchitectureModal';
import { ModelCardTab } from '../components/ModelCardTab';
import { api } from '../services/api';

interface ModelDetailPageProps {
  model?: Model;
  onBack?: () => void;
  onModelUpdated?: (updated: Model) => void;
}

export function ModelDetailPage({
  model,
  onBack,
  onModelUpdated,
}: ModelDetailPageProps) {
  const { id } = useParams<{ id: string }>();
  const location = useLocation();
  const navigate = useNavigate();
  const locationModel = (location.state as { model?: Model } | undefined)?.model;
  const initialModel = model || (locationModel && (!id || locationModel.id === id) ? locationModel : null);

  const [currentModel, setCurrentModel] = useState<Model | null>(initialModel);
  const [loading, setLoading] = useState<boolean>(!initialModel && Boolean(id));
  const [loadError, setLoadError] = useState<string | null>(null);

  const [activeTab, setActiveTab] = useState<'card' | 'lineage' | 'versions' | 'specs' | 'source'>('card');
  const [selectedVersion, setSelectedVersion] = useState<ModelVersion | null>(
    initialModel?.versions?.[0] || null
  );
  const [activeRun, setActiveRun] = useState<TrainingRun | null>(null);
  const [downloadingVersionId, setDownloadingVersionId] = useState<string | null>(null);

  useEffect(() => {
    if (selectedVersion?.training_run_id) {
      api.getTrainingRun(selectedVersion.training_run_id)
        .then((r) => setActiveRun(r))
        .catch(() => setActiveRun(null));
    } else {
      setActiveRun(null);
    }
  }, [selectedVersion?.training_run_id]);

  useEffect(() => {
    if (!id) return;
    setLoadError(null);
    api.getModel(id)
      .then((m) => {
        if (m) {
          setCurrentModel(m);
          setSelectedVersion((prev) => prev || m.versions?.[0] || null);
        } else {
          setLoadError(`Model "${id}" not found.`);
        }
      })
      .catch((err) => {
        setLoadError(err?.message || 'Failed to load model details.');
      })
      .finally(() => setLoading(false));
  }, [id]);

  const handleBack = () => {
    if (onBack) {
      onBack();
    } else {
      navigate('/models');
    }
  };

  // Storage Browser & Version Registration state
  const [isVersionModalOpen, setIsVersionModalOpen] = useState(false);
  const [versionSourceMode, setVersionSourceMode] = useState<'upload' | 'uri'>('upload');
  const [selectedModelFiles, setSelectedModelFiles] = useState<File[]>([]);
  const [isDragOver, setIsDragOver] = useState(false);
  const [isStorageBrowserOpen, setIsStorageBrowserOpen] = useState(false);
  const [selectedArtifact, setSelectedArtifact] = useState<StorageSelection | null>(null);
  const [manualStorageUri, setManualStorageUri] = useState('');
  const [versionTag, setVersionTag] = useState('');
  const [parametersCount, setParametersCount] = useState<number | undefined>(undefined);
  const [versionModalError, setVersionModalError] = useState<string | null>(null);
  const [isSubmittingVersion, setIsSubmittingVersion] = useState(false);
  const [recalculatingVersionId, setRecalculatingVersionId] = useState<string | null>(null);
  const [copiedKey, setCopiedKey] = useState<string | null>(null);
  const [isTrainingScriptModalOpen, setIsTrainingScriptModalOpen] = useState(false);
  const [isEditArchModalOpen, setIsEditArchModalOpen] = useState(false);

  // Governance Review & Quality Gate state
  const [versionApproval, setVersionApproval] = useState<Approval | null>(null);
  const [versionEvaluations, setVersionEvaluations] = useState<Evaluation[]>([]);
  const [loadingApprovalAndEvals, setLoadingApprovalAndEvals] = useState(false);
  const [isSubmitReviewModalOpen, setIsSubmitReviewModalOpen] = useState(false);
  const [reviewNotes, setReviewNotes] = useState('');
  const [isSubmittingReview, setIsSubmittingReview] = useState(false);
  const [submitReviewError, setSubmitReviewError] = useState<string | null>(null);

  const fetchApprovalAndEvaluations = async (modelId: string, versionId: string) => {
    setLoadingApprovalAndEvals(true);
    try {
      const [appr, evals] = await Promise.all([
        api.getModelVersionApproval(modelId, versionId).catch(() => null),
        api.getEvaluations(modelId, versionId).catch(() => []),
      ]);
      setVersionApproval(appr);
      setVersionEvaluations(evals);
    } finally {
      setLoadingApprovalAndEvals(false);
    }
  };

  useEffect(() => {
    if (currentModel?.id && selectedVersion?.id) {
      fetchApprovalAndEvaluations(currentModel.id, selectedVersion.id);
    } else {
      setVersionApproval(null);
      setVersionEvaluations([]);
    }
  }, [currentModel?.id, selectedVersion?.id]);

  const isApprovalPending = versionApproval?.decision === 'PENDING';
  const isApprovalFinalized = versionApproval?.decision === 'APPROVED' || versionApproval?.decision === 'REJECTED';
  const hasEvaluations = versionEvaluations.length > 0;
  const allEvaluationsPassed = hasEvaluations && versionEvaluations.every((e) => e.status === 'PASSED');
  const canSubmitForReview = selectedVersion?.lifecycle_state === 'EVALUATED' && allEvaluationsPassed && !isApprovalPending && !isApprovalFinalized;

  const handleSubmitForReview = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!currentModel || !selectedVersion) return;
    setIsSubmittingReview(true);
    setSubmitReviewError(null);
    try {
      const createdAppr = await api.requestApproval({
        model_version_id: selectedVersion.id,
        notes: reviewNotes.trim() || undefined,
      });
      setVersionApproval(createdAppr);
      setIsSubmitReviewModalOpen(false);
      setReviewNotes('');

      // Refresh model details to reflect PENDING_APPROVAL state from server
      const refreshedModel = await api.getModel(currentModel.id);
      if (refreshedModel) {
        setCurrentModel(refreshedModel);
        const updatedVersion = refreshedModel.versions?.find((v) => v.id === selectedVersion.id);
        if (updatedVersion) {
          setSelectedVersion(updatedVersion);
        }
        onModelUpdated?.(refreshedModel);
      }
      await fetchApprovalAndEvaluations(currentModel.id, selectedVersion.id);
    } catch (err: any) {
      setSubmitReviewError(err?.message || 'Failed to submit model version for review.');
    } finally {
      setIsSubmittingReview(false);
    }
  };

  // Project Boundary details & Inspector Modal state
  const [projectDetails, setProjectDetails] = useState<Project | null>(null);
  const [projectTeam, setProjectTeam] = useState<Team | null>(null);
  const [projectModels, setProjectModels] = useState<Model[]>([]);
  const [isProjectModalOpen, setIsProjectModalOpen] = useState(false);
  const [isCreateProjectModalOpen, setIsCreateProjectModalOpen] = useState(false);
  const [loadingProject, setLoadingProject] = useState(false);

  useEffect(() => {
    if (!currentModel?.project_id) return;
    setLoadingProject(true);
    Promise.all([
      api.getProject(currentModel.project_id),
      api.getModels(),
    ])
      .then(async ([proj, allModels]) => {
        if (proj) {
          setProjectDetails(proj);
          if (proj.team_id) {
            const t = await api.getTeam(proj.team_id).catch(() => null);
            if (t) setProjectTeam(t);
          }
        }
        if (allModels) {
          const filtered = allModels.filter((m) => m.project_id === currentModel.project_id);
          setProjectModels(filtered);
        }
      })
      .catch(() => {})
      .finally(() => setLoadingProject(false));
  }, [currentModel?.project_id]);

  const formatBytes = (bytes: number): string => {
    if (!bytes || bytes === 0) return '0 B';
    const k = 1024;
    const sizes = ['B', 'KB', 'MB', 'GB', 'TB'];
    const i = Math.floor(Math.log(bytes) / Math.log(k));
    return `${parseFloat((bytes / Math.pow(k, i)).toFixed(2))} ${sizes[i]}`;
  };

  const handleModelFilesSelect = (files: File[]) => {
    if (!files || files.length === 0) return;
    setSelectedModelFiles((prev) => {
      const existingNames = new Set(prev.map((f) => f.name));
      const newFiles = files.filter((f) => !existingNames.has(f.name));
      return [...prev, ...newFiles];
    });
    if (!versionTag.trim()) {
      setVersionTag('1.0.0');
    }
  };

  const handleRemoveModelFile = (index: number) => {
    setSelectedModelFiles((prev) => prev.filter((_, i) => i !== index));
  };

  // Provenance & Source Code (Git) state for Register Modal
  const [provenanceMode, setProvenanceMode] = useState<'existing_run' | 'manual_git' | 'none'>('existing_run');
  const [availableRuns, setAvailableRuns] = useState<TrainingRun[]>([]);
  const [loadingRuns, setLoadingRuns] = useState(false);
  const [selectedRunId, setSelectedRunId] = useState('');
  const [gitRepoUrl, setGitRepoUrl] = useState('https://git.provenancehub.local/nlp/persian-ocr.git');
  const [gitCommitHash, setGitCommitHash] = useState('');
  const [gitBranch, setGitBranch] = useState('main');
  const [customRunName, setCustomRunName] = useState('');

  // Attach Provenance Modal state for existing version
  const [isAttachModalOpen, setIsAttachModalOpen] = useState(false);
  const [attachTargetVersion, setAttachTargetVersion] = useState<ModelVersion | null>(null);
  const [attachProvenanceMode, setAttachProvenanceMode] = useState<'existing_run' | 'manual_git'>('existing_run');
  const [attachSelectedRunId, setAttachSelectedRunId] = useState('');
  const [attachGitRepoUrl, setAttachGitRepoUrl] = useState('https://git.provenancehub.local/nlp/persian-ocr.git');
  const [attachGitCommitHash, setAttachGitCommitHash] = useState('');
  const [attachGitBranch, setAttachGitBranch] = useState('main');
  const [attachRunName, setAttachRunName] = useState('');
  const [isSubmittingAttach, setIsSubmittingAttach] = useState(false);
  const [attachModalError, setAttachModalError] = useState<string | null>(null);

  const loadAvailableRuns = async () => {
    setLoadingRuns(true);
    try {
      const runs = await api.getTrainingRuns();
      setAvailableRuns(runs);
      if (runs.length > 0) {
        setSelectedRunId((prev) => prev || runs[0].id);
        setAttachSelectedRunId((prev) => prev || runs[0].id);
      }
    } catch {
      // fallback
    } finally {
      setLoadingRuns(false);
    }
  };

  useEffect(() => {
    if (isVersionModalOpen || isAttachModalOpen) {
      loadAvailableRuns();
    }
  }, [isVersionModalOpen, isAttachModalOpen]);

  // Polling for pending/calculating checksums
  useEffect(() => {
    if (!currentModel?.id) return;
    const hasPending = currentModel.versions?.some(
      (v) => v.status === 'PENDING' || v.status === 'CALCULATING_CHECKSUM'
    );
    if (!hasPending) return;

    const interval = setInterval(async () => {
      try {
        const updated = await api.getModel(currentModel.id);
        if (updated) {
          setCurrentModel(updated);
          if (onModelUpdated) onModelUpdated(updated);
          if (selectedVersion) {
            const cur = updated.versions?.find((v) => v.id === selectedVersion.id);
            if (cur) setSelectedVersion(cur);
          }
        }
      } catch {
        // ignore background poll errors
      }
    }, 3000);

    return () => clearInterval(interval);
  }, [currentModel, onModelUpdated, selectedVersion]);

  const handleCopy = (text: string, key: string) => {
    navigator.clipboard.writeText(text);
    setCopiedKey(key);
    setTimeout(() => setCopiedKey(null), 2000);
  };

  const handleRecalculateChecksum = async (versionId: string) => {
    setRecalculatingVersionId(versionId);
    try {
      await api.recalculateModelVersionChecksum(versionId);
      if (currentModel) {
        const updatedVersions = (currentModel.versions || []).map((v) =>
          v.id === versionId ? { ...v, status: 'CALCULATING_CHECKSUM', error_message: null } : v
        );
        const updatedModel = { ...currentModel, versions: updatedVersions };
        setCurrentModel(updatedModel);
        if (onModelUpdated) onModelUpdated(updatedModel);
      }
    } catch (err: any) {
      alert(err.message || 'Failed to trigger checksum recalculation.');
    } finally {
      setRecalculatingVersionId(null);
    }
  };

  const handleDownloadVersion = async (ver: ModelVersion) => {
    try {
      setDownloadingVersionId(ver.id);
      const res = await api.getModelDownloadUrl(ver.id);
      if (res.download_url && res.download_url.startsWith('http')) {
        const a = document.createElement('a');
        a.href = res.download_url;
        a.download = res.filename || `${currentModel?.name || 'model'}-v${ver.version_tag}.safetensors`;
        document.body.appendChild(a);
        a.click();
        document.body.removeChild(a);
      } else {
        // Air-gapped fallback: download JSON weights manifest and CLI instructions
        const blob = new Blob(
          [
            JSON.stringify(
              {
                registry: 'ProvenanceHub Official Model Catalog',
                model_name: currentModel?.name,
                framework: currentModel?.framework,
                architecture_family: currentModel?.architecture_family,
                architecture_class: currentModel?.architecture_class,
                model_variant: currentModel?.model_variant,
                runtime_engine: currentModel?.runtime_engine,
                model_format: currentModel?.model_format,
                architecture: currentModel?.architecture_class || currentModel?.architecture_family || currentModel?.architecture,
                version_tag: ver.version_tag,
                lifecycle_state: ver.lifecycle_state,
                weights_checksum_sha256: ver.weights_checksum_sha256,
                storage_uri: ver.storage_uri,
                training_run_id: ver.training_run_id,
                parameters_count: ver.parameters_count,
                exported_at: new Date().toISOString(),
                download_commands: {
                  aws_s3: `aws s3 cp ${ver.storage_uri} ./weights/`,
                  s3_cli: `aws s3 cp ${ver.storage_uri} ./weights/`,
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
        a.download = `${currentModel?.name || 'model'}-v${ver.version_tag}-artifact.json`;
        document.body.appendChild(a);
        a.click();
        document.body.removeChild(a);
        URL.revokeObjectURL(url);
      }
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : String(err);
      alert(`Error downloading model: ${msg}`);
    } finally {
      setDownloadingVersionId(null);
    }
  };


  const handleCreateVersionSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!currentModel) return;

    if (!currentModel || !versionTag.trim()) return;

    setIsSubmittingVersion(true);
    setVersionModalError(null);
    try {
      let runIdToLink: string | null = null;

      if (provenanceMode === 'existing_run' && selectedRunId) {
        runIdToLink = selectedRunId;
      } else if (provenanceMode === 'manual_git') {
        const cleanCommit = gitCommitHash.trim().toLowerCase();
        if (!cleanCommit || cleanCommit.length !== 40 || !/^[0-9a-fA-F]{40}$/.test(cleanCommit)) {
          throw new Error('Git Commit SHA-1 must be a valid 40-character hexadecimal string (e.g. 4a7b2c9d1e3f5a6b8c0d2e4f6a8b0c2d4e6f8a0b).');
        }
        if (!gitRepoUrl.trim()) {
          throw new Error('Git Repository URL is required for manual provenance.');
        }

        const createdRun = await api.createTrainingRun({
          run_name: customRunName.trim() || `run-${currentModel.name.toLowerCase()}-${versionTag.trim()}`,
          git_repo_url: gitRepoUrl.trim(),
          git_commit_hash: cleanCommit,
          git_branch: gitBranch.trim() || 'main',
          training_config: {
            registered_via: 'web_panel_manual',
            source: 'external_git_provenance',
          },
        });
        runIdToLink = createdRun.id;
      }

      let newVersion: ModelVersion;

      if (versionSourceMode === 'upload') {
        if (selectedModelFiles.length === 0) {
          throw new Error('Please select or drag & drop model file(s) (.safetensors, .json, .zip, etc.).');
        }
        newVersion = await api.uploadModelDirect(currentModel.id, selectedModelFiles, versionTag.trim(), {
          parameters_count: parametersCount,
          git_repo_url: provenanceMode === 'manual_git' ? gitRepoUrl.trim() : undefined,
          git_commit_hash: provenanceMode === 'manual_git' ? gitCommitHash.trim().toLowerCase() : undefined,
          git_branch: provenanceMode === 'manual_git' ? (gitBranch.trim() || 'main') : undefined,
          run_name: provenanceMode === 'manual_git' ? (customRunName.trim() || `run-${currentModel.name.toLowerCase()}-${versionTag.trim()}`) : undefined,
        });
      } else {
        let bucket = selectedArtifact?.bucket || 'official-models';
        let objectKey = selectedArtifact?.key || '';
        let effectiveUri = manualStorageUri.trim();
        let sizeBytes = selectedArtifact?.size_bytes;

        if (effectiveUri) {
          const clean = effectiveUri.replace(/^storage:\/\//, 's3://');
          if (clean.startsWith('s3://')) {
            const parts = clean.slice(5).split('/');
            bucket = parts[0];
            objectKey = parts.slice(1).join('/');
          } else {
            bucket = 'official-models';
            objectKey = clean.replace(/^\/+/, '');
          }
        } else {
          const autoKey = `${currentModel.name.toLowerCase().replace(/\s+/g, '-')}/${versionTag.trim()}/model.safetensors`;
          effectiveUri = `s3://${bucket}/${autoKey}`;
          objectKey = autoKey;
        }

        const payload: ModelVersionCreatePayload = {
          version_tag: versionTag.trim(),
          bucket: bucket,
          key: objectKey,
          storage_uri: effectiveUri,
          parameters_count: parametersCount,
          size_bytes: sizeBytes,
          training_run_id: runIdToLink,
        };

        newVersion = await api.createModelVersion(currentModel.id, payload);
      }

      const updatedVersions = [newVersion, ...(currentModel.versions || [])];
      const updatedModel = { ...currentModel, versions: updatedVersions };
      setCurrentModel(updatedModel);
      setSelectedVersion(newVersion);
      if (onModelUpdated) onModelUpdated(updatedModel);
      setIsVersionModalOpen(false);
      setVersionTag('');
      setSelectedArtifact(null);
      setSelectedModelFiles([]);
      setParametersCount(undefined);
      setGitCommitHash('');
      setCustomRunName('');
      setActiveTab('lineage');
    } catch (err: any) {
      setVersionModalError(err.message || 'Failed to register model version.');
    } finally {
      setIsSubmittingVersion(false);
    }
  };

  const openAttachProvenanceModal = (version: ModelVersion) => {
    setAttachTargetVersion(version);
    setAttachModalError(null);
    setAttachRunName(`provenance-${currentModel?.name.toLowerCase() || 'model'}-v${version.version_tag}`);
    setIsAttachModalOpen(true);
  };

  const handleAttachProvenanceSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!attachTargetVersion || !currentModel) return;

    setIsSubmittingAttach(true);
    setAttachModalError(null);
    try {
      let runIdToLink: string | null = null;

      if (attachProvenanceMode === 'existing_run') {
        if (!attachSelectedRunId) {
          throw new Error('Please select an existing training run.');
        }
        runIdToLink = attachSelectedRunId;
      } else {
        const cleanCommit = attachGitCommitHash.trim().toLowerCase();
        if (!cleanCommit || cleanCommit.length !== 40 || !/^[0-9a-fA-F]{40}$/.test(cleanCommit)) {
          throw new Error('Git Commit SHA-1 must be a valid 40-character hexadecimal string.');
        }
        if (!attachGitRepoUrl.trim()) {
          throw new Error('Git Repository URL is required.');
        }

        const createdRun = await api.createTrainingRun({
          run_name: attachRunName.trim() || `provenance-${currentModel.name.toLowerCase()}-v${attachTargetVersion.version_tag}`,
          git_repo_url: attachGitRepoUrl.trim(),
          git_commit_hash: cleanCommit,
          git_branch: attachGitBranch.trim() || 'main',
          training_config: {
            registered_via: 'web_panel_manual',
            source: 'attached_git_provenance',
          },
        });
        runIdToLink = createdRun.id;
      }

      await api.updateModelVersion(attachTargetVersion.id, {
        training_run_id: runIdToLink,
      });

      const updatedVersions = (currentModel.versions || []).map((v) =>
        v.id === attachTargetVersion.id ? { ...v, training_run_id: runIdToLink } : v
      );
      const updatedModel = { ...currentModel, versions: updatedVersions };
      setCurrentModel(updatedModel);
      if (selectedVersion?.id === attachTargetVersion.id) {
        setSelectedVersion({ ...selectedVersion, training_run_id: runIdToLink });
      }
      if (onModelUpdated) onModelUpdated(updatedModel);
      setIsAttachModalOpen(false);
      setAttachTargetVersion(null);
      setAttachGitCommitHash('');
      setAttachRunName('');
      setActiveTab('lineage');
    } catch (err: any) {
      setAttachModalError(err.message || 'Failed to attach provenance.');
    } finally {
      setIsSubmittingAttach(false);
    }
  };

  if (loading) {
    return (
      <div className="model-detail-page" style={{ padding: '4rem 2rem', textAlign: 'center' }}>
        <div style={{ display: 'inline-block', width: 36, height: 36, border: '3px solid rgba(255,255,255,0.1)', borderTopColor: 'var(--accent-blue)', borderRadius: '50%', animation: 'spin 1s linear infinite' }} />
        <p style={{ marginTop: '1rem', color: 'var(--text-secondary)' }}>Loading model details...</p>
      </div>
    );
  }

  if (loadError || !currentModel) {
    return (
      <div className="model-detail-page" style={{ padding: '4rem 2rem', textAlign: 'center' }}>
        <h3 style={{ color: 'var(--accent-red, #ef4444)', marginBottom: '0.8rem', fontSize: '1.25rem' }}>Model Not Found</h3>
        <p style={{ color: 'var(--text-secondary)', marginBottom: '1.5rem' }}>{loadError || 'The requested model could not be found or access is restricted.'}</p>
        <button className="btn btn-secondary" onClick={handleBack}>
          <ArrowLeft size={16} />
          <span>Back to Model Catalog</span>
        </button>
      </div>
    );
  }

  return (
    <div className="model-detail-page">
      {/* Top Breadcrumb & Actions Bar */}
      <div className="detail-top-nav">
        <button className="btn btn-secondary back-btn" onClick={handleBack} id="btn-back-to-catalog">
          <ArrowLeft size={16} />
          <span>Back to Catalog</span>
        </button>

        <div className="detail-actions" style={{ display: 'flex', alignItems: 'center', gap: '0.65rem' }}>
          <button
            type="button"
            className="btn btn-secondary"
            onClick={() => setIsTrainingScriptModalOpen(true)}
            id="btn-open-training-script-modal"
            style={{
              display: 'inline-flex',
              alignItems: 'center',
              gap: '0.45rem',
            }}
          >
            <Code2 size={16} />
            <span>Training &amp; Auto-Register Script</span>
          </button>

          {selectedVersion && (
            <button
              type="button"
              className="btn btn-secondary"
              onClick={() => handleDownloadVersion(selectedVersion)}
              disabled={downloadingVersionId === selectedVersion.id}
              id="btn-download-selected-version"
              style={{
                display: 'inline-flex',
                alignItems: 'center',
                gap: '0.45rem',
              }}
              title="Download model checkpoint weights (.safetensors)"
            >
              {downloadingVersionId === selectedVersion.id ? (
                <>
                  <Loader2 size={15} className="spin" />
                  <span>Downloading...</span>
                </>
              ) : (
                <>
                  <Download size={15} />
                  <span>Download Weights (v{selectedVersion.version_tag})</span>
                </>
              )}
            </button>
          )}

          {selectedVersion && canSubmitForReview && (
            <button
              type="button"
              className="btn btn-primary"
              onClick={() => {
                setSubmitReviewError(null);
                setIsSubmitReviewModalOpen(true);
              }}
              id="btn-top-submit-for-review"
              style={{
                display: 'inline-flex',
                alignItems: 'center',
                gap: '0.45rem',
                background: 'linear-gradient(135deg, #0284c7 0%, #0369a1 100%)',
                fontWeight: 600,
              }}
            >
              <Send size={15} />
              <span>Submit for Review</span>
            </button>
          )}

          {selectedVersion && isApprovalPending && (
            <button
              type="button"
              className="btn btn-secondary"
              onClick={() => navigate('/approvals')}
              id="btn-top-pending-review"
              style={{
                display: 'inline-flex',
                alignItems: 'center',
                gap: '0.45rem',
                borderColor: 'rgba(245, 158, 11, 0.4)',
                color: '#fbbf24',
              }}
            >
              <ShieldCheck size={15} />
              <span>Pending Review</span>
            </button>
          )}

          <button
            className="btn btn-primary"
            onClick={() => setIsVersionModalOpen(true)}
            id="btn-register-version"
            style={{ fontWeight: 600 }}
          >
            <Plus size={16} />
            <span>Register New Version</span>
          </button>
        </div>
      </div>

      {/* Model Overview Banner */}
      <div className="model-banner glass-panel">
        <div className="banner-main-row">
          <div className="model-icon-box">
            <Cpu size={32} />
          </div>
          <div className="model-title-block">
            <div className="badges-meta-row">
              <span className="badge badge-framework">{currentModel.framework}</span>
              {currentModel.runtime_engine && (
                <span className="badge badge-runtime" style={{ background: 'rgba(99, 102, 241, 0.15)', color: '#818cf8', border: '1px solid rgba(99, 102, 241, 0.35)', padding: '0.15rem 0.5rem', borderRadius: '6px', fontSize: '0.75rem', fontWeight: 600 }}>
                  ⚡ {currentModel.runtime_engine}
                </span>
              )}
              <div style={{ display: 'inline-flex', alignItems: 'center', gap: '0.3rem' }}>
                <span className="badge-arch-pill">{currentModel.architecture_family || currentModel.architecture}</span>
                <button
                  type="button"
                  className="btn-icon-tiny"
                  onClick={() => setIsEditArchModalOpen(true)}
                  title="Edit Architecture Family"
                  id="btn-edit-arch-family-header"
                >
                  <Edit2 size={11} />
                </button>
              </div>
              {currentModel.model_variant && (
                <span className="badge-variant-pill" style={{ background: 'rgba(14, 165, 233, 0.12)', color: '#38bdf8', border: '1px solid rgba(56, 189, 248, 0.3)', padding: '0.15rem 0.5rem', borderRadius: '6px', fontSize: '0.75rem', fontWeight: 600, fontFamily: 'var(--font-mono)' }}>
                  {currentModel.model_variant}
                </span>
              )}
              {currentModel.task_type && (
                <span className="task-tag">{currentModel.task_type}</span>
              )}
            </div>
            <h1 className="model-banner-title">{currentModel.name}</h1>
            <div className="code-copy-inline" style={{ marginTop: '0.25rem', marginBottom: '0.5rem', display: 'inline-flex', alignItems: 'center', gap: '0.45rem' }}>
              <span style={{ fontSize: '0.78rem', color: '#64748b', fontWeight: 600 }}>Model ID:</span>
              <code style={{ fontSize: '0.78rem', color: '#0284c7', background: 'var(--bg-surface-elevated, rgba(15, 23, 42, 0.7))', padding: '0.15rem 0.45rem', borderRadius: '4px', border: '1px solid var(--border-subtle)', fontFamily: 'var(--font-mono)' }} title={currentModel.id}>
                {currentModel.id}
              </code>
              <button
                type="button"
                className="btn-icon-tiny"
                onClick={() => handleCopy(currentModel.id, 'model-id-banner')}
                title="Copy Model ID"
                id="btn-copy-model-id-banner"
              >
                {copiedKey === 'model-id-banner' ? <Check size={12} className="text-emerald" /> : <Copy size={12} />}
              </button>
            </div>
            <p className="model-banner-desc">
              {currentModel.description || 'No description provided.'}
            </p>
          </div>
        </div>

        {/* Quick specs ribbon */}
        <div className="banner-specs-ribbon">
          <div className="ribbon-item">
            <span className="ribbon-label">PROJECT BOUNDARY</span>
            <button
              type="button"
              className="ribbon-btn-boundary"
              onClick={() => setIsProjectModalOpen(true)}
              title="Inspect Project Boundary Details"
              id="btn-inspect-project-boundary-ribbon"
              style={{
                background: 'rgba(56, 189, 248, 0.12)',
                border: '1px solid rgba(56, 189, 248, 0.3)',
                color: '#38bdf8',
                borderRadius: '6px',
                padding: '0.2rem 0.55rem',
                fontSize: '0.82rem',
                fontWeight: 600,
                cursor: 'pointer',
                display: 'inline-flex',
                alignItems: 'center',
                gap: '0.4rem',
                transition: 'all 0.15s ease',
              }}
            >
              <FolderKanban size={13} />
              <span>{loadingProject ? 'Loading...' : (projectDetails?.name || 'ProvenanceHub-Core')}</span>
              <Info size={11} style={{ opacity: 0.7 }} />
            </button>
          </div>
          <div className="ribbon-item">
            <span className="ribbon-label">OWNER</span>
            <span className="ribbon-value">@{currentModel.owner_username || 'system'}</span>
          </div>
          <div className="ribbon-item">
            <span className="ribbon-label">TOTAL VERSIONS</span>
            <span className="ribbon-value">{currentModel.versions?.length || 0}</span>
          </div>
          <div className="ribbon-item">
            <span className="ribbon-label">ACTIVE VERSION</span>
            <span className="ribbon-value text-cyan">
              {selectedVersion ? `v${selectedVersion.version_tag}` : 'None'}
            </span>
          </div>
          {activeRun?.git_repo_url && (
            <div className="ribbon-item">
              <span className="ribbon-label">GIT REPOSITORY</span>
              <span className="ribbon-value text-cyan font-mono" style={{ fontSize: '0.82rem' }}>
                {activeRun.git_repo_url.split('/').pop() || activeRun.git_repo_url}
              </span>
            </div>
          )}
          {activeRun?.git_commit_hash && (
            <div className="ribbon-item">
              <span className="ribbon-label">SOURCE COMMIT</span>
              <span className="ribbon-value font-mono" style={{ fontSize: '0.82rem', color: '#fbbf24' }}>
                #{activeRun.git_commit_hash.slice(0, 8)}
              </span>
            </div>
          )}
        </div>
      </div>

      {/* Governance & Quality Gate Status Banner for Active Version */}
      {selectedVersion && (
        <div
          className="glass-panel"
          id="active-version-governance-card"
          style={{
            padding: '1rem 1.25rem',
            borderRadius: 'var(--radius-lg)',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            gap: '1rem',
            flexWrap: 'wrap',
            background: isApprovalPending
              ? 'linear-gradient(135deg, rgba(245, 158, 11, 0.08) 0%, rgba(15, 23, 42, 0.6) 100%)'
              : versionApproval?.decision === 'APPROVED'
              ? 'linear-gradient(135deg, rgba(16, 185, 129, 0.08) 0%, rgba(15, 23, 42, 0.6) 100%)'
              : canSubmitForReview
              ? 'linear-gradient(135deg, rgba(6, 182, 212, 0.08) 0%, rgba(15, 23, 42, 0.6) 100%)'
              : 'rgba(15, 23, 42, 0.4)',
            border: isApprovalPending
              ? '1px solid rgba(245, 158, 11, 0.3)'
              : versionApproval?.decision === 'APPROVED'
              ? '1px solid rgba(16, 185, 129, 0.3)'
              : canSubmitForReview
              ? '1px solid rgba(6, 182, 212, 0.3)'
              : '1px solid var(--border-subtle)',
          }}
        >
          <div style={{ display: 'flex', alignItems: 'flex-start', gap: '0.85rem' }}>
            <div
              style={{
                width: '38px',
                height: '38px',
                borderRadius: '10px',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
                flexShrink: 0,
                background: isApprovalPending
                  ? 'rgba(245, 158, 11, 0.15)'
                  : versionApproval?.decision === 'APPROVED'
                  ? 'rgba(16, 185, 129, 0.15)'
                  : canSubmitForReview
                  ? 'rgba(6, 182, 212, 0.15)'
                  : 'rgba(100, 116, 139, 0.15)',
                color: isApprovalPending
                  ? '#f59e0b'
                  : versionApproval?.decision === 'APPROVED'
                  ? '#10b981'
                  : canSubmitForReview
                  ? '#22d3ee'
                  : '#94a3b8',
              }}
            >
              <ShieldCheck size={20} />
            </div>
            <div>
              <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', flexWrap: 'wrap' }}>
                <span style={{ fontWeight: 700, fontSize: '0.95rem', color: 'var(--text-primary)' }}>
                  Quality Gate &amp; Governance
                </span>
                <span className="badge badge-framework" style={{ fontSize: '0.72rem' }}>
                  v{selectedVersion.version_tag}
                </span>
                <span className={`badge badge-${selectedVersion.lifecycle_state.toLowerCase()}`} style={{ fontSize: '0.72rem' }}>
                  {selectedVersion.lifecycle_state}
                </span>
                {isApprovalPending && (
                  <span className="badge badge-pending" style={{ fontSize: '0.72rem', background: 'rgba(245, 158, 11, 0.2)', color: '#fbbf24', border: '1px solid rgba(245, 158, 11, 0.4)' }}>
                    PENDING REVIEW
                  </span>
                )}
                {versionApproval?.decision === 'APPROVED' && (
                  <span className="badge badge-approved" style={{ fontSize: '0.72rem', background: 'rgba(16, 185, 129, 0.2)', color: '#34d399', border: '1px solid rgba(16, 185, 129, 0.4)' }}>
                    APPROVED
                  </span>
                )}
                {versionApproval?.decision === 'REJECTED' && (
                  <span className="badge badge-rejected" style={{ fontSize: '0.72rem', background: 'rgba(244, 63, 94, 0.2)', color: '#fb7185', border: '1px solid rgba(244, 63, 94, 0.4)' }}>
                    REJECTED
                  </span>
                )}
              </div>

              <p style={{ margin: '0.35rem 0 0 0', fontSize: '0.82rem', color: 'var(--text-secondary)', lineHeight: 1.5 }}>
                {loadingApprovalAndEvals ? (
                  'Checking quality gate evaluations and governance status...'
                ) : isApprovalPending ? (
                  `Review request submitted by ${versionApproval?.requested_by ? `User (${versionApproval.requested_by.slice(0, 8)})` : 'ML Team'} is currently pending sign-off in the Gate.`
                ) : versionApproval?.decision === 'APPROVED' ? (
                  `Quality gate sign-off completed and officially approved${versionApproval.decided_at ? ` on ${new Date(versionApproval.decided_at).toLocaleDateString()}` : ''}. Model is eligible for production promotion.`
                ) : versionApproval?.decision === 'REJECTED' ? (
                  `Governance review was rejected. Notes: "${versionApproval.decision_notes || 'Criteria not met'}".`
                ) : canSubmitForReview ? (
                  `All quality gate benchmarks have passed (${versionEvaluations.length} evaluation${versionEvaluations.length === 1 ? '' : 's'}). Version is ready for formal governance review.`
                ) : selectedVersion.lifecycle_state === 'TRAINED' ? (
                  'Version is in TRAINED state. It must undergo automated quality gate benchmark evaluations before governance review can be requested.'
                ) : selectedVersion.lifecycle_state === 'DRAFT' ? (
                  'Version is in DRAFT state. Training and artifact generation must complete before evaluation.'
                ) : !hasEvaluations ? (
                  'No evaluation benchmarks registered for this version. At least one passing evaluation is required.'
                ) : !allEvaluationsPassed ? (
                  'One or more evaluation benchmarks have not met the required acceptance criteria.'
                ) : (
                  `Version is currently in ${selectedVersion.lifecycle_state} stage.`
                )}
              </p>
            </div>
          </div>

          <div style={{ display: 'flex', alignItems: 'center', gap: '0.6rem' }}>
            {isApprovalPending && (
              <button
                type="button"
                className="btn btn-secondary"
                onClick={() => navigate('/approvals')}
                id="btn-view-in-gate"
                style={{
                  fontSize: '0.8rem',
                  padding: '0.4rem 0.8rem',
                  display: 'inline-flex',
                  alignItems: 'center',
                  gap: '0.4rem',
                  borderColor: 'rgba(245, 158, 11, 0.4)',
                  color: '#fbbf24',
                }}
              >
                <span>View in Gate</span>
                <ExternalLink size={13} />
              </button>
            )}

            {versionApproval?.decision === 'APPROVED' && (
              <button
                type="button"
                className="btn btn-secondary"
                onClick={() => navigate('/approvals')}
                id="btn-view-in-gate-approved"
                style={{
                  fontSize: '0.8rem',
                  padding: '0.4rem 0.8rem',
                  display: 'inline-flex',
                  alignItems: 'center',
                  gap: '0.4rem',
                }}
              >
                <span>View Decision in Gate</span>
                <ExternalLink size={13} />
              </button>
            )}

            {canSubmitForReview && (
              <button
                type="button"
                className="btn btn-primary"
                onClick={() => {
                  setSubmitReviewError(null);
                  setIsSubmitReviewModalOpen(true);
                }}
                id="btn-submit-for-review"
                style={{
                  fontSize: '0.8rem',
                  padding: '0.4rem 0.85rem',
                  display: 'inline-flex',
                  alignItems: 'center',
                  gap: '0.4rem',
                  background: 'linear-gradient(135deg, #0284c7 0%, #0369a1 100%)',
                  fontWeight: 600,
                }}
              >
                <Send size={13} />
                <span>Submit for Review</span>
              </button>
            )}

            {!canSubmitForReview && !isApprovalPending && !versionApproval && (
              <button
                type="button"
                className="btn btn-secondary"
                disabled
                title={
                  selectedVersion.lifecycle_state === 'TRAINED'
                    ? 'Model is in TRAINED state. It must be evaluated with passing benchmarks first.'
                    : !hasEvaluations
                    ? 'No evaluation records found. At least one passing evaluation is required.'
                    : !allEvaluationsPassed
                    ? 'Evaluations did not pass thresholds.'
                    : 'Not eligible for review.'
                }
                style={{
                  fontSize: '0.8rem',
                  padding: '0.4rem 0.8rem',
                  opacity: 0.6,
                  cursor: 'not-allowed',
                }}
              >
                <span>Submit for Review</span>
              </button>
            )}
          </div>
        </div>
      )}

      {/* Tabs Navigation */}
      <div className="tabs-header-bar">
        <button
          className={`tab-item ${activeTab === 'card' ? 'active' : ''}`}
          onClick={() => setActiveTab('card')}
          id="tab-card"
        >
          <FileText size={16} />
          <span>Model Card</span>
        </button>

        <button
          className={`tab-item ${activeTab === 'lineage' ? 'active' : ''}`}
          onClick={() => setActiveTab('lineage')}
          id="tab-lineage"
        >
          <GitBranch size={16} />
          <span>Interactive Lineage DAG</span>
        </button>

        <button
          className={`tab-item ${activeTab === 'source' ? 'active' : ''}`}
          onClick={() => setActiveTab('source')}
          id="tab-source"
        >
          <GitCommit size={16} />
          <span>Source Code & Git</span>
        </button>

        <button
          className={`tab-item ${activeTab === 'versions' ? 'active' : ''}`}
          onClick={() => setActiveTab('versions')}
          id="tab-versions"
        >
          <History size={16} />
          <span>Version History ({currentModel.versions?.length || 0})</span>
        </button>

        <button
          className={`tab-item ${activeTab === 'specs' ? 'active' : ''}`}
          onClick={() => setActiveTab('specs')}
          id="tab-specs"
        >
          <FileCode size={16} />
          <span>Architecture & Metadata</span>
        </button>
      </div>

      {/* Tab Content */}
      <div className="tab-body-container">
        <div style={{ display: activeTab === 'card' ? 'block' : 'none' }}>
          <ModelCardTab
            model={currentModel}
            onModelUpdated={(updated) => {
              setCurrentModel(updated);
              if (onModelUpdated) {
                onModelUpdated(updated);
              }
            }}
          />
        </div>

        {activeTab === 'lineage' && (
          selectedVersion ? (
            <div>
              {/* Provenance Quick-Bar */}
              <div className="provenance-quick-bar">
                <div style={{ display: 'flex', alignItems: 'center', gap: '0.65rem', flexWrap: 'wrap' }}>
                  <GitBranch size={16} className={selectedVersion.training_run_id ? 'text-emerald' : 'text-amber'} />
                  <span style={{ fontSize: '0.85rem', color: 'var(--text-secondary)' }}>
                    Lineage for <strong>v{selectedVersion.version_tag}</strong>:
                  </span>
                  {activeRun ? (
                    <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', fontFamily: 'var(--font-mono)', fontSize: '0.8rem', flexWrap: 'wrap' }}>
                      <code className="provenance-code">
                        {activeRun.git_repo_url}
                      </code>
                      <span style={{ color: '#fbbf24', fontWeight: 600 }}>
                        #{activeRun.git_commit_hash?.slice(0, 8)}
                      </span>
                      <span className="badge badge-trained" style={{ fontSize: '0.7rem', padding: '1px 6px' }}>
                        {activeRun.git_branch || 'main'}
                      </span>
                    </div>
                  ) : (
                    <span className="badge badge-pending" style={{ fontSize: '0.7rem', padding: '1px 6px' }}>
                      No Git Provenance Attached
                    </span>
                  )}
                </div>
                <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', flexWrap: 'wrap' }}>
                  <button
                    className="btn btn-secondary"
                    style={{ fontSize: '0.8rem', padding: '0.35rem 0.75rem', display: 'flex', alignItems: 'center', gap: '0.4rem' }}
                    onClick={async () => {
                      const exported = await api.exportLineage(selectedVersion.id, 'cyclonedx');
                      const text = JSON.stringify(exported.content, null, 2);
                      const blob = new Blob([text], { type: 'application/vnd.cyclonedx+json' });
                      const url = URL.createObjectURL(blob);
                      const a = document.createElement('a');
                      a.href = url;
                      a.download = `${currentModel.name}-v${selectedVersion.version_tag}.cdx.json`;
                      a.click();
                      URL.revokeObjectURL(url);
                    }}
                  >
                    <Download size={13} />
                    <span>CycloneDX ML-BOM</span>
                  </button>
                  <button
                    className="btn btn-secondary"
                    style={{ fontSize: '0.8rem', padding: '0.35rem 0.75rem', display: 'flex', alignItems: 'center', gap: '0.4rem' }}
                    onClick={async () => {
                      const exported = await api.exportLineage(selectedVersion.id, 'mermaid');
                      const text = typeof exported.content === 'string' ? exported.content : JSON.stringify(exported.content, null, 2);
                      const blob = new Blob([text], { type: 'text/plain;charset=utf-8' });
                      const url = URL.createObjectURL(blob);
                      const a = document.createElement('a');
                      a.href = url;
                      a.download = `${currentModel.name}-v${selectedVersion.version_tag}-lineage.mmd`;
                      a.click();
                      URL.revokeObjectURL(url);
                    }}
                  >
                    <Download size={13} />
                    <span>Mermaid DAG</span>
                  </button>
                  <button
                    className="btn btn-secondary"
                    style={{ fontSize: '0.8rem', padding: '0.35rem 0.75rem', display: 'flex', alignItems: 'center', gap: '0.4rem' }}
                    onClick={() => openAttachProvenanceModal(selectedVersion)}
                  >
                    <Link2 size={13} />
                    <span>{selectedVersion.training_run_id ? 'Edit Git / Run Link' : 'Link Git / Training Run'}</span>
                  </button>
                </div>
              </div>

              <LineageGraph
                versionId={selectedVersion.id}
                modelName={currentModel.name}
                versionTag={selectedVersion.version_tag}
              />
            </div>
          ) : (
            <div className="empty-versions-alert glass-panel">
              <Layers size={36} className="text-muted" />
              <p>No model versions registered yet. Register a version to view its lineage graph.</p>
              <button
                className="btn btn-primary"
                onClick={() => setIsVersionModalOpen(true)}
              >
                Register First Version
              </button>
            </div>
          )
        )}

        {activeTab === 'versions' && (
          <div className="versions-table-view glass-panel">
            <div className="versions-header-row">
              <h3>Immutable Version Artifacts</h3>
              <span className="text-muted text-sm">
                Each version represents a frozen, tamper-proof neural checkpoint with cryptographic SHA-256 verification.
              </span>
            </div>

            <div className="data-table-container">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Version Tag</th>
                    <th>Lifecycle State</th>
                    <th>SHA-256 Checksum Status</th>
                    <th>Parameters</th>
                    <th>Storage URI</th>
                    <th>Size</th>
                    <th>Created</th>
                    <th>Action</th>
                  </tr>
                </thead>
                <tbody>
                  {(currentModel.versions || []).map((ver) => (
                    <tr
                      key={ver.id}
                      className={selectedVersion?.id === ver.id ? 'active-row' : ''}
                    >
                      <td>
                        <span className="version-tag-pill">v{ver.version_tag}</span>
                      </td>
                      <td>
                        <span className={`badge badge-${ver.lifecycle_state.toLowerCase()}`}>
                          {ver.lifecycle_state}
                        </span>
                      </td>
                      <td>
                        {ver.status === 'PENDING' || ver.status === 'CALCULATING_CHECKSUM' ? (
                          <div style={{ display: 'flex', alignItems: 'center', gap: '0.4rem', color: 'var(--accent-cyan)' }}>
                            <Loader2 size={13} className="spin" />
                            <span style={{ fontSize: '0.75rem', fontWeight: 500 }}>
                              {ver.status === 'CALCULATING_CHECKSUM' ? 'Calculating...' : 'Pending...'}
                            </span>
                          </div>
                        ) : ver.status === 'FAILED' ? (
                          <div style={{ display: 'flex', alignItems: 'center', gap: '0.4rem' }}>
                            <span
                              className="badge badge-rejected"
                              style={{ fontSize: '0.7rem', display: 'flex', alignItems: 'center', gap: '3px' }}
                              title={ver.error_message || 'Checksum calculation failed'}
                            >
                              <AlertCircle size={11} />
                              FAILED
                            </span>
                            <button
                              className="btn btn-secondary btn-icon-tiny"
                              onClick={() => handleRecalculateChecksum(ver.id)}
                              disabled={recalculatingVersionId === ver.id}
                              title="Retry Checksum Calculation"
                            >
                              <RefreshCw size={11} className={recalculatingVersionId === ver.id ? 'spin' : ''} />
                            </button>
                          </div>
                        ) : ver.weights_checksum_sha256 ? (
                          <div className="code-copy-inline">
                            <ShieldCheck size={13} className="text-emerald" style={{ marginRight: 2 }} />
                            <code title={ver.weights_checksum_sha256}>
                              {ver.weights_checksum_sha256.slice(0, 14)}...
                            </code>
                            <button
                              className="btn-icon-tiny"
                              onClick={() =>
                                handleCopy(ver.weights_checksum_sha256!, `sha-${ver.id}`)
                              }
                              title="Copy Checksum"
                            >
                              {copiedKey === `sha-${ver.id}` ? (
                                <Check size={12} className="text-emerald" />
                              ) : (
                                <Copy size={12} />
                              )}
                            </button>
                          </div>
                        ) : (
                          <span className="text-muted text-xs">—</span>
                        )}
                      </td>
                      <td>
                        {ver.parameters_count
                          ? `${(ver.parameters_count / 1e9).toFixed(2)}B`
                          : '—'}
                      </td>
                      <td>
                        <div className="code-copy-inline">
                          <code title={ver.storage_uri}>{ver.storage_uri}</code>
                          <button
                            className="btn-icon-tiny"
                            onClick={() => handleCopy(ver.storage_uri, `uri-${ver.id}`)}
                            title="Copy URI"
                          >
                            {copiedKey === `uri-${ver.id}` ? (
                              <Check size={12} className="text-emerald" />
                            ) : (
                              <Copy size={12} />
                            )}
                          </button>
                        </div>
                      </td>
                      <td>{ver.size_bytes ? `${(ver.size_bytes / 1e9).toFixed(2)} GB` : '—'}</td>
                      <td>{new Date(ver.created_at).toLocaleDateString()}</td>
                      <td>
                        <div style={{ display: 'flex', gap: '0.4rem', alignItems: 'center' }}>
                          <button
                            className="btn btn-primary"
                            style={{
                              padding: '0.35rem 0.65rem',
                              fontSize: '0.75rem',
                              display: 'flex',
                              alignItems: 'center',
                              gap: '0.35rem',
                              background: 'linear-gradient(135deg, #0284c7 0%, #0369a1 100%)',
                              border: '1px solid rgba(56, 189, 248, 0.4)',
                              color: '#ffffff',
                              fontWeight: 600,
                            }}
                            onClick={() => handleDownloadVersion(ver)}
                            disabled={downloadingVersionId === ver.id}
                            id={`btn-download-model-${ver.id}`}
                            title="Download trained model checkpoint weights (.safetensors)"
                          >
                            {downloadingVersionId === ver.id ? (
                              <>
                                <Loader2 size={12} className="spin" />
                                <span>Downloading...</span>
                              </>
                            ) : (
                              <>
                                <Download size={12} />
                                <span>Download</span>
                              </>
                            )}
                          </button>
                          <button
                            className="btn btn-secondary"
                            style={{ padding: '0.35rem 0.65rem', fontSize: '0.75rem' }}
                            onClick={() => {
                              setSelectedVersion(ver);
                              setActiveTab('lineage');
                            }}
                          >
                            Trace DAG →
                          </button>
                          <button
                            className="btn btn-secondary"
                            style={{ padding: '0.35rem 0.65rem', fontSize: '0.75rem', display: 'flex', alignItems: 'center', gap: '0.25rem' }}
                            onClick={() => openAttachProvenanceModal(ver)}
                            title={ver.training_run_id ? "Edit Git Provenance" : "Attach Git Provenance"}
                          >
                            <GitBranch size={12} className={ver.training_run_id ? 'text-emerald' : 'text-amber'} />
                            <span>{ver.training_run_id ? 'Git Linked' : 'Link Git'}</span>
                          </button>
                          {ver.lifecycle_state === 'EVALUATED' && (
                            <button
                              className="btn btn-secondary"
                              style={{ padding: '0.35rem 0.65rem', fontSize: '0.75rem', display: 'flex', alignItems: 'center', gap: '0.25rem', borderColor: 'rgba(56, 189, 248, 0.4)', color: '#38bdf8' }}
                              onClick={() => {
                                setSelectedVersion(ver);
                                setSubmitReviewError(null);
                                setIsSubmitReviewModalOpen(true);
                              }}
                              title="Submit this evaluated version for governance review"
                            >
                              <Send size={12} />
                              <span>Submit Review</span>
                            </button>
                          )}
                          {ver.lifecycle_state === 'PENDING_APPROVAL' && (
                            <button
                              className="btn btn-secondary"
                              style={{ padding: '0.35rem 0.65rem', fontSize: '0.75rem', display: 'flex', alignItems: 'center', gap: '0.25rem', borderColor: 'rgba(245, 158, 11, 0.4)', color: '#fbbf24' }}
                              onClick={() => navigate('/approvals')}
                              title="View pending request in Gate"
                            >
                              <ShieldCheck size={12} />
                              <span>In Review →</span>
                            </button>
                          )}
                          {ver.status === 'READY' && (
                            <button
                              className="btn-icon-tiny"
                              onClick={() => handleRecalculateChecksum(ver.id)}
                              disabled={recalculatingVersionId === ver.id}
                              title="Recalculate Checksum"
                              style={{ padding: '4px' }}
                            >
                              <RefreshCw size={12} className={recalculatingVersionId === ver.id ? 'spin' : ''} />
                            </button>
                          )}
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}

        {activeTab === 'specs' && (
          <div className="specs-grid-layout">
            <div className="glass-panel specs-card">
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '0.85rem' }}>
                <h4 style={{ margin: 0 }}>Architecture Specification</h4>
                <div style={{ display: 'flex', alignItems: 'center', gap: '0.4rem' }}>
                  <button
                    type="button"
                    className="btn btn-secondary btn-sm"
                    onClick={() => navigate('/admin?tab=architectures')}
                    id="btn-manage-taxonomies-specs"
                    style={{ fontSize: '0.78rem', padding: '0.35rem 0.65rem', display: 'flex', alignItems: 'center', gap: '0.35rem' }}
                    title="Open full Architecture Families CRUD manager"
                  >
                    <Cpu size={13} />
                    <span>Manage Taxonomies</span>
                  </button>
                  <button
                    type="button"
                    className="btn btn-primary btn-sm"
                    onClick={() => setIsEditArchModalOpen(true)}
                    id="btn-edit-architecture"
                    style={{ fontSize: '0.78rem', padding: '0.35rem 0.65rem', display: 'flex', alignItems: 'center', gap: '0.35rem' }}
                  >
                    <Edit2 size={13} />
                    <span>Edit Architecture</span>
                  </button>
                </div>
              </div>
              <div className="spec-item-list">
                <div className="spec-row">
                  <span className="spec-k">Framework</span>
                  <span className="spec-v">{currentModel.framework}</span>
                </div>
                {currentModel.runtime_engine && (
                  <div className="spec-row">
                    <span className="spec-k">Runtime / Serving Engine</span>
                    <span className="spec-v">{currentModel.runtime_engine}</span>
                  </div>
                )}
                {currentModel.model_format && (
                  <div className="spec-row">
                    <span className="spec-k">Model Format</span>
                    <span className="spec-v font-mono">{currentModel.model_format}</span>
                  </div>
                )}
                <div className="spec-row">
                  <span className="spec-k">Architecture Family</span>
                  <div style={{ display: 'flex', alignItems: 'center', gap: '0.45rem' }}>
                    <span className="spec-v font-mono">{currentModel.architecture_family || currentModel.architecture}</span>
                    <button
                      type="button"
                      className="btn-icon-tiny"
                      onClick={() => setIsEditArchModalOpen(true)}
                      title="Edit Architecture Family"
                      id="btn-edit-arch-family-row"
                    >
                      <Edit2 size={11} />
                    </button>
                  </div>
                </div>
                <div className="spec-row">
                  <span className="spec-k">Architecture Class</span>
                  <div style={{ display: 'flex', alignItems: 'center', gap: '0.45rem' }}>
                    <span className="spec-v font-mono">
                      {currentModel.architecture_class || <span style={{ color: '#64748b', fontStyle: 'italic', fontSize: '0.82rem' }}>Unspecified</span>}
                    </span>
                    <button
                      type="button"
                      className="btn-icon-tiny"
                      onClick={() => setIsEditArchModalOpen(true)}
                      title="Edit Architecture Class"
                      id="btn-edit-arch-class-row"
                    >
                      <Edit2 size={11} />
                    </button>
                  </div>
                </div>
                {currentModel.model_variant && (
                  <div className="spec-row">
                    <span className="spec-k">Model Variant</span>
                    <span className="spec-v font-mono">{currentModel.model_variant}</span>
                  </div>
                )}
                <div className="spec-row">
                  <span className="spec-k">Primary Task</span>
                  <span className="spec-v">{currentModel.task_type || 'general'}</span>
                </div>
                <div className="spec-row">
                  <span className="spec-k">Tags</span>
                  <div className="spec-tags">
                    {(currentModel.tags || []).map((t) => (
                      <span key={t} className="tag-pill">
                        #{t}
                      </span>
                    ))}
                  </div>
                </div>
              </div>
            </div>

            <div className="glass-panel specs-card">
              <h4>Governance & Lineage Identity</h4>
              <div className="spec-item-list">
                <div className="spec-row">
                  <span className="spec-k">Model Identifier</span>
                  <div className="code-copy-inline">
                    <span className="spec-v font-mono">{currentModel.id}</span>
                    <button
                      type="button"
                      className="btn-icon-tiny"
                      onClick={() => handleCopy(currentModel.id, 'model-id-spec')}
                      title="Copy Model ID"
                      id="btn-copy-model-id-spec"
                    >
                      {copiedKey === 'model-id-spec' ? <Check size={12} className="text-emerald" /> : <Copy size={12} />}
                    </button>
                  </div>
                </div>
                <div className="spec-row">
                  <span className="spec-k">Project Boundary</span>
                  <div style={{ display: 'flex', flexDirection: 'column', gap: '0.35rem', alignItems: 'flex-end' }}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
                      <button
                        type="button"
                        className="btn btn-secondary btn-sm"
                        style={{
                          padding: '0.2rem 0.6rem',
                          fontSize: '0.78rem',
                          display: 'inline-flex',
                          alignItems: 'center',
                          gap: '0.35rem',
                          background: 'rgba(14, 165, 233, 0.12)',
                          border: '1px solid rgba(14, 165, 233, 0.3)',
                          color: '#38bdf8',
                        }}
                        onClick={() => setIsProjectModalOpen(true)}
                        title="Inspect Project Boundary Details"
                        id="btn-inspect-project-boundary-spec"
                      >
                        <FolderKanban size={12} />
                        <strong>{projectDetails?.name || 'ProvenanceHub-Core'}</strong>
                        <Info size={12} />
                      </button>
                    </div>
                    <div className="code-copy-inline">
                      <span className="spec-v font-mono" style={{ fontSize: '0.75rem', color: '#94a3b8' }}>
                        {currentModel.project_id}
                      </span>
                      <button
                        type="button"
                        className="btn-icon-tiny"
                        onClick={() => handleCopy(currentModel.project_id, 'project-id-spec')}
                        title="Copy Project ID"
                        id="btn-copy-project-id-spec"
                      >
                        {copiedKey === 'project-id-spec' ? <Check size={12} className="text-emerald" /> : <Copy size={12} />}
                      </button>
                    </div>
                  </div>
                </div>
                <div className="spec-row">
                  <span className="spec-k">Registered Timestamp</span>
                  <span className="spec-v">
                    {new Date(currentModel.created_at).toUTCString()}
                  </span>
                </div>
                <div className="spec-row">
                  <span className="spec-k">Deployment Isolation</span>
                  <span className="spec-v">
                    {currentModel.project_id ? 'Isolated Project Boundary' : 'Default Cluster Policy'}
                  </span>
                </div>
              </div>
            </div>

            {selectedVersion && (selectedVersion.metadata as any)?.files && Array.isArray((selectedVersion.metadata as any).files) && (
              <div className="glass-panel specs-card" style={{ gridColumn: '1 / -1' }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', borderBottom: '1px solid var(--border-subtle)', paddingBottom: '0.75rem' }}>
                  <h4 style={{ margin: 0, border: 'none', padding: 0, display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
                    <Layers size={18} className="text-cyan" />
                    <span>Version Files & Artifacts Manifest (v{selectedVersion.version_tag})</span>
                  </h4>
                  <span className="badge badge-arch-pill">
                    {(selectedVersion.metadata as any).files.length} {(selectedVersion.metadata as any).files.length === 1 ? 'File' : 'Files'}
                  </span>
                </div>
                <div style={{ maxHeight: '280px', overflowY: 'auto' }}>
                  <table className="data-table" style={{ width: '100%', fontSize: '0.82rem' }}>
                    <thead>
                      <tr>
                        <th>File Name / Relative Path</th>
                        <th>Size</th>
                        <th>SHA-256 Checksum</th>
                      </tr>
                    </thead>
                    <tbody>
                      {(selectedVersion.metadata as any).files.map((f: any, idx: number) => (
                        <tr key={idx}>
                          <td className="font-mono text-cyan" style={{ fontWeight: 600 }}>{f.path}</td>
                          <td>{formatBytes(f.size_bytes)}</td>
                          <td>
                            <div className="code-copy-inline">
                              <code title={f.sha256}>{f.sha256 ? `${f.sha256.slice(0, 16)}...` : '—'}</code>
                              {f.sha256 && (
                                <button
                                  className="btn-icon-tiny"
                                  onClick={() => handleCopy(f.sha256, `file-sha-${idx}`)}
                                  title="Copy Checksum"
                                >
                                  {copiedKey === `file-sha-${idx}` ? (
                                    <Check size={12} className="text-emerald" />
                                  ) : (
                                    <Copy size={12} />
                                  )}
                                </button>
                              )}
                            </div>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )}
          </div>
        )}

        {activeTab === 'source' && (
          <div className="glass-panel" style={{ padding: '1.75rem', borderRadius: '14px' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '1.5rem', flexWrap: 'wrap', gap: '1rem' }}>
              <div>
                <h3 style={{ margin: 0, fontSize: '1.25rem', color: '#f8fafc', display: 'flex', alignItems: 'center', gap: '0.6rem' }}>
                  <GitBranch size={20} className="text-cyan" />
                  <span>Source Code Provenance & Git Tracking</span>
                </h3>
                <p style={{ margin: '0.35rem 0 0 0', color: 'var(--text-secondary)', fontSize: '0.85rem' }}>
                  Verifiable Git repository commit and lineage trace for active version: <strong>v{selectedVersion?.version_tag || 'none'}</strong>
                </p>
              </div>
              {selectedVersion && (
                <button
                  className="btn btn-primary"
                  onClick={() => openAttachProvenanceModal(selectedVersion)}
                  style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}
                >
                  <Link2 size={15} />
                  <span>{activeRun ? 'Edit Git Source / Commit' : 'Link Git Source Code'}</span>
                </button>
              )}
            </div>

            {/* Quick In-Platform Training Script Generator Banner */}
            <div
              style={{
                background: 'linear-gradient(135deg, rgba(56, 189, 248, 0.08), rgba(168, 85, 247, 0.08))',
                border: '1px solid rgba(56, 189, 248, 0.25)',
                borderRadius: '10px',
                padding: '1.25rem',
                marginBottom: '1.5rem',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'space-between',
                flexWrap: 'wrap',
                gap: '1rem',
              }}
            >
              <div style={{ display: 'flex', alignItems: 'center', gap: '0.85rem' }}>
                <div
                  style={{
                    width: '38px',
                    height: '38px',
                    borderRadius: '8px',
                    background: 'rgba(56, 189, 248, 0.15)',
                    border: '1px solid rgba(56, 189, 248, 0.35)',
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'center',
                    color: '#38bdf8',
                  }}
                >
                  <Code2 size={20} />
                </div>
                <div>
                  <h4 style={{ margin: 0, fontSize: '0.96rem', color: '#f8fafc', fontWeight: 600 }}>
                    Automated In-Platform Training & Auto-Registration Script
                  </h4>
                  <p style={{ margin: '0.2rem 0 0 0', fontSize: '0.82rem', color: '#94a3b8' }}>
                    Generate ready-to-run Python code configured with this Model ID, dataset versions, SafeTensors RustFS / S3 storage, and automated state promotion to TRAINED.
                  </p>
                </div>
              </div>

              <button
                type="button"
                className="btn btn-primary"
                onClick={() => setIsTrainingScriptModalOpen(true)}
                id="btn-source-tab-launch-script-gen"
                style={{ display: 'inline-flex', alignItems: 'center', gap: '0.45rem', fontSize: '0.84rem' }}
              >
                <Terminal size={15} />
                <span>Launch Script Generator</span>
              </button>
            </div>

            {activeRun ? (
              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(320px, 1fr))', gap: '1.25rem' }}>
                <div className="detail-sub-card">
                  <h4 style={{ margin: '0 0 1rem 0', fontSize: '0.95rem', color: '#38bdf8', display: 'flex', alignItems: 'center', gap: '0.4rem' }}>
                    <GitBranch size={16} />
                    <span>Git Repository & Branch</span>
                  </h4>
                  <div className="spec-item-list">
                    <div className="spec-row">
                      <span className="spec-k">Repository URL</span>
                      <div className="code-copy-inline">
                        <code title={activeRun.git_repo_url}>{activeRun.git_repo_url}</code>
                        <button
                          className="btn-icon-tiny"
                          onClick={() => handleCopy(activeRun.git_repo_url, 'repo-url')}
                          title="Copy Repository URL"
                        >
                          {copiedKey === 'repo-url' ? <Check size={12} className="text-emerald" /> : <Copy size={12} />}
                        </button>
                        {activeRun.git_repo_url.startsWith('http') && (
                          <a
                            href={activeRun.git_repo_url.replace(/\.git$/, '')}
                            target="_blank"
                            rel="noreferrer"
                            className="btn-icon-tiny"
                            title="Open in GitLab / Web"
                            style={{ color: '#38bdf8', display: 'inline-flex', alignItems: 'center' }}
                          >
                            <ExternalLink size={12} />
                          </a>
                        )}
                      </div>
                    </div>
                    <div className="spec-row">
                      <span className="spec-k">Git Branch</span>
                      <span className="badge badge-trained font-mono">{activeRun.git_branch || 'main'}</span>
                    </div>
                    <div className="spec-row">
                      <span className="spec-k">Commit SHA-1</span>
                      <div className="code-copy-inline">
                        <code className="text-amber" title={activeRun.git_commit_hash}>
                          {activeRun.git_commit_hash}
                        </code>
                        <button
                          className="btn-icon-tiny"
                          onClick={() => handleCopy(activeRun.git_commit_hash, 'commit-hash')}
                          title="Copy Commit SHA"
                        >
                          {copiedKey === 'commit-hash' ? <Check size={12} className="text-emerald" /> : <Copy size={12} />}
                        </button>
                        {activeRun.git_repo_url.startsWith('http') && (
                          <a
                            href={`${activeRun.git_repo_url.replace(/\.git$/, '')}/-/commit/${activeRun.git_commit_hash}`}
                            target="_blank"
                            rel="noreferrer"
                            className="btn-icon-tiny"
                            title="View Commit in GitLab"
                            style={{ color: '#fbbf24', display: 'inline-flex', alignItems: 'center' }}
                          >
                            <ExternalLink size={12} />
                          </a>
                        )}
                      </div>
                    </div>
                  </div>
                </div>

                <div className="detail-sub-card">
                  <h4 style={{ margin: '0 0 1rem 0', fontSize: '0.95rem', color: '#a855f7', display: 'flex', alignItems: 'center', gap: '0.4rem' }}>
                    <PlayCircle size={16} />
                    <span>Originating Training Run</span>
                  </h4>
                  <div className="spec-item-list">
                    <div className="spec-row">
                      <span className="spec-k">Run Name</span>
                      <span className="spec-v font-mono">{activeRun.run_name}</span>
                    </div>
                    <div className="spec-row">
                      <span className="spec-k">Run ID</span>
                      <span className="spec-v font-mono text-xs">{activeRun.id}</span>
                    </div>
                    <div className="spec-row">
                      <span className="spec-k">Run Status</span>
                      <span className={`badge badge-${activeRun.status.toLowerCase()}`}>{activeRun.status}</span>
                    </div>
                    <div className="spec-row">
                      <span className="spec-k">Lineage Trace</span>
                      <span className="spec-v text-emerald" style={{ display: 'flex', alignItems: 'center', gap: '4px' }}>
                        <ShieldCheck size={14} /> Cryptographically Verifiable
                      </span>
                    </div>
                  </div>
                </div>
              </div>
            ) : (
              <div style={{ textAlign: 'center', padding: '3rem 1.5rem', background: 'var(--bg-surface-elevated, rgba(15, 23, 42, 0.4))', borderRadius: '10px', border: '1px dashed var(--border-medium)' }}>
                <GitBranch size={40} className="text-muted" style={{ margin: '0 auto 0.75rem auto' }} />
                <h4 style={{ margin: '0 0 0.5rem 0', color: 'var(--text-primary)' }}>No Git Provenance Linked</h4>
                <p style={{ margin: '0 0 1.25rem 0', color: 'var(--text-secondary)', maxWidth: '520px', marginInline: 'auto', fontSize: '0.85rem' }}>
                  This model version (v{selectedVersion?.version_tag || 'none'}) does not currently have a linked Git repository commit. You can connect an existing training run or enter Git commit details directly.
                </p>
                {selectedVersion && (
                  <button
                    className="btn btn-primary"
                    onClick={() => openAttachProvenanceModal(selectedVersion)}
                    style={{ display: 'inline-flex', alignItems: 'center', gap: '0.5rem' }}
                  >
                    <Link2 size={15} />
                    <span>Link Git Source Code</span>
                  </button>
                )}
              </div>
            )}
          </div>
        )}
      </div>

      {/* Edit Architecture Specification Modal */}
      <EditArchitectureModal
        isOpen={isEditArchModalOpen}
        model={currentModel}
        onClose={() => setIsEditArchModalOpen(false)}
        onSuccess={(updated) => {
          setCurrentModel(updated);
          onModelUpdated?.(updated);
        }}
      />

      {/* Register Version Modal */}
      {isVersionModalOpen && (
        <div className="modal-backdrop" onClick={() => setIsVersionModalOpen(false)}>
          <div
            className="modal-content"
            onClick={(e) => e.stopPropagation()}
            style={{ maxWidth: '640px', maxHeight: '90vh', display: 'flex', flexDirection: 'column' }}
          >
            <div className="modal-header">
              <div className="modal-title-group">
                <History size={18} className="text-cyan" />
                <h3>Register Model Version</h3>
              </div>
              <button
                className="btn-icon"
                onClick={() => setIsVersionModalOpen(false)}
                aria-label="Close"
              >
                <X size={18} />
              </button>
            </div>

            <form
              onSubmit={handleCreateVersionSubmit}
              style={{ display: 'flex', flexDirection: 'column', flex: 1, minHeight: 0, overflow: 'hidden' }}
            >
              <div className="modal-body" style={{ overflowY: 'auto', flex: 1, minHeight: 0 }}>
                {versionModalError && (
                  <div
                    style={{
                      padding: '0.75rem 1rem',
                      background: 'rgba(244, 63, 94, 0.12)',
                      border: '1px solid rgba(244, 63, 94, 0.35)',
                      borderRadius: '8px',
                      color: 'var(--accent-rose)',
                      fontSize: '0.85rem',
                      display: 'flex',
                      alignItems: 'center',
                      gap: '0.5rem',
                    }}
                  >
                    <AlertCircle size={16} style={{ flexShrink: 0 }} />
                    <span>{versionModalError}</span>
                  </div>
                )}

                {/* Source Selection Mode: Upload vs Storage URI */}
                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '0.5rem', marginBottom: '1rem' }}>
                  <button
                    type="button"
                    className={`btn ${versionSourceMode === 'upload' ? 'btn-primary' : 'btn-secondary'}`}
                    style={{ padding: '0.55rem', fontSize: '0.85rem', justifyContent: 'center', display: 'flex', alignItems: 'center', gap: '0.4rem' }}
                    onClick={() => setVersionSourceMode('upload')}
                  >
                    <UploadCloud size={16} />
                    <span>Upload Weights File (Direct)</span>
                  </button>
                  <button
                    type="button"
                    className={`btn ${versionSourceMode === 'uri' ? 'btn-primary' : 'btn-secondary'}`}
                    style={{ padding: '0.55rem', fontSize: '0.85rem', justifyContent: 'center', display: 'flex', alignItems: 'center', gap: '0.4rem' }}
                    onClick={() => setVersionSourceMode('uri')}
                  >
                    <Database size={16} />
                    <span>Existing Storage URI</span>
                  </button>
                </div>

                <div className="form-group">
                  <label className="form-label">Version Tag (SemVer) <span className="required-star">*</span></label>
                  <input
                    type="text"
                    required
                    placeholder="e.g. 1.0.0 or 2.2.0"
                    className="input-field"
                    value={versionTag}
                    onChange={(e) => setVersionTag(e.target.value)}
                  />
                </div>

                {versionSourceMode === 'upload' ? (
                  <div className="form-group">
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '0.4rem' }}>
                      <label className="form-label" style={{ margin: 0 }}>Model Weights Files or Archive <span className="required-star">*</span></label>
                      <span style={{ fontSize: '0.75rem', color: 'var(--accent-cyan)' }}>
                        Multi-file & .zip supported
                      </span>
                    </div>
                    <div
                      className={`artifact-dropzone ${isDragOver ? 'dragover' : ''} ${selectedModelFiles.length > 0 ? 'has-file' : ''}`}
                      onDragOver={(e) => {
                        e.preventDefault();
                        setIsDragOver(true);
                      }}
                      onDragLeave={() => setIsDragOver(false)}
                      onDrop={(e) => {
                        e.preventDefault();
                        setIsDragOver(false);
                        const dropped = e.dataTransfer.files;
                        if (dropped && dropped.length > 0) {
                          handleModelFilesSelect(Array.from(dropped));
                        }
                      }}
                      onClick={() => document.getElementById('model-file-input')?.click()}
                    >
                      <input
                        id="model-file-input"
                        type="file"
                        multiple
                        style={{ display: 'none' }}
                        onChange={(e) => {
                          if (e.target.files && e.target.files.length > 0) {
                            handleModelFilesSelect(Array.from(e.target.files));
                          }
                        }}
                      />
                      {selectedModelFiles.length > 0 ? (
                        <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: '0.6rem' }} onClick={(e) => e.stopPropagation()}>
                          <div style={{ display: 'flex', alignItems: 'center', gap: '0.6rem' }}>
                            <div
                              style={{
                                width: '34px',
                                height: '34px',
                                borderRadius: '50%',
                                background: 'rgba(16, 185, 129, 0.15)',
                                display: 'flex',
                                alignItems: 'center',
                                justifyContent: 'center',
                                color: '#10b981',
                              }}
                            >
                              <CheckCircle2 size={20} />
                            </div>
                            <div style={{ textAlign: 'left' }}>
                              <div style={{ fontWeight: 700, color: 'var(--text-primary)', fontSize: '0.92rem' }}>
                                {selectedModelFiles.length} {selectedModelFiles.length === 1 ? 'file' : 'files'} selected
                              </div>
                              <div style={{ fontSize: '0.78rem', color: 'var(--text-secondary)' }}>
                                Total Size: <strong style={{ color: 'var(--accent-cyan)' }}>{formatBytes(selectedModelFiles.reduce((sum, f) => sum + f.size, 0))}</strong>
                              </div>
                            </div>
                          </div>

                          {selectedModelFiles.some((f) => f.name.toLowerCase().endsWith('.zip')) && (
                            <div style={{ fontSize: '0.75rem', color: '#d97706', background: 'rgba(251, 191, 36, 0.12)', border: '1px solid rgba(251, 191, 36, 0.3)', borderRadius: '6px', padding: '0.35rem 0.65rem', width: '100%', textAlign: 'center' }}>
                              📦 .zip archive detected: platform will automatically unpack all files into the model version directory.
                            </div>
                          )}

                          <div style={{ maxHeight: '130px', overflowY: 'auto', width: '100%', display: 'flex', flexDirection: 'column', gap: '0.35rem', marginTop: '0.2rem' }}>
                            {selectedModelFiles.map((f, idx) => (
                              <div
                                key={idx}
                                style={{
                                  display: 'flex',
                                  justifyContent: 'space-between',
                                  alignItems: 'center',
                                  background: 'var(--bg-surface-elevated, rgba(255, 255, 255, 0.04))',
                                  padding: '0.3rem 0.65rem',
                                  borderRadius: '6px',
                                  fontSize: '0.8rem',
                                  border: '1px solid var(--border-subtle)',
                                }}
                              >
                                <span style={{ fontFamily: 'var(--font-mono)', color: 'var(--text-primary)', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', maxWidth: '260px' }}>
                                  {f.name}
                                </span>
                                <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
                                  <span style={{ color: 'var(--accent-cyan)', fontSize: '0.75rem' }}>{formatBytes(f.size)}</span>
                                  <button
                                    type="button"
                                    className="btn-icon-tiny"
                                    onClick={() => handleRemoveModelFile(idx)}
                                    title="Remove this file"
                                    style={{ padding: '2px', background: 'transparent', border: 'none', color: '#f43f5e', cursor: 'pointer' }}
                                  >
                                    <X size={13} />
                                  </button>
                                </div>
                              </div>
                            ))}
                          </div>

                          <div style={{ display: 'flex', gap: '0.5rem', marginTop: '0.25rem' }}>
                            <button
                              type="button"
                              className="btn btn-secondary"
                              style={{ padding: '0.25rem 0.65rem', fontSize: '0.75rem' }}
                              onClick={() => document.getElementById('model-file-input')?.click()}
                            >
                              + Add more files
                            </button>
                            <button
                              type="button"
                              className="btn btn-secondary"
                              style={{ padding: '0.25rem 0.65rem', fontSize: '0.75rem', color: '#f43f5e' }}
                              onClick={() => setSelectedModelFiles([])}
                            >
                              Clear all
                            </button>
                          </div>
                        </div>
                      ) : (
                        <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: '0.5rem' }}>
                          <UploadCloud size={36} className="text-cyan" />
                          <div style={{ fontWeight: 600, color: 'var(--text-primary)', fontSize: '0.92rem' }}>
                            Drag & drop model file(s) or .zip archive here, or click to browse
                          </div>
                          <div style={{ fontSize: '0.78rem', color: 'var(--text-secondary)' }}>
                            Supported: .safetensors, .pt, .bin, .onnx, .json, .zip
                          </div>
                          <div style={{ fontSize: '0.72rem', color: 'var(--text-muted, #94a3b8)', marginTop: '0.2rem' }}>
                            Upload multiple files simultaneously or a .zip archive to be unpacked directly into storage
                          </div>
                        </div>
                      )}
                    </div>
                  </div>
                ) : (
                  /* Storage Artifact Selection */
                  <div className="form-group">
                    <label className="form-label">Model Storage Artifact (S3 / RustFS URI) <span className="required-star">*</span></label>
                    <div style={{ display: 'flex', gap: '0.5rem', alignItems: 'center' }}>
                      <input
                        type="text"
                        className="input-field font-mono"
                        style={{ flex: 1, fontSize: '0.85rem' }}
                        placeholder={`s3://official-models/${currentModel?.name?.toLowerCase().replace(/\s+/g, '-') || 'model'}/${versionTag.trim() || '0.1.0-base'}/model.safetensors`}
                        value={manualStorageUri}
                        onChange={(e) => {
                          setManualStorageUri(e.target.value);
                        }}
                      />
                      <button
                        type="button"
                        className="btn btn-secondary"
                        onClick={() => setIsStorageBrowserOpen(true)}
                        id="btn-browse-storage"
                        style={{ display: 'inline-flex', alignItems: 'center', gap: '0.4rem', whiteSpace: 'nowrap' }}
                      >
                        <Database size={15} className="text-cyan" />
                        <span>Browse Storage...</span>
                      </button>
                    </div>
                    <span style={{ fontSize: '0.75rem', color: 'var(--text-secondary)', marginTop: '4px', display: 'block' }}>
                      Standard Path: <code style={{ color: 'var(--accent-cyan)' }}>s3://official-models/{currentModel?.name?.toLowerCase().replace(/\s+/g, '-') || 'model'}/{versionTag.trim() || '0.1.0-base'}/model.safetensors</code> (leave blank to use auto-path).
                    </span>
                  </div>
                )}

                {/* Provenance & Source Code (Git) Integration */}
                <div className="form-group" style={{ marginTop: '0.5rem' }}>
                  <label className="form-label" style={{ display: 'flex', alignItems: 'center', gap: '0.4rem' }}>
                    <GitBranch size={15} className="text-cyan" />
                    <span>Code Provenance & Training Run (Lineage DAG)</span>
                  </label>
                  <div style={{ display: 'grid', gridTemplateColumns: 'repeat(3, 1fr)', gap: '0.5rem', marginBottom: '0.8rem' }}>
                    <button
                      type="button"
                      className={`btn ${provenanceMode === 'existing_run' ? 'btn-primary' : 'btn-secondary'}`}
                      style={{ padding: '0.45rem 0.6rem', fontSize: '0.8rem', justifyContent: 'center' }}
                      onClick={() => setProvenanceMode('existing_run')}
                    >
                      <PlayCircle size={14} />
                      <span>Existing Run</span>
                    </button>
                    <button
                      type="button"
                      className={`btn ${provenanceMode === 'manual_git' ? 'btn-primary' : 'btn-secondary'}`}
                      style={{ padding: '0.45rem 0.6rem', fontSize: '0.8rem', justifyContent: 'center' }}
                      onClick={() => setProvenanceMode('manual_git')}
                    >
                      <GitCommit size={14} />
                      <span>Manual Git</span>
                    </button>
                    <button
                      type="button"
                      className={`btn ${provenanceMode === 'none' ? 'btn-primary' : 'btn-secondary'}`}
                      style={{ padding: '0.45rem 0.6rem', fontSize: '0.8rem', justifyContent: 'center' }}
                      onClick={() => setProvenanceMode('none')}
                    >
                      <span>Skip / Unlinked</span>
                    </button>
                  </div>

                  {provenanceMode === 'existing_run' && (
                    <div style={{ padding: '0.85rem', background: 'var(--bg-surface-elevated, #f1f5f9)', border: '1px solid var(--border-color)', borderRadius: '8px' }}>
                      <label style={{ fontSize: '0.78rem', color: 'var(--text-secondary)', display: 'block', marginBottom: '0.35rem', fontWeight: 600 }}>
                        Select Originating Training Run
                      </label>
                      {loadingRuns ? (
                        <div style={{ display: 'flex', alignItems: 'center', gap: '0.4rem', fontSize: '0.8rem', color: 'var(--text-muted)' }}>
                          <Loader2 size={14} className="spin" /> Loading training runs...
                        </div>
                      ) : availableRuns.length === 0 ? (
                        <div style={{ fontSize: '0.8rem', color: 'var(--text-muted)' }}>
                          No existing training runs found. Switch to "Manual Git" to input Git info directly.
                        </div>
                      ) : (
                        <select
                          className="select-field"
                          style={{ width: '100%' }}
                          value={selectedRunId}
                          onChange={(e) => setSelectedRunId(e.target.value)}
                        >
                          <option value="">-- Choose a Training Run --</option>
                          {availableRuns.map((r) => (
                            <option key={r.id} value={r.id}>
                              {r.run_name} (Commit: {r.git_commit_hash?.slice(0, 8) || 'N/A'}, Branch: {r.git_branch || 'main'}) [{r.status}]
                            </option>
                          ))}
                        </select>
                      )}
                    </div>
                  )}

                  {provenanceMode === 'manual_git' && (
                    <div style={{ padding: '0.85rem', background: 'var(--bg-surface-elevated, #f1f5f9)', border: '1px solid var(--border-color)', borderRadius: '8px', display: 'flex', flexDirection: 'column', gap: '0.75rem' }}>
                      <div style={{ fontSize: '0.78rem', color: 'var(--text-secondary)', lineHeight: 1.4 }}>
                        💡 <strong style={{ color: '#0284c7' }}>Direct Git Provenance:</strong> Registers verifiable Git source code provenance without needing to run an external pipeline script or cURL command.
                      </div>
                      <div>
                        <label style={{ fontSize: '0.78rem', color: 'var(--text-secondary)', display: 'block', marginBottom: '0.25rem' }}>
                          Git Repository URL <span className="required-star">*</span>
                        </label>
                        <input
                          type="text"
                          className="input-field"
                          placeholder="e.g. https://git.provenancehub.local/nlp/persian-ocr.git"
                          value={gitRepoUrl}
                          onChange={(e) => setGitRepoUrl(e.target.value)}
                        />
                      </div>
                      <div style={{ display: 'grid', gridTemplateColumns: '2fr 1fr', gap: '0.6rem' }}>
                        <div>
                          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '0.25rem' }}>
                            <label style={{ fontSize: '0.78rem', color: 'var(--text-secondary)' }}>
                              Git Commit SHA-1 <span className="required-star">*</span>
                            </label>
                            <span style={{ fontSize: '0.7rem', color: gitCommitHash.length === 40 && /^[0-9a-fA-F]{40}$/.test(gitCommitHash) ? '#10b981' : '#94a3b8' }}>
                              {gitCommitHash.length}/40 chars
                            </span>
                          </div>
                          <input
                            type="text"
                            className="input-field font-mono"
                            style={{ fontSize: '0.82rem' }}
                            placeholder="4a7b2c9d1e3f5a6b8c0d2e4f6a8b0c2d4e6f8a0b"
                            value={gitCommitHash}
                            onChange={(e) => setGitCommitHash(e.target.value.trim())}
                          />
                        </div>
                        <div>
                          <label style={{ fontSize: '0.78rem', color: 'var(--text-secondary)', display: 'block', marginBottom: '0.25rem' }}>
                            Branch
                          </label>
                          <input
                            type="text"
                            className="input-field font-mono"
                            style={{ fontSize: '0.82rem' }}
                            placeholder="main"
                            value={gitBranch}
                            onChange={(e) => setGitBranch(e.target.value)}
                          />
                        </div>
                      </div>
                      <div>
                        <label style={{ fontSize: '0.78rem', color: 'var(--text-secondary)', display: 'block', marginBottom: '0.25rem' }}>
                          Run / Provenance Label (Optional)
                        </label>
                        <input
                          type="text"
                          className="input-field"
                          placeholder={`run-${currentModel.name.toLowerCase()}-${versionTag || 'v1'}`}
                          value={customRunName}
                          onChange={(e) => setCustomRunName(e.target.value)}
                        />
                      </div>
                    </div>
                  )}
                </div>

                <div className="form-group">
                  <label className="form-label">Parameter Count (Optional)</label>
                  <input
                    type="number"
                    placeholder="e.g. 8000000000"
                    className="input-field"
                    value={parametersCount || ''}
                    onChange={(e) =>
                      setParametersCount(e.target.value ? Number(e.target.value) : undefined)
                    }
                  />
                </div>
              </div>

              <div className="modal-footer">
                <button
                  type="button"
                  className="btn btn-secondary"
                  onClick={() => setIsVersionModalOpen(false)}
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  className="btn btn-primary"
                  disabled={isSubmittingVersion || !versionTag.trim() || (versionSourceMode === 'upload' && selectedModelFiles.length === 0)}
                  id="btn-submit-register-version"
                >
                  {isSubmittingVersion ? (
                    <>
                      <Loader2 size={16} className="spin" />
                      <span>{versionSourceMode === 'upload' ? 'Uploading & Registering...' : 'Registering...'}</span>
                    </>
                  ) : (
                    <span>{versionSourceMode === 'upload' ? 'Upload & Register Version' : 'Register Version'}</span>
                  )}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Attach / Update Git Provenance Modal */}
      {isAttachModalOpen && attachTargetVersion && (
        <div className="modal-backdrop" onClick={() => setIsAttachModalOpen(false)}>
          <div
            className="modal-content"
            onClick={(e) => e.stopPropagation()}
            style={{ maxWidth: '580px', maxHeight: '90vh', display: 'flex', flexDirection: 'column' }}
          >
            <div className="modal-header">
              <div className="modal-title-group">
                <GitBranch size={18} className="text-cyan" />
                <h3>Link Git Provenance: v{attachTargetVersion.version_tag}</h3>
              </div>
              <button
                className="btn-icon"
                onClick={() => setIsAttachModalOpen(false)}
                aria-label="Close"
              >
                <X size={18} />
              </button>
            </div>

            <form
              onSubmit={handleAttachProvenanceSubmit}
              style={{ display: 'flex', flexDirection: 'column', flex: 1, minHeight: 0, overflow: 'hidden' }}
            >
              <div className="modal-body" style={{ overflowY: 'auto', flex: 1, minHeight: 0 }}>
                {attachModalError && (
                  <div
                    style={{
                      padding: '0.75rem 1rem',
                      background: 'rgba(244, 63, 94, 0.12)',
                      border: '1px solid rgba(244, 63, 94, 0.35)',
                      borderRadius: '8px',
                      color: 'var(--accent-rose)',
                      fontSize: '0.85rem',
                      display: 'flex',
                      alignItems: 'center',
                      gap: '0.5rem',
                    }}
                  >
                    <AlertCircle size={16} style={{ flexShrink: 0 }} />
                    <span>{attachModalError}</span>
                  </div>
                )}

                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '0.5rem', marginBottom: '0.9rem' }}>
                  <button
                    type="button"
                    className={`btn ${attachProvenanceMode === 'existing_run' ? 'btn-primary' : 'btn-secondary'}`}
                    style={{ padding: '0.45rem 0.6rem', fontSize: '0.8rem', justifyContent: 'center' }}
                    onClick={() => setAttachProvenanceMode('existing_run')}
                  >
                    <PlayCircle size={14} />
                    <span>Select Existing Run</span>
                  </button>
                  <button
                    type="button"
                    className={`btn ${attachProvenanceMode === 'manual_git' ? 'btn-primary' : 'btn-secondary'}`}
                    style={{ padding: '0.45rem 0.6rem', fontSize: '0.8rem', justifyContent: 'center' }}
                    onClick={() => setAttachProvenanceMode('manual_git')}
                  >
                    <GitCommit size={14} />
                    <span>Input Git Info</span>
                  </button>
                </div>

                {attachProvenanceMode === 'existing_run' && (
                  <div className="form-group">
                    <label className="form-label">Select Training Run</label>
                    {loadingRuns ? (
                      <div style={{ display: 'flex', alignItems: 'center', gap: '0.4rem', fontSize: '0.8rem', color: 'var(--text-muted)' }}>
                        <Loader2 size={14} className="spin" /> Loading training runs...
                      </div>
                    ) : availableRuns.length === 0 ? (
                      <div style={{ fontSize: '0.8rem', color: 'var(--text-muted)' }}>
                        No existing training runs found. Switch to "Input Git Info" to register Git info directly.
                      </div>
                    ) : (
                      <select
                        className="select-field"
                        style={{ width: '100%' }}
                        value={attachSelectedRunId}
                        onChange={(e) => setAttachSelectedRunId(e.target.value)}
                      >
                        <option value="">-- Choose a Training Run --</option>
                        {availableRuns.map((r) => (
                          <option key={r.id} value={r.id}>
                            {r.run_name} (Commit: {r.git_commit_hash?.slice(0, 8) || 'N/A'}, Branch: {r.git_branch || 'main'}) [{r.status}]
                          </option>
                        ))}
                      </select>
                    )}
                  </div>
                )}

                {attachProvenanceMode === 'manual_git' && (
                  <div style={{ display: 'flex', flexDirection: 'column', gap: '0.85rem' }}>
                    <div className="form-group">
                      <label className="form-label">Git Repository URL <span className="required-star">*</span></label>
                      <input
                        type="text"
                        className="input-field"
                        placeholder="e.g. https://git.provenancehub.local/nlp/persian-ocr.git"
                        value={attachGitRepoUrl}
                        onChange={(e) => setAttachGitRepoUrl(e.target.value)}
                      />
                    </div>
                    <div style={{ display: 'grid', gridTemplateColumns: '2fr 1fr', gap: '0.6rem' }}>
                      <div className="form-group">
                        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '0.25rem' }}>
                          <label className="form-label" style={{ margin: 0 }}>Git Commit SHA-1 <span className="required-star">*</span></label>
                          <span style={{ fontSize: '0.7rem', color: attachGitCommitHash.length === 40 && /^[0-9a-fA-F]{40}$/.test(attachGitCommitHash) ? '#10b981' : '#94a3b8' }}>
                            {attachGitCommitHash.length}/40 chars
                          </span>
                        </div>
                        <input
                          type="text"
                          className="input-field font-mono"
                          style={{ fontSize: '0.82rem' }}
                          placeholder="4a7b2c9d1e3f5a6b8c0d2e4f6a8b0c2d4e6f8a0b"
                          value={attachGitCommitHash}
                          onChange={(e) => setAttachGitCommitHash(e.target.value.trim())}
                        />
                      </div>
                      <div className="form-group">
                        <label className="form-label">Branch</label>
                        <input
                          type="text"
                          className="input-field font-mono"
                          style={{ fontSize: '0.82rem' }}
                          placeholder="main"
                          value={attachGitBranch}
                          onChange={(e) => setAttachGitBranch(e.target.value)}
                        />
                      </div>
                    </div>
                  </div>
                )}
              </div>

              <div className="modal-footer">
                <button
                  type="button"
                  className="btn btn-secondary"
                  onClick={() => setIsAttachModalOpen(false)}
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  className="btn btn-primary"
                  disabled={isSubmittingAttach}
                  id="btn-submit-attach-provenance"
                >
                  {isSubmittingAttach ? 'Linking...' : 'Save Provenance'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Storage Browser Modal */}
      <StorageBrowserModal
        isOpen={isStorageBrowserOpen}
        onClose={() => setIsStorageBrowserOpen(false)}
        onSelect={(selection) => {
          setSelectedArtifact(selection);
          setManualStorageUri(`s3://${selection.bucket}/${selection.key}`);
          if (!versionTag) {
            const match = selection.key.match(/v?(\d+\.\d+\.\d+)/);
            if (match) {
              setVersionTag(match[1]);
            }
          }
        }}
        initialBucket={selectedArtifact?.bucket || 'official-models'}
      />

      {/* Training & Auto-Registration Script Generator Modal */}
      <TrainingScriptModal
        isOpen={isTrainingScriptModalOpen}
        onClose={() => setIsTrainingScriptModalOpen(false)}
        initialModelId={currentModel.id}
      />

      {/* Project Boundary Inspector Modal */}
      {isProjectModalOpen && (
        <div className="modal-backdrop">
          <div
            className="modal-content glass-panel"
            style={{
              maxWidth: '680px',
              width: '95%',
              maxHeight: '90vh',
              overflowY: 'auto',
              border: '1px solid rgba(56, 189, 248, 0.3)',
              boxShadow: '0 16px 48px rgba(0, 0, 0, 0.6)',
            }}
          >
            <div className="modal-header">
              <div style={{ display: 'flex', alignItems: 'center', gap: '0.65rem' }}>
                <div
                  style={{
                    width: '36px',
                    height: '36px',
                    borderRadius: '8px',
                    background: 'rgba(56, 189, 248, 0.15)',
                    border: '1px solid rgba(56, 189, 248, 0.3)',
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'center',
                    color: '#38bdf8',
                  }}
                >
                  <FolderKanban size={18} />
                </div>
                <div>
                  <h3 style={{ margin: 0, fontSize: '1.15rem', color: 'var(--text-primary)' }}>
                    Project Boundary Inspector
                  </h3>
                  <p style={{ margin: 0, fontSize: '0.78rem', color: 'var(--text-secondary)' }}>
                    Multi-tenant isolation, RBAC governance, and asset boundaries
                  </p>
                </div>
              </div>
              <button
                type="button"
                className="btn-icon"
                onClick={() => setIsProjectModalOpen(false)}
                title="Close"
              >
                <X size={18} />
              </button>
            </div>

            <div className="modal-body" style={{ display: 'flex', flexDirection: 'column', gap: '1.25rem', padding: '1.25rem' }}>
              {/* Project Primary Info Card */}
              <div
                className="project-inspector-tile"
                style={{
                  borderRadius: '10px',
                  padding: '1.25rem',
                  display: 'flex',
                  flexDirection: 'column',
                  gap: '0.85rem',
                }}
              >
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', flexWrap: 'wrap', gap: '0.5rem' }}>
                  <div>
                    <span style={{ fontSize: '0.72rem', color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.05em', fontWeight: 700 }}>
                      Project Name
                    </span>
                    <h2 style={{ margin: '0.2rem 0 0 0', fontSize: '1.35rem', color: 'var(--text-primary)', fontWeight: 700 }}>
                      {projectDetails?.name || 'ProvenanceHub-Core'}
                    </h2>
                  </div>
                  <span
                    className="badge badge-status-completed"
                    style={{
                      padding: '0.3rem 0.65rem',
                      borderRadius: '6px',
                      fontSize: '0.75rem',
                      fontWeight: 600,
                      display: 'inline-flex',
                      alignItems: 'center',
                      gap: '0.35rem',
                    }}
                  >
                    <Shield size={12} /> Air-Gapped Boundary
                  </span>
                </div>

                <p style={{ margin: 0, fontSize: '0.85rem', color: 'var(--text-secondary)', lineHeight: 1.5 }}>
                  {projectDetails?.description || 'Core governance boundary isolating AI models, lakeFS dataset branches, and MLflow experiments.'}
                </p>

                <div
                  style={{
                    display: 'grid',
                    gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))',
                    gap: '0.75rem',
                    paddingTop: '0.75rem',
                    borderTop: '1px solid var(--border-color)',
                  }}
                >
                  <div>
                    <span style={{ fontSize: '0.72rem', color: 'var(--text-muted)', display: 'block' }}>Project UUID</span>
                    <div className="code-copy-inline" style={{ marginTop: '0.2rem' }}>
                      <code style={{ fontSize: '0.75rem', color: '#0284c7' }}>{currentModel.project_id}</code>
                      <button
                        type="button"
                        className="btn-icon-tiny"
                        onClick={() => handleCopy(currentModel.project_id, 'proj-modal-id')}
                        title="Copy Project ID"
                      >
                        {copiedKey === 'proj-modal-id' ? <Check size={12} className="text-emerald" /> : <Copy size={12} />}
                      </button>
                    </div>
                  </div>

                  <div>
                    <span style={{ fontSize: '0.72rem', color: 'var(--text-muted)', display: 'block' }}>Parent Team</span>
                    <div style={{ display: 'flex', alignItems: 'center', gap: '0.4rem', marginTop: '0.2rem' }}>
                      <Building2 size={13} color="var(--text-secondary)" />
                      <span style={{ fontSize: '0.82rem', fontWeight: 600, color: 'var(--text-primary)' }}>
                        {projectTeam?.name || 'Platform Engineering'}
                      </span>
                    </div>
                  </div>
                </div>
              </div>

              {/* What is a Project Boundary? (Architectural Guidance) */}
              <div
                style={{
                  background: 'rgba(6, 182, 212, 0.04)',
                  border: '1px solid rgba(6, 182, 212, 0.18)',
                  borderRadius: '10px',
                  padding: '1rem',
                  display: 'flex',
                  flexDirection: 'column',
                  gap: '0.65rem',
                }}
              >
                <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', color: '#0284c7' }}>
                  <ShieldCheck size={16} />
                  <span style={{ fontSize: '0.85rem', fontWeight: 700 }}>
                    Project Boundary Isolation Principles
                  </span>
                </div>
                <div
                  style={{
                    display: 'grid',
                    gridTemplateColumns: '1fr 1fr',
                    gap: '0.75rem',
                    fontSize: '0.78rem',
                    color: 'var(--text-secondary)',
                  }}
                >
                  <div className="project-inspector-item" style={{ padding: '0.65rem', borderRadius: '6px' }}>
                    <strong style={{ color: 'var(--text-primary)', display: 'block', marginBottom: '0.2rem' }}>1. RBAC & Access</strong>
                    Only members of the parent team ({projectTeam?.name || 'Platform Engineering'}) can mutate, publish, or evaluate assets in this project.
                  </div>
                  <div className="project-inspector-item" style={{ padding: '0.65rem', borderRadius: '6px' }}>
                    <strong style={{ color: 'var(--text-primary)', display: 'block', marginBottom: '0.2rem' }}>2. Name Scoping</strong>
                    Model and dataset names are strictly unique within this project boundary, preventing cross-team naming collisions.
                  </div>
                  <div className="project-inspector-item" style={{ padding: '0.65rem', borderRadius: '6px' }}>
                    <strong style={{ color: 'var(--text-primary)', display: 'block', marginBottom: '0.2rem' }}>3. Data & Storage</strong>
                    Datasets and lakeFS commits registered under this project cannot be accessed by unauthorized boundaries.
                  </div>
                  <div className="project-inspector-item" style={{ padding: '0.65rem', borderRadius: '6px' }}>
                    <strong style={{ color: 'var(--text-primary)', display: 'block', marginBottom: '0.2rem' }}>4. Lineage & MLflow</strong>
                    Training runs, experiment metrics, and lineage DAGs are anchored to this project boundary for audit compliance.
                  </div>
                </div>
              </div>

              {/* Models inside this boundary */}
              <div>
                <span style={{ fontSize: '0.75rem', color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.05em', fontWeight: 700, display: 'block', marginBottom: '0.5rem' }}>
                  Models in this Boundary ({projectModels.length})
                </span>
                <div style={{ display: 'flex', flexDirection: 'column', gap: '0.45rem', maxHeight: '160px', overflowY: 'auto' }}>
                  {projectModels.map((m) => (
                    <div
                      key={m.id}
                      className={m.id === currentModel.id ? 'project-inspector-item active' : 'project-inspector-item'}
                      style={{
                        display: 'flex',
                        justifyContent: 'space-between',
                        alignItems: 'center',
                        padding: '0.55rem 0.85rem',
                        borderRadius: '6px',
                        background: m.id === currentModel.id ? 'rgba(56, 189, 248, 0.12)' : undefined,
                        border: m.id === currentModel.id ? '1px solid rgba(56, 189, 248, 0.35)' : undefined,
                      }}
                    >
                      <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
                        <Cpu size={14} color={m.id === currentModel.id ? '#0284c7' : 'var(--text-muted)'} />
                        <span style={{ fontSize: '0.82rem', fontWeight: 600, color: m.id === currentModel.id ? '#0284c7' : 'var(--text-primary)' }}>
                          {m.name}
                        </span>
                        {m.id === currentModel.id && (
                          <span style={{ fontSize: '0.68rem', background: 'rgba(56, 189, 248, 0.2)', color: '#0284c7', padding: '0.1rem 0.4rem', borderRadius: '4px' }}>
                            Current
                          </span>
                        )}
                      </div>
                      <div style={{ display: 'flex', alignItems: 'center', gap: '0.65rem' }}>
                        <span style={{ fontSize: '0.72rem', color: 'var(--text-muted)' }}>{m.framework} • {m.architecture}</span>
                        <span style={{ fontSize: '0.72rem', color: 'var(--text-secondary)' }}>v{m.versions?.length || 0}</span>
                      </div>
                    </div>
                  ))}
                </div>
              </div>

              {/* Developer Reference: Code & API */}
              <div
                className="project-inspector-tile"
                style={{
                  borderRadius: '8px',
                  padding: '0.85rem',
                }}
              >
                <div style={{ display: 'flex', alignItems: 'center', gap: '0.45rem', marginBottom: '0.45rem', color: 'var(--text-secondary)', fontSize: '0.78rem', fontWeight: 600 }}>
                  <Code2 size={14} />
                  <span>How to Reference or Create Projects via API / Code:</span>
                </div>
                <pre
                  style={{
                    background: 'rgba(0, 0, 0, 0.4)',
                    padding: '0.75rem',
                    borderRadius: '6px',
                    fontSize: '0.74rem',
                    color: '#a5f3fc',
                    margin: 0,
                    overflowX: 'auto',
                    fontFamily: 'var(--font-mono)',
                    lineHeight: 1.45,
                  }}
                >{`# 1. Register model into this project boundary:
curl -X POST http://localhost:8336/api/v1/models \\
  -H "Content-Type: application/json" \\
  -d '{"project_id": "${currentModel.project_id}", "name": "my-new-model", "framework": "PyTorch", "architecture": "Qwen2.5"}'

# 2. Create a new Project Boundary under this team:
curl -X POST http://localhost:8336/api/v1/projects \\
  -H "Content-Type: application/json" \\
  -d '{"team_id": "${projectDetails?.team_id || 'a0000000-0000-0000-0000-000000000002'}", "name": "Voice-AI-Boundary", "description": "Speech Recognition"}'`}</pre>
              </div>
            </div>

            <div className="modal-footer" style={{ padding: '0.85rem 1.25rem', borderTop: '1px solid var(--border-color)', display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
              <button
                type="button"
                className="btn btn-primary btn-sm"
                onClick={() => setIsCreateProjectModalOpen(true)}
                style={{ display: 'inline-flex', alignItems: 'center', gap: '0.45rem' }}
                id="btn-open-create-boundary-modal"
              >
                <FolderPlus size={14} />
                <span>+ Create New Project Boundary</span>
              </button>
              <button
                type="button"
                className="btn btn-secondary"
                onClick={() => setIsProjectModalOpen(false)}
              >
                Close Inspector
              </button>
            </div>
          </div>
        </div>
      )}

      {/* GUI Project Boundary Creator Modal */}
      <CreateProjectModal
        isOpen={isCreateProjectModalOpen}
        onClose={() => setIsCreateProjectModalOpen(false)}
        defaultTeamId={projectDetails?.team_id}
        onProjectCreated={(newProj) => {
          // Refresh current project list
          if (newProj) {
            api.getModels().then((allModels) => {
              if (currentModel?.project_id) {
                setProjectModels(allModels.filter((m) => m.project_id === currentModel.project_id));
              }
            }).catch(() => {});
          }
        }}
      />

      {/* Modal: Submit Model Version for Governance Review */}
      {isSubmitReviewModalOpen && selectedVersion && currentModel && (
        <div className="modal-backdrop" onClick={() => !isSubmittingReview && setIsSubmitReviewModalOpen(false)}>
          <div
            className="modal-content glass-panel"
            onClick={(e) => e.stopPropagation()}
            style={{ maxWidth: '600px' }}
            id="modal-submit-for-review"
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
                  <Send size={18} />
                </div>
                <div>
                  <h3 style={{ margin: 0, fontSize: '1.15rem', color: 'var(--text-primary)', fontWeight: 700 }}>
                    Submit Version for Governance Review
                  </h3>
                  <div style={{ fontSize: '0.78rem', color: 'var(--text-muted)' }}>
                    Formal gate compliance request with verified evaluation benchmarks
                  </div>
                </div>
              </div>
              <button
                className="btn-icon"
                onClick={() => setIsSubmitReviewModalOpen(false)}
                disabled={isSubmittingReview}
              >
                <X size={18} />
              </button>
            </div>

            <form onSubmit={handleSubmitForReview}>
              <div className="modal-body" style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
                {submitReviewError && (
                  <div
                    className="alert-box alert-danger"
                    style={{
                      background: 'rgba(239, 68, 68, 0.12)',
                      border: '1px solid rgba(239, 68, 68, 0.35)',
                      borderRadius: '8px',
                      padding: '0.75rem 1rem',
                      display: 'flex',
                      alignItems: 'center',
                      gap: '0.6rem',
                      color: '#f87171',
                      fontSize: '0.85rem',
                    }}
                  >
                    <AlertCircle size={16} style={{ flexShrink: 0 }} />
                    <div>{submitReviewError}</div>
                  </div>
                )}

                {/* Target Version Info Card */}
                <div
                  style={{
                    background: 'rgba(15, 23, 42, 0.6)',
                    border: '1px solid var(--border-subtle)',
                    borderRadius: '8px',
                    padding: '0.85rem 1rem',
                    display: 'grid',
                    gridTemplateColumns: 'repeat(2, 1fr)',
                    gap: '0.65rem 1rem',
                    fontSize: '0.82rem',
                  }}
                >
                  <div>
                    <span style={{ color: 'var(--text-muted)', display: 'block' }}>Target Model</span>
                    <span style={{ fontWeight: 600, color: 'var(--text-primary)' }}>{currentModel.name}</span>
                  </div>
                  <div>
                    <span style={{ color: 'var(--text-muted)', display: 'block' }}>Target Version Tag</span>
                    <span style={{ fontWeight: 600, color: '#38bdf8' }}>v{selectedVersion.version_tag}</span>
                  </div>
                  <div>
                    <span style={{ color: 'var(--text-muted)', display: 'block' }}>Current State</span>
                    <span className="badge badge-evaluated" style={{ fontSize: '0.72rem' }}>
                      {selectedVersion.lifecycle_state}
                    </span>
                  </div>
                  <div>
                    <span style={{ color: 'var(--text-muted)', display: 'block' }}>Server Version UUID</span>
                    <code style={{ fontSize: '0.72rem', color: '#94a3b8' }} title={selectedVersion.id}>
                      {selectedVersion.id}
                    </code>
                  </div>
                </div>

                {/* Evaluations Summary */}
                <div>
                  <label className="input-label" style={{ marginBottom: '0.35rem', display: 'block' }}>
                    Verified Evaluation Quality Gates ({versionEvaluations.length})
                  </label>
                  {versionEvaluations.length > 0 ? (
                    <div
                      style={{
                        display: 'flex',
                        flexDirection: 'column',
                        gap: '0.4rem',
                        maxHeight: '160px',
                        overflowY: 'auto',
                      }}
                    >
                      {versionEvaluations.map((ev) => (
                        <div
                          key={ev.id}
                          style={{
                            background: 'rgba(16, 185, 129, 0.06)',
                            border: '1px solid rgba(16, 185, 129, 0.25)',
                            borderRadius: '6px',
                            padding: '0.5rem 0.75rem',
                            display: 'flex',
                            alignItems: 'center',
                            justifyContent: 'space-between',
                            fontSize: '0.8rem',
                          }}
                        >
                          <div>
                            <span style={{ fontWeight: 600, color: 'var(--text-primary)' }}>{ev.eval_type}</span>
                            <div style={{ fontSize: '0.72rem', color: 'var(--text-muted)' }}>
                              Dataset: {ev.dataset_name || 'Benchmark'} (v{ev.dataset_version_tag || '1.0.0'})
                            </div>
                          </div>
                          <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
                            {ev.metrics && typeof ev.metrics === 'object' && (
                              <span style={{ fontSize: '0.75rem', color: '#cbd5e1', fontFamily: 'var(--font-mono)' }}>
                                {Object.entries(ev.metrics).slice(0, 2).map(([k, v]) => `${k}: ${v}`).join(', ')}
                              </span>
                            )}
                            <span className="badge badge-approved" style={{ fontSize: '0.7rem' }}>
                              PASSED
                            </span>
                          </div>
                        </div>
                      ))}
                    </div>
                  ) : (
                    <div style={{ fontSize: '0.8rem', color: 'var(--text-muted)', fontStyle: 'italic' }}>
                      No evaluation records registered for this version.
                    </div>
                  )}
                </div>

                {/* Governance Request Notes */}
                <div className="input-group">
                  <label className="input-label" htmlFor="input-review-notes">
                    Governance Notes (Optional)
                  </label>
                  <textarea
                    id="input-review-notes"
                    className="input-field"
                    rows={3}
                    placeholder="Describe testing results, accuracy improvements, and justification for production promotion..."
                    value={reviewNotes}
                    onChange={(e) => setReviewNotes(e.target.value)}
                    disabled={isSubmittingReview}
                  />
                </div>
              </div>

              <div className="modal-footer" style={{ borderTop: '1px solid var(--border-subtle)', paddingTop: '1rem' }}>
                <button
                  type="button"
                  className="btn btn-secondary"
                  onClick={() => setIsSubmitReviewModalOpen(false)}
                  disabled={isSubmittingReview}
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  className="btn btn-primary"
                  disabled={isSubmittingReview || !canSubmitForReview}
                  style={{
                    display: 'inline-flex',
                    alignItems: 'center',
                    gap: '0.4rem',
                    background: 'linear-gradient(135deg, #0284c7 0%, #0369a1 100%)',
                    fontWeight: 600,
                  }}
                  id="btn-confirm-submit-review"
                >
                  {isSubmittingReview ? (
                    <>
                      <Loader2 size={15} className="spin" />
                      <span>Submitting...</span>
                    </>
                  ) : (
                    <>
                      <Send size={15} />
                      <span>Submit Request</span>
                    </>
                  )}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      <style>{`
        .model-detail-page {
          display: flex;
          flex-direction: column;
          gap: 1.75rem;
        }

        .detail-top-nav {
          display: flex;
          align-items: center;
          justify-content: space-between;
        }

        .back-btn {
          font-weight: 500;
        }

        /* Banner */
        .model-banner {
          padding: 2rem;
          display: flex;
          flex-direction: column;
          gap: 1.5rem;
          background: linear-gradient(135deg, rgba(18, 26, 43, 0.85), rgba(12, 19, 36, 0.7));
          border-color: var(--border-cyan);
          box-shadow: 0 4px 25px rgba(0, 0, 0, 0.45);
        }

        .banner-main-row {
          display: flex;
          align-items: flex-start;
          gap: 1.5rem;
        }

        .model-icon-box {
          width: 58px;
          height: 58px;
          border-radius: 14px;
          background: linear-gradient(135deg, rgba(6, 182, 212, 0.2), rgba(99, 102, 241, 0.25));
          border: 1px solid var(--border-cyan);
          color: var(--accent-cyan);
          display: flex;
          align-items: center;
          justify-content: center;
          flex-shrink: 0;
        }

        .model-title-block {
          display: flex;
          flex-direction: column;
          gap: 0.4rem;
        }

        .badges-meta-row {
          display: flex;
          align-items: center;
          gap: 0.5rem;
        }

        .badge-arch-pill {
          font-family: var(--font-mono);
          font-size: 0.72rem;
          color: var(--accent-cyan);
          background: rgba(6, 182, 212, 0.08);
          border: 1px solid rgba(6, 182, 212, 0.25);
          padding: 0.15rem 0.55rem;
          border-radius: 5px;
        }

        .task-tag {
          font-size: 0.72rem;
          color: var(--text-muted);
          background: rgba(255, 255, 255, 0.04);
          padding: 0.15rem 0.55rem;
          border-radius: 5px;
        }

        .model-banner-title {
          font-size: 1.95rem;
          font-weight: 700;
          color: #ffffff;
          letter-spacing: -0.02em;
        }

        .model-banner-desc {
          color: var(--text-secondary);
          font-size: 0.925rem;
          max-width: 850px;
          line-height: 1.55;
        }

        .banner-specs-ribbon {
          display: grid;
          grid-template-columns: repeat(auto-fit, minmax(170px, 1fr));
          gap: 1rem;
          padding-top: 1.25rem;
          border-top: 1px solid var(--border-subtle);
        }

        .ribbon-item {
          display: flex;
          flex-direction: column;
          gap: 0.2rem;
        }

        .ribbon-label {
          font-size: 0.68rem;
          font-weight: 700;
          color: var(--text-muted);
          letter-spacing: 0.05em;
        }

        .ribbon-value {
          font-size: 0.875rem;
          font-weight: 600;
          color: var(--text-primary);
        }

        /* Tabs Header */
        .tabs-header-bar {
          display: flex;
          align-items: center;
          gap: 0.5rem;
          border-bottom: 1px solid var(--border-subtle);
          padding-bottom: 0.25rem;
        }

        .tab-item {
          display: flex;
          align-items: center;
          gap: 0.5rem;
          padding: 0.65rem 1.25rem;
          border-radius: 8px 8px 0 0;
          background: transparent;
          border: none;
          color: var(--text-muted);
          font-size: 0.875rem;
          font-weight: 600;
          cursor: pointer;
          transition: all var(--transition-fast);
          position: relative;
        }

        .tab-item:hover {
          color: var(--text-primary);
          background: rgba(255, 255, 255, 0.03);
        }

        .tab-item.active {
          color: var(--accent-cyan);
          background: rgba(6, 182, 212, 0.08);
        }

        .tab-item.active::after {
          content: '';
          position: absolute;
          bottom: -0.25rem;
          left: 0;
          right: 0;
          height: 2px;
          background: var(--accent-cyan);
          box-shadow: 0 0 10px var(--accent-cyan);
        }

        /* Versions Tab */
        .versions-table-view {
          padding: 1.5rem;
          display: flex;
          flex-direction: column;
          gap: 1.25rem;
        }

        .versions-header-row h3 {
          font-size: 1.15rem;
          margin-bottom: 0.25rem;
        }

        .code-copy-inline {
          display: flex;
          align-items: center;
          gap: 0.35rem;
        }

        .code-copy-inline code {
          font-size: 0.75rem;
          background: rgba(8, 12, 22, 0.6);
          padding: 0.2rem 0.4rem;
          border-radius: 4px;
        }

        .active-row {
          background: rgba(6, 182, 212, 0.06) !important;
        }

        /* Specs Tab */
        .specs-grid-layout {
          display: grid;
          grid-template-columns: 1fr 1fr;
          gap: 1.5rem;
        }

        .specs-card {
          padding: 1.5rem;
          display: flex;
          flex-direction: column;
          gap: 1.25rem;
        }

        .specs-card h4 {
          font-size: 1.05rem;
          padding-bottom: 0.75rem;
          border-bottom: 1px solid var(--border-subtle);
        }

        .spec-item-list {
          display: flex;
          flex-direction: column;
          gap: 1rem;
        }

        .spec-row {
          display: flex;
          justify-content: space-between;
          align-items: center;
          font-size: 0.85rem;
        }

        .spec-k {
          color: var(--text-muted);
          font-weight: 500;
        }

        .spec-v {
          color: var(--text-primary);
          font-weight: 600;
        }

        .font-mono {
          font-family: var(--font-mono);
          font-size: 0.8rem;
        }

        .spec-tags {
          display: flex;
          flex-wrap: wrap;
          gap: 0.35rem;
        }

        .empty-versions-alert {
          padding: 3rem;
          display: flex;
          flex-direction: column;
          align-items: center;
          justify-content: center;
          gap: 1rem;
          text-align: center;
        }
      `}</style>
    </div>
  );
};
