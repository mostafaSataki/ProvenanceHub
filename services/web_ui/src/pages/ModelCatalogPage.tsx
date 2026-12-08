import { useState, useEffect, useMemo, useRef } from 'react';
import type { FormEvent } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  Layers,
  Plus,
  Search,
  Grid,
  List,
  Sparkles,
  X,
  Code2,
  Globe,
  FileText,
  Tag,
  Boxes,
  Volume2,
  RotateCcw,
  SlidersHorizontal,
  Shuffle,
  ImageIcon,
  Video,
  PenTool,
  Cpu,
  Flame,
  Check,
  Zap,
  Type,
  Activity,
  ChevronRight,
  ChevronDown,
  FolderPlus,
  Edit2,
} from 'lucide-react';
import type { Model, ModelCreatePayload, CatalogStats, Project, TaskTypeItem } from '../types';
import { useCalendar } from '../context/CalendarContext';
import { CreateProjectModal } from '../components/CreateProjectModal';
import { EditArchitectureModal } from '../components/EditArchitectureModal';
import { api } from '../services/api';

interface ModelCatalogPageProps {
  onSelectModel: (model: Model) => void;
  externalSearch?: string;
}

// --------------------------------------------------------------------------
// Hugging Face Specific Taxonomy Configuration
// --------------------------------------------------------------------------

interface TaskPillDef {
  id: string;
  label: string;
  category: 'multimodal' | 'nlp' | 'vision' | 'audio' | 'code';
  iconType: string;
}

const PRIMARY_TASKS: TaskPillDef[] = [
  { id: 'text-generation', label: 'Text Generation', category: 'nlp', iconType: 'text' },
  { id: 'ocr', label: 'Optical Character Recognition (OCR)', category: 'vision', iconType: 'image-text' },
  { id: 'image-text-to-text', label: 'Image-Text-to-Text', category: 'multimodal', iconType: 'image-text' },
  { id: 'object-detection', label: 'Object Detection', category: 'vision', iconType: 'image' },
  { id: 'image-classification', label: 'Image Classification', category: 'vision', iconType: 'image' },
  { id: 'image-to-text', label: 'Image-to-Text', category: 'vision', iconType: 'image' },
  { id: 'text-to-image', label: 'Text-to-Image', category: 'vision', iconType: 'pen' },
  { id: 'speech-recognition', label: 'Speech Recognition (ASR)', category: 'audio', iconType: 'audio' },
];

const EXTENDED_TASKS: TaskPillDef[] = [
  { id: 'handwriting-recognition', label: 'Handwriting Recognition (HTR)', category: 'vision', iconType: 'pen' },
  { id: 'document-layout-analysis', label: 'Document Layout Analysis', category: 'vision', iconType: 'image' },
  { id: 'table-extraction', label: 'Table Extraction', category: 'vision', iconType: 'image-text' },
  { id: 'document-question-answering', label: 'DocVQA & Understanding', category: 'multimodal', iconType: 'image-text' },
  { id: 'image-segmentation', label: 'Image Segmentation', category: 'vision', iconType: 'image' },
  { id: 'image-to-image', label: 'Image-to-Image', category: 'vision', iconType: 'image-swap' },
  { id: 'text-to-video', label: 'Text-to-Video', category: 'vision', iconType: 'video' },
  { id: 'text-to-speech', label: 'Text-to-Speech', category: 'audio', iconType: 'audio' },
  { id: 'any-to-any', label: 'Any-to-Any', category: 'multimodal', iconType: 'shuffle' },
  { id: 'reasoning', label: 'Reasoning & Math', category: 'nlp', iconType: 'text' },
  { id: 'code-generation', label: 'Code Generation', category: 'code', iconType: 'code' },
  { id: 'feature-extraction', label: 'Feature Extraction', category: 'nlp', iconType: 'text' },
  { id: 'text-classification', label: 'Text Classification', category: 'nlp', iconType: 'text' },
  { id: 'translation', label: 'Translation', category: 'nlp', iconType: 'text' },
  { id: 'summarization', label: 'Summarization', category: 'nlp', iconType: 'text' },
];

const ALL_ARCHITECTURE_FAMILIES = [
  'YOLO',
  'DETR',
  'RT-DETR',
  'DINO',
  'LayoutLM',
  'LayoutLMv2',
  'LayoutLMv3',
  'DiT',
  'CNN',
  'Transformer',
  'Vision Transformer',
  'CRNN',
  'TrOCR',
];

const TASK_FAMILY_PRIORITIES: Record<string, string[]> = {
  'document-layout-analysis': [
    'YOLO',
    'DETR',
    'RT-DETR',
    'DINO',
    'LayoutLM',
    'LayoutLMv2',
    'LayoutLMv3',
    'DiT',
    'CNN',
    'Transformer',
  ],
  'ocr': ['TrOCR', 'CRNN', 'Vision Transformer', 'Transformer', 'CNN'],
  'handwriting-recognition': ['TrOCR', 'CRNN', 'Vision Transformer', 'CNN'],
  'table-extraction': ['LayoutLMv3', 'DETR', 'YOLO', 'Transformer'],
  'visual-information-extraction': ['LayoutLMv3', 'LayoutLMv2', 'LayoutLM', 'Transformer'],
  'object-detection': ['YOLO', 'DETR', 'RT-DETR', 'DINO', 'CNN', 'Vision Transformer'],
  'image-segmentation': ['YOLO', 'DETR', 'Vision Transformer'],
  'image-text-to-text': ['Vision Transformer', 'Transformer'],
  'text-generation': ['Transformer', 'CNN'],
  'code-generation': ['Transformer'],
  'reasoning': ['Transformer'],
};

interface LibraryPillDef {
  id: string;
  label: string;
  brandColor: string;
  iconType: 'pytorch' | 'tensorflow' | 'jax' | 'transformers' | 'diffusers' | 'gguf' | 'mlx' | 'transformersjs' | 'safetensors' | 'onnx' | 'vllm' | 'generic';
}

const PRIMARY_LIBRARIES: LibraryPillDef[] = [
  { id: 'PyTorch', label: 'PyTorch', brandColor: '#EE4C2C', iconType: 'pytorch' },
  { id: 'TensorFlow', label: 'TensorFlow', brandColor: '#FF6F00', iconType: 'tensorflow' },
  { id: 'JAX', label: 'JAX', brandColor: '#8C52FF', iconType: 'jax' },
  { id: 'Transformers', label: 'Transformers', brandColor: '#FFD21E', iconType: 'transformers' },
  { id: 'Diffusers', label: 'Diffusers', brandColor: '#EC4899', iconType: 'diffusers' },
  { id: 'GGUF', label: 'GGUF', brandColor: '#06B6D4', iconType: 'gguf' },
  { id: 'MLX', label: 'MLX', brandColor: '#A3E635', iconType: 'mlx' },
  { id: 'Transformers.js', label: 'Transformers.js', brandColor: '#F59E0B', iconType: 'transformersjs' },
  { id: 'Safetensors', label: 'Safetensors', brandColor: '#38BDF8', iconType: 'safetensors' },
];

const EXTENDED_LIBRARIES: LibraryPillDef[] = [
  { id: 'ONNX', label: 'ONNX', brandColor: '#005CED', iconType: 'onnx' },
  { id: 'vLLM', label: 'vLLM', brandColor: '#06B6D4', iconType: 'vllm' },
  { id: 'TensorRT-LLM', label: 'TensorRT-LLM', brandColor: '#76B900', iconType: 'generic' },
  { id: 'SGLang', label: 'SGLang', brandColor: '#6366F1', iconType: 'generic' },
  { id: 'TGI', label: 'Text Generation Inference', brandColor: '#F43F5E', iconType: 'generic' },
];

// Parameter Scale Steps: < 1B, 6B, 12B, 32B, 128B, > 500B
const PARAM_STEPS = ['< 1B', '6B', '12B', '32B', '128B', '> 500B'];

const STANDARD_LANGUAGES = [
  { id: 'fa', label: 'Persian' },
  { id: 'en', label: 'English' },
  { id: 'bilingual', label: 'Bilingual (FA/EN)' },
  { id: 'ar', label: 'Arabic' },
  { id: 'multilingual', label: 'Multilingual' },
];

const STANDARD_LICENSES = [
  { id: 'Apache-2.0', label: 'Apache-2.0' },
  { id: 'MIT', label: 'MIT' },
  { id: 'Llama-3-Community', label: 'Llama-3-Community' },
  { id: 'Sovereign-Proprietary', label: 'Sovereign-Proprietary' },
  { id: 'DeepSeek-License', label: 'DeepSeek-License' },
  { id: 'OpenRAIL', label: 'OpenRAIL' },
];

// --------------------------------------------------------------------------
// Hugging Face Card Helpers & Metadata Utilities
// --------------------------------------------------------------------------

function TaskMetaIcon({ taskType }: { taskType?: string | null }) {
  const t = (taskType || 'text-generation').toLowerCase();
  if (t.includes('text-generation') || t.includes('nlp')) {
    return <Type size={12} style={{ color: '#ef4444' }} />;
  }
  if (t.includes('image-to-text') || t.includes('ocr')) {
    return <FileText size={12} style={{ color: '#059669' }} />;
  }
  if (t.includes('image') || t.includes('vision') || t.includes('diffusion')) {
    return <ImageIcon size={12} style={{ color: '#10b981' }} />;
  }
  if (t.includes('speech') || t.includes('audio') || t.includes('voice')) {
    return <Volume2 size={12} style={{ color: '#a855f7' }} />;
  }
  if (t.includes('video')) {
    return <Video size={12} style={{ color: '#6366f1' }} />;
  }
  if (t.includes('time') || t.includes('forecast')) {
    return <Activity size={12} style={{ color: '#f97316' }} />;
  }
  return <Layers size={12} style={{ color: '#38bdf8' }} />;
}

function formatTaskLabel(taskType?: string | null): string {
  if (!taskType) return 'Text Generation';
  const map: Record<string, string> = {
    'text-generation': 'Text Generation',
    'feature-extraction': 'Feature Extraction',
    'text-to-image': 'Text-to-Image',
    'image-to-text': 'Image-to-Text',
    'image-to-image': 'Image-to-Image',
    'text-to-video': 'Text-to-Video',
    'speech-recognition': 'Text-to-Speech',
    'time-series': 'Time Series Forecasting',
    'sentence-similarity': 'Sentence Similarity',
  };
  return map[taskType.toLowerCase()] || taskType.split('-').map(s => s.charAt(0).toUpperCase() + s.slice(1)).join(' ');
}



function getModelOrgAvatar(name: string) {
  const lower = name.toLowerCase();
  if (lower.includes('qwen')) {
    return (
      <span style={{ width: 18, height: 18, borderRadius: '50%', background: '#0284c7', display: 'inline-flex', alignItems: 'center', justifyContent: 'center', fontSize: '10px', color: '#fff' }}>
        ◎
      </span>
    );
  }
  if (lower.includes('deepseek')) {
    return (
      <span style={{ width: 18, height: 18, borderRadius: '50%', background: '#2563eb', display: 'inline-flex', alignItems: 'center', justifyContent: 'center', fontSize: '10px', color: '#fff' }}>
        🐳
      </span>
    );
  }
  if (lower.includes('google')) {
    return (
      <span style={{ width: 18, height: 18, borderRadius: '4px', background: '#ffffff', display: 'inline-flex', alignItems: 'center', justifyContent: 'center', fontSize: '11px', fontWeight: 800, color: '#ea4335' }}>
        G
      </span>
    );
  }
  if (lower.includes('openbmb') || lower.includes('minimax')) {
    return (
      <span style={{ width: 18, height: 18, borderRadius: '4px', background: '#dc2626', display: 'inline-flex', alignItems: 'center', justifyContent: 'center', fontSize: '10px', color: '#fff' }}>
        ■
      </span>
    );
  }
  if (lower.includes('unsloth')) {
    return (
      <span style={{ width: 18, height: 18, borderRadius: '50%', background: '#10b981', display: 'inline-flex', alignItems: 'center', justifyContent: 'center', fontSize: '10px', color: '#fff' }}>
        🦥
      </span>
    );
  }
  if (lower.includes('xhtoken') || lower.includes('spark')) {
    return (
      <span style={{ width: 18, height: 18, borderRadius: '4px', background: '#7c3aed', display: 'inline-flex', alignItems: 'center', justifyContent: 'center', fontSize: '11px', color: '#f3e8ff' }}>
        ✦
      </span>
    );
  }
  if (lower.includes('vllm')) {
    return (
      <span style={{ width: 18, height: 18, borderRadius: '4px', background: '#f59e0b', display: 'inline-flex', alignItems: 'center', justifyContent: 'center', fontSize: '10px', color: '#000' }}>
        ⚡
      </span>
    );
  }
  if (lower.includes('whisper')) {
    return (
      <span style={{ width: 18, height: 18, borderRadius: '4px', background: '#8b5cf6', display: 'inline-flex', alignItems: 'center', justifyContent: 'center', fontSize: '10px', color: '#fff' }}>
        🎙
      </span>
    );
  }
  const letter = (name.split('/')[0] || name)[0].toUpperCase();
  return (
    <span className="model-org-avatar-fallback">
      {letter}
    </span>
  );
}

