import React, { useEffect, useState } from 'react';
import { AlertCircle, Loader2 } from 'lucide-react';
import { api } from '../services/api';

interface AuthenticatedMediaImageProps {
  src?: string;
  alt?: string;
  className?: string;
  modelId?: string;
  title?: string;
  onClick?: () => void;
}

const CANONICAL_PATH_REGEX = /^\/api\/v1\/models\/[0-9a-fA-F-]{36}\/(?:media\/[0-9a-fA-F-]{36}\/content|card-images\/[^/?#\s]+)$/;
const PROHIBITED_SCHEME_REGEX = /^(?:https?:|data:|blob:|file:|s3:|ftp:|\/\/)/i;

export const AuthenticatedMediaImage: React.FC<AuthenticatedMediaImageProps> = ({
  src,
  alt = '',
  className = '',
  modelId,
  title,
  onClick,
}) => {
  const [blobUrl, setBlobUrl] = useState<string | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!src || !src.trim()) {
      setLoading(false);
      setError('Empty image source.');
      return;
    }

    const cleanSrc = src.trim();

    // Check for prohibited external, data, or local protocol URLs
    if (PROHIBITED_SCHEME_REGEX.test(cleanSrc)) {
      setLoading(false);
      setError('External, data, or protocol-relative image sources are prohibited.');
      return;
    }

    // Verify canonical path structure
    if (!CANONICAL_PATH_REGEX.test(cleanSrc)) {
      setLoading(false);
      setError('Invalid or unsupported image path.');
      return;
    }

    // Optional cross-model check if modelId prop is supplied
    if (modelId) {
      const match = cleanSrc.match(/\/models\/([0-9a-fA-F-]{36})\//);
      if (match && match[1].toLowerCase() !== modelId.toLowerCase()) {
        setLoading(false);
        setError('Cross-model media references are prohibited.');
        return;
      }
    }

    const controller = new AbortController();
    let currentObjectUrl: string | null = null;

    setLoading(true);
    setError(null);

    api
      .fetchMediaBlob(cleanSrc, controller.signal)
      .then((blob) => {
        currentObjectUrl = URL.createObjectURL(blob);
        setBlobUrl(currentObjectUrl);
        setLoading(false);
      })
      .catch((err: unknown) => {
        if (!controller.signal.aborted) {
          const msg = err instanceof Error ? err.message : 'Failed to load authenticated image';
          setError(msg);
          setLoading(false);
        }
      });

    return () => {
      controller.abort();
      if (currentObjectUrl) {
        URL.revokeObjectURL(currentObjectUrl);
      }
    };
  }, [src, modelId]);

  if (loading) {
    return (
      <span className={`inline-flex items-center justify-center p-4 bg-slate-800/40 rounded border border-slate-700/50 text-slate-400 text-xs gap-2 ${className}`}>
        <Loader2 className="w-4 h-4 animate-spin text-cyan-400" />
        <span>Loading image...</span>
      </span>
    );
  }

  if (error || !blobUrl) {
    return (
      <span
        className={`inline-flex items-center gap-2 p-2 px-3 bg-rose-950/30 border border-rose-800/40 rounded text-rose-300 text-xs ${className}`}
        title={error || 'Unable to display media'}
      >
        <AlertCircle className="w-3.5 h-3.5 text-rose-400 flex-shrink-0" />
        <span className="font-mono truncate max-w-xs">{alt || src || 'Image unavailable'}</span>
        <span className="text-slate-400 text-[10px]">({error || 'Failed to load'})</span>
      </span>
    );
  }

  return (
    <img
      src={blobUrl}
      alt={alt}
      title={title || alt}
      loading="lazy"
      className={className}
      onClick={onClick}
    />
  );
};
