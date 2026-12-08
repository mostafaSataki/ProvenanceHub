import { useState, useEffect, useRef } from 'react';
import {
  Edit3,
  Save,
  X,
  FileText,
  Eye,
  Columns,
  Code,
  Sparkles,
  AlertCircle,
  HelpCircle,
  CheckCircle2,
  RefreshCw,
  Heading2,
  Heading3,
  Bold,
  Italic,
  Terminal,
  Quote,
  Table,
  Info,
  AlertTriangle,
  List,
  ListOrdered,
  Link2,
  Image,
  Loader2,
  Layers,
  Trash2,
} from 'lucide-react';
import type { Model } from '../types';
import { api } from '../services/api';
import { MarkdownRenderer } from './MarkdownRenderer';
import { MediaGalleryModal } from './MediaGalleryModal';

const MAX_CARD_CHARS = 256000;

interface UploadQueueItem {
  id: string;
  file: File;
  status: 'uploading' | 'success' | 'error';
  error?: string;
  abortController: AbortController;
}

interface ModelCardTabProps {
  model: Model;
  onModelUpdated?: (updated: Model) => void;
  userRole?: string;
}

export function ModelCardTab({ model, onModelUpdated, userRole }: ModelCardTabProps) {
  const [isEditing, setIsEditing] = useState(false);
  const [markdownContent, setMarkdownContent] = useState<string>(model.model_card || '');
  const [editorMode, setEditorMode] = useState<'split' | 'edit' | 'preview'>('split');
  const [saving, setSaving] = useState(false);
  const [saveSuccess, setSaveSuccess] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [isConflict, setIsConflict] = useState(false);
  const [currentUserRole, setCurrentUserRole] = useState<string | null>(userRole || null);

  // Fetch current user profile to determine RBAC permissions
  useEffect(() => {
    if (userRole) {
      setCurrentUserRole(userRole);
      return;
    }
    let mounted = true;
    api
      .getProfile()
      .then((p) => {
        if (mounted && p?.role) {
          setCurrentUserRole(p.role);
        }
      })
      .catch(() => {});
    return () => {
      mounted = false;
    };
  }, [userRole]);

  const canEdit = currentUserRole === 'ADMIN' || currentUserRole === 'ML_ENGINEER';

  // Sync state if model prop updates
  useEffect(() => {
    if (!isEditing) {
      setMarkdownContent(model.model_card || '');
    }
  }, [model.model_card, isEditing]);

  // Warning for unsaved changes on window navigation/close
  useEffect(() => {
    const hasUnsavedChanges = isEditing && markdownContent !== (model.model_card || '');
    if (!hasUnsavedChanges) return;

    const handleBeforeUnload = (e: BeforeUnloadEvent) => {
      e.preventDefault();
      e.returnValue = '';
    };

    window.addEventListener('beforeunload', handleBeforeUnload);
    return () => {
      window.removeEventListener('beforeunload', handleBeforeUnload);
    };
  }, [isEditing, markdownContent, model.model_card]);

  const generateDefaultTemplate = (m: Model): string => {
    const formattedParams = m.parameters_count || m.parameter_count
      ? Number(m.parameters_count || m.parameter_count).toLocaleString()
      : 'Unspecified';

    return `---
language: [fa, en]
tags:
  - provenance-hub
  - ${m.framework.toLowerCase()}
  - ${m.architecture_family.toLowerCase()}
pipeline_tag: ${m.task_type || 'text-generation'}
license: ${m.license || 'apache-2.0'}
---

# ${m.name}

${m.description || 'Enterprise sovereign model registered in ProvenanceHub Model Catalog.'}

## Model Summary
- **Architecture Family:** ${m.architecture_family}
- **Architecture Class:** ${m.architecture_class || 'Standard'}
- **Model Variant:** ${m.model_variant || 'Base'}
- **Framework:** ${m.framework}
- **Parameter Count:** ${formattedParams}
- **Runtime Engine:** ${m.runtime_engine || 'Native'}
- **Model Format:** ${m.model_format || 'Safetensors'}

## How to Use

\`\`\`python
import provenance_hub

# Load model from ProvenanceHub On-Prem Catalog
model = provenance_hub.load_model(
    model_id="${m.id}",
    version="latest"
)

# Run Inference
response = model.predict({
    "prompt": "Hello! Check system status."
})
print(response)
\`\`\`

## Evaluation & Benchmarks

${(() => {
  const realEvals: { version: string; type: string; passed: boolean; metricsStr: string }[] = [];
  if (m.versions) {
    for (const v of m.versions) {
      if (v.evaluations && Array.isArray(v.evaluations)) {
        for (const ev of v.evaluations) {
          if (ev.metrics && Object.keys(ev.metrics).length > 0) {
            const formattedMetrics = Object.entries(ev.metrics)
              .map(([k, val]) => `${k}: ${val}`)
              .join(', ');
            realEvals.push({
              version: v.version_tag || 'v1.0.0',
              type: ev.eval_type || 'Standard',
              passed: ev.status === 'PASSED',
              metricsStr: formattedMetrics,
            });
          }
        }
      }
    }
  }

  if (realEvals.length > 0) {
    return `> [!NOTE]\n> Official evaluation results recorded by the platform quality gate engine:\n\n| Version | Evaluation Type | Gate Status | Metrics |\n|---|---|---|---|\n` +
      realEvals.map((e) => `| ${e.version} | ${e.type} | ${e.passed ? 'PASSED' : 'FAILED'} | ${e.metricsStr} |`).join('\n');
  }

  return `> [!NOTE]\n> Evaluation and benchmark results are extracted directly by the platform Evaluation engine. See the **Interactive Lineage DAG** and **Version History** tabs for official scores.\n\n*No evaluation data has been recorded for this model yet.*`;
})()}

> [!NOTE]
> This model is hosted within the organization's sovereign air-gapped infrastructure. No data is sent to external cloud APIs.

## Intended Use & Ethical Considerations
- **Intended Use:** *(Describe the intended use cases for this model.)*
- **Limitations:** *(Document known limitations and failure modes.)*
- **Data Lineage:** Model weights and datasets are tracked with immutable SHA-256 cryptographic hashes.
`;
  };

  const hasCustomCard = Boolean(model.model_card && model.model_card.trim().length > 0);
  const activeContent = hasCustomCard ? (model.model_card || '') : generateDefaultTemplate(model);

  const handleStartEdit = () => {
    if (!markdownContent || markdownContent.trim().length === 0) {
      setMarkdownContent(generateDefaultTemplate(model));
    }
    setIsEditing(true);
    setErrorMsg(null);
    setIsConflict(false);
    setSaveSuccess(false);
  };

  const handleCancelEdit = () => {
    const hasUnsavedChanges = markdownContent !== (model.model_card || '');
    if (hasUnsavedChanges) {
      if (!window.confirm('You have unsaved changes in this Model Card. Are you sure you want to discard them?')) {
        return;
      }
    }
    setMarkdownContent(model.model_card || '');
    setIsEditing(false);
    setErrorMsg(null);
    setIsConflict(false);
  };

  const handleSave = async () => {
    if (markdownContent.length > MAX_CARD_CHARS) {
      setErrorMsg(`Model Card exceeds maximum limit of 250KB (${MAX_CARD_CHARS.toLocaleString()} characters). Current size: ${markdownContent.length.toLocaleString()} characters.`);
      return;
    }

    setSaving(true);
    setErrorMsg(null);
    setIsConflict(false);
    try {
      const payloadCard = markdownContent.trim().length === 0 ? '' : markdownContent;
      const updated = await api.updateModel(model.id, {
        model_card: payloadCard,
        updated_at: model.updated_at,
      });
      if (onModelUpdated) {
        onModelUpdated(updated);
      }
      setSaveSuccess(true);
      setTimeout(() => setSaveSuccess(false), 2500);
      setIsEditing(false);
    } catch (err: any) {
      const msg = err.message || 'Failed to save Model Card.';
      setErrorMsg(msg);
      if (msg.toLowerCase().includes('conflict') || msg.toLowerCase().includes('modified')) {
        setIsConflict(true);
      }
    } finally {
      setSaving(false);
    }
  };

  const handleReloadLatest = async () => {
    try {
      const fresh = await api.getModel(model.id);
      if (fresh) {
        if (onModelUpdated) {
          onModelUpdated(fresh);
        }
        setMarkdownContent(fresh.model_card || '');
        setErrorMsg(null);
        setIsConflict(false);
      }
    } catch (err: any) {
      setErrorMsg(err.message || 'Failed to reload latest model.');
    }
  };

  const handleInsertTemplate = () => {
    if (window.confirm('Replace editor content with standard Model Card template?')) {
      setMarkdownContent(generateDefaultTemplate(model));
    }
  };

  const handleClearCard = () => {
    if (window.confirm('Are you sure you want to clear the entire Model Card? This will wipe the card content upon saving.')) {
      setMarkdownContent('');
    }
  };

  const insertSnippet = (prefix: string, suffix: string = '') => {
    const textarea = document.getElementById('hf-modelcard-textarea') as HTMLTextAreaElement | null;
    if (!textarea) return;

    const start = textarea.selectionStart;
    const end = textarea.selectionEnd;
    const selected = textarea.value.substring(start, end);
    const replacement = `${prefix}${selected || 'text'}${suffix}`;

    const newContent = textarea.value.substring(0, start) + replacement + textarea.value.substring(end);
    setMarkdownContent(newContent);

    setTimeout(() => {
      textarea.focus();
      textarea.setSelectionRange(start + prefix.length, start + prefix.length + (selected ? selected.length : 4));
    }, 50);
  };

  const [isGalleryOpen, setIsGalleryOpen] = useState(false);
  const [uploadQueue, setUploadQueue] = useState<UploadQueueItem[]>([]);
  const hasPendingUploads = uploadQueue.some((i) => i.status === 'uploading');

  const handleDismissUpload = (uploadId: string) => {
    setUploadQueue((prev) => prev.filter((i) => i.id !== uploadId));
    setMarkdownContent((prev) =>
      prev.replace(`<!-- media-upload:${uploadId} -->\n`, '').replace(`<!-- media-upload:${uploadId} -->`, '')
    );
  };

  const handleRetryUpload = (item: UploadQueueItem) => {
    const newController = new AbortController();
    setUploadQueue((prev) =>
      prev.map((q) =>
        q.id === item.id ? { ...q, status: 'uploading', error: undefined, abortController: newController } : q
      )
    );
    api
      .uploadModelCardMedia(model.id, item.file, newController.signal)
      .then((mediaItem) => {
        setUploadQueue((prev) =>
          prev.map((q) => (q.id === item.id ? { ...q, status: 'success' } : q))
        );
        const cleanAlt = item.file.name
          .replace(/\.[^/.]+$/, '')
          .replace(/[^a-zA-Z0-9_\-\s]/g, ' ')
          .trim();
        const replacementMarkdown = `![${cleanAlt || 'Image'}](${mediaItem.content_path})\n`;
        setMarkdownContent((prev) => {
          const m = `<!-- media-upload:${item.id} -->\n`;
          if (prev.includes(m)) return prev.replace(m, replacementMarkdown);
          const m2 = `<!-- media-upload:${item.id} -->`;
          if (prev.includes(m2)) return prev.replace(m2, replacementMarkdown);
          return prev;
        });
      })
      .catch((err: unknown) => {
        if (newController.signal.aborted) return;
        const msg = err instanceof Error ? err.message : 'Retry failed';
        setUploadQueue((prev) =>
          prev.map((q) => (q.id === item.id ? { ...q, status: 'error', error: msg } : q))
        );
      });
  };

  const handleQueueFiles = (files: File[]) => {
    if (!files || files.length === 0) return;

    const validFiles: File[] = [];
    for (const f of files.slice(0, 10)) {
      const isImage =
        f.type === 'image/png' ||
        f.type === 'image/jpeg' ||
        f.type === 'image/webp' ||
        /\.(png|jpe?g|webp)$/i.test(f.name);

      if (!isImage) {
        setErrorMsg(`Unsupported file '${f.name}'. Only static PNG, JPEG, and WebP are supported.`);
        continue;
      }
      if (f.size > 10 * 1024 * 1024) {
        setErrorMsg(`File '${f.name}' exceeds the maximum 10 MiB upload limit.`);
        continue;
      }
      validFiles.push(f);
    }

    if (validFiles.length === 0) return;

    const textarea = document.getElementById('hf-modelcard-textarea') as HTMLTextAreaElement | null;
    const start = textarea ? textarea.selectionStart : markdownContent.length;
    const end = textarea ? textarea.selectionEnd : markdownContent.length;

    const newQueueItems: UploadQueueItem[] = [];
    let placeholdersText = '';

    for (const file of validFiles) {
      const uploadId = crypto.randomUUID();
      const controller = new AbortController();
      newQueueItems.push({
        id: uploadId,
        file,
        status: 'uploading',
        abortController: controller,
      });
      placeholdersText += `<!-- media-upload:${uploadId} -->\n`;
    }

    // Insert placeholders at current selection
    setMarkdownContent((prev) => prev.substring(0, start) + placeholdersText + prev.substring(end));
    setUploadQueue((prev) => [...prev, ...newQueueItems]);

    // Restore focus and selection
    if (textarea) {
      setTimeout(() => {
        textarea.focus();
        textarea.setSelectionRange(start + placeholdersText.length, start + placeholdersText.length);
      }, 50);
    }

    // Launch uploads in queue
    for (const item of newQueueItems) {
      api
        .uploadModelCardMedia(model.id, item.file, item.abortController.signal)
        .then((mediaItem) => {
          setUploadQueue((prev) =>
            prev.map((q) => (q.id === item.id ? { ...q, status: 'success' } : q))
          );
          const cleanAlt = item.file.name
            .replace(/\.[^/.]+$/, '')
            .replace(/[^a-zA-Z0-9_\-\s]/g, ' ')
            .trim();
          const replacementMarkdown = `![${cleanAlt || 'Image'}](${mediaItem.content_path})\n`;

          setMarkdownContent((prev) => {
            const m = `<!-- media-upload:${item.id} -->\n`;
            if (prev.includes(m)) return prev.replace(m, replacementMarkdown);
            const m2 = `<!-- media-upload:${item.id} -->`;
            if (prev.includes(m2)) return prev.replace(m2, replacementMarkdown);
            return prev;
          });
        })
        .catch((err: unknown) => {
          if (item.abortController.signal.aborted) return;
          const msg = err instanceof Error ? err.message : 'Upload failed';
          setUploadQueue((prev) =>
            prev.map((q) => (q.id === item.id ? { ...q, status: 'error', error: msg } : q))
          );
          setErrorMsg(`Upload failed for ${item.file.name}: ${msg}`);
        });
    }
  };

  const imageInputRef = useRef<HTMLInputElement>(null);

  const handleImageFileSelect = (e: React.ChangeEvent<HTMLInputElement>) => {
    if (e.target.files) {
      handleQueueFiles(Array.from(e.target.files));
    }
    e.target.value = '';
  };

  const handlePaste = (e: React.ClipboardEvent<HTMLTextAreaElement>) => {
    const items = e.clipboardData?.items;
    if (!items) return;
    const pastedImages: File[] = [];
    for (let i = 0; i < items.length; i++) {
      if (items[i].type.startsWith('image/')) {
        const file = items[i].getAsFile();
        if (file) {
          pastedImages.push(file);
        }
      }
    }
    if (pastedImages.length > 0) {
      e.preventDefault();
      handleQueueFiles(pastedImages);
    }
  };

  const handleDrop = (e: React.DragEvent<HTMLTextAreaElement>) => {
    const files = e.dataTransfer?.files;
    if (files && files.length > 0) {
      const imageFiles = Array.from(files).filter((f) => f.type.startsWith('image/'));
      if (imageFiles.length > 0) {
        e.preventDefault();
        handleQueueFiles(imageFiles);
      }
    }
  };

  const isOversized = markdownContent.length > MAX_CARD_CHARS;

  return (
    <div className="hf-modelcard-container">
      {/* Top Banner & Action Header */}
      <div className="hf-modelcard-header">
        <div className="hf-modelcard-header-left">
          <div className="hf-modelcard-icon-badge">
            <FileText size={18} className="text-cyan" />
          </div>
          <div>
            <h2 className="hf-modelcard-title">
              {model.name} <span className="hf-modelcard-badge">Model Card</span>
            </h2>
            <div className="hf-modelcard-subinfo">
              <span>Framework: <strong>{model.framework}</strong></span>
              <span>•</span>
              <span>Family: <strong>{model.architecture_family}</strong></span>
              {model.runtime_engine && (
                <>
                  <span>•</span>
                  <span>Engine: <strong>{model.runtime_engine}</strong></span>
                </>
              )}
            </div>
          </div>
        </div>

        <div className="hf-modelcard-header-actions">
          {!isEditing ? (
            canEdit && (
              <button
                className="btn btn-secondary hf-edit-card-btn"
                onClick={handleStartEdit}
                id="btn-edit-model-card"
                title="Edit Model Card"
              >
                <Edit3 size={15} />
                <span>Edit model card</span>
              </button>
            )
          ) : (
            <div className="hf-editor-actions-group">
              <div className="hf-viewmode-toggle">
                <button
                  type="button"
                  className={`hf-mode-btn ${editorMode === 'split' ? 'active' : ''}`}
                  onClick={() => setEditorMode('split')}
                  title="Split View"
                >
                  <Columns size={15} />
                  <span>Split</span>
                </button>
                <button
                  type="button"
                  className={`hf-mode-btn ${editorMode === 'edit' ? 'active' : ''}`}
                  onClick={() => setEditorMode('edit')}
                  title="Editor Only"
                >
                  <Code size={15} />
                  <span>Raw</span>
                </button>
                <button
                  type="button"
                  className={`hf-mode-btn ${editorMode === 'preview' ? 'active' : ''}`}
                  onClick={() => setEditorMode('preview')}
                  title="Preview Only"
                >
                  <Eye size={15} />
                  <span>Preview</span>
                </button>
              </div>

              <button
                type="button"
                className="btn btn-secondary"
                onClick={handleInsertTemplate}
                title="Reset to Model Card Template"
              >
                <Sparkles size={14} />
                <span>Template</span>
              </button>

              <button
                type="button"
                className="btn btn-secondary"
                onClick={handleClearCard}
                title="Clear all Model Card content"
              >
                <Trash2 size={14} />
                <span>Clear Card</span>
              </button>

              <button
                type="button"
                className="btn btn-secondary"
                onClick={handleCancelEdit}
                disabled={saving}
              >
                <X size={14} />
                <span>Cancel</span>
              </button>

              <button
                type="button"
                className="btn btn-primary"
                onClick={handleSave}
                disabled={saving || isOversized || hasPendingUploads}
                id="btn-save-model-card"
                title={isOversized ? 'Content exceeds 250KB limit' : hasPendingUploads ? 'Please wait for pending media uploads to finish' : 'Save Model Card'}
              >
                {saving ? (
                  <span className="spinner-border spinner-border-sm" />
                ) : (
                  <Save size={15} />
                )}
                <span>{saving ? 'Saving...' : 'Save Changes'}</span>
              </button>
            </div>
          )}
        </div>
      </div>

      {/* Concurrency Conflict Banner */}
      {isConflict && (
        <div className="hf-notice-alert hf-notice-error" style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
            <AlertCircle size={16} />
            <span>
              This model was modified by another session or user while you were editing. To prevent overwriting, please reload the latest version.
            </span>
          </div>
          <button
            type="button"
            className="btn btn-secondary"
            onClick={handleReloadLatest}
            style={{ display: 'flex', alignItems: 'center', gap: '4px', padding: '4px 10px', fontSize: '12px' }}
          >
            <RefreshCw size={13} />
            <span>Reload Latest</span>
          </button>
        </div>
      )}

      {/* General Notifications / Alerts */}
      {errorMsg && !isConflict && (
        <div className="hf-notice-alert hf-notice-error">
          <AlertCircle size={16} />
          <span>{errorMsg}</span>
        </div>
      )}

      {saveSuccess && (
        <div className="hf-notice-alert hf-notice-success">
          <CheckCircle2 size={16} />
          <span>Model Card successfully updated and saved to catalog!</span>
        </div>
      )}

      {!hasCustomCard && !isEditing && (
        <div className="hf-notice-alert hf-notice-info">
          <HelpCircle size={16} />
          <span>
            This is an auto-generated Model Card based on model metadata and quality benchmarks.{' '}
            {canEdit && (
              <>
                Click{' '}
                <strong onClick={handleStartEdit} style={{ cursor: 'pointer', textDecoration: 'underline' }}>
                  Edit model card
                </strong>{' '}
                to customize it.
              </>
            )}
          </span>
        </div>
      )}

      {/* Main Content Area */}
      {!isEditing ? (
        <div className="hf-modelcard-view-panel">
          <MarkdownRenderer content={activeContent} modelId={model.id} />
        </div>
      ) : (
        <div className="hf-modelcard-editor-container">
          {/* Quick Markdown Formatting Toolbar */}
          {(editorMode === 'split' || editorMode === 'edit') && (
            <div className="hf-editor-toolbar">
              <button
                type="button"
                className="hf-tb-btn"
                onClick={() => insertSnippet('## ')}
                title="Heading 2 (##)"
                aria-label="Heading 2"
              >
                <Heading2 size={15} />
              </button>
              <button
                type="button"
                className="hf-tb-btn"
                onClick={() => insertSnippet('### ')}
                title="Heading 3 (###)"
                aria-label="Heading 3"
              >
                <Heading3 size={15} />
              </button>
              <div className="hf-tb-sep" />
              <button
                type="button"
                className="hf-tb-btn"
                onClick={() => insertSnippet('**', '**')}
                title="Bold (**text**)"
                aria-label="Bold"
              >
                <Bold size={15} />
              </button>
              <button
                type="button"
                className="hf-tb-btn"
                onClick={() => insertSnippet('*', '*')}
                title="Italic (*text*)"
                aria-label="Italic"
              >
                <Italic size={15} />
              </button>
              <div className="hf-tb-sep" />
              <button
                type="button"
                className="hf-tb-btn"
                onClick={() => insertSnippet('`', '`')}
                title="Inline Code (`code`)"
                aria-label="Inline Code"
              >
                <Code size={15} />
              </button>
              <button
                type="button"
                className="hf-tb-btn"
                onClick={() => insertSnippet('```python\n', '\n```')}
                title="Python Code Block"
                aria-label="Python Code Block"
              >
                <Terminal size={15} />
              </button>
              <button
                type="button"
                className="hf-tb-btn"
                onClick={() => insertSnippet('> ')}
                title="Blockquote (> quote)"
                aria-label="Blockquote"
              >
                <Quote size={15} />
              </button>
              <button
                type="button"
                className="hf-tb-btn"
                onClick={() =>
                  insertSnippet(
                    '\n| Metric | Baseline | Target | Score |\n|---|---|---|---|\n| Accuracy | Not recorded | Not recorded | Not recorded |\n| Latency | Not recorded | Not recorded | Not recorded |\n'
                  )
                }
                title="Table"
                aria-label="Table"
              >
                <Table size={15} />
              </button>
              <div className="hf-tb-sep" />
              <button
                type="button"
                className="hf-tb-btn"
                onClick={() => insertSnippet('> [!NOTE]\n> ')}
                title="Note Callout (> [!NOTE])"
                aria-label="Note Callout"
              >
                <Info size={15} />
              </button>
              <button
                type="button"
                className="hf-tb-btn"
                onClick={() => insertSnippet('> [!WARNING]\n> ')}
                title="Warning Callout (> [!WARNING])"
                aria-label="Warning Callout"
              >
                <AlertTriangle size={15} />
              </button>
              <div className="hf-tb-sep" />
              <button
                type="button"
                className="hf-tb-btn"
                onClick={() => insertSnippet('- ')}
                title="Bulleted List (- item)"
                aria-label="Bulleted List"
              >
                <List size={15} />
              </button>
              <button
                type="button"
                className="hf-tb-btn"
                onClick={() => insertSnippet('1. ')}
                title="Numbered List (1. item)"
                aria-label="Numbered List"
              >
                <ListOrdered size={15} />
              </button>
              <div className="hf-tb-sep" />
              <button
                type="button"
                className="hf-tb-btn"
                onClick={() => insertSnippet('[link text](/models/...)\n')}
                title="Link ([text](url))"
                aria-label="Link"
              >
                <Link2 size={15} />
              </button>
              <input
                ref={imageInputRef}
                type="file"
                accept="image/png,image/jpeg,image/webp,image/svg+xml,image/gif"
                style={{ display: 'none' }}
                onChange={handleImageFileSelect}
              />
              <button
                type="button"
                className="hf-tb-btn"
                onClick={() => imageInputRef.current?.click()}
                disabled={hasPendingUploads}
                title="Insert Image (Upload from computer, drag & drop, or paste)"
                aria-label="Insert Image"
              >
                {hasPendingUploads ? <Loader2 size={15} className="spin" /> : <Image size={15} />}
              </button>
              <button
                type="button"
                className="hf-tb-btn"
                onClick={() => setIsGalleryOpen(true)}
                title="Media Gallery (Browse & manage images)"
                aria-label="Media Gallery"
              >
                <Layers size={15} />
              </button>
            </div>
          )}

          {/* Upload Queue Banner */}
          {uploadQueue.length > 0 && (
            <div className="hf-upload-queue-container" style={{ margin: '0.5rem 0', display: 'flex', flexDirection: 'column', gap: '0.4rem' }}>
              {uploadQueue.map((item) => (
                <div
                  key={item.id}
                  style={{
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'space-between',
                    padding: '0.4rem 0.8rem',
                    borderRadius: '6px',
                    fontSize: '0.8rem',
                    background: item.status === 'error' ? 'rgba(239, 68, 68, 0.1)' : item.status === 'uploading' ? 'rgba(56, 189, 248, 0.1)' : 'rgba(34, 197, 94, 0.1)',
                    border: `1px solid ${item.status === 'error' ? 'rgba(239, 68, 68, 0.3)' : item.status === 'uploading' ? 'rgba(56, 189, 248, 0.3)' : 'rgba(34, 197, 94, 0.3)'}`,
                  }}
                >
                  <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
                    {item.status === 'uploading' && <Loader2 size={14} className="spin" style={{ color: '#38bdf8' }} />}
                    {item.status === 'error' && <AlertTriangle size={14} style={{ color: '#ef4444' }} />}
                    <span style={{ fontWeight: 500 }}>{item.file.name}</span>
                    {item.status === 'uploading' && <span style={{ opacity: 0.7 }}>(Uploading...)</span>}
                    {item.status === 'error' && (
                      <span style={{ color: '#ef4444' }}>{item.error || 'Upload failed'}</span>
                    )}
                  </div>
                  <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
                    {item.status === 'error' && (
                      <button
                        type="button"
                        className="btn btn-sm btn-secondary"
                        style={{ padding: '2px 8px', fontSize: '0.75rem' }}
                        onClick={() => handleRetryUpload(item)}
                      >
                        Retry
                      </button>
                    )}
                    <button
                      type="button"
                      className="btn btn-sm btn-secondary"
                      style={{ padding: '2px 6px', fontSize: '0.75rem' }}
                      onClick={() => handleDismissUpload(item.id)}
                      title="Dismiss"
                    >
                      Dismiss
                    </button>
                  </div>
                </div>
              ))}
            </div>
          )}

          {/* Split / Single View Editor Layout */}
          <div className={`hf-editor-split-panes mode-${editorMode}`}>
            {(editorMode === 'split' || editorMode === 'edit') && (
              <div className="hf-editor-pane">
                <textarea
                  id="hf-modelcard-textarea"
                  className="hf-editor-textarea"
                  value={markdownContent}
                  onChange={(e) => setMarkdownContent(e.target.value)}
                  onPaste={handlePaste}
                  onDrop={handleDrop}
                  onDragOver={(e) => e.preventDefault()}
                  placeholder="Write your Model Card in Markdown format (overview, how to use, benchmarks, limitations)... Tip: You can drag & drop or paste (Ctrl+V) images directly here!"
                  spellCheck={false}
                />
                <div className="hf-editor-pane-footer">
                  <span style={{ color: isOversized ? '#ef4444' : undefined, fontWeight: isOversized ? 600 : undefined }}>
                    {markdownContent.length.toLocaleString()} / {MAX_CARD_CHARS.toLocaleString()} characters ({Math.round(markdownContent.length / 1024)} KB / 250 KB)
                    {isOversized && ' (Limit Exceeded!)'}
                  </span>
                  <span>{markdownContent.split('\n').length} lines</span>
                </div>
              </div>
            )}

            {(editorMode === 'split' || editorMode === 'preview') && (
              <div className="hf-preview-pane">
                <div className="hf-preview-badge">Live Preview</div>
                <div className="hf-preview-body">
                  <MarkdownRenderer content={markdownContent} modelId={model.id} />
                </div>
              </div>
            )}
          </div>
        </div>
      )}
      {/* Media Gallery Modal */}
      {isGalleryOpen && (
        <MediaGalleryModal
          isOpen={isGalleryOpen}
          onClose={() => setIsGalleryOpen(false)}
          modelId={model.id}
          currentDraftMarkdown={markdownContent}
          onInsertMarkdown={(snippet) => {
            insertSnippet(snippet);
          }}
          canEdit={canEdit}
        />
      )}
    </div>
  );
}
