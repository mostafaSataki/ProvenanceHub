import React, { useState, useEffect, useCallback } from 'react';
import {
  Image as ImageIcon,
  Search,
  Upload,
  Trash2,
  Copy,
  Check,
  Plus,
  X,
  Loader2,
  AlertCircle,
  FileCheck,
  Layers,
  HardDrive,
  RefreshCw,
} from 'lucide-react';
import type { ModelCardMediaItem, ModelCardMediaListResponse } from '../types';
import { api } from '../services/api';
import { AuthenticatedMediaImage } from './AuthenticatedMediaImage';

interface MediaGalleryModalProps {
  isOpen: boolean;
  onClose: () => void;
  modelId: string;
  currentDraftMarkdown: string;
  onInsertMarkdown: (markdown: string) => void;
  canEdit: boolean;
}

function formatBytes(bytes?: number | null): string {
  if (!bytes || bytes <= 0) return '0 B';
  const k = 1024;
  const sizes = ['B', 'KB', 'MB', 'GB'];
  const i = Math.floor(Math.log(bytes) / Math.log(k));
  return `${parseFloat((bytes / Math.pow(k, i)).toFixed(1))} ${sizes[i]}`;
}

export const MediaGalleryModal: React.FC<MediaGalleryModalProps> = ({
  isOpen,
  onClose,
  modelId,
  currentDraftMarkdown,
  onInsertMarkdown,
  canEdit,
}) => {
  const [data, setData] = useState<ModelCardMediaListResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [search, setSearch] = useState('');
  const [usageFilter, setUsageFilter] = useState<'all' | 'used' | 'unused'>('all');
  const [copiedId, setCopiedId] = useState<string | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<ModelCardMediaItem | null>(null);
  const [deleting, setDeleting] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [uploadError, setUploadError] = useState<string | null>(null);

  const fileInputRef = React.useRef<HTMLInputElement>(null);

  const fetchGallery = useCallback(
    async (cursor?: string) => {
      setLoading(true);
      setError(null);
      try {
        const res = await api.listModelCardMedia(modelId, {
          search: search.trim() || undefined,
          usage: usageFilter,
          cursor,
          limit: 24,
        });
        setData(res);
      } catch (err: unknown) {
        setError(err instanceof Error ? err.message : 'Failed to fetch media gallery.');
      } finally {
        setLoading(false);
      }
    },
    [modelId, search, usageFilter]
  );

  useEffect(() => {
    if (!isOpen) return;
    let active = true;
    Promise.resolve().then(() => {
      if (active) {
        void fetchGallery();
      }
    });
    return () => {
      active = false;
    };
  }, [isOpen, fetchGallery]);

  // Handle escape key
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && isOpen) {
        if (deleteTarget) {
          setDeleteTarget(null);
        } else {
          onClose();
        }
      }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [isOpen, deleteTarget, onClose]);

  const handleCopyMarkdown = (item: ModelCardMediaItem) => {
    navigator.clipboard.writeText(item.markdown);
    setCopiedId(item.id);
    setTimeout(() => setCopiedId(null), 2000);
  };

  const handleInsert = (item: ModelCardMediaItem) => {
    onInsertMarkdown(item.markdown);
    onClose();
  };

  const handleConfirmDelete = async () => {
    if (!deleteTarget) return;
    setDeleting(true);
    try {
      await api.deleteModelCardMedia(modelId, deleteTarget.id);
      setDeleteTarget(null);
      fetchGallery();
    } catch (err: unknown) {
      alert(err instanceof Error ? err.message : 'Failed to delete media item.');
    } finally {
      setDeleting(false);
    }
  };

  const handleUploadFromGallery = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setUploading(true);
    setUploadError(null);
    try {
      await api.uploadModelCardMedia(modelId, file);
      fetchGallery();
    } catch (err: unknown) {
      setUploadError(err instanceof Error ? err.message : 'Upload failed');
    } finally {
      setUploading(false);
      if (fileInputRef.current) {
        fileInputRef.current.value = '';
      }
    }
  };

  // Determine local draft usage
  const isUsedInDraft = useCallback(
    (item: ModelCardMediaItem) => {
      return currentDraftMarkdown.includes(item.id);
    },
    [currentDraftMarkdown]
  );

  if (!isOpen) return null;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-950/80 backdrop-blur-sm animate-in fade-in duration-200">
      <div className="flex flex-col w-full max-w-5xl h-[85vh] bg-slate-900 border border-slate-700/80 rounded-xl shadow-2xl overflow-hidden">
        {/* Header */}
        <div className="flex items-center justify-between px-6 py-4 border-b border-slate-800 bg-slate-900/90">
          <div className="flex items-center gap-3">
            <div className="p-2 bg-cyan-950/40 text-cyan-400 border border-cyan-800/40 rounded-lg">
              <ImageIcon className="w-5 h-5" />
            </div>
            <div>
              <h2 className="text-lg font-semibold text-slate-100 flex items-center gap-2">
                Model Card Media Gallery
              </h2>
              {data?.quota && (
                <div className="flex items-center gap-2 text-xs text-slate-400 mt-0.5">
                  <HardDrive className="w-3.5 h-3.5 text-slate-500" />
                  <span>
                    Quota: {data.quota.active_items} / {data.limits.max_media_per_model} items (
                    {formatBytes(data.quota.total_bytes)} / {formatBytes(data.limits.max_stored_bytes_per_model)})
                  </span>
                </div>
              )}
            </div>
          </div>

          <div className="flex items-center gap-2">
            {canEdit && data?.capabilities?.can_upload && (
              <>
                <input
                  type="file"
                  ref={fileInputRef}
                  className="hidden"
                  accept="image/png,image/jpeg,image/webp"
                  onChange={handleUploadFromGallery}
                />
                <button
                  onClick={() => fileInputRef.current?.click()}
                  disabled={uploading}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium text-white bg-cyan-600 hover:bg-cyan-500 rounded-lg transition-colors shadow-sm disabled:opacity-50"
                  id="btn-gallery-upload"
                >
                  {uploading ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Upload className="w-3.5 h-3.5" />}
                  <span>{uploading ? 'Uploading...' : 'Upload Image'}</span>
                </button>
              </>
            )}
            <button
              onClick={onClose}
              className="p-1.5 text-slate-400 hover:text-slate-200 hover:bg-slate-800 rounded-lg transition-colors"
              aria-label="Close Gallery"
            >
              <X className="w-5 h-5" />
            </button>
          </div>
        </div>

        {uploadError && (
          <div className="px-6 py-2 bg-rose-950/40 border-b border-rose-800/40 text-rose-300 text-xs flex items-center justify-between">
            <span className="flex items-center gap-2">
              <AlertCircle className="w-4 h-4 text-rose-400" />
              <span>{uploadError}</span>
            </span>
            <button onClick={() => setUploadError(null)} className="text-slate-400 hover:text-white">
              <X className="w-3.5 h-3.5" />
            </button>
          </div>
        )}

        {/* Toolbar & Filters */}
        <div className="flex flex-wrap items-center justify-between gap-3 px-6 py-3 border-b border-slate-800/80 bg-slate-900/60">
          <div className="relative flex-1 min-w-[240px] max-w-md">
            <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-slate-400" />
            <input
              type="text"
              placeholder="Search images by filename..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              className="w-full pl-9 pr-4 py-1.5 text-xs bg-slate-950/60 border border-slate-700/60 rounded-lg text-slate-200 placeholder-slate-500 focus:outline-none focus:border-cyan-500/80"
              id="gallery-search-input"
            />
          </div>

          <div className="flex items-center gap-1.5 p-1 bg-slate-950/50 border border-slate-800 rounded-lg">
            {(['all', 'used', 'unused'] as const).map((filter) => (
              <button
                key={filter}
                onClick={() => setUsageFilter(filter)}
                className={`px-3 py-1 text-xs rounded-md transition-colors capitalize ${
                  usageFilter === filter
                    ? 'bg-slate-800 text-cyan-400 font-medium shadow-sm'
                    : 'text-slate-400 hover:text-slate-200'
                }`}
              >
                {filter === 'all' ? 'All Images' : filter === 'used' ? 'Used in Card' : 'Unused'}
              </button>
            ))}
          </div>

          <button
            onClick={() => fetchGallery()}
            disabled={loading}
            className="p-1.5 text-slate-400 hover:text-slate-200 hover:bg-slate-800 rounded-lg transition-colors ml-auto"
            title="Refresh gallery"
          >
            <RefreshCw className={`w-4 h-4 ${loading ? 'animate-spin text-cyan-400' : ''}`} />
          </button>
        </div>

        {/* Gallery Content Area */}
        <div className="flex-1 overflow-y-auto p-6">
          {loading && !data ? (
            <div className="flex flex-col items-center justify-center h-64 text-slate-400 gap-3">
              <Loader2 className="w-8 h-8 animate-spin text-cyan-500" />
              <p className="text-sm">Loading media attachments...</p>
            </div>
          ) : error ? (
            <div className="flex flex-col items-center justify-center h-64 text-rose-400 gap-2">
              <AlertCircle className="w-8 h-8" />
              <p className="text-sm font-medium">{error}</p>
              <button
                onClick={() => fetchGallery()}
                className="mt-2 px-3 py-1 text-xs text-slate-300 bg-slate-800 hover:bg-slate-700 rounded"
              >
                Retry
              </button>
            </div>
          ) : !data?.items || data.items.length === 0 ? (
            <div className="flex flex-col items-center justify-center h-64 text-slate-400 gap-3">
              <Layers className="w-12 h-12 text-slate-600 stroke-[1.5]" />
              <div className="text-center">
                <p className="text-sm font-medium text-slate-300">No images found</p>
                <p className="text-xs text-slate-500 mt-1">
                  {search
                    ? `No media matches "${search}" with usage filter "${usageFilter}".`
                    : 'Upload images to attach them to this Model Card.'}
                </p>
              </div>
            </div>
          ) : (
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-4">
              {data.items.map((item) => {
                const inDraft = isUsedInDraft(item);
                const isBlockedFromDelete = item.in_use || inDraft;

                return (
                  <div
                    key={item.id}
                    className="flex flex-col bg-slate-950/50 border border-slate-800 rounded-lg overflow-hidden hover:border-slate-700 transition-all group"
                  >
                    {/* Image Preview Box */}
                    <div className="relative aspect-video w-full bg-slate-900 flex items-center justify-center overflow-hidden border-b border-slate-800/80">
                      <AuthenticatedMediaImage
                        src={item.content_path}
                        alt={item.original_filename}
                        modelId={modelId}
                        className="w-full h-full object-contain"
                      />

                      {/* Usage Badges */}
                      <div className="absolute top-2 left-2 flex flex-col gap-1">
                        {item.in_use && (
                          <span className="inline-flex items-center gap-1 px-2 py-0.5 text-[10px] font-semibold bg-cyan-950/80 text-cyan-300 border border-cyan-700/50 rounded-full shadow-sm backdrop-blur-sm">
                            <FileCheck className="w-2.5 h-2.5" />
                            <span>Saved Card</span>
                          </span>
                        )}
                        {inDraft && !item.in_use && (
                          <span className="inline-flex items-center gap-1 px-2 py-0.5 text-[10px] font-semibold bg-blue-950/80 text-blue-300 border border-blue-700/50 rounded-full shadow-sm backdrop-blur-sm">
                            <span>In Draft</span>
                          </span>
                        )}
                        {!item.in_use && !inDraft && (
                          <span className="inline-flex items-center gap-1 px-2 py-0.5 text-[10px] font-medium bg-slate-800/80 text-slate-400 border border-slate-700/50 rounded-full shadow-sm backdrop-blur-sm">
                            <span>Unused</span>
                          </span>
                        )}
                      </div>
                    </div>

                    {/* Metadata Details */}
                    <div className="flex flex-col flex-1 p-3 gap-2">
                      <div className="flex items-start justify-between gap-2">
                        <span
                          className="text-xs font-medium text-slate-200 truncate flex-1"
                          title={item.original_filename}
                        >
                          {item.original_filename}
                        </span>
                        <span className="text-[10px] font-mono text-slate-400 uppercase bg-slate-800/80 px-1.5 py-0.5 rounded">
                          {item.content_type.replace('image/', '')}
                        </span>
                      </div>

                      <div className="grid grid-cols-2 text-[11px] text-slate-400 gap-x-2 gap-y-0.5 font-mono">
                        <div>
                          Size: <span className="text-slate-300">{formatBytes(item.size_bytes)}</span>
                        </div>
                        {item.width && item.height ? (
                          <div>
                            Dims: <span className="text-slate-300">{item.width}×{item.height}</span>
                          </div>
                        ) : null}
                      </div>

                      {/* Action buttons */}
                      <div className="flex items-center gap-1.5 mt-auto pt-2 border-t border-slate-800/60">
                        <button
                          onClick={() => handleInsert(item)}
                          className="flex-1 inline-flex items-center justify-center gap-1 py-1 text-xs font-medium text-cyan-400 hover:text-cyan-300 bg-cyan-950/30 hover:bg-cyan-900/40 border border-cyan-800/40 rounded transition-colors"
                          title="Insert Markdown into Model Card"
                        >
                          <Plus className="w-3.5 h-3.5" />
                          <span>Insert</span>
                        </button>

                        <button
                          onClick={() => handleCopyMarkdown(item)}
                          className="p-1.5 text-slate-400 hover:text-slate-200 hover:bg-slate-800 rounded transition-colors"
                          title="Copy Markdown Link"
                        >
                          {copiedId === item.id ? (
                            <Check className="w-3.5 h-3.5 text-emerald-400" />
                          ) : (
                            <Copy className="w-3.5 h-3.5" />
                          )}
                        </button>

                        {canEdit && data.capabilities?.can_delete && (
                          <button
                            onClick={() => setDeleteTarget(item)}
                            disabled={isBlockedFromDelete}
                            className="p-1.5 text-slate-400 hover:text-rose-400 hover:bg-rose-950/30 rounded transition-colors disabled:opacity-30 disabled:hover:text-slate-400 disabled:hover:bg-transparent"
                            title={
                              isBlockedFromDelete
                                ? 'Cannot delete: referenced by saved card or current draft'
                                : 'Delete image attachment'
                            }
                          >
                            <Trash2 className="w-3.5 h-3.5" />
                          </button>
                        )}
                      </div>
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>

        {/* Footer */}
        <div className="flex items-center justify-between px-6 py-3 border-t border-slate-800 bg-slate-900/90 text-xs text-slate-400">
          <span>
            Showing {data?.items?.length || 0} image attachments
          </span>
          <button
            onClick={onClose}
            className="px-4 py-1.5 text-xs text-slate-300 hover:text-white bg-slate-800 hover:bg-slate-700 rounded-lg transition-colors"
          >
            Close
          </button>
        </div>
      </div>

      {/* Delete Confirmation Modal */}
      {deleteTarget && (
        <div className="fixed inset-0 z-60 flex items-center justify-center p-4 bg-slate-950/90 backdrop-blur-sm animate-in fade-in duration-150">
          <div className="w-full max-w-md bg-slate-900 border border-slate-700 rounded-xl p-6 shadow-2xl space-y-4">
            <div className="flex items-center gap-3 text-rose-400">
              <div className="p-2 bg-rose-950/60 border border-rose-800/60 rounded-lg">
                <Trash2 className="w-5 h-5" />
              </div>
              <h3 className="text-base font-semibold text-slate-100">Delete Image Attachment</h3>
            </div>

            <p className="text-xs text-slate-300 leading-relaxed">
              Are you sure you want to permanently delete{' '}
              <strong className="text-white font-mono">{deleteTarget.original_filename}</strong>? This action removes
              the image bytes from storage and cannot be undone.
            </p>

            <div className="flex items-center justify-end gap-2 pt-2">
              <button
                onClick={() => setDeleteTarget(null)}
                disabled={deleting}
                className="px-3 py-1.5 text-xs text-slate-300 hover:text-white bg-slate-800 hover:bg-slate-700 rounded-lg transition-colors"
              >
                Cancel
              </button>
              <button
                onClick={handleConfirmDelete}
                disabled={deleting}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium text-white bg-rose-600 hover:bg-rose-500 rounded-lg transition-colors disabled:opacity-50"
                id="btn-confirm-delete-media"
              >
                {deleting && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
                <span>{deleting ? 'Deleting...' : 'Delete Permanently'}</span>
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