export function ModelCatalogPage({
  onSelectModel,
  externalSearch = '',
}: ModelCatalogPageProps) {
  const navigate = useNavigate();
  const { getRelativeTime } = useCalendar();
  const [models, setModels] = useState<Model[]>([]);
  const [stats, setStats] = useState<CatalogStats>({
    totalModels: 0,
    totalVersions: 0,
    deployedModels: 0,
    inGovernance: 0,
  });
  const [loading, setLoading] = useState(true);

  // Top Tabs: Main | Tasks | Libraries | Advanced
  const [activeNavTab, setActiveNavTab] = useState<'Main' | 'Tasks' | 'Libraries' | 'Advanced'>('Main');
  const [isAdvancedFiltersOpen, setIsAdvancedFiltersOpen] = useState(false);
  const [editingArchModel, setEditingArchModel] = useState<Model | null>(null);
  const [isEditArchModalOpen, setIsEditArchModalOpen] = useState(false);

  // Active Facet Filters
  const [internalSearch, setInternalSearch] = useState('');
  const activeSearch = externalSearch || internalSearch;
  const [selectedTask, setSelectedTask] = useState<string>('ALL');
  const [selectedLibrary, setSelectedLibrary] = useState<string>('ALL');
  const [selectedHardware, setSelectedHardware] = useState<string>('ALL');
  const [selectedLanguage, setSelectedLanguage] = useState<string>('ALL');
  const [selectedLicense, setSelectedLicense] = useState<string>('ALL');
  const [selectedTag, setSelectedTag] = useState<string | null>(null);

  // Parameters Range Slider Indices: [0, 5] (where 0 = '< 1B' and 5 = '> 500B')
  const [paramRange, setParamRange] = useState<[number, number]>([0, 5]);
  const paramTrackRef = useRef<HTMLDivElement>(null);
  const [paramDragging, setParamDragging] = useState<'min' | 'max' | null>(null);

  const handleParamPointerDown = (handle: 'min' | 'max', e: React.PointerEvent<HTMLDivElement>) => {
    e.preventDefault();
    e.stopPropagation();
    setParamDragging(handle);
    (e.target as HTMLElement).setPointerCapture(e.pointerId);
  };

  const handleParamPointerMove = (e: React.PointerEvent<HTMLDivElement>) => {
    if (!paramDragging || !paramTrackRef.current) return;
    const rect = paramTrackRef.current.getBoundingClientRect();
    const pct = Math.max(0, Math.min(1, (e.clientX - rect.left) / rect.width));
    const step = Math.round(pct * (PARAM_STEPS.length - 1));

    if (paramDragging === 'min') {
      const newMin = Math.min(step, paramRange[1]);
      if (newMin !== paramRange[0]) {
        setParamRange([newMin, paramRange[1]]);
      }
    } else {
      const newMax = Math.max(step, paramRange[0]);
      if (newMax !== paramRange[1]) {
        setParamRange([paramRange[0], newMax]);
      }
    }
  };

  const handleParamPointerUp = (e: React.PointerEvent<HTMLDivElement>) => {
    if (paramDragging) {
      try {
        (e.target as HTMLElement).releasePointerCapture(e.pointerId);
      } catch {}
      setParamDragging(null);
    }
  };

  const handleParamTrackClick = (e: React.MouseEvent<HTMLDivElement>) => {
    if (!paramTrackRef.current) return;
    const rect = paramTrackRef.current.getBoundingClientRect();
    const pct = Math.max(0, Math.min(1, (e.clientX - rect.left) / rect.width));
    const clickedStep = Math.round(pct * (PARAM_STEPS.length - 1));

    const distMin = Math.abs(clickedStep - paramRange[0]);
    const distMax = Math.abs(clickedStep - paramRange[1]);

    if (distMin < distMax) {
      setParamRange([clickedStep, Math.max(clickedStep, paramRange[1])]);
    } else {
      setParamRange([Math.min(paramRange[0], clickedStep), clickedStep]);
    }
  };

  const handleStepLabelClick = (idx: number) => {
    // If full range [0, 5] is active, clicking a specific tier selects only that tier [idx, idx]
    if (paramRange[0] === 0 && paramRange[1] === PARAM_STEPS.length - 1) {
      setParamRange([idx, idx]);
      return;
    }
    // If already filtered to exactly this step, clicking again toggles back to full range
    if (paramRange[0] === idx && paramRange[1] === idx) {
      setParamRange([0, PARAM_STEPS.length - 1]);
      return;
    }
    // If a range is active and user clicks on an active boundary, isolate that step
    if (idx === paramRange[0] || idx === paramRange[1]) {
      setParamRange([idx, idx]);
      return;
    }
    // If clicked outside current range, expand to include it
    if (idx < paramRange[0]) {
      setParamRange([idx, paramRange[1]]);
    } else if (idx > paramRange[1]) {
      setParamRange([paramRange[0], idx]);
    } else {
      // Clicked inside range: set to single tier
      setParamRange([idx, idx]);
    }
  };

  // Expandable sections
  const [showAllTasks, setShowAllTasks] = useState(false);
  const [showAllLibraries, setShowAllLibraries] = useState(false);
  const [showHardwareSelector, setShowHardwareSelector] = useState(false);

  // Sorting & Layout
  const [sortBy, setSortBy] = useState<'recent' | 'name' | 'params' | 'versions'>('recent');
  const [viewMode, setViewMode] = useState<'grid' | 'table'>('grid');
  const [isMobileSidebarOpen, setIsMobileSidebarOpen] = useState(false);
  const [isBaseOnly, setIsBaseOnly] = useState(false);
  const [isInferenceOnly, setIsInferenceOnly] = useState(false);

  // Modal Registration State
  const [isRegisterModalOpen, setIsRegisterModalOpen] = useState(false);
  const [formData, setFormData] = useState<ModelCreatePayload>({
    name: '',
    description: '',
    framework: 'PyTorch',
    architecture_family: 'Transformer',
    architecture_class: '',
    model_variant: '',
    runtime_engine: '',
    model_format: '',
    architecture: '',
    task_type: 'text-generation',
    license: 'Apache-2.0',
    language: 'fa',
    tags: ['sovereign', 'persian'],
  });
  const [isCustomFramework, setIsCustomFramework] = useState(false);
  const [customFramework, setCustomFramework] = useState('');
  const [isCustomFamily, setIsCustomFamily] = useState(false);
  const [customFamily, setCustomFamily] = useState('');
  const [isCustomFormat, setIsCustomFormat] = useState(false);
  const [customFormat, setCustomFormat] = useState('');
  const [isCustomTask, setIsCustomTask] = useState(false);
  const [customTask, setCustomTask] = useState('');
  const [isCustomLicense, setIsCustomLicense] = useState(false);
  const [customLicense, setCustomLicense] = useState('');
  const [tagInput, setTagInput] = useState('sovereign, persian');
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [projects, setProjects] = useState<Project[]>([]);
  const [isCreateProjectModalOpen, setIsCreateProjectModalOpen] = useState(false);
  const [dynamicTaskTypes, setDynamicTaskTypes] = useState<TaskTypeItem[]>([]);

  const loadData = async () => {
    setLoading(true);
    try {
      const [modelList, catalogStats, projList, taskList] = await Promise.all([
        api.getModels(),
        api.getCatalogStats(),
        api.getProjects().catch(() => []),
        api.getTaskTypes(true).catch(() => []),
      ]);
      setModels(modelList);
      setStats(catalogStats);
      setProjects(projList);
      setDynamicTaskTypes(taskList);
      if (projList.length > 0 && !formData.project_id) {
        setFormData((prev) => ({ ...prev, project_id: projList[0].id }));
      }
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    let isMounted = true;
    Promise.all([
      api.getModels(),
      api.getCatalogStats(),
      api.getProjects().catch(() => []),
      api.getTaskTypes(true).catch(() => []),
    ]).then(([modelList, catalogStats, projList, taskList]) => {
      if (isMounted) {
        setModels(modelList);
        setStats(catalogStats);
        setProjects(projList);
        setDynamicTaskTypes(taskList);
        if (projList.length > 0) {
          setFormData((prev) => ({
            ...prev,
            project_id: prev.project_id || projList[0].id,
          }));
        }
        setLoading(false);
      }
    });
    return () => {
      isMounted = false;
    };
  }, []);

  useEffect(() => {
    if (isRegisterModalOpen) {
      api.getProjects()
        .then((projList) => {
          setProjects(projList);
          if (projList.length > 0) {
            setFormData((prev) => ({
              ...prev,
              project_id: prev.project_id || projList[0].id,
            }));
          }
        })
        .catch(() => {});
      api.getTaskTypes(true)
        .then(setDynamicTaskTypes)
        .catch(() => {});
    }
  }, [isRegisterModalOpen]);

  const groupedTaskTypes = useMemo(() => {
    const categoryLabels: Record<string, string> = {
      ocr: 'OCR & Document Intelligence',
      'computer-vision': 'Computer Vision & Multimodal',
      nlp: 'Natural Language Processing (NLP)',
      audio: 'Audio & Speech',
      tabular: 'Tabular & Time-Series',
      other: 'Other / Specialized',
    };

    if (dynamicTaskTypes.length === 0) {
      return [
        {
          category: 'ocr',
          label: 'OCR & Document Intelligence',
          tasks: [
            { id: '1', slug: 'ocr', name: 'Optical Character Recognition (OCR)' },
            { id: '2', slug: 'handwriting-recognition', name: 'Handwriting Recognition (HTR)' },
            { id: '3', slug: 'document-question-answering', name: 'Document Question Answering (DocVQA)' },
            { id: '4', slug: 'document-layout-analysis', name: 'Document Layout Analysis' },
            { id: '5', slug: 'table-extraction', name: 'Table Recognition & Extraction' },
            { id: '6', slug: 'visual-information-extraction', name: 'Visual Information Extraction (KIE)' },
          ],
        },
        {
          category: 'computer-vision',
          label: 'Computer Vision & Multimodal',
          tasks: [
            { id: '10', slug: 'image-text-to-text', name: 'Image-Text-to-Text (Vision-Language / VLM)' },
            { id: '11', slug: 'image-to-text', name: 'Image-to-Text / Captioning' },
            { id: '12', slug: 'image-classification', name: 'Image Classification' },
            { id: '13', slug: 'object-detection', name: 'Object Detection' },
            { id: '14', slug: 'image-segmentation', name: 'Image Segmentation' },
            { id: '15', slug: 'text-to-image', name: 'Text-to-Image' },
            { id: '16', slug: 'image-to-image', name: 'Image-to-Image' },
            { id: '17', slug: 'text-to-video', name: 'Text-to-Video' },
          ],
        },
        {
          category: 'nlp',
          label: 'Natural Language Processing (NLP)',
          tasks: [
            { id: '20', slug: 'text-generation', name: 'Text Generation' },
            { id: '21', slug: 'reasoning', name: 'Reasoning & Math' },
            { id: '22', slug: 'code-generation', name: 'Code Generation' },
            { id: '23', slug: 'feature-extraction', name: 'Feature Extraction / Embeddings' },
            { id: '24', slug: 'text-classification', name: 'Text Classification' },
            { id: '25', slug: 'translation', name: 'Translation' },
            { id: '26', slug: 'summarization', name: 'Summarization' },
            { id: '27', slug: 'any-to-any', name: 'Any-to-Any' },
          ],
        },
        {
          category: 'audio',
          label: 'Audio & Speech',
          tasks: [
            { id: '30', slug: 'speech-recognition', name: 'Speech Recognition (ASR)' },
            { id: '31', slug: 'text-to-speech', name: 'Text-to-Speech (TTS)' },
          ],
        },
      ];
    }

    const groupsMap = new Map<string, { category: string; label: string; tasks: Array<{ id: string; slug: string; name: string }> }>();
    dynamicTaskTypes.forEach((t) => {
      const cat = t.category || 'other';
      if (!groupsMap.has(cat)) {
        groupsMap.set(cat, {
          category: cat,
          label: categoryLabels[cat] || cat.toUpperCase(),
          tasks: [],
        });
      }
      groupsMap.get(cat)!.tasks.push({
        id: t.id,
        slug: t.slug,
        name: t.name,
      });
    });

    return Array.from(groupsMap.values());
  }, [dynamicTaskTypes]);

  // --------------------------------------------------------------------------
  // Dynamic Helpers & Taxonomies
  // --------------------------------------------------------------------------

  // Map parameter count to step index 0..5
  const getModelParamStep = (m: Model): number => {
    const params = m.parameter_count || m.parameters_count || m.versions?.[0]?.parameters_count;
    if (!params) {
      // Fallback heuristics from name, architecture, or tags
      const name = `${m.name} ${m.architecture_family || ''} ${m.model_variant || ''} ${m.architecture || ''} ${(m.tags || []).join(' ')}`.toLowerCase();
      if (name.includes('500b') || name.includes('405b')) return 5;
      if (name.includes('70b') || name.includes('72b') || name.includes('65b') || name.includes('110b')) return 4;
      if (name.includes('32b') || name.includes('34b') || name.includes('27b')) return 3;
      if (
        name.includes('14b') ||
        name.includes('13b') ||
        name.includes('12b') ||
        name.includes('8b') ||
        name.includes('7b') ||
        name.includes('6.7b')
      )
        return 2;
      if (
        name.includes('6b') ||
        name.includes('3b') ||
        name.includes('2b') ||
        name.includes('1.5b') ||
        name.includes('1b')
      )
        return 1;
      if (
        name.includes('0.5b') ||
        name.includes('500m') ||
        name.includes('350m') ||
        name.includes('125m') ||
        name.includes('small') ||
        name.includes('mini') ||
        name.includes('tiny')
      )
        return 0;
      return 1;
    }
    if (params < 1_000_000_000) return 0; // < 1B
    if (params <= 6_000_000_000) return 1; // 6B
    if (params <= 14_000_000_000) return 2; // 12B (includes 6.7B, 7B, 8B, 12B, 13B, 14B)
    if (params <= 35_000_000_000) return 3; // 32B (includes 27B, 32B, 34B)
    if (params <= 150_000_000_000) return 4; // 128B (includes 70B, 72B, 110B)
    return 5; // > 500B (includes 405B, 500B+)
  };

  const isParamFiltered = paramRange[0] > 0 || paramRange[1] < 5;

  // Active counts for Top Navigation Tabs
  const activeTaskCount = selectedTask !== 'ALL' ? 1 : 0;
  const activeLibCount = selectedLibrary !== 'ALL' ? 1 : 0;
  const activeLangCount = selectedLanguage !== 'ALL' ? 1 : 0;
  const activeLicCount = selectedLicense !== 'ALL' ? 1 : 0;
  const activeOtherCount = selectedTag ? 1 : 0;
  const activeAdvancedCount =
    (isParamFiltered ? 1 : 0) +
    (selectedHardware !== 'ALL' ? 1 : 0) +
    activeLangCount +
    activeLicCount +
    activeOtherCount;

  // Dynamic discovery of custom frameworks/tasks
  const dynamicLibraries = useMemo(() => {
    const known = new Set(PRIMARY_LIBRARIES.map((l) => l.id).concat(EXTENDED_LIBRARIES.map((l) => l.id)));
    const extra: LibraryPillDef[] = [];
    models.forEach((m) => {
      if (m.framework && !known.has(m.framework)) {
        known.add(m.framework);
        extra.push({
          id: m.framework,
          label: m.framework,
          brandColor: '#38BDF8',
          iconType: 'generic',
        });
      }
    });
    return extra;
  }, [models]);

  const allAvailableTasks = useMemo(() => {
    const known = new Set(PRIMARY_TASKS.map((t) => t.id).concat(EXTENDED_TASKS.map((t) => t.id)));
    const extra: TaskPillDef[] = [];

    // Include any active custom tasks from dynamic backend taxonomy
    dynamicTaskTypes.forEach((t) => {
      if (!known.has(t.slug)) {
        known.add(t.slug);
        extra.push({
          id: t.slug,
          label: t.name,
          category: (t.category as any) || 'multimodal',
          iconType: (t.icon_type as any) || 'shuffle',
        });
      }
    });

    // Also include any unexpected task types found on active models
    models.forEach((m) => {
      if (m.task_type && !known.has(m.task_type)) {
        known.add(m.task_type);
        extra.push({
          id: m.task_type,
          label: m.task_type,
          category: 'multimodal',
          iconType: 'shuffle',
        });
      }
    });
    return [...PRIMARY_TASKS, ...EXTENDED_TASKS, ...extra];
  }, [models, dynamicTaskTypes]);

  // Filtering Models
  const filteredModels = useMemo(() => {
    return models
      .filter((m) => {
        // Search text
        const q = activeSearch.toLowerCase().trim();
        const matchesSearch =
          !q ||
          m.name.toLowerCase().includes(q) ||
          (m.description || '').toLowerCase().includes(q) ||
          (m.architecture_family || '').toLowerCase().includes(q) ||
          (m.architecture_class || '').toLowerCase().includes(q) ||
          (m.model_variant || '').toLowerCase().includes(q) ||
          (m.runtime_engine || '').toLowerCase().includes(q) ||
          (m.model_format || '').toLowerCase().includes(q) ||
          (m.architecture || '').toLowerCase().includes(q) ||
          (m.tags || []).some((t) => t.toLowerCase().includes(q));

        // Task filter
        const matchesTask =
          selectedTask === 'ALL' || (m.task_type || 'text-generation') === selectedTask;

        // Library filter
        const matchesLibrary =
          selectedLibrary === 'ALL' || m.framework.toLowerCase() === selectedLibrary.toLowerCase();

        // Parameter range filter
        const step = getModelParamStep(m);
        const matchesParams = step >= paramRange[0] && step <= paramRange[1];

        // Hardware filter
        const matchesHardware =
          selectedHardware === 'ALL' ||
          (m.tags || []).some((t) => t.toLowerCase().includes(selectedHardware.toLowerCase()));

        // Language & License & Tag
        const matchesLanguage =
          selectedLanguage === 'ALL' || (m.language || 'fa') === selectedLanguage;
        const matchesLicense =
          selectedLicense === 'ALL' || (m.license || 'Apache-2.0') === selectedLicense;
        const matchesTag = !selectedTag || (m.tags || []).includes(selectedTag);

        // Base only filter
        const matchesBaseOnly =
          !isBaseOnly ||
          (!m.name.toLowerCase().includes('instruct') &&
            !m.name.toLowerCase().includes('chat') &&
            !(m.tags || []).includes('lora'));

        // Inference only filter
        const matchesInference =
          !isInferenceOnly ||
          m.versions?.some((v) => v.lifecycle_state === 'DEPLOYED') ||
          (m.tags || []).some((t) =>
            ['vllm', 'serving', 'inference', 'production', 'llama.cpp'].includes(t.toLowerCase())
          );

        return (
          matchesSearch &&
          matchesTask &&
          matchesLibrary &&
          matchesParams &&
          matchesHardware &&
          matchesLanguage &&
          matchesLicense &&
          matchesTag &&
          matchesBaseOnly &&
          matchesInference
        );
      })
      .sort((a, b) => {
        if (sortBy === 'name') return a.name.localeCompare(b.name);
        if (sortBy === 'params') {
          const aParam = a.versions?.[0]?.parameters_count || 0;
          const bParam = b.versions?.[0]?.parameters_count || 0;
          return bParam - aParam;
        }
        if (sortBy === 'versions')
          return (b.versions?.length || 0) - (a.versions?.length || 0);
        return new Date(b.created_at).getTime() - new Date(a.created_at).getTime();
      });
  }, [
    models,
    activeSearch,
    selectedTask,
    selectedLibrary,
    paramRange,
    selectedHardware,
    selectedLanguage,
    selectedLicense,
    selectedTag,
    sortBy,
    isBaseOnly,
    isInferenceOnly,
  ]);

  const hasAnyFilterActive =
    Boolean(activeSearch) ||
    selectedTask !== 'ALL' ||
    selectedLibrary !== 'ALL' ||
    isParamFiltered ||
    isBaseOnly ||
    isInferenceOnly ||
    selectedHardware !== 'ALL' ||
    selectedLanguage !== 'ALL' ||
    selectedLicense !== 'ALL' ||
    Boolean(selectedTag);

  const resetAllFilters = () => {
    setInternalSearch('');
    setSelectedTask('ALL');
    setSelectedLibrary('ALL');
    setParamRange([0, 5]);
    setSelectedHardware('ALL');
    setSelectedLanguage('ALL');
    setSelectedLicense('ALL');
    setSelectedTag(null);
    setIsBaseOnly(false);
    setIsInferenceOnly(false);
  };

  // Form Submit
  const handleRegisterSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (!formData.name) return;

    const finalFramework = isCustomFramework
      ? customFramework.trim() || 'PyTorch'
      : formData.framework;
    const finalFamily = isCustomFamily
      ? customFamily.trim() || 'Custom'
      : formData.architecture_family || 'Transformer';
    const finalFormat = isCustomFormat
      ? customFormat.trim()
      : formData.model_format;
    const finalTaskType = isCustomTask
      ? customTask.trim() || 'text-generation'
      : formData.task_type;
    const finalLicense = isCustomLicense
      ? customLicense.trim() || 'Apache-2.0'
      : formData.license;

    setIsSubmitting(true);
    try {
      const tags = tagInput
        .split(',')
        .map((t) => t.trim())
        .filter(Boolean);

      await api.createModel({
        ...formData,
        framework: finalFramework,
        architecture_family: finalFamily,
        architecture_class: formData.architecture_class?.trim() || undefined,
        model_variant: formData.model_variant?.trim() || undefined,
        runtime_engine: formData.runtime_engine?.trim() || undefined,
        model_format: finalFormat?.trim() || undefined,
        task_type: finalTaskType,
        license: finalLicense,
        tags,
      });

      setIsRegisterModalOpen(false);
      setFormData({
        name: '',
        description: '',
        framework: 'PyTorch',
        architecture_family: 'Transformer',
        architecture_class: '',
        model_variant: '',
        runtime_engine: '',
        model_format: '',
        architecture: '',
        task_type: 'text-generation',
        license: 'Apache-2.0',
        language: 'fa',
        tags: ['sovereign', 'persian'],
      });
      setIsCustomFramework(false);
      setCustomFramework('');
      setIsCustomFamily(false);
      setCustomFamily('');
      setIsCustomFormat(false);
      setCustomFormat('');
      setIsCustomTask(false);
      setCustomTask('');
      setIsCustomLicense(false);
      setCustomLicense('');
      setTagInput('sovereign, persian');
      await loadData();
    } catch (err: any) {
      alert(err.message || 'Failed to register model in sovereign catalog.');
    } finally {
      setIsSubmitting(false);
    }
  };

  // Render Icon for Task Pill
  const renderTaskIcon = (iconType: string, isSelected: boolean) => {
    const size = 13;
    const color = isSelected ? '#ffffff' : 'currentColor';
    switch (iconType) {
      case 'shuffle':
        return <Shuffle size={size} color={color} />;
      case 'image-text':
      case 'image':
        return <ImageIcon size={size} color={color} />;
      case 'image-swap':
        return <ImageIcon size={size} color={color} />;
      case 'pen':
        return <PenTool size={size} color={color} />;
      case 'video':
        return <Video size={size} color={color} />;
      case 'audio':
        return <Volume2 size={size} color={color} />;
      case 'code':
        return <Code2 size={size} color={color} />;
      default:
        return <FileText size={size} color={color} />;
    }
  };

  // Render Icon for Library Pill
  const renderLibraryIcon = (lib: LibraryPillDef) => {
    switch (lib.iconType) {
      case 'pytorch':
        return <Flame size={13} color="#EE4C2C" style={{ flexShrink: 0 }} />;
      case 'tensorflow':
        return (
          <span style={{ color: '#FF6F00', fontWeight: 800, fontSize: '11px', flexShrink: 0 }}>
            TF
          </span>
        );
      case 'jax':
        return (
          <span style={{ color: '#8C52FF', fontWeight: 800, fontSize: '11px', flexShrink: 0 }}>
            JAX
          </span>
        );
      case 'transformers':
        return <span style={{ fontSize: '12px', flexShrink: 0 }}>🤗</span>;
      case 'diffusers':
        return <span style={{ fontSize: '12px', flexShrink: 0 }}>🖍️</span>;
      case 'gguf':
        return (
          <span
            style={{
              fontSize: '10px',
              fontFamily: 'var(--font-mono)',
              background: 'rgba(6, 182, 212, 0.2)',
              color: '#06B6D4',
              padding: '1px 3px',
              borderRadius: '3px',
            }}
          >
            GG
          </span>
        );
      case 'mlx':
        return (
          <span
            style={{
              fontSize: '10px',
              fontFamily: 'var(--font-mono)',
              background: 'rgba(163, 230, 53, 0.2)',
              color: '#A3E635',
              padding: '1px 3px',
              borderRadius: '3px',
            }}
          >
            MLX
          </span>
        );
      case 'transformersjs':
        return (
          <span
            style={{
              fontSize: '10px',
              fontFamily: 'var(--font-mono)',
              background: '#F59E0B',
              color: '#000000',
              fontWeight: 800,
              padding: '1px 3px',
              borderRadius: '3px',
            }}
          >
            JS
          </span>
        );
      case 'safetensors':
        return <Boxes size={12} color="#38BDF8" style={{ flexShrink: 0 }} />;
      case 'vllm':
        return <Zap size={12} color="#06B6D4" style={{ flexShrink: 0 }} />;
      default:
        return <Code2 size={12} color="#94a3b8" style={{ flexShrink: 0 }} />;
    }
  };

  const scrollToSection = (sectionId: string, tabName: typeof activeNavTab) => {
    setActiveNavTab(tabName);
    const container = document.getElementById('hf-sidebar-scroll-area');
    const target = document.getElementById(sectionId);
    if (container && target) {
      const topOffset = target.offsetTop - container.offsetTop;
      container.scrollTo({ top: Math.max(0, topOffset), behavior: 'smooth' });
    }
  };

  const scrollToTop = () => {
    setActiveNavTab('Main');
    const container = document.getElementById('hf-sidebar-scroll-area');
    if (container) {
      container.scrollTo({ top: 0, behavior: 'smooth' });
    }
  };

  return (
    <div className="model-catalog-page">
      {/* Main 2-Column Hugging Face Layout */}
      <div className="hf-catalog-container">
        {/* =================================================================== */}
        {/* LEFT COLUMN: AUTHENTIC HUGGING FACE SIDEBAR                         */}
        {/* =================================================================== */}
        <aside className={`hf-sidebar ${isMobileSidebarOpen ? 'open' : ''}`}>
          {/* Pinned Top Horizontal Category Bar: Overview | Tasks | Frameworks | Advanced */}
          <div className="hf-sidebar-top-tabs-bar">
            <div className="hf-top-tabs">
              <button
                className={`hf-tab-btn ${activeNavTab === 'Main' ? 'active' : ''}`}
                onClick={scrollToTop}
              >
                Overview
              </button>

              <button
                className={`hf-tab-btn ${activeNavTab === 'Tasks' ? 'active' : ''}`}
                onClick={() => scrollToSection('hf-section-tasks', 'Tasks')}
              >
                <span>Tasks</span>
                {activeTaskCount > 0 && <span className="hf-tab-badge">{activeTaskCount}</span>}
              </button>

              <button
                className={`hf-tab-btn ${activeNavTab === 'Libraries' ? 'active' : ''}`}
                onClick={() => scrollToSection('hf-section-libraries', 'Libraries')}
              >
                <span>Frameworks</span>
                {activeLibCount > 0 && <span className="hf-tab-badge">{activeLibCount}</span>}
              </button>

              <button
                className={`hf-tab-btn ${activeNavTab === 'Advanced' ? 'active' : ''}`}
                onClick={() => {
                  setIsAdvancedFiltersOpen(true);
                  scrollToSection('hf-section-advanced', 'Advanced');
                }}
              >
                <span>Advanced</span>
                {activeAdvancedCount > 0 && <span className="hf-tab-badge">{activeAdvancedCount}</span>}
              </button>
            </div>
          </div>

          {/* Scrollable Sidebar Body with All Sections */}
          <div className="hf-sidebar-scroll-area" id="hf-sidebar-scroll-area">
            {/* --------------------------------------------------------------- */}
            {/* SECTION 1: TASKS                                                */}
            {/* --------------------------------------------------------------- */}
            <div className="hf-section" id="hf-section-tasks">
              <div className="hf-section-header">
                <span className="hf-section-title">Tasks</span>
                {selectedTask !== 'ALL' && (
                  <button
                    className="hf-btn-reset"
                    onClick={() => setSelectedTask('ALL')}
                    title="Reset Task Filter"
                  >
                    <RotateCcw size={12} />
                    <span>Reset Tasks</span>
                  </button>
                )}
              </div>

              <div className="hf-pills-wrap">
                {/* Primary Tasks */}
                {PRIMARY_TASKS.map((task) => {
                  const isSelected = selectedTask === task.id;
                  return (
                    <button
                      key={task.id}
                      className={`hf-pill ${isSelected ? 'selected' : ''}`}
                      onClick={() => setSelectedTask(isSelected ? 'ALL' : task.id)}
                    >
                      {renderTaskIcon(task.iconType, isSelected)}
                      <span>{task.label}</span>
                    </button>
                  );
                })}

                {/* Additional Tasks when expanded */}
                {showAllTasks &&
                  EXTENDED_TASKS.map((task) => {
                    const isSelected = selectedTask === task.id;
                    return (
                      <button
                        key={task.id}
                        className={`hf-pill ${isSelected ? 'selected' : ''}`}
                        onClick={() => setSelectedTask(isSelected ? 'ALL' : task.id)}
                      >
                        {renderTaskIcon(task.iconType, isSelected)}
                        <span>{task.label}</span>
                      </button>
                    );
                  })}

                {/* Dynamic custom tasks added by user */}
                {allAvailableTasks
                  .filter(
                    (t) =>
                      !PRIMARY_TASKS.some((p) => p.id === t.id) &&
                      !EXTENDED_TASKS.some((e) => e.id === t.id)
                  )
                  .map((task) => {
                    const isSelected = selectedTask === task.id;
                    return (
                      <button
                        key={task.id}
                        className={`hf-pill ${isSelected ? 'selected' : ''}`}
                        onClick={() => setSelectedTask(isSelected ? 'ALL' : task.id)}
                      >
                        {renderTaskIcon(task.iconType, isSelected)}
                        <span>{task.label}</span>
                      </button>
                    );
                  })}

                {/* + 44 / Collapse Toggle */}
                <button
                  className="hf-pill hf-pill-more"
                  onClick={() => setShowAllTasks(!showAllTasks)}
                >
                  {showAllTasks ? '- Less' : `+ ${EXTENDED_TASKS.length + 37}`}
                </button>
              </div>
            </div>

            {/* --------------------------------------------------------------- */}
            {/* SECTION 2: FRAMEWORKS & LIBRARIES                               */}
            {/* --------------------------------------------------------------- */}
            <div className="hf-section" id="hf-section-libraries">
              <div className="hf-section-header">
                <span className="hf-section-title">Frameworks & Libraries</span>
                {selectedLibrary !== 'ALL' && (
                  <button
                    className="hf-btn-reset"
                    onClick={() => setSelectedLibrary('ALL')}
                    title="Reset Library Filter"
                  >
                    <RotateCcw size={12} />
                    <span>Reset</span>
                  </button>
                )}
              </div>

              <div className="hf-pills-wrap">
                {PRIMARY_LIBRARIES.map((lib) => {
                  const isSelected = selectedLibrary.toLowerCase() === lib.id.toLowerCase();
                  return (
                    <button
                      key={lib.id}
                      className={`hf-pill ${isSelected ? 'selected' : ''}`}
                      onClick={() => setSelectedLibrary(isSelected ? 'ALL' : lib.id)}
                    >
                      {renderLibraryIcon(lib)}
                      <span>{lib.label}</span>
                      {isSelected && (
                        <span
                          className="hf-pill-x"
                          onClick={(e) => {
                            e.stopPropagation();
                            setSelectedLibrary('ALL');
                          }}
                        >
                          ✕
                        </span>
                      )}
                    </button>
                  );
                })}

                {showAllLibraries &&
                  EXTENDED_LIBRARIES.map((lib) => {
                    const isSelected = selectedLibrary.toLowerCase() === lib.id.toLowerCase();
                    return (
                      <button
                        key={lib.id}
                        className={`hf-pill ${isSelected ? 'selected' : ''}`}
                        onClick={() => setSelectedLibrary(isSelected ? 'ALL' : lib.id)}
                      >
                        {renderLibraryIcon(lib)}
                        <span>{lib.label}</span>
                        {isSelected && (
                          <span
                            className="hf-pill-x"
                            onClick={(e) => {
                              e.stopPropagation();
                              setSelectedLibrary('ALL');
                            }}
                          >
                            ✕
                          </span>
                        )}
                      </button>
                    );
                  })}

                {dynamicLibraries.map((lib) => {
                  const isSelected = selectedLibrary.toLowerCase() === lib.id.toLowerCase();
                  return (
                    <button
                      key={lib.id}
                      className={`hf-pill ${isSelected ? 'selected' : ''}`}
                      onClick={() => setSelectedLibrary(isSelected ? 'ALL' : lib.id)}
                    >
                      {renderLibraryIcon(lib)}
                      <span>{lib.label}</span>
                      {isSelected && (
                        <span
                          className="hf-pill-x"
                          onClick={(e) => {
                            e.stopPropagation();
                            setSelectedLibrary('ALL');
                          }}
                        >
                          ✕
                        </span>
                      )}
                    </button>
                  );
                })}

                <button
                  className="hf-pill hf-pill-more"
                  onClick={() => setShowAllLibraries(!showAllLibraries)}
                >
                  {showAllLibraries ? '- Less' : `+ ${EXTENDED_LIBRARIES.length + 39}`}
                </button>
              </div>
            </div>

            {/* --------------------------------------------------------------- */}
            {/* COLLAPSIBLE ADVANCED FILTERS SECTION                            */}
            {/* --------------------------------------------------------------- */}
            <div className="hf-section" id="hf-section-advanced">
              <button
                type="button"
                className="hf-advanced-toggle-btn"
                onClick={() => setIsAdvancedFiltersOpen(!isAdvancedFiltersOpen)}
                id="btn-toggle-advanced-filters"
              >
                <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
                  <SlidersHorizontal size={14} className="text-cyan" />
                  <span style={{ fontWeight: 600 }}>Advanced Filters</span>
                  {activeAdvancedCount > 0 && (
                    <span className="hf-tab-badge" style={{ background: '#0284c7', color: '#ffffff' }}>
                      {activeAdvancedCount}
                    </span>
                  )}
                </div>
                <ChevronDown
                  size={15}
                  style={{
                    transform: isAdvancedFiltersOpen ? 'rotate(180deg)' : 'none',
                    transition: 'transform 0.2s ease',
                  }}
                />
              </button>

              {isAdvancedFiltersOpen && (
                <div className="hf-advanced-filters-body">
                  {/* PARAMETERS (Dual-notch Slider) */}
                  <div className="hf-section" id="hf-section-params" style={{ marginBottom: 0 }}>
                    <div className="hf-section-header">
                      <span className="hf-section-title">Parameters Scale</span>
                      {isParamFiltered && (
                        <button
                          className="hf-btn-reset"
                          onClick={() => setParamRange([0, 5])}
                          title="Reset Parameters Filter"
                        >
                          <RotateCcw size={12} />
                          <span>Reset</span>
                        </button>
                      )}
                    </div>

                    <div className="hf-param-slider-container">
                      <div className="hf-slider-labels">
                        {PARAM_STEPS.map((stepLabel, idx) => {
                          const isMin = paramRange[0] === idx;
                          const isMax = paramRange[1] === idx;
                          const isInRange = idx >= paramRange[0] && idx <= paramRange[1];

                          return (
                            <span
                              key={stepLabel}
                              className={`hf-step-label ${
                                isMin || isMax ? 'active-handle-badge' : isInRange ? 'in-range' : ''
                              }`}
                              onClick={() => handleStepLabelClick(idx)}
                              style={{ cursor: 'pointer' }}
                              title={`Filter by category ${stepLabel}`}
                            >
                              {stepLabel}
                            </span>
                          );
                        })}
                      </div>

                      <div
                        className="hf-slider-track-wrap"
                        ref={paramTrackRef}
                        onClick={handleParamTrackClick}
                        onPointerMove={handleParamPointerMove}
                        onPointerUp={handleParamPointerUp}
                        style={{ cursor: 'pointer' }}
                      >
                        <div className="hf-slider-track-bg"></div>
                        <div
                          className="hf-slider-track-fill"
                          style={{
                            left: `${(paramRange[0] / (PARAM_STEPS.length - 1)) * 100}%`,
                            width: `${((paramRange[1] - paramRange[0]) / (PARAM_STEPS.length - 1)) * 100}%`,
                          }}
                        ></div>

                        {PARAM_STEPS.map((_, idx) => (
                          <div
                            key={idx}
                            className={`hf-slider-tick ${
                              idx >= paramRange[0] && idx <= paramRange[1] ? 'tick-active' : ''
                            }`}
                            style={{ left: `${(idx / (PARAM_STEPS.length - 1)) * 100}%` }}
                          />
                        ))}

                        <div
                          className={`hf-slider-handle handle-min ${paramDragging === 'min' ? 'dragging' : ''}`}
                          style={{ left: `${(paramRange[0] / (PARAM_STEPS.length - 1)) * 100}%`, touchAction: 'none' }}
                          onPointerDown={(e) => handleParamPointerDown('min', e)}
                          title={`Min: ${PARAM_STEPS[paramRange[0]]}`}
                        />
                        <div
                          className={`hf-slider-handle handle-max ${paramDragging === 'max' ? 'dragging' : ''}`}
                          style={{ left: `${(paramRange[1] / (PARAM_STEPS.length - 1)) * 100}%`, touchAction: 'none' }}
                          onPointerDown={(e) => handleParamPointerDown('max', e)}
                          title={`Max: ${PARAM_STEPS[paramRange[1]]}`}
                        />
                      </div>
                    </div>
                  </div>

                  {/* HARDWARE */}
                  <div className="hf-section" id="hf-section-hardware" style={{ marginBottom: 0 }}>
                    <div className="hf-section-header">
                      <span className="hf-section-title">Hardware</span>
                      {selectedHardware !== 'ALL' && (
                        <button
                          className="hf-btn-reset"
                          onClick={() => setSelectedHardware('ALL')}
                          title="Reset Hardware"
                        >
                          <RotateCcw size={12} />
                          <span>Reset</span>
                        </button>
                      )}
                    </div>

                    <div style={{ display: 'flex', flexDirection: 'column', gap: '0.5rem' }}>
                      <button
                        className={`hf-btn-hardware ${selectedHardware !== 'ALL' ? 'active' : ''}`}
                        onClick={() => setShowHardwareSelector(!showHardwareSelector)}
                      >
                        <Cpu size={14} />
                        <span>
                          {selectedHardware !== 'ALL'
                            ? `Hardware: ${selectedHardware}`
                            : 'Add your hardware'}
                        </span>
                      </button>

                      {showHardwareSelector && (
                        <div className="hf-hardware-drawer">
                          {[
                            'NVIDIA H100 SXM5',
                            'NVIDIA A100 80GB',
                            'NVIDIA L40S',
                            'RTX 4090 24GB',
                            'Apple Silicon M-Series',
                            'CPU (AVX-512)',
                          ].map((hw) => (
                            <button
                              key={hw}
                              className={`hf-hardware-opt ${
                                selectedHardware === hw ? 'selected' : ''
                              }`}
                              onClick={() => {
                                setSelectedHardware(selectedHardware === hw ? 'ALL' : hw);
                                setShowHardwareSelector(false);
                              }}
                            >
                              <span>{hw}</span>
                              {selectedHardware === hw && <Check size={13} />}
                            </button>
                          ))}
                        </div>
                      )}
                    </div>
                  </div>

                  {/* LANGUAGES */}
                  <div className="hf-section" id="hf-section-languages" style={{ marginBottom: 0 }}>
                    <div className="hf-section-header">
                      <span className="hf-section-title">Languages</span>
                      {selectedLanguage !== 'ALL' && (
                        <button
                          className="hf-btn-reset"
                          onClick={() => setSelectedLanguage('ALL')}
                          title="Reset Language Filter"
                        >
                          <RotateCcw size={12} />
                          <span>Reset</span>
                        </button>
                      )}
                    </div>

                    <div className="hf-pills-wrap">
                      {STANDARD_LANGUAGES.map((lang) => {
                        const isSelected = selectedLanguage === lang.id;
                        return (
                          <button
                            key={lang.id}
                            className={`hf-pill ${isSelected ? 'selected' : ''}`}
                            onClick={() => setSelectedLanguage(isSelected ? 'ALL' : lang.id)}
                          >
                            <Globe size={13} color={isSelected ? '#000000' : 'rgba(255,255,255,0.65)'} />
                            <span>{lang.label}</span>
                            {isSelected && (
                              <span
                                className="hf-pill-x"
                                onClick={(e) => {
                                  e.stopPropagation();
                                  setSelectedLanguage('ALL');
                                }}
                              >
                                ✕
                              </span>
                            )}
                          </button>
                        );
                      })}
                    </div>
                  </div>

                  {/* LICENSES */}
                  <div className="hf-section" id="hf-section-licenses" style={{ marginBottom: 0 }}>
                    <div className="hf-section-header">
                      <span className="hf-section-title">Licenses</span>
                      {selectedLicense !== 'ALL' && (
                        <button
                          className="hf-btn-reset"
                          onClick={() => setSelectedLicense('ALL')}
                          title="Reset License Filter"
                        >
                          <RotateCcw size={12} />
                          <span>Reset</span>
                        </button>
                      )}
                    </div>

                    <div className="hf-pills-wrap">
                      {STANDARD_LICENSES.map((lic) => {
                        const isSelected = selectedLicense === lic.id;
                        return (
                          <button
                            key={lic.id}
                            className={`hf-pill ${isSelected ? 'selected' : ''}`}
                            onClick={() => setSelectedLicense(isSelected ? 'ALL' : lic.id)}
                          >
                            <FileText size={13} color={isSelected ? '#000000' : 'rgba(255,255,255,0.65)'} />
                            <span>{lic.label}</span>
                            {isSelected && (
                              <span
                                className="hf-pill-x"
                                onClick={(e) => {
                                  e.stopPropagation();
                                  setSelectedLicense('ALL');
                                }}
                              >
                                ✕
                              </span>
                            )}
                          </button>
                        );
                      })}
                    </div>
                  </div>

                  {/* OTHER TAGS */}
                  <div className="hf-section" id="hf-section-other" style={{ marginBottom: 0 }}>
                    <div className="hf-section-header">
                      <span className="hf-section-title">Other Tags</span>
                      {selectedTag && (
                        <button
                          className="hf-btn-reset"
                          onClick={() => setSelectedTag(null)}
                          title="Reset Tags Filter"
                        >
                          <RotateCcw size={12} />
                          <span>Reset</span>
                        </button>
                      )}
                    </div>

                    <div className="hf-pills-wrap">
                      {[
                        'persian',
                        'instruction-tuned',
                        'sovereign',
                        'reasoning',
                        'math',
                        'code',
                        'audio',
                        'asr',
                        'vision',
                        'diffusion',
                        'embedding',
                        'rag',
                        'vector',
                        'fp8',
                        'high-throughput',
                      ].map((t) => {
                        const isSelected = selectedTag === t;
                        return (
                          <button
                            key={t}
                            className={`hf-pill ${isSelected ? 'selected' : ''}`}
                            onClick={() => setSelectedTag(isSelected ? null : t)}
                          >
                            <Tag size={12} color={isSelected ? '#000000' : 'rgba(255,255,255,0.65)'} />
                            <span>#{t}</span>
                            {isSelected && (
                              <span
                                className="hf-pill-x"
                                onClick={(e) => {
                                  e.stopPropagation();
                                  setSelectedTag(null);
                                }}
                              >
                                ✕
                              </span>
                            )}
                          </button>
                        );
                      })}
                    </div>
                  </div>
                </div>
              )}
            </div>
          </div>
        </aside>

        {/* =================================================================== */}
        {/* RIGHT COLUMN: SEARCH, ACTIVE PILLS, SORT, & RESULTS GRID           */}
        {/* =================================================================== */}
        <div className="hf-main-content">
          {/* Authentic HF Models Header matching Screenshot */}
          <div className="hf-models-header">
            <div className="hf-models-header-left">
              <div className="hf-models-title-group">
                <h1 className="hf-models-title">Models</h1>
                <span className="hf-models-count">
                  {(hasAnyFilterActive ? filteredModels.length : (stats.totalModels || models.length)).toLocaleString()}
                </span>
              </div>

              <div className="hf-filter-by-name-wrap">
                <Search size={14} className="hf-filter-search-icon" />
                <input
                  type="text"
                  placeholder="Filter by name"
                  value={internalSearch}
                  onChange={(e) => setInternalSearch(e.target.value)}
                  className="hf-filter-by-name-input"
                  id="input-filter-models-by-name"
                />
                {internalSearch && (
                  <button
                    className="hf-search-clear"
                    onClick={() => setInternalSearch('')}
                    title="Clear search"
                  >
                    <X size={12} />
                  </button>
                )}
              </div>
            </div>

            <div className="hf-models-header-right">
              {/* Base only toggle */}
              <button
                className={`hf-pill-toggle ${isBaseOnly ? 'active' : ''}`}
                onClick={() => setIsBaseOnly(!isBaseOnly)}
                title="Filter for base foundation models"
                id="btn-filter-base-only"
              >
                <span className={`toggle-dot ${isBaseOnly ? 'active' : ''}`} />
                <span>Base only</span>
              </button>

              {/* Inference Available pill */}
              <button
                className={`hf-pill-toggle inference-pill ${isInferenceOnly ? 'active' : ''}`}
                onClick={() => setIsInferenceOnly(!isInferenceOnly)}
                title="Filter for models with serving / inference runtime"
                id="btn-filter-inference-only"
              >
                <Sparkles size={13} style={{ color: isInferenceOnly ? '#facc15' : '#eab308' }} />
                <span>Inference Available</span>
              </button>

              {/* Sort dropdown */}
              <div className="hf-sort-wrap">
                <select
                  className="hf-sort-select"
                  value={sortBy}
                  onChange={(e) => setSortBy(e.target.value as any)}
                  id="select-sort-models"
                >
                  <option value="recent">⇅ Sort: Trending</option>
                  <option value="name">⇅ Sort: Alphabetical (A-Z)</option>
                  <option value="params">⇅ Sort: Parameters</option>
                  <option value="versions">⇅ Sort: Most Versions</option>
                </select>
              </div>

              {/* View Mode Toggle (Grid / Table) */}
              <div className="view-mode-toggle">
                <button
                  className={`btn-icon ${viewMode === 'grid' ? 'active' : ''}`}
                  onClick={() => setViewMode('grid')}
                  title="Grid view"
                  id="btn-view-grid"
                >
                  <Grid size={15} />
                </button>
                <button
                  className={`btn-icon ${viewMode === 'table' ? 'active' : ''}`}
                  onClick={() => setViewMode('table')}
                  title="Table view"
                  id="btn-view-table"
                >
                  <List size={15} />
                </button>
              </div>

              {/* Mobile Sidebar Toggle */}
              <button
                className="mobile-sidebar-toggle"
                onClick={() => setIsMobileSidebarOpen(!isMobileSidebarOpen)}
                title="Filters"
                id="btn-toggle-mobile-sidebar"
              >
                <SlidersHorizontal size={14} />
                <span>Filters</span>
              </button>

              <button
                type="button"
                className="btn btn-secondary"
                onClick={() => navigate('/admin?tab=architectures')}
                title="Manage and perform full CRUD on Architecture Families"
                id="btn-manage-arch-taxonomies"
                style={{ fontSize: '0.82rem', gap: '0.4rem', padding: '0.5rem 0.75rem' }}
              >
                <Cpu size={14} />
                <span>Architecture Families</span>
              </button>

              {/* Register New Model Button (PRESERVED AS REQUESTED) */}
              <button
                className="btn btn-primary hf-btn-add-model"
                onClick={() => setIsRegisterModalOpen(true)}
                id="btn-register-model"
              >
                <Plus size={15} />
                <span>Add Model</span>
              </button>
            </div>
          </div>

          {/* Active Filter Badges Bar */}
          {hasAnyFilterActive && (
            <div className="hf-active-filters-bar">
              <span className="active-filters-title">Active Filters:</span>

              {selectedTask !== 'ALL' && (
                <span className="active-filter-badge">
                  <span>Task: {selectedTask}</span>
                  <button onClick={() => setSelectedTask('ALL')}>✕</button>
                </span>
              )}

              {selectedLibrary !== 'ALL' && (
                <span className="active-filter-badge">
                  <span>Library: {selectedLibrary}</span>
                  <button onClick={() => setSelectedLibrary('ALL')}>✕</button>
                </span>
              )}

              {isParamFiltered && (
                <span className="active-filter-badge">
                  <span>
                    Params: {PARAM_STEPS[paramRange[0]]} – {PARAM_STEPS[paramRange[1]]}
                  </span>
                  <button onClick={() => setParamRange([0, 5])}>✕</button>
                </span>
              )}

              {isBaseOnly && (
                <span className="active-filter-badge">
                  <span>Base only</span>
                  <button onClick={() => setIsBaseOnly(false)}>✕</button>
                </span>
              )}

              {isInferenceOnly && (
                <span className="active-filter-badge">
                  <span>Inference Available</span>
                  <button onClick={() => setIsInferenceOnly(false)}>✕</button>
                </span>
              )}

              {selectedHardware !== 'ALL' && (
                <span className="active-filter-badge">
                  <span>Hardware: {selectedHardware}</span>
                  <button onClick={() => setSelectedHardware('ALL')}>✕</button>
                </span>
              )}

              {selectedLanguage !== 'ALL' && (
                <span className="active-filter-badge">
                  <span>Language: {selectedLanguage}</span>
                  <button onClick={() => setSelectedLanguage('ALL')}>✕</button>
                </span>
              )}

              {selectedLicense !== 'ALL' && (
                <span className="active-filter-badge">
                  <span>License: {selectedLicense}</span>
                  <button onClick={() => setSelectedLicense('ALL')}>✕</button>
                </span>
              )}

              {selectedTag && (
                <span className="active-filter-badge">
                  <span>Tag: #{selectedTag}</span>
                  <button onClick={() => setSelectedTag(null)}>✕</button>
                </span>
              )}

              {internalSearch && (
                <span className="active-filter-badge">
                  <span>Search: "{internalSearch}"</span>
                  <button onClick={() => setInternalSearch('')}>✕</button>
                </span>
              )}

              <button className="btn-clear-all" onClick={resetAllFilters}>
                Clear all
              </button>
            </div>
          )}

          {/* Model Cards Grid / Table View */}
          {loading ? (
            <div className="loading-state-container">
              <div className="loading-spinner"></div>
              <p>Querying sovereign model catalog & taxonomy...</p>
            </div>
          ) : filteredModels.length === 0 ? (
            <div className="empty-catalog-state glass-panel">
              <Layers size={44} className="empty-icon" />
              {models.length === 0 && !hasAnyFilterActive ? (
                <>
                  <h3>Model catalog is empty</h3>
                  <p>No models have been registered yet (Database is at Point Zero).</p>
                  <button
                    className="btn btn-primary"
                    onClick={() => setIsRegisterModalOpen(true)}
                    style={{ marginTop: '0.8rem' }}
                  >
                    <Plus size={15} />
                    <span>Register First Model</span>
                  </button>
                </>
              ) : (
                <>
                  <h3>No models found matching criteria</h3>
                  <p>Try resetting tasks, libraries, languages, or widening your search filters.</p>
                  <button className="btn btn-secondary" onClick={resetAllFilters}>
                    Reset All Filters
                  </button>
                </>
              )}
            </div>
          ) : viewMode === 'grid' ? (
            <div className="hf-models-grid">
              {filteredModels.map((model) => {
                const latest = model.versions?.[0];
                const paramText = latest?.parameters_count
                  ? latest.parameters_count >= 1e9
                    ? `${(latest.parameters_count / 1e9).toFixed(1).replace('.0', '')}B`
                    : `${(latest.parameters_count / 1e6).toFixed(0)}M`
                  : null;

                const displayName = model.name.includes('/')
                  ? model.name
                  : `${model.owner_username || 'sovereign'}/${model.name}`;

                const relativeTime = getRelativeTime(model.created_at);
                const hasInference =
                  model.versions?.some((v) => v.lifecycle_state === 'DEPLOYED') ||
                  (model.tags || []).some((t) =>
                    ['vllm', 'serving', 'inference', 'production', 'llama.cpp'].includes(t.toLowerCase())
                  );

                return (
                  <div
                    key={model.id}
                    className="hf-model-card"
                    onClick={() => onSelectModel(model)}
                    id={`model-card-${model.id}`}
                  >
                    <div className="hf-card-top-row" style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
                      <div style={{ display: 'flex', alignItems: 'center', gap: '0.6rem', minWidth: 0, flex: 1 }}>
                        <div className="hf-card-avatar">
                          {getModelOrgAvatar(displayName)}
                        </div>
                        <span className="hf-card-model-name" title={displayName}>
                          {displayName}
                        </span>
                      </div>
                      <button
                        type="button"
                        className="btn-icon-tiny"
                        title="Edit Architecture Family"
                        onClick={(e) => {
                          e.stopPropagation();
                          setEditingArchModel(model);
                          setIsEditArchModalOpen(true);
                        }}
                        id={`btn-edit-card-arch-${model.id}`}
                        style={{ opacity: 0.7 }}
                      >
                        <Edit2 size={12} />
                      </button>
                    </div>

                    <div className="hf-card-bottom-row">
                      {/* Task */}
                      <span className="hf-card-meta-task">
                        <TaskMetaIcon taskType={model.task_type} />
                        <span>{formatTaskLabel(model.task_type)}</span>
                      </span>

                      <span className="hf-meta-sep">•</span>

                      {/* Parameters */}
                      {paramText && (
                        <>
                          <span className="hf-card-meta-param">
                            <span className="hf-param-icon">⚑</span>
                            <span>{paramText}</span>
                          </span>
                          <span className="hf-meta-sep">•</span>
                        </>
                      )}

                      {/* Version & Lifecycle */}
                      {latest && (
                        <>
                          <span className="version-tag-pill" style={{ fontSize: '0.72rem', padding: '0.1rem 0.35rem' }}>
                            v{latest.version_tag}
                          </span>
                          <span className={`badge badge-${latest.lifecycle_state.toLowerCase()}`} style={{ fontSize: '0.68rem', padding: '0.1rem 0.35rem' }}>
                            {latest.lifecycle_state}
                          </span>
                          <span className="hf-meta-sep">•</span>
                        </>
                      )}

                      {/* Updated time */}
                      <span className="hf-card-meta-time">
                        Updated {relativeTime}
                      </span>

                      {hasInference && (
                        <>
                          <span className="hf-meta-sep">•</span>
                          <span className="hf-card-meta-inference" title="Inference Available">
                            ⚡
                          </span>
                        </>
                      )}
                    </div>
                  </div>
                );
              })}
            </div>
          ) : (
            <div className="data-table-container">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Model</th>
                    <th>Task</th>
                    <th>Framework & Arch</th>
                    <th>Parameters</th>
                    <th>Language</th>
                    <th>Version</th>
                    <th>Status</th>
                    <th>Owner</th>
                    <th style={{ textAlign: 'right' }}>Action</th>
                  </tr>
                </thead>
                <tbody>
                  {filteredModels.map((model) => {
                    const latest = model.versions?.[0];
                    const paramText = latest?.parameters_count
                      ? latest.parameters_count >= 1e9
                        ? `${(latest.parameters_count / 1e9).toFixed(1).replace('.0', '')}B`
                        : `${(latest.parameters_count / 1e6).toFixed(0)}M`
                      : '—';

                    const displayName = model.name.includes('/')
                      ? model.name
                      : `${model.owner_username || 'sovereign'}/${model.name}`;

                    const relativeTime = getRelativeTime(model.created_at);

                    return (
                      <tr
                        key={model.id}
                        onClick={() => onSelectModel(model)}
                        id={`model-row-${model.id}`}
                      >
                        <td>
                          <div className="table-entity-cell">
                            <div className="table-entity-avatar">
                              {getModelOrgAvatar(displayName)}
                            </div>
                            <div className="table-entity-info">
                              <span className="table-entity-name" title={displayName}>
                                {displayName}
                              </span>
                              <span className="table-entity-sub">Updated {relativeTime}</span>
                            </div>
                          </div>
                        </td>
                        <td>
                          <span className="table-task-pill">
                            <TaskMetaIcon taskType={model.task_type} />
                            <span>{formatTaskLabel(model.task_type)}</span>
                          </span>
                        </td>
                        <td>
                          <div className="table-framework-arch">
                            <span className="badge badge-framework">{model.framework}</span>
                            {model.runtime_engine && (
                              <span
                                className="badge badge-runtime"
                                style={{
                                  fontSize: '0.68rem',
                                  padding: '0.1rem 0.35rem',
                                  background: 'rgba(99, 102, 241, 0.12)',
                                  color: '#818cf8',
                                  border: '1px solid rgba(99, 102, 241, 0.3)',
                                  borderRadius: '4px',
                                }}
                              >
                                {model.runtime_engine}
                              </span>
                            )}
                            <div style={{ display: 'inline-flex', alignItems: 'center', gap: '0.3rem' }}>
                              <code className="table-arch-code">
                                {model.architecture_family || model.architecture}
                              </code>
                              <button
                                type="button"
                                className="btn-icon-tiny"
                                title="Edit Architecture Family"
                                onClick={(e) => {
                                  e.stopPropagation();
                                  setEditingArchModel(model);
                                  setIsEditArchModalOpen(true);
                                }}
                                id={`btn-edit-arch-${model.id}`}
                              >
                                <Edit2 size={11} />
                              </button>
                            </div>
                            {model.model_variant && (
                              <span
                                style={{
                                  fontSize: '0.72rem',
                                  color: 'var(--text-muted)',
                                  fontFamily: 'var(--font-mono)',
                                }}
                              >
                                ({model.model_variant})
                              </span>
                            )}
                          </div>
                        </td>
                        <td>
                          <span className="table-param-pill">
                            {paramText}
                          </span>
                        </td>
                        <td>
                          <span className="table-lang-pill">
                            {model.language || 'fa'}
                          </span>
                        </td>
                        <td>
                          {latest ? (
                            <span className="version-tag-pill">v{latest.version_tag}</span>
                          ) : (
                            <span style={{ color: '#64748b' }}>—</span>
                          )}
                        </td>
                        <td>
                          {latest ? (
                            <span className={`badge badge-${latest.lifecycle_state.toLowerCase()}`}>
                              {latest.lifecycle_state}
                            </span>
                          ) : (
                            <span style={{ color: '#64748b' }}>—</span>
                          )}
                        </td>
                        <td>
                          <span style={{ fontSize: '0.78rem', color: 'var(--text-muted)' }}>
                            {model.owner_username || 'sovereign'}
                          </span>
                        </td>
                        <td style={{ textAlign: 'right' }}>
                          <button
                            className="btn btn-secondary table-inspect-btn"
                            onClick={(e) => {
                              e.stopPropagation();
                              onSelectModel(model);
                            }}
                          >
                            <span>Inspect</span>
                            <ChevronRight size={13} />
                          </button>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </div>

      {/* =================================================================== */}
      {/* REGISTER MODEL MODAL WITH CUSTOM TASK & FRAMEWORK SUPPORT           */}
      {/* =================================================================== */}
      {isRegisterModalOpen && (
        <div className="modal-backdrop" onClick={() => setIsRegisterModalOpen(false)}>
          <div className="modal-content" onClick={(e) => e.stopPropagation()} style={{ maxWidth: '620px' }}>
            <div className="modal-header">
              <div className="modal-title-group">
                <Layers size={18} className="text-cyan" />
                <h3>Register ProvenanceHub Model</h3>
              </div>
              <button
                className="btn-icon"
                onClick={() => setIsRegisterModalOpen(false)}
                aria-label="Close"
              >
                <X size={18} />
              </button>
            </div>

            <form onSubmit={handleRegisterSubmit}>
              <div className="modal-body">
                {/* Target Project Boundary Selection */}
                <div className="form-group">
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '0.35rem' }}>
                    <label className="form-label" style={{ margin: 0 }}>Target Project Boundary <span className="required-star">*</span></label>
                    <button
                      type="button"
                      className="btn btn-secondary"
                      style={{
                        padding: '0.15rem 0.55rem',
                        fontSize: '0.74rem',
                        display: 'inline-flex',
                        alignItems: 'center',
                        gap: '0.3rem',
                        color: '#38bdf8',
                        background: 'rgba(56, 189, 248, 0.12)',
                        border: '1px solid rgba(56, 189, 248, 0.3)',
                      }}
                      onClick={() => setIsCreateProjectModalOpen(true)}
                      id="btn-open-create-proj-from-model"
                    >
                      <FolderPlus size={12} />
                      <span>+ New Project</span>
                    </button>
                  </div>
                  <select
                    className="select-field"
                    value={formData.project_id || (projects[0]?.id || '')}
                    onChange={(e) => setFormData({ ...formData, project_id: e.target.value })}
                    required
                  >
                    {projects.length === 0 ? (
                      <option value="" disabled>
                        No project boundaries found. Click + New Project above.
                      </option>
                    ) : (
                      projects.map((p) => (
                        <option key={p.id} value={p.id}>
                          {p.name} ({p.description || 'Project Boundary'})
                        </option>
                      ))
                    )}
                  </select>
                </div>

                <div className="form-group">
                  <label className="form-label">Model Identifier Name <span className="required-star">*</span></label>
                  <input
                    type="text"
                    required
                    placeholder="e.g. qwen-2.5-14b-persian-sft or mistral-persian-instruct"
                    className="input-field"
                    value={formData.name}
                    onChange={(e) =>
                      setFormData({ ...formData, name: e.target.value })
                    }
                  />
                </div>

                <div className="form-row">
                  {/* Framework with Custom definition */}
                  <div className="form-group">
                    <label className="form-label">Framework <span className="required-star">*</span></label>
                    {!isCustomFramework ? (
                      <select
                        className="select-field"
                        value={formData.framework}
                        onChange={(e) => {
                          if (e.target.value === '__CUSTOM__') {
                            setIsCustomFramework(true);
                            setCustomFramework('');
                          } else {
                            setFormData({ ...formData, framework: e.target.value });
                          }
                        }}
                      >
                        <option value="PyTorch">PyTorch</option>
                        <option value="Transformers">Transformers</option>
                        <option value="vLLM">vLLM</option>
                        <option value="Diffusers">Diffusers</option>
                        <option value="ONNX">ONNX</option>
                        <option value="GGUF">GGUF</option>
                        <option value="TensorFlow">TensorFlow</option>
                        <option value="JAX">JAX</option>
                        <option value="__CUSTOM__">+ Custom Framework...</option>
                      </select>
                    ) : (
                      <div style={{ display: 'flex', gap: '0.4rem' }}>
                        <input
                          type="text"
                          required
                          placeholder="e.g. SGLang, TensorRT-LLM, Triton"
                          className="input-field"
                          value={customFramework}
                          onChange={(e) => setCustomFramework(e.target.value)}
                          autoFocus
                        />
                        <button
                          type="button"
                          className="btn btn-secondary"
                          style={{ padding: '0 0.6rem' }}
                          onClick={() => setIsCustomFramework(false)}
                          title="Back to predefined list"
                        >
                          ✕
                        </button>
                      </div>
                    )}
                  </div>

                  {/* Task Type with Dynamic and Custom definition */}
                  <div className="form-group">
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                      <label className="form-label">Task Type <span className="required-star">*</span></label>
                      <a
                        href="/admin/users?tab=taxonomies"
                        target="_blank"
                        rel="noreferrer"
                        className="modal-field-referral-link"
                        title="Manage task taxonomies in Admin Console"
                      >
                        Manage Taxonomies ↗
                      </a>
                    </div>
                    {!isCustomTask ? (
                      <select
                        className="select-field"
                        value={formData.task_type || 'text-generation'}
                        onChange={(e) => {
                          if (e.target.value === '__CUSTOM__') {
                            setIsCustomTask(true);
                            setCustomTask('');
                          } else {
                            const nextTask = e.target.value;
                            const taskPriorities = TASK_FAMILY_PRIORITIES[nextTask];
                            const updates: Partial<ModelCreatePayload> = { task_type: nextTask };
                            if (taskPriorities && taskPriorities.length > 0 && !isCustomFamily && (formData.architecture_family === 'Transformer' || !formData.architecture_family)) {
                              updates.architecture_family = taskPriorities[0];
                            }
                            setFormData({ ...formData, ...updates });
                          }
                        }}
                      >
                        {groupedTaskTypes.map((group) => (
                          <optgroup key={group.category} label={group.label}>
                            {group.tasks.map((t) => (
                              <option key={t.id} value={t.slug}>
                                {t.name}
                              </option>
                            ))}
                          </optgroup>
                        ))}
                        <optgroup label="Custom">
                          <option value="__CUSTOM__">+ Custom Task Type...</option>
                        </optgroup>
                      </select>
                    ) : (
                      <div style={{ display: 'flex', gap: '0.4rem' }}>
                        <input
                          type="text"
                          required
                          placeholder="e.g. reranking, document-parsing, ocr"
                          className="input-field"
                          value={customTask}
                          onChange={(e) => setCustomTask(e.target.value)}
                          autoFocus
                        />
                        <button
                          type="button"
                          className="btn btn-secondary"
                          style={{ padding: '0 0.6rem' }}
                          onClick={() => setIsCustomTask(false)}
                          title="Back to predefined list"
                        >
                          ✕
                        </button>
                      </div>
                    )}
                  </div>
                </div>

                <div className="form-row">
                  {/* License */}
                  <div className="form-group">
                    <label className="form-label">License <span className="required-star">*</span></label>
                    {!isCustomLicense ? (
                      <select
                        className="select-field"
                        value={formData.license || 'Apache-2.0'}
                        onChange={(e) => {
                          if (e.target.value === '__CUSTOM__') {
                            setIsCustomLicense(true);
                            setCustomLicense('');
                          } else {
                            setFormData({ ...formData, license: e.target.value });
                          }
                        }}
                      >
                        <option value="Apache-2.0">Apache-2.0</option>
                        <option value="MIT">MIT</option>
                        <option value="Llama-3-Community">Llama-3-Community</option>
                        <option value="Sovereign-Proprietary">Sovereign-Proprietary</option>
                        <option value="DeepSeek-License">DeepSeek-License</option>
                        <option value="OpenRAIL">OpenRAIL</option>
                        <option value="__CUSTOM__">+ Custom License...</option>
                      </select>
                    ) : (
                      <div style={{ display: 'flex', gap: '0.4rem' }}>
                        <input
                          type="text"
                          required
                          placeholder="e.g. CC-BY-4.0, BSD-3-Clause"
                          className="input-field"
                          value={customLicense}
                          onChange={(e) => setCustomLicense(e.target.value)}
                          autoFocus
                        />
                        <button
                          type="button"
                          className="btn btn-secondary"
                          style={{ padding: '0 0.6rem' }}
                          onClick={() => setIsCustomLicense(false)}
                          title="Back to predefined list"
                        >
                          ✕
                        </button>
                      </div>
                    )}
                  </div>

                  {/* Primary Language */}
                  <div className="form-group">
                    <label className="form-label">Primary Language <span className="required-star">*</span></label>
                    <select
                      className="select-field"
                      value={formData.language || 'fa'}
                      onChange={(e) =>
                        setFormData({ ...formData, language: e.target.value })
                      }
                    >
                      <option value="fa">Persian</option>
                      <option value="bilingual">Bilingual (FA/EN)</option>
                      <option value="en">English</option>
                      <option value="ar">Arabic</option>
                      <option value="multilingual">Multilingual</option>
                    </select>
                  </div>
                </div>

                {/* Architecture Family & Model Variant */}
                <div className="form-row">
                  <div className="form-group">
                    <label className="form-label">
                      Architecture Family <span className="required-star">*</span>
                    </label>
                    {!isCustomFamily ? (
                      <select
                        className="select-field"
                        value={formData.architecture_family || 'Transformer'}
                        onChange={(e) => {
                          if (e.target.value === '__CUSTOM__') {
                            setIsCustomFamily(true);
                            setCustomFamily('');
                          } else {
                            setFormData({ ...formData, architecture_family: e.target.value });
                          }
                        }}
                      >
                        {(() => {
                          const currentPriorities = TASK_FAMILY_PRIORITIES[formData.task_type || ''] || [];
                          const remaining = ALL_ARCHITECTURE_FAMILIES.filter((f) => !currentPriorities.includes(f));
                          return (
                            <>
                              {currentPriorities.length > 0 && (
                                <optgroup label={`Recommended for ${formatTaskLabel(formData.task_type || '')}`}>
                                  {currentPriorities.map((f) => (
                                    <option key={f} value={f}>
                                      {f}
                                    </option>
                                  ))}
                                </optgroup>
                              )}
                              <optgroup label={currentPriorities.length > 0 ? 'Other Architectures' : 'Standard Architectures'}>
                                {remaining.map((f) => (
                                  <option key={f} value={f}>
                                    {f}
                                  </option>
                                ))}
                              </optgroup>
                              <optgroup label="Custom">
                                <option value="__CUSTOM__">+ Custom Architecture Family...</option>
                              </optgroup>
                            </>
                          );
                        })()}
                      </select>
                    ) : (
                      <div style={{ display: 'flex', gap: '0.4rem' }}>
                        <input
                          type="text"
                          required
                          placeholder="e.g. YOLO, LayoutLMv3, ConvNeXt"
                          className="input-field"
                          value={customFamily}
                          onChange={(e) => setCustomFamily(e.target.value)}
                          autoFocus
                        />
                        <button
                          type="button"
                          className="btn btn-secondary"
                          style={{ padding: '0 0.6rem' }}
                          onClick={() => setIsCustomFamily(false)}
                          title="Back to predefined list"
                        >
                          ✕
                        </button>
                      </div>
                    )}
                  </div>

                  <div className="form-group">
                    <label className="form-label">Model Variant</label>
                    <input
                      type="text"
                      placeholder="e.g. DocLayout-YOLO"
                      className="input-field"
                      value={formData.model_variant || ''}
                      onChange={(e) =>
                        setFormData({ ...formData, model_variant: e.target.value })
                      }
                    />
                  </div>
                </div>

                {/* Architecture Class & Runtime / Serving Engine */}
                <div className="form-row">
                  <div className="form-group">
                    <label className="form-label">Architecture Class</label>
                    <input
                      type="text"
                      placeholder="e.g. LayoutLMv3ForTokenClassification"
                      className="input-field"
                      value={formData.architecture_class || ''}
                      onChange={(e) =>
                        setFormData({ ...formData, architecture_class: e.target.value })
                      }
                    />
                  </div>

                  <div className="form-group">
                    <label className="form-label">Runtime / Serving Engine</label>
                    <input
                      type="text"
                      placeholder="e.g. TensorRT, vLLM, Triton"
                      className="input-field"
                      value={formData.runtime_engine || ''}
                      onChange={(e) =>
                        setFormData({ ...formData, runtime_engine: e.target.value })
                      }
                    />
                  </div>
                </div>

                {/* Model Format */}
                <div className="form-row">
                  <div className="form-group">
                    <label className="form-label">Model Format</label>
                    {!isCustomFormat ? (
                      <select
                        className="select-field"
                        value={formData.model_format || ''}
                        onChange={(e) => {
                          if (e.target.value === '__CUSTOM__') {
                            setIsCustomFormat(true);
                            setCustomFormat('');
                          } else {
                            setFormData({ ...formData, model_format: e.target.value });
                          }
                        }}
                      >
                        <option value="">(Not specified)</option>
                        <option value="Safetensors">Safetensors</option>
                        <option value="PyTorch">PyTorch (.pt / .bin)</option>
                        <option value="ONNX">ONNX</option>
                        <option value="TensorRT Engine">TensorRT Engine (.plan / .engine)</option>
                        <option value="GGUF">GGUF</option>
                        <option value="__CUSTOM__">+ Custom Format...</option>
                      </select>
                    ) : (
                      <div style={{ display: 'flex', gap: '0.4rem' }}>
                        <input
                          type="text"
                          placeholder="e.g. OpenVINO, CoreML"
                          className="input-field"
                          value={customFormat}
                          onChange={(e) => setCustomFormat(e.target.value)}
                          autoFocus
                        />
                        <button
                          type="button"
                          className="btn btn-secondary"
                          style={{ padding: '0 0.6rem' }}
                          onClick={() => setIsCustomFormat(false)}
                          title="Back to predefined list"
                        >
                          ✕
                        </button>
                      </div>
                    )}
                  </div>
                  <div className="form-group">
                    {/* Spacer to maintain grid alignment */}
                  </div>
                </div>

                <div className="form-group">
                  <label className="form-label">Description & Capabilities</label>
                  <textarea
                    rows={3}
                    placeholder="Describe model domain, tokenizer details, sovereign training objective..."
                    className="textarea-field"
                    value={formData.description || ''}
                    onChange={(e) =>
                      setFormData({ ...formData, description: e.target.value })
                    }
                  />
                </div>

                <div className="form-group">
                  <label className="form-label">Domain Tags (comma separated)</label>
                  <input
                    type="text"
                    placeholder="e.g. persian, instruction-tuned, math, medical, c4-cleaned"
                    className="input-field"
                    value={tagInput}
                    onChange={(e) => setTagInput(e.target.value)}
                  />
                </div>
              </div>

              <div className="modal-footer">
                <button
                  type="button"
                  className="btn btn-secondary"
                  onClick={() => setIsRegisterModalOpen(false)}
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  className="btn btn-primary"
                  disabled={isSubmitting || !formData.name}
                >
                  {isSubmitting ? 'Registering...' : 'Register Model'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* =================================================================== */}
      {/* GUI CREATE PROJECT MODAL                                             */}
      {/* =================================================================== */}
      <CreateProjectModal
        isOpen={isCreateProjectModalOpen}
        onClose={() => setIsCreateProjectModalOpen(false)}
        onProjectCreated={(newProj) => {
          setProjects((prev) => [newProj, ...prev]);
          setFormData((prev) => ({ ...prev, project_id: newProj.id }));
        }}
      />

      {/* Edit Architecture Modal */}
      <EditArchitectureModal
        isOpen={isEditArchModalOpen}
        model={editingArchModel}
        onClose={() => {
          setIsEditArchModalOpen(false);
          setEditingArchModel(null);
        }}
        onSuccess={(updated) => {
          setModels((prev) => prev.map((m) => (m.id === updated.id ? { ...m, ...updated } : m)));
        }}
      />

      {/* =================================================================== */}
      {/* EMBEDDED HUGGING FACE STYLES                                        */}
      {/* =================================================================== */}
      <style>{`
        .model-catalog-page {
          display: flex;
          flex-direction: column;
          gap: 1rem;
          width: 100%;
          min-width: 0;
        }

        /* ================================================================ */
        /* HUGGING FACE TWO-COLUMN LAYOUT CONTAINER                         */
        /* ================================================================ */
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

        /* ================================================================ */
        /* AUTHENTIC HUGGING FACE SIDEBAR STYLING                           */
        /* ================================================================ */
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

        /* Pinned Non-Clipping Top Category Tabs Bar */
        .hf-sidebar-top-tabs-bar {
          background: #0d1322;
          border-bottom: 1px solid rgba(255, 255, 255, 0.08);
          padding: 0.65rem 0.6rem;
          flex-shrink: 0;
          z-index: 10;
        }

        .hf-top-tabs {
          display: flex;
          align-items: center;
          justify-content: space-between;
          gap: 0.2rem;
          width: 100%;
        }

        .hf-tab-btn {
          background: transparent;
          border: none;
          color: #94a3b8;
          font-size: 0.72rem;
          font-weight: 500;
          padding: 0.28rem 0.45rem;
          border-radius: 6px;
          cursor: pointer;
          display: flex;
          align-items: center;
          gap: 0.25rem;
          white-space: nowrap;
          transition: all 0.15s ease;
        }

        .hf-tab-btn:hover {
          color: #ffffff;
          background: rgba(255, 255, 255, 0.07);
        }

        .hf-tab-btn.active {
          background: rgba(255, 255, 255, 0.14);
          color: #ffffff;
          font-weight: 600;
        }

        .hf-tab-badge {
          background: #1e293b;
          color: #38bdf8;
          font-size: 0.62rem;
          font-weight: 700;
          width: 15px;
          height: 15px;
          border-radius: 50%;
          display: flex;
          align-items: center;
          justify-content: center;
          border: 1px solid rgba(56, 189, 248, 0.35);
        }

        /* Scrollable Sidebar Body with all sections */
        .hf-sidebar-scroll-area {
          flex: 1;
          overflow-y: auto;
          padding: 1rem 0.9rem 2rem 0.9rem;
          display: flex;
          flex-direction: column;
          gap: 1.35rem;
          scroll-behavior: smooth;
          scrollbar-width: thin;
          scrollbar-color: rgba(255, 255, 255, 0.15) transparent;
        }

        .hf-sidebar-scroll-area::-webkit-scrollbar {
          width: 5px;
        }
        .hf-sidebar-scroll-area::-webkit-scrollbar-thumb {
          background: rgba(255, 255, 255, 0.15);
          border-radius: 4px;
        }

        /* Section Block */
        .hf-section {
          display: flex;
          flex-direction: column;
          gap: 0.65rem;
          scroll-margin-top: 0.5rem;
        }

        .hf-section-header {
          display: flex;
          align-items: center;
          justify-content: space-between;
        }

        .hf-section-title {
          font-size: 0.82rem;
          font-weight: 600;
          color: #94a3b8;
          letter-spacing: -0.01em;
        }

        .hf-btn-reset {
          background: transparent;
          border: none;
          color: #64748b;
          font-size: 0.72rem;
          display: flex;
          align-items: center;
          gap: 0.3rem;
          cursor: pointer;
          padding: 0.15rem 0.35rem;
          border-radius: 4px;
          transition: all 0.15s ease;
        }

        .hf-btn-reset:hover {
          color: #38bdf8;
          background: rgba(56, 189, 248, 0.08);
        }

        /* Pills Wrap Container */
        .hf-pills-wrap {
          display: flex;
          flex-wrap: wrap;
          gap: 0.4rem;
        }

        /* Pill Button (Inactive dark state) */
        .hf-pill {
          background: #141c2b;
          border: 1px solid rgba(255, 255, 255, 0.08);
          color: #cbd5e1;
          font-size: 0.75rem;
          font-weight: 500;
          padding: 0.32rem 0.6rem;
          border-radius: 6px;
          cursor: pointer;
          display: inline-flex;
          align-items: center;
          gap: 0.4rem;
          transition: all 0.15s ease;
          line-height: 1.2;
          user-select: none;
        }

        .hf-pill:hover {
          background: #1e293b;
          border-color: rgba(255, 255, 255, 0.18);
          color: #ffffff;
          transform: translateY(-1px);
        }

        /* Pill Button (ACTIVE STATE - AUTHENTIC WHITE PILL) */
        .hf-pill.selected {
          background: #ffffff !important;
          color: #0b0f19 !important;
          border-color: #ffffff !important;
          font-weight: 600 !important;
          box-shadow: 0 2px 8px rgba(0, 0, 0, 0.35);
          transform: translateY(-1px);
        }

        .hf-pill.selected span {
          color: #0b0f19 !important;
        }

        .hf-pill-x {
          font-size: 0.75rem;
          font-weight: 800;
          color: #0b0f19 !important;
          margin-left: 0.2rem;
          display: inline-flex;
          align-items: center;
          justify-content: center;
          border-radius: 50%;
          width: 14px;
          height: 14px;
          transition: background 0.15s;
        }

        .hf-pill-x:hover {
          background: rgba(0, 0, 0, 0.12);
        }

        /* + More Pill */
        .hf-pill-more {
          background: rgba(255, 255, 255, 0.04);
          border-color: rgba(255, 255, 255, 0.06);
          color: #64748b;
          font-size: 0.72rem;
        }

        .hf-pill-more:hover {
          background: rgba(255, 255, 255, 0.08);
          color: #cbd5e1;
        }

        /* ================================================================ */
        /* PARAMETERS SLIDER STYLING (MATCHING SCREENSHOT)                  */
        /* ================================================================ */
        .hf-param-slider-container {
          display: flex;
          flex-direction: column;
          gap: 0.5rem;
          padding: 0.25rem 0.2rem;
        }

        .hf-slider-labels {
          display: flex;
          justify-content: space-between;
          align-items: center;
          font-size: 0.7rem;
          color: #64748b;
          font-weight: 500;
          user-select: none;
        }

        .hf-step-label {
          padding: 0.1rem 0.35rem;
          border-radius: 4px;
          transition: all 0.15s ease;
        }

        .hf-step-label.in-range {
          color: #94a3b8;
        }

        /* Active Handle Badge like < 1B and > 500B */
        .hf-step-label.active-handle-badge {
          background: #141c2b;
          border: 1px solid rgba(255, 255, 255, 0.18);
          color: #ffffff;
          font-weight: 600;
          box-shadow: 0 1px 4px rgba(0, 0, 0, 0.3);
        }

        .hf-slider-track-wrap {
          position: relative;
          height: 18px;
          display: flex;
          align-items: center;
        }

        .hf-slider-track-bg {
          position: absolute;
          width: 100%;
          height: 3px;
          background: #1e293b;
          border-radius: 9999px;
        }

        .hf-slider-track-fill {
          position: absolute;
          height: 3px;
          background: #38bdf8;
          border-radius: 9999px;
          box-shadow: 0 0 8px rgba(56, 189, 248, 0.5);
          pointer-events: none;
        }

        .hf-slider-tick {
          position: absolute;
          width: 2px;
          height: 7px;
          background: #334155;
          transform: translateX(-50%);
          cursor: pointer;
          transition: background 0.15s;
        }

        .hf-slider-tick.tick-active {
          background: #38bdf8;
        }

        .hf-slider-handle {
          position: absolute;
          width: 15px;
          height: 15px;
          border-radius: 50%;
          background: #ffffff;
          border: 2px solid #0b0f19;
          box-shadow: 0 0 6px rgba(255, 255, 255, 0.5);
          transform: translateX(-50%);
          cursor: grab;
          transition: transform 0.1s ease, box-shadow 0.15s ease;
          z-index: 3;
          touch-action: none;
          user-select: none;
        }

        .hf-slider-handle:hover,
        .hf-slider-handle:active,
        .hf-slider-handle.dragging {
          transform: translateX(-50%) scale(1.35);
          box-shadow: 0 0 12px rgba(56, 189, 248, 0.9);
          background: #f8fafc;
          cursor: grabbing;
        }

        /* Hardware button & drawer */
        .hf-btn-hardware {
          width: 100%;
          background: #141c2b;
          border: 1px solid rgba(255, 255, 255, 0.08);
          color: #94a3b8;
          font-size: 0.75rem;
          padding: 0.5rem 0.75rem;
          border-radius: 6px;
          cursor: pointer;
          display: flex;
          align-items: center;
          gap: 0.5rem;
          transition: all 0.15s ease;
        }

        .hf-btn-hardware:hover, .hf-btn-hardware.active {
          background: #1e293b;
          color: #ffffff;
          border-color: rgba(255, 255, 255, 0.18);
        }

        .hf-hardware-drawer {
          display: flex;
          flex-direction: column;
          gap: 0.25rem;
          padding: 0.5rem;
          background: #101726;
          border: 1px solid rgba(255, 255, 255, 0.08);
          border-radius: 6px;
        }

        .hf-hardware-opt {
          background: transparent;
          border: none;
          color: #cbd5e1;
          font-size: 0.72rem;
          padding: 0.35rem 0.5rem;
          border-radius: 4px;
          display: flex;
          align-items: center;
          justify-content: space-between;
          cursor: pointer;
          text-align: left;
        }

        .hf-hardware-opt:hover {
          background: rgba(255, 255, 255, 0.06);
          color: #ffffff;
        }

        .hf-hardware-opt.selected {
          background: rgba(56, 189, 248, 0.12);
          color: #38bdf8;
          font-weight: 600;
        }

        /* Light theme overrides for hardware filter */
        [data-theme="light"] .hf-btn-hardware {
          background: #ffffff;
          border: 1px solid rgba(0, 0, 0, 0.12);
          color: #334155;
          box-shadow: 0 1px 2px rgba(0, 0, 0, 0.03);
        }

        [data-theme="light"] .hf-btn-hardware:hover,
        [data-theme="light"] .hf-btn-hardware.active {
          background: #f1f5f9;
          color: #0f172a;
          border-color: rgba(2, 132, 199, 0.4);
        }

        [data-theme="light"] .hf-hardware-drawer {
          background: #ffffff;
          border: 1px solid rgba(0, 0, 0, 0.1);
          box-shadow: 0 4px 12px rgba(0, 0, 0, 0.08);
        }

        [data-theme="light"] .hf-hardware-opt {
          color: #334155;
        }

        [data-theme="light"] .hf-hardware-opt:hover {
          background: #f1f5f9;
          color: #0f172a;
        }

        [data-theme="light"] .hf-hardware-opt.selected {
          background: #e0f2fe;
          color: #0284c7;
          font-weight: 600;
        }

        /* ================================================================ */
        /* RIGHT CONTENT AREA STYLING                                       */
        /* ================================================================ */
        .hf-main-content {
          display: flex;
          flex-direction: column;
          gap: 0.9rem;
          min-width: 0;
        }

        /* Authentic Hugging Face Top Toolbar Header */
        .hf-models-header {
          display: flex;
          align-items: center;
          justify-content: space-between;
          gap: 1rem;
          flex-wrap: wrap;
          padding: 0.2rem 0;
        }

        .hf-models-header-left {
          display: flex;
          align-items: center;
          gap: 1.25rem;
          flex-wrap: wrap;
        }

        .hf-models-title-group {
          display: flex;
          align-items: baseline;
          gap: 0.55rem;
        }

        .hf-models-title {
          font-size: 1.35rem;
          font-weight: 700;
          color: #ffffff;
          margin: 0;
          line-height: 1;
          letter-spacing: -0.02em;
        }

        .hf-models-count {
          font-size: 1.15rem;
          font-weight: 400;
          color: #64748b;
          line-height: 1;
        }

        .hf-filter-by-name-wrap {
          position: relative;
          display: flex;
          align-items: center;
        }

        .hf-filter-search-icon {
          position: absolute;
          left: 0.8rem;
          color: #64748b;
          pointer-events: none;
        }

        .hf-filter-by-name-input {
          background: #0f172a;
          border: 1px solid rgba(255, 255, 255, 0.12);
          border-radius: 9999px;
          padding: 0.38rem 1.8rem 0.38rem 2.2rem;
          color: #ffffff;
          font-size: 0.78rem;
          width: 170px;
          outline: none;
          transition: all 0.15s ease;
        }

        .hf-filter-by-name-input:focus {
          width: 220px;
          border-color: #38bdf8;
          background: #131d33;
          box-shadow: 0 0 0 2px rgba(56, 189, 248, 0.15);
        }

        .hf-models-header-right {
          display: flex;
          align-items: center;
          gap: 0.6rem;
          flex-wrap: wrap;
        }

        .hf-pill-toggle {
          height: 36px;
          padding: 0 0.85rem;
          border-radius: 9999px;
          border: 1px solid rgba(255, 255, 255, 0.12);
          background: #0d1322;
          color: #94a3b8;
          font-size: 0.8rem;
          font-weight: 500;
          display: inline-flex;
          align-items: center;
          gap: 0.45rem;
          cursor: pointer;
          transition: all 0.15s ease;
          user-select: none;
        }

        .hf-pill-toggle:hover {
          border-color: rgba(255, 255, 255, 0.24);
          color: #ffffff;
          background: #141c2e;
        }

        .hf-pill-toggle.active {
          background: rgba(59, 130, 246, 0.15);
          border-color: #3b82f6;
          color: #60a5fa;
          font-weight: 600;
        }

        .toggle-dot {
          width: 11px;
          height: 11px;
          border-radius: 50%;
          background: #334155;
          border: 1px solid rgba(255, 255, 255, 0.2);
          transition: all 0.15s ease;
        }

        .toggle-dot.active {
          background: #ffffff;
          box-shadow: 0 0 6px #ffffff;
        }

        .inference-pill.active {
          background: rgba(234, 179, 8, 0.12) !important;
          border-color: rgba(234, 179, 8, 0.5) !important;
          color: #fef08a !important;
        }

        .hf-sort-wrap {
          position: relative;
        }

        .hf-sort-select {
          height: 36px;
          background: #0d1322;
          border: 1px solid rgba(255, 255, 255, 0.12);
          border-radius: 9999px;
          padding: 0 1rem;
          font-size: 0.8rem;
          font-weight: 500;
          color: #cbd5e1;
          outline: none;
          cursor: pointer;
          appearance: none;
          -webkit-appearance: none;
          background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='12' height='12' viewBox='0 0 24 24' fill='none' stroke='%2394a3b8' stroke-width='2' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpath d='m6 9 6 6 6-6'/%3E%3C/svg%3E");
          background-repeat: no-repeat;
          background-position: right 0.75rem center;
          padding-right: 2rem;
          transition: all 0.15s ease;
        }

        .hf-sort-select:hover {
          border-color: rgba(255, 255, 255, 0.24);
          color: #ffffff;
        }

        .hf-sort-select:focus {
          border-color: #3b82f6;
        }

        /* Add Model Button (Unified Pill Shape & Royal Blue Theme) */
        .hf-btn-add-model {
          height: 36px;
          padding: 0 1rem;
          border-radius: 9999px;
          background: #2563eb !important;
          color: #ffffff !important;
          font-size: 0.82rem;
          font-weight: 600;
          display: inline-flex;
          align-items: center;
          gap: 0.4rem;
          border: none;
          cursor: pointer;
          transition: all 0.15s ease;
          white-space: nowrap;
          box-shadow: 0 2px 8px rgba(37, 99, 235, 0.35);
        }

        .hf-btn-add-model:hover {
          background: #1d4ed8 !important;
          transform: translateY(-1px);
          box-shadow: 0 4px 12px rgba(37, 99, 235, 0.45);
        }

        .view-mode-toggle {
          display: flex;
          align-items: center;
          background: #0d1322;
          border: 1px solid rgba(255, 255, 255, 0.12);
          border-radius: 8px;
          padding: 2px;
        }

        .view-mode-toggle .btn-icon {
          width: 32px;
          height: 30px;
          border-radius: 6px;
          border: none;
          background: transparent;
          color: #64748b;
          cursor: pointer;
          display: flex;
          align-items: center;
          justify-content: center;
          transition: all 0.15s ease;
        }

        .view-mode-toggle .btn-icon:hover {
          color: #cbd5e1;
        }

        .view-mode-toggle .btn-icon.active {
          background: rgba(255, 255, 255, 0.12);
          color: #ffffff;
        }

        .mobile-sidebar-toggle {
          display: none;
          height: 36px;
          padding: 0 0.85rem;
          background: #0d1322;
          border: 1px solid rgba(255, 255, 255, 0.12);
          border-radius: 9999px;
          color: #cbd5e1;
          font-size: 0.8rem;
          font-weight: 500;
          cursor: pointer;
          align-items: center;
          gap: 0.4rem;
        }

        @media (max-width: 1100px) {
          .mobile-sidebar-toggle {
            display: inline-flex;
          }
          .hf-sidebar {
            display: none;
          }
          .hf-sidebar.open {
            display: flex;
            position: fixed;
            top: 0;
            left: 0;
            bottom: 0;
            width: 320px;
            z-index: 1000;
            box-shadow: 0 0 30px rgba(0, 0, 0, 0.8);
          }
        }

        /* Active Filter Badges */
        .hf-active-filters-bar {
          display: flex;
          align-items: center;
          flex-wrap: wrap;
          gap: 0.45rem;
          padding: 0.45rem 0.75rem;
          background: #0f172a;
          border: 1px solid rgba(255, 255, 255, 0.08);
          border-radius: 8px;
        }

        .active-filters-title {
          font-size: 0.73rem;
          color: #64748b;
          margin-right: 0.2rem;
          font-weight: 500;
        }

        .active-filter-badge {
          display: inline-flex;
          align-items: center;
          gap: 0.35rem;
          padding: 0.18rem 0.5rem;
          border-radius: 6px;
          background: #1e293b;
          border: 1px solid rgba(255, 255, 255, 0.12);
          color: #f1f5f9;
          font-size: 0.72rem;
          font-weight: 500;
        }

        .active-filter-badge button {
          background: none;
          border: none;
          color: #94a3b8;
          cursor: pointer;
          padding: 0;
          font-size: 0.72rem;
          display: flex;
          align-items: center;
          justify-content: center;
        }

        .active-filter-badge button:hover {
          color: #ef4444;
        }

        .btn-clear-all {
          background: transparent;
          border: none;
          color: #38bdf8;
          font-size: 0.72rem;
          cursor: pointer;
          margin-left: auto;
          font-weight: 500;
        }

        .btn-clear-all:hover {
          text-decoration: underline;
        }

        /* Collapsible Advanced Filters Section */
        .hf-advanced-toggle-btn {
          width: 100%;
          display: flex;
          align-items: center;
          justify-content: space-between;
          padding: 0.65rem 0.85rem;
          background: rgba(15, 23, 42, 0.6);
          border: 1px solid rgba(255, 255, 255, 0.08);
          border-radius: 8px;
          color: var(--text-primary, #f1f5f9);
          font-size: 0.82rem;
          cursor: pointer;
          transition: all 0.2s ease;
          margin-top: 0.25rem;
          margin-bottom: 0.75rem;
        }

        .hf-advanced-toggle-btn:hover {
          background: rgba(30, 41, 59, 0.8);
          border-color: rgba(56, 189, 248, 0.3);
        }

        .hf-advanced-filters-body {
          display: flex;
          flex-direction: column;
          gap: 1.25rem;
          padding-top: 0.5rem;
          border-left: 2px solid rgba(56, 189, 248, 0.25);
          padding-left: 0.65rem;
          margin-left: 0.25rem;
        }

        [data-theme="light"] .hf-advanced-toggle-btn {
          background: #f8fafc;
          border-color: #e2e8f0;
          color: #0f172a;
        }

        [data-theme="light"] .hf-advanced-toggle-btn:hover {
          background: #f1f5f9;
          border-color: #cbd5e1;
        }

        /* Active Filters Light Theme Overrides */
        [data-theme="light"] .hf-active-filters-bar {
          background: #f0f9ff !important;
          border: 1px solid #bae6fd !important;
          box-shadow: 0 1px 3px rgba(2, 132, 199, 0.08) !important;
        }

        [data-theme="light"] .active-filters-title {
          color: #0369a1 !important;
          font-weight: 600 !important;
        }

        [data-theme="light"] .active-filter-badge {
          background: #ffffff !important;
          border: 1px solid #bae6fd !important;
          color: #0284c7 !important;
          font-weight: 600 !important;
          box-shadow: 0 1px 2px rgba(2, 132, 199, 0.08) !important;
        }

        [data-theme="light"] .active-filter-badge span {
          color: #0284c7 !important;
        }

        [data-theme="light"] .active-filter-badge button {
          color: #64748b !important;
        }

        [data-theme="light"] .active-filter-badge button:hover {
          color: #ef4444 !important;
        }

        [data-theme="light"] .btn-clear-all {
          color: #0284c7 !important;
          font-weight: 600 !important;
        }

        [data-theme="light"] .btn-clear-all:hover {
          color: #0369a1 !important;
          text-decoration: underline !important;
        }

        /* Empty State in Light Theme */
        [data-theme="light"] .empty-catalog-state {
          background: #ffffff !important;
          border: 1px solid #e2e8f0 !important;
          box-shadow: 0 2px 10px rgba(0, 0, 0, 0.04) !important;
          color: #64748b !important;
        }

        [data-theme="light"] .empty-catalog-state h3 {
          color: #0f172a !important;
        }

        [data-theme="light"] .empty-catalog-state p {
          color: #64748b !important;
        }

        /* ================================================================ */
        /* AUTHENTIC HUGGING FACE 2-COLUMN MODEL CARDS GRID                */
        /* ================================================================ */
        .hf-models-grid {
          display: grid;
          grid-template-columns: repeat(2, 1fr);
          gap: 0.75rem;
        }

        @media (max-width: 900px) {
          .hf-models-grid {
            grid-template-columns: 1fr;
          }
        }

        .hf-model-card {
          background: #0b0f19;
          border: 1px solid rgba(255, 255, 255, 0.08);
          border-radius: 10px;
          padding: 0.85rem 1rem;
          display: flex;
          flex-direction: column;
          gap: 0.55rem;
          cursor: pointer;
          transition: border-color 0.15s ease, background 0.15s ease, transform 0.1s ease;
          text-decoration: none;
          user-select: none;
        }

        .hf-model-card:hover {
          border-color: rgba(255, 255, 255, 0.22);
          background: #0f1524;
          transform: translateY(-1px);
        }

        .hf-card-top-row {
          display: flex;
          align-items: center;
          gap: 0.6rem;
          min-width: 0;
        }

        .hf-card-avatar {
          display: inline-flex;
          align-items: center;
          justify-content: center;
          flex-shrink: 0;
        }

        .hf-card-model-name {
          font-size: 0.88rem;
          font-weight: 600;
          color: #f8fafc;
          overflow: hidden;
          text-overflow: ellipsis;
          white-space: nowrap;
          letter-spacing: -0.01em;
        }

        .hf-card-bottom-row {
          display: flex;
          align-items: center;
          gap: 0.45rem;
          font-size: 0.72rem;
          color: #94a3b8;
          overflow: hidden;
          white-space: nowrap;
          text-overflow: ellipsis;
        }

        .hf-meta-sep {
          color: #475569;
          font-size: 0.65rem;
          user-select: none;
        }

        .hf-card-meta-task {
          display: inline-flex;
          align-items: center;
          gap: 0.28rem;
          color: #cbd5e1;
        }

        .hf-card-meta-param {
          display: inline-flex;
          align-items: center;
          gap: 0.2rem;
          color: #cbd5e1;
          font-weight: 500;
        }

        .hf-param-icon {
          font-size: 0.65rem;
          opacity: 0.6;
        }

        .hf-card-meta-time {
          color: #64748b;
        }

        .hf-card-meta-metric {
          display: inline-flex;
          align-items: center;
          gap: 0.15rem;
          color: #94a3b8;
        }

        .hf-down-arrow {
          font-size: 0.72rem;
          color: #64748b;
        }

        .hf-card-meta-inference {
          color: #eab308;
          font-size: 0.75rem;
        }

        .hf-card-meta-likes {
          display: inline-flex;
          align-items: center;
          gap: 0.15rem;
          color: #94a3b8;
        }

        .hf-heart-icon {
          font-size: 0.75rem;
          color: #64748b;
        }

        /* Table custom */
        .table-model-name {
          display: flex;
          flex-direction: column;
        }

        .name-bold {
          font-weight: 600;
          color: #ffffff;
        }

        .owner-sub {
          font-size: 0.72rem;
          color: var(--text-muted);
        }

        /* Modal specific */
        .modal-title-group {
          display: flex;
          align-items: center;
          gap: 0.6rem;
        }

        .form-row {
          display: grid;
          grid-template-columns: 1fr 1fr;
          gap: 1rem;
        }

        @media (max-width: 640px) {
          .form-row {
            grid-template-columns: 1fr;
          }
        }

        .form-group {
          display: flex;
          flex-direction: column;
          gap: 0.35rem;
        }

        .form-label {
          font-size: 0.78rem;
          font-weight: 600;
          color: var(--text-secondary);
        }

        .field-hint {
          font-size: 0.7rem;
          color: var(--text-muted);
        }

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

        @keyframes spin {
          to { transform: rotate(360deg); }
        }
      `}</style>
    </div>
  );
}
