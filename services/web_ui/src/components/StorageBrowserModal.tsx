import { useState, useEffect, useMemo } from 'react';
import {
  Database,
  Folder,
  File,
  FolderUp,
  Search,
  RefreshCw,
  X,
  Check,
  HardDrive,
  Info,
  Loader2,
} from 'lucide-react';
import type { StorageBucketItem, StorageObjectItem } from '../types';
import { api } from '../services/api';

export interface StorageSelection {
  bucket: string;
  key: string;
  size_bytes: number;
}

interface StorageBrowserModalProps {
  isOpen: boolean;
  onClose: () => void;
  onSelect: (selection: StorageSelection) => void;
  initialBucket?: string;
}

function formatBytes(bytes: number): string {
  if (!bytes || bytes === 0) return '0 B';
  const k = 1024;
  const sizes = ['B', 'KB', 'MB', 'GB', 'TB'];
  const i = Math.floor(Math.log(bytes) / Math.log(k));
  return `${parseFloat((bytes / Math.pow(k, i)).toFixed(2))} ${sizes[i]}`;
}

function isDirectory(item: StorageObjectItem): boolean {
  return Boolean(
    item.is_directory ||
    item.is_prefix ||
    item.key.endsWith('/')
  );
}

export function StorageBrowserModal({
  isOpen,
  onClose,
  onSelect,
  initialBucket,
}: StorageBrowserModalProps) {
  const [buckets, setBuckets] = useState<StorageBucketItem[]>([]);
  const [selectedBucket, setSelectedBucket] = useState<string>(initialBucket || '');
  const [currentPrefix, setCurrentPrefix] = useState<string>('');
  const [items, setItems] = useState<StorageObjectItem[]>([]);
  const [selectedObject, setSelectedObject] = useState<StorageObjectItem | null>(null);
  const [searchQuery, setSearchQuery] = useState<string>('');
  const [customPath, setCustomPath] = useState<string>('');

  const [loadingBuckets, setLoadingBuckets] = useState<boolean>(false);
  const [loadingObjects, setLoadingObjects] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);

  // Load buckets on open
  useEffect(() => {
    if (!isOpen) return;
    setLoadingBuckets(true);
    setError(null);
    api.listStorageBuckets()
      .then((res) => {
        setBuckets(res);
        if (res.length > 0) {
          const defaultBucket = initialBucket && res.some((b) => b.name === initialBucket)
            ? initialBucket
            : res[0].name;
          setSelectedBucket(defaultBucket);
        }
      })
      .catch((err) => {
        setError(err?.message || 'Failed to load storage buckets.');
      })
      .finally(() => {
        setLoadingBuckets(false);
      });
  }, [isOpen, initialBucket]);

  // Load objects when bucket or prefix changes
  const loadObjects = () => {
    if (!selectedBucket) return;
    setLoadingObjects(true);
    setError(null);
    setSelectedObject(null);
    api.listStorageObjects(selectedBucket, currentPrefix)
      .then((res) => {
        setItems(res);
      })
      .catch((err) => {
        setError(err?.message || `Failed to list objects in ${selectedBucket}`);
      })
      .finally(() => {
        setLoadingObjects(false);
      });
  };

  useEffect(() => {
    if (!isOpen || !selectedBucket) return;
    loadObjects();
  }, [isOpen, selectedBucket, currentPrefix]);

  // Handle Breadcrumbs
  const breadcrumbs = useMemo(() => {
    if (!currentPrefix) return [];
    const parts = currentPrefix.split('/').filter(Boolean);
    const crumbs: { label: string; prefix: string }[] = [];
    let acc = '';
    for (const part of parts) {
      acc += `${part}/`;
      crumbs.push({ label: part, prefix: acc });
    }
    return crumbs;
  }, [currentPrefix]);

  const handleParentDirectory = () => {
    if (!currentPrefix) return;
    const parts = currentPrefix.split('/').filter(Boolean);
    parts.pop();
    const newPrefix = parts.length > 0 ? `${parts.join('/')}/` : '';
    setCurrentPrefix(newPrefix);
  };

  // Filter items
  const filteredItems = useMemo(() => {
    if (!searchQuery.trim()) return items;
    const q = searchQuery.toLowerCase();
    return items.filter((item) => item.name.toLowerCase().includes(q) || item.key.toLowerCase().includes(q));
  }, [items, searchQuery]);

  const handleItemClick = (item: StorageObjectItem) => {
    if (isDirectory(item)) {
      setCurrentPrefix(item.key.endsWith('/') ? item.key : `${item.key}/`);
    } else {
      setSelectedObject(item);
    }
  };

  const handleItemDoubleClick = (item: StorageObjectItem) => {
    if (isDirectory(item)) {
      setCurrentPrefix(item.key.endsWith('/') ? item.key : `${item.key}/`);
    } else {
      onSelect({
        bucket: selectedBucket,
        key: item.key,
        size_bytes: item.size_bytes,
      });
      onClose();
    }
  };

  const handleConfirmSelection = () => {
    if (!selectedObject || isDirectory(selectedObject)) return;
    onSelect({
      bucket: selectedBucket,
      key: selectedObject.key,
      size_bytes: selectedObject.size_bytes,
    });
    onClose();
  };

  if (!isOpen) return null;

  return (
    <div className="modal-backdrop" onClick={onClose} style={{ zIndex: 1100 }}>
      <div
        className="modal-content storage-browser-modal"
        onClick={(e) => e.stopPropagation()}
        style={{
          maxWidth: '820px',
          width: '90vw',
          maxHeight: '85vh',
          display: 'flex',
          flexDirection: 'column',
        }}
      >
        {/* Header */}
        <div className="modal-header" style={{ padding: '1rem 1.5rem' }}>
          <div className="modal-title-group" style={{ display: 'flex', alignItems: 'center', gap: '0.6rem' }}>
            <Database size={20} className="text-cyan" />
            <div>
              <h3 style={{ margin: 0, fontSize: '1.15rem' }}>Storage Object Browser</h3>
              <p style={{ margin: 0, fontSize: '0.75rem', color: 'var(--text-secondary)' }}>
                Select a model artifact directly from RustFS / S3 object store
              </p>
            </div>
          </div>
          <button className="btn-icon" onClick={onClose} aria-label="Close">
            <X size={18} />
          </button>
        </div>

        {/* Toolbar: Bucket Selection + Search */}
        <div
          style={{
            padding: '0.75rem 1.5rem',
            borderBottom: '1px solid var(--border-subtle)',
            background: 'var(--bg-surface-elevated, #f1f5f9)',
            display: 'flex',
            flexWrap: 'wrap',
            alignItems: 'center',
            gap: '1rem',
            justifyContent: 'space-between',
          }}
        >
          {/* Bucket Dropdown */}
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', minWidth: '240px' }}>
            <span style={{ fontSize: '0.8rem', color: 'var(--text-secondary)', fontWeight: 500 }}>
              Bucket:
            </span>
            <select
              className="input-field"
              style={{ padding: '0.4rem 0.8rem', fontSize: '0.85rem', width: 'auto', flex: 1 }}
              value={selectedBucket}
              onChange={(e) => {
                setSelectedBucket(e.target.value);
                setCurrentPrefix('');
              }}
              disabled={loadingBuckets || buckets.length === 0}
            >
              {buckets.map((b) => (
                <option key={b.name} value={b.name}>
                  {b.name}
                </option>
              ))}
            </select>
            <button
              className="btn-icon"
              onClick={loadObjects}
              disabled={loadingObjects}
              title="Refresh objects"
              style={{ width: 32, height: 32 }}
            >
              <RefreshCw size={14} className={loadingObjects ? 'spin' : ''} />
            </button>
          </div>

          {/* Quick Search */}
          <div style={{ position: 'relative', minWidth: '220px', flex: 1 }}>
            <Search
              size={14}
              style={{
                position: 'absolute',
                left: 10,
                top: '50%',
                transform: 'translateY(-50%)',
                color: 'var(--text-muted)',
              }}
            />
            <input
              type="text"
              className="input-field"
              placeholder="Filter current directory..."
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              style={{ paddingLeft: '2rem', paddingRight: '0.75rem', fontSize: '0.8rem', height: 34 }}
            />
          </div>
        </div>

        {/* Breadcrumb Navigation Bar */}
        <div
          style={{
            padding: '0.5rem 1.5rem',
            background: 'rgba(10, 15, 28, 0.6)',
            borderBottom: '1px solid var(--border-subtle)',
            display: 'flex',
            alignItems: 'center',
            gap: '0.35rem',
            fontSize: '0.8rem',
            overflowX: 'auto',
            whiteSpace: 'nowrap',
          }}
        >
          {currentPrefix && (
            <button
              className="btn-icon-tiny"
              onClick={handleParentDirectory}
              title="Up one folder level"
              style={{ marginRight: '0.25rem' }}
            >
              <FolderUp size={14} />
            </button>
          )}

          <button
            onClick={() => setCurrentPrefix('')}
            style={{
              background: 'none',
              border: 'none',
              cursor: 'pointer',
              color: currentPrefix === '' ? 'var(--accent-cyan)' : 'var(--text-secondary)',
              fontWeight: 600,
              padding: '2px 6px',
              borderRadius: '4px',
            }}
          >
            s3://{selectedBucket}/
          </button>

          {breadcrumbs.map((crumb, idx) => (
            <span key={crumb.prefix} style={{ display: 'flex', alignItems: 'center', gap: '0.35rem' }}>
              <span style={{ color: 'var(--text-dim)' }}>/</span>
              <button
                onClick={() => setCurrentPrefix(crumb.prefix)}
                style={{
                  background: 'none',
                  border: 'none',
                  cursor: 'pointer',
                  color:
                    idx === breadcrumbs.length - 1
                      ? 'var(--accent-cyan)'
                      : 'var(--text-secondary)',
                  fontWeight: idx === breadcrumbs.length - 1 ? 600 : 400,
                  padding: '2px 6px',
                  borderRadius: '4px',
                }}
              >
                {crumb.label}
              </button>
            </span>
          ))}
        </div>

        {/* Main Content: Directory List */}
        <div
          style={{
            flex: 1,
            overflowY: 'auto',
            minHeight: '280px',
            maxHeight: '400px',
            padding: '0.5rem',
          }}
        >
          {error && (
            <div
              style={{
                margin: '1rem',
                padding: '0.75rem 1rem',
                background: 'rgba(244, 63, 94, 0.1)',
                border: '1px solid rgba(244, 63, 94, 0.3)',
                borderRadius: '8px',
                color: 'var(--accent-rose)',
                fontSize: '0.85rem',
              }}
            >
              {error}
            </div>
          )}

          {loadingObjects ? (
            <div style={{ padding: '3rem 1rem', textAlign: 'center', color: 'var(--text-secondary)' }}>
              <Loader2 size={24} className="spin" style={{ margin: '0 auto 0.5rem auto', color: 'var(--accent-cyan)' }} />
              <p style={{ fontSize: '0.85rem' }}>Listing storage objects...</p>
            </div>
          ) : filteredItems.length === 0 ? (
            <div style={{ padding: '2.5rem 1rem', textAlign: 'center', color: 'var(--text-muted)' }}>
              <Folder size={36} style={{ margin: '0 auto 0.5rem auto', opacity: 0.4 }} />
              <p style={{ fontSize: '0.95rem', fontWeight: 600, color: 'var(--text-primary)', marginBottom: '0.35rem' }}>
                This directory is empty or no matching files found.
              </p>
              <p style={{ fontSize: '0.82rem', color: 'var(--text-secondary)', maxWidth: '480px', margin: '0 auto 1.25rem auto' }}>
                No artifacts exist yet in <code style={{ color: 'var(--accent-cyan)' }}>s3://{selectedBucket}/{currentPrefix}</code>.
                You can specify an artifact key or sub-path directly below:
              </p>
            </div>
          ) : (
            <table
              className="data-table"
              style={{ width: '100%', fontSize: '0.85rem', borderCollapse: 'collapse' }}
            >
              <thead>
                <tr style={{ borderBottom: '1px solid var(--border-subtle)', textAlign: 'left', color: 'var(--text-muted)' }}>
                  <th style={{ padding: '0.5rem 0.75rem' }}>Name</th>
                  <th style={{ padding: '0.5rem 0.75rem', width: '120px' }}>Size</th>
                  <th style={{ padding: '0.5rem 0.75rem', width: '160px' }}>Last Modified</th>
                </tr>
              </thead>
              <tbody>
                {filteredItems.map((item) => {
                  const isSelected = selectedObject?.key === item.key;
                  const isDir = isDirectory(item);
                  return (
                    <tr
                      key={item.key}
                      onClick={() => handleItemClick(item)}
                      onDoubleClick={() => handleItemDoubleClick(item)}
                      style={{
                        cursor: 'pointer',
                        background: isSelected
                          ? 'rgba(6, 182, 212, 0.15)'
                          : 'transparent',
                        borderBottom: '1px solid rgba(255, 255, 255, 0.03)',
                        transition: 'background 120ms ease',
                      }}
                      className={isSelected ? 'active-row' : ''}
                    >
                      <td style={{ padding: '0.6rem 0.75rem' }}>
                        <div style={{ display: 'flex', alignItems: 'center', gap: '0.6rem' }}>
                          {isDir ? (
                            <Folder size={16} className="text-cyan" />
                          ) : (
                            <File size={16} className="text-muted" />
                          )}
                          <span
                            style={{
                              fontWeight: isDir ? 600 : 400,
                              color: isDir
                                ? 'var(--text-primary)'
                                : isSelected
                                ? 'var(--accent-cyan)'
                                : 'var(--text-primary)',
                            }}
                          >
                            {item.name}
                          </span>
                        </div>
                      </td>
                      <td style={{ padding: '0.6rem 0.75rem', color: 'var(--text-secondary)' }}>
                        {isDir ? '—' : formatBytes(item.size_bytes)}
                      </td>
                      <td style={{ padding: '0.6rem 0.75rem', color: 'var(--text-dim)', fontSize: '0.8rem' }}>
                        {item.last_modified ? new Date(item.last_modified).toLocaleString() : '—'}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          )}
        </div>

        {/* Selected File Details Banner */}
        {selectedObject && !isDirectory(selectedObject) && (
          <div
            style={{
              padding: '0.8rem 1.5rem',
              background: 'rgba(6, 182, 212, 0.08)',
              borderTop: '1px solid rgba(6, 182, 212, 0.25)',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'space-between',
              gap: '1rem',
            }}
          >
            <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem', minWidth: 0 }}>
              <HardDrive size={22} className="text-cyan" style={{ flexShrink: 0 }} />
              <div style={{ minWidth: 0 }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
                  <span style={{ fontWeight: 600, fontSize: '0.88rem', color: 'var(--text-primary)' }}>
                    {selectedObject.name}
                  </span>
                  <span
                    className="badge badge-draft"
                    style={{ fontSize: '0.7rem', padding: '1px 6px' }}
                  >
                    {formatBytes(selectedObject.size_bytes)}
                  </span>
                </div>
                <div
                  style={{
                    fontSize: '0.75rem',
                    color: 'var(--text-secondary)',
                    fontFamily: 'var(--font-mono)',
                    overflow: 'hidden',
                    textOverflow: 'ellipsis',
                    whiteSpace: 'nowrap',
                  }}
                >
                  s3://{selectedBucket}/{selectedObject.key}
                </div>
              </div>
            </div>

            <div style={{ display: 'flex', alignItems: 'center', gap: '0.35rem', color: 'var(--accent-emerald)', fontSize: '0.75rem', flexShrink: 0 }}>
              <Info size={14} />
              <span>SHA-256 will be calculated automatically</span>
            </div>
          </div>
        )}

        {/* Manual Custom Path Specification Toolbar */}
        <div
          style={{
            padding: '0.75rem 1.5rem',
            background: 'var(--bg-surface-elevated, #f1f5f9)',
            borderTop: '1px solid var(--border-subtle)',
            display: 'flex',
            alignItems: 'center',
            gap: '0.75rem',
            flexWrap: 'wrap',
          }}
        >
          <span style={{ fontSize: '0.82rem', color: 'var(--text-secondary)', fontWeight: 500 }}>
            Specify Object Path / Key:
          </span>
          <div style={{ display: 'flex', flex: 1, minWidth: '240px', gap: '0.5rem' }}>
            <input
              type="text"
              className="input-field font-mono"
              style={{ flex: 1, fontSize: '0.82rem', padding: '0.4rem 0.75rem' }}
              placeholder={currentPrefix ? `${currentPrefix}model.safetensors` : "e.g. model-name/0.1.0-base/model.safetensors"}
              value={customPath}
              onChange={(e) => setCustomPath(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === 'Enter') {
                  e.preventDefault();
                  const targetKey = customPath.trim() || currentPrefix.replace(/\/$/, '');
                  if (targetKey) {
                    onSelect({
                      bucket: selectedBucket,
                      key: targetKey,
                      size_bytes: 350000000,
                    });
                    onClose();
                  }
                }
              }}
            />
            <button
              type="button"
              className="btn btn-secondary"
              style={{ fontSize: '0.82rem', whiteSpace: 'nowrap' }}
              disabled={!customPath.trim() && !currentPrefix}
              onClick={() => {
                const targetKey = customPath.trim() || currentPrefix.replace(/\/$/, '');
                if (targetKey) {
                  onSelect({
                    bucket: selectedBucket,
                    key: targetKey,
                    size_bytes: 350000000,
                  });
                  onClose();
                }
              }}
            >
              Use Custom Path
            </button>
          </div>
        </div>

        {/* Footer */}
        <div className="modal-footer" style={{ padding: '0.9rem 1.5rem' }}>
          <button type="button" className="btn btn-secondary" onClick={onClose}>
            Cancel
          </button>
          <button
            type="button"
            className="btn btn-primary"
            onClick={() => {
              if (selectedObject && !isDirectory(selectedObject)) {
                handleConfirmSelection();
              } else if (customPath.trim() || currentPrefix) {
                const targetKey = customPath.trim() || currentPrefix.replace(/\/$/, '');
                if (targetKey) {
                  onSelect({
                    bucket: selectedBucket,
                    key: targetKey,
                    size_bytes: 350000000,
                  });
                  onClose();
                }
              }
            }}
            disabled={(!selectedObject || isDirectory(selectedObject)) && !customPath.trim() && !currentPrefix}
            style={{ display: 'flex', alignItems: 'center', gap: '0.4rem' }}
          >
            <Check size={16} />
            <span>Select Artifact</span>
          </button>
        </div>
      </div>
    </div>
  );
}
