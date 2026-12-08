import React, { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import { Cpu, X, AlertCircle, CheckCircle2, Loader2, RefreshCw, Settings } from 'lucide-react';
import type { Model, ArchitectureFamilyItem, FrameworkTaxonomyItem } from '../types';
import { api } from '../services/api';

export interface EditArchitectureModalProps {
  isOpen: boolean;
  model: Model | null;
  onClose: () => void;
  onSuccess: (updatedModel: Model) => void;
}

const PRESET_ARCHITECTURE_FAMILIES = [
  'TrOCR',
  'Vision Transformer',
  'VisionEncoderDecoderModel',
  'LayoutLM',
  'LayoutLMv2',
  'LayoutLMv3',
  'YOLO',
  'DETR',
  'RT-DETR',
  'DINO',
  'DiT',
  'CNN',
  'Transformer',
  'CRNN',
  'Whisper',
  'LLaMA',
  'BERT',
];

export function EditArchitectureModal({
  isOpen,
  model,
  onClose,
  onSuccess,
}: EditArchitectureModalProps) {
  const navigate = useNavigate();
  const [liveFamilies, setLiveFamilies] = useState<ArchitectureFamilyItem[]>([]);
  const [liveFrameworks, setLiveFrameworks] = useState<FrameworkTaxonomyItem[]>([]);
  const [selectedFamily, setSelectedFamily] = useState<string>('Transformer');
  const [isCustomFamily, setIsCustomFamily] = useState<boolean>(false);
  const [customFamily, setCustomFamily] = useState<string>('');
  const [architectureClass, setArchitectureClass] = useState<string>('');
  const [modelVariant, setModelVariant] = useState<string>('');
  const [framework, setFramework] = useState<string>('PyTorch');

  const [isSubmitting, setIsSubmitting] = useState<boolean>(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [successMessage, setSuccessMessage] = useState<string | null>(null);

  useEffect(() => {
    if (isOpen) {
      api.getArchitectureFamilies(false)
        .then((fams) => setLiveFamilies(fams))
        .catch(() => {});
      api.getFrameworks(false)
        .then((fws) => setLiveFrameworks(fws))
        .catch(() => {});
    }
  }, [isOpen]);

  useEffect(() => {
    if (!model || !isOpen) return;
    let active = true;
    Promise.resolve().then(() => {
      if (!active) return;
      const currentFamily = model.architecture_family || model.architecture || 'Transformer';
      const isKnownPreset = PRESET_ARCHITECTURE_FAMILIES.includes(currentFamily);

      if (isKnownPreset) {
        setSelectedFamily(currentFamily);
        setIsCustomFamily(false);
        setCustomFamily('');
      } else {
        setSelectedFamily('__CUSTOM__');
        setIsCustomFamily(true);
        setCustomFamily(currentFamily);
      }

      setArchitectureClass(model.architecture_class || '');
      setModelVariant(model.model_variant || '');
      setFramework(model.framework || 'PyTorch');
      setErrorMessage(null);
      setSuccessMessage(null);
      setIsSubmitting(false);
    });
    return () => {
      active = false;
    };
  }, [model, isOpen]);

  if (!isOpen || !model) return null;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const finalFamily = isCustomFamily ? customFamily.trim() : selectedFamily.trim();

    if (!finalFamily) {
      setErrorMessage('Architecture Family cannot be empty.');
      return;
    }

    setIsSubmitting(true);
    setErrorMessage(null);
    setSuccessMessage(null);

    try {
      const updated = await api.updateModel(model.id, {
        architecture_family: finalFamily,
        architecture_class: architectureClass.trim() || null,
        model_variant: modelVariant.trim() || null,
        framework: framework.trim() || undefined,
      });

      setSuccessMessage('Architecture specification updated successfully.');
      onSuccess(updated);
      setTimeout(() => {
        onClose();
        setSuccessMessage(null);
      }, 700);
    } catch (err: any) {
      setErrorMessage(err?.message || 'Failed to update architecture specification.');
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div
        className="modal-content"
        onClick={(e) => e.stopPropagation()}
        style={{ maxWidth: '560px', width: '100%', maxHeight: '90vh', display: 'flex', flexDirection: 'column' }}
      >
        <div className="modal-header">
          <div className="modal-title-group">
            <Cpu size={20} className="text-cyan" />
            <h3 style={{ margin: 0, fontSize: '1.15rem' }}>Edit Architecture Specification</h3>
          </div>
          <button
            type="button"
            className="btn-icon"
            onClick={onClose}
            aria-label="Close modal"
            id="btn-close-edit-arch-modal"
          >
            <X size={18} />
          </button>
        </div>

        <form onSubmit={handleSubmit} style={{ display: 'flex', flexDirection: 'column', flex: 1, minHeight: 0 }}>
          <div className="modal-body" style={{ overflowY: 'auto', flex: 1, display: 'flex', flexDirection: 'column', gap: '1.1rem' }}>
            {/* Model Target Identity Banner */}
            <div
              style={{
                padding: '0.75rem 1rem',
                background: 'rgba(56, 189, 248, 0.08)',
                border: '1px solid rgba(56, 189, 248, 0.2)',
                borderRadius: 'var(--radius-md, 8px)',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'space-between',
              }}
            >
              <div>
                <span style={{ fontSize: '0.72rem', color: '#94a3b8', textTransform: 'uppercase', fontWeight: 600, display: 'block' }}>
                  Target Model
                </span>
                <span style={{ fontSize: '0.95rem', fontWeight: 700, color: 'var(--text-primary)' }}>
                  {model.name}
                </span>
              </div>
              <div style={{ display: 'flex', alignItems: 'center', gap: '0.4rem' }}>
                <span className="badge badge-framework" style={{ fontSize: '0.72rem' }}>
                  {model.framework}
                </span>
                <span className="badge-arch-pill" style={{ fontSize: '0.72rem' }}>
                  {model.architecture_family || model.architecture}
                </span>
              </div>
            </div>

            {/* Error Notification */}
            {errorMessage && (
              <div
                style={{
                  padding: '0.7rem 0.9rem',
                  background: 'rgba(244, 63, 94, 0.12)',
                  border: '1px solid rgba(244, 63, 94, 0.35)',
                  borderRadius: 'var(--radius-md, 8px)',
                  color: 'var(--accent-rose, #f43f5e)',
                  fontSize: '0.85rem',
                  display: 'flex',
                  alignItems: 'center',
                  gap: '0.5rem',
                }}
              >
                <AlertCircle size={16} style={{ flexShrink: 0 }} />
                <span>{errorMessage}</span>
              </div>
            )}

            {/* Success Notification */}
            {successMessage && (
              <div
                style={{
                  padding: '0.7rem 0.9rem',
                  background: 'rgba(52, 211, 153, 0.12)',
                  border: '1px solid rgba(52, 211, 153, 0.35)',
                  borderRadius: 'var(--radius-md, 8px)',
                  color: 'var(--accent-emerald, #34d399)',
                  fontSize: '0.85rem',
                  display: 'flex',
                  alignItems: 'center',
                  gap: '0.5rem',
                }}
              >
                <CheckCircle2 size={16} style={{ flexShrink: 0 }} />
                <span>{successMessage}</span>
              </div>
            )}

            {/* Field: Architecture Family */}
            <div className="form-group">
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '0.35rem' }}>
                <label className="form-label" htmlFor="select-arch-family" style={{ margin: 0 }}>
                  Architecture Family <span className="required-star">*</span>
                </label>
                <div style={{ display: 'flex', alignItems: 'center', gap: '0.4rem' }}>
                  {isCustomFamily && (
                    <button
                      type="button"
                      className="btn btn-secondary btn-sm"
                      style={{ fontSize: '0.72rem', padding: '0.15rem 0.45rem', height: 'auto' }}
                      onClick={() => {
                        setIsCustomFamily(false);
                        setSelectedFamily('Transformer');
                      }}
                    >
                      Select from presets
                    </button>
                  )}
                  <button
                    type="button"
                    className="btn btn-secondary btn-sm"
                    style={{ fontSize: '0.72rem', padding: '0.15rem 0.45rem', height: 'auto', display: 'flex', alignItems: 'center', gap: '0.25rem' }}
                    onClick={() => {
                      onClose();
                      navigate('/admin?tab=architectures');
                    }}
                    title="Open full Architecture Families CRUD manager"
                  >
                    <Settings size={11} />
                    <span>Manage Taxonomies</span>
                  </button>
                </div>
              </div>

              {!isCustomFamily ? (
                <select
                  id="select-arch-family"
                  className="select-field"
                  value={selectedFamily}
                  onChange={(e) => {
                    if (e.target.value === '__CUSTOM__') {
                      setIsCustomFamily(true);
                      setCustomFamily('');
                    } else {
                      setSelectedFamily(e.target.value);
                    }
                  }}
                  required
                >
                  <optgroup label="Standard Architectural Families">
                    {Array.from(new Set([
                      ...PRESET_ARCHITECTURE_FAMILIES,
                      ...liveFamilies.map((f) => f.name),
                    ])).map((fam) => (
                      <option key={fam} value={fam}>
                        {fam}
                      </option>
                    ))}
                  </optgroup>
                  <optgroup label="Custom Option">
                    <option value="__CUSTOM__">+ Custom Architecture Family...</option>
                  </optgroup>
                </select>
              ) : (
                <div style={{ display: 'flex', gap: '0.5rem' }}>
                  <input
                    type="text"
                    id="input-custom-arch-family"
                    className="input-field"
                    placeholder="e.g. VisionEncoderDecoderModel, Whisper, ConvNeXt"
                    value={customFamily}
                    onChange={(e) => setCustomFamily(e.target.value)}
                    required
                    autoFocus
                  />
                </div>
              )}
              <span style={{ fontSize: '0.75rem', color: '#64748b', marginTop: '0.2rem' }}>
                Governs algorithmic classification, training script templates, and benchmark compatibility.
              </span>
            </div>

            {/* Field: Architecture Class */}
            <div className="form-group">
              <label className="form-label" htmlFor="input-arch-class">
                Architecture Class (Optional)
              </label>
              <input
                type="text"
                id="input-arch-class"
                className="input-field font-mono"
                placeholder="e.g. VisionEncoderDecoderModel, TrOCRForCTC, YOLOv8x"
                value={architectureClass}
                onChange={(e) => setArchitectureClass(e.target.value)}
              />
              <span style={{ fontSize: '0.75rem', color: '#64748b', marginTop: '0.2rem' }}>
                Specific Python/HuggingFace model class used for loading weights and runtime execution.
              </span>
            </div>

            {/* Field: Model Variant */}
            <div className="form-group">
              <label className="form-label" htmlFor="input-model-variant">
                Model Variant (Optional)
              </label>
              <input
                type="text"
                id="input-model-variant"
                className="input-field font-mono"
                placeholder="e.g. Base, Large, Small, v1.0, 350M"
                value={modelVariant}
                onChange={(e) => setModelVariant(e.target.value)}
              />
              <span style={{ fontSize: '0.75rem', color: '#64748b', marginTop: '0.2rem' }}>
                Variant or capacity scale identifier within the architecture family.
              </span>
            </div>

            {/* Field: Framework */}
            <div className="form-group">
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '0.35rem' }}>
                <label className="form-label" htmlFor="select-framework" style={{ margin: 0 }}>
                  Framework
                </label>
                <button
                  type="button"
                  className="btn btn-secondary btn-sm"
                  style={{ fontSize: '0.72rem', padding: '0.15rem 0.45rem', height: 'auto', display: 'flex', alignItems: 'center', gap: '0.25rem' }}
                  onClick={() => {
                    onClose();
                    navigate('/admin?tab=frameworks');
                  }}
                  title="Open ML Frameworks manager"
                >
                  <Settings size={11} />
                  <span>Manage Frameworks</span>
                </button>
              </div>
              <select
                id="select-framework"
                className="select-field"
                value={framework}
                onChange={(e) => setFramework(e.target.value)}
              >
                {liveFrameworks.length > 0 ? (
                  liveFrameworks.map((fw) => (
                    <option key={fw.id} value={fw.name}>
                      {fw.name}
                    </option>
                  ))
                ) : (
                  <>
                    <option value="PyTorch">PyTorch</option>
                    <option value="HuggingFace">HuggingFace</option>
                    <option value="ONNX">ONNX</option>
                    <option value="TensorFlow">TensorFlow</option>
                    <option value="JAX">JAX</option>
                    <option value="vLLM">vLLM</option>
                  </>
                )}
              </select>
            </div>
          </div>

          <div className="modal-footer" style={{ display: 'flex', justifyContent: 'flex-end', gap: '0.6rem', padding: '1rem' }}>
            <button
              type="button"
              className="btn btn-secondary"
              onClick={onClose}
              disabled={isSubmitting}
              id="btn-cancel-edit-arch"
            >
              Cancel
            </button>
            <button
              type="submit"
              className="btn btn-primary"
              disabled={isSubmitting}
              id="btn-save-edit-arch"
              style={{ minWidth: '140px', justifyContent: 'center' }}
            >
              {isSubmitting ? (
                <>
                  <Loader2 size={15} className="animate-spin" />
                  <span>Saving...</span>
                </>
              ) : (
                <>
                  <RefreshCw size={15} />
                  <span>Save Architecture</span>
                </>
              )}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
