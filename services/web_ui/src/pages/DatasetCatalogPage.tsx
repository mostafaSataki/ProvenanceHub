import { useState, useEffect, useMemo, useRef } from 'react';
import type { FormEvent } from 'react';
import {
  Database,
  Plus,
  Search,
  SlidersHorizontal,
  Grid,
  List,
  GitBranch,
  X,
  RotateCcw,
  Boxes,
  Volume2,
  FileText,
  Globe,
  ImageIcon,
  Table,
  Type,
  Activity,
  Video,
  Folder,
  FolderArchive,
  Trophy,
  Bot,
  Tag,
  ChevronRight,
  ChevronDown,
  FolderPlus,
} from 'lucide-react';
import type { Dataset, DatasetCreatePayload, DatasetStats, Project, TaskTypeItem } from '../types';
import { useCalendar } from '../context/CalendarContext';
import { CreateProjectModal } from '../components/CreateProjectModal';
import { api } from '../services/api';

interface DatasetCatalogPageProps {
  onSelectDataset: (dataset: Dataset) => void;
  externalSearch?: string;
}

// ---------------------------------------------------------------------------
// Hugging Face Faceted Taxonomy Definitions for Datasets
// ---------------------------------------------------------------------------

// 1. Modalities (Matching HF Screenshot colors and icons)
const PRIMARY_MODALITIES = [
  { id: '3D', label: '3D', icon: Boxes, color: '#2563eb' },
  { id: 'Audio', label: 'Audio', icon: Volume2, color: '#9333ea' },
  { id: 'Document', label: 'Document', icon: FileText, color: '#dc2626' },
  { id: 'Geospatial', label: 'Geospatial', icon: Globe, color: '#ea580c' },
  { id: 'Image', label: 'Image', icon: ImageIcon, color: '#059669' },
  { id: 'Tabular', label: 'Tabular', icon: Table, color: '#0284c7' },
  { id: 'Text', label: 'Text', icon: Type, color: '#e11d48' },
  { id: 'Time-series', label: 'Time-series', icon: Activity, color: '#d97706' },
  { id: 'Video', label: 'Video', icon: Video, color: '#4f46e5' },
];

// 2. Size (rows) steps for dual slider: < 1K, 10K, 100K, 1M, 10M, 100M, 1B, > 1T
const SIZE_STEPS = ['< 1K', '10K', '100K', '1M', '10M', '100M', '1B', '> 1T'];

function getRowStepIndex(recordCount: number): number {
  if (recordCount < 1000) return 0;
  if (recordCount < 10000) return 1;
  if (recordCount < 100000) return 2;
  if (recordCount < 1000000) return 3;
  if (recordCount < 10000000) return 4;
  if (recordCount < 100000000) return 5;
  if (recordCount < 1000000000) return 6;
  return 7;
}

// 3. Formats (Matching HF Screenshot)
const PRIMARY_FORMATS = [
  { id: 'json', label: 'json', symbol: '{ }' },
  { id: 'csv', label: 'csv', symbol: '☷' },
  { id: 'parquet', label: 'parquet', symbol: '⬖' },
  { id: 'optimized-parquet', label: 'optimized-parquet', symbol: '⬖' },
  { id: 'imagefolder', label: 'imagefolder', icon: Folder },
  { id: 'soundfolder', label: 'soundfolder', icon: Folder },
  { id: 'webdataset', label: 'webdataset', icon: FolderArchive },
  { id: 'text', label: 'text', symbol: '≡' },
  { id: 'arrow', label: 'arrow', symbol: '»' },
];

// 4. Types (Matching HF Screenshot Benchmark & Traces with custom accents)
const PRIMARY_TYPES = [
  { id: 'Benchmark', label: 'Benchmark', icon: Trophy, isAccent: 'benchmark' },
  { id: 'Traces', label: 'Traces', icon: Bot, isAccent: 'traces' },
  { id: 'Instruction', label: 'Instruction', symbol: '💬' },
  { id: 'Preference', label: 'Preference', symbol: '⚖️' },
  { id: 'Synthetic', label: 'Synthetic', symbol: '🧪' },
  { id: 'Pre-training', label: 'Pre-training', symbol: '📚' },
];

// 5. Tasks (Dataset application domains)
const PRIMARY_TASKS = [
  { id: 'text-generation', label: 'Text Generation' },
  { id: 'speech-recognition', label: 'Speech Recognition' },
  { id: 'image-to-text', label: 'Image to Text / OCR' },
  { id: 'tabular', label: 'Tabular Analytics' },
  { id: 'time-series', label: 'Time-Series Forecasting' },
  { id: 'reasoning', label: 'Reasoning & Benchmark' },
  { id: 'geospatial', label: 'Geospatial & Remote Sensing' },
  { id: '3d-modeling', label: '3D Point Cloud & Heritage' },
  { id: 'video-classification', label: 'Video Understanding' },
];

// 6. Languages
const STANDARD_LANGUAGES = [
  { id: 'fa', label: 'Persian' },
  { id: 'en', label: 'English' },
  { id: 'bilingual', label: 'Bilingual (FA/EN)' },
  { id: 'ar', label: 'Arabic' },
  { id: 'multilingual', label: 'Multilingual' },
];

// 7. Licenses
const STANDARD_LICENSES = [
  { id: 'Apache-2.0', label: 'Apache-2.0' },
  { id: 'MIT', label: 'MIT' },
  { id: 'CC-BY-4.0', label: 'CC-BY-4.0' },
  { id: 'OpenRAIL', label: 'OpenRAIL' },
  { id: 'CC0-1.0', label: 'CC0-1.0' },
  { id: 'Sovereign-Internal', label: 'Sovereign-Internal' },
];


function formatMetricCount(count: number): string {
  if (count >= 1_000_000) return `${(count / 1_000_000).toFixed(1)}M`;
  if (count >= 1_000) return `${(count / 1_000).toFixed(1)}k`;
  return `${count}`;
}


function getDatasetSamplesCount(dataset: Dataset, latestVersion?: { record_count?: number | null }): string {
  if (latestVersion?.record_count !== undefined && latestVersion?.record_count !== null) {
    return formatMetricCount(latestVersion.record_count);
  }
  if (dataset.samples_count !== undefined && dataset.samples_count !== null) {
    return formatMetricCount(dataset.samples_count);
  }
  return '—';
}

function getDatasetOrgAvatar(displayName: string) {
  const org = displayName.includes('/') ? displayName.split('/')[0] : 'sovereign';
  const initial = (org[0] || 'D').toUpperCase();

  const colors = [
    'linear-gradient(135deg, #3b82f6, #1d4ed8)',
    'linear-gradient(135deg, #10b981, #047857)',
    'linear-gradient(135deg, #8b5cf6, #6d28d9)',
    'linear-gradient(135deg, #f59e0b, #b45309)',
    'linear-gradient(135deg, #ec4899, #be185d)',
    'linear-gradient(135deg, #06b6d4, #0e7490)',
  ];
  let hash = 0;
  for (let i = 0; i < org.length; i++) {
    hash = (hash << 5) - hash + org.charCodeAt(i);
    hash |= 0;
  }
  const bg = colors[Math.abs(hash) % colors.length];

  return (
    <span className="hf-dataset-avatar-box" style={{ background: bg }}>
      {initial}
    </span>
  );
}

export function DatasetCatalogPage({
  onSelectDataset,
  externalSearch = '',
}: DatasetCatalogPageProps) {
  const { getRelativeTime } = useCalendar();
  const [datasets, setDatasets] = useState<Dataset[]>([]);
  const [stats, setStats] = useState<DatasetStats>({
    totalDatasets: 0,
    totalVersions: 0,
    totalRecords: 0,
    availableDatasets: 0,
  });
  const [loading, setLoading] = useState(true);

  // Top Category Tabs: Overview | Modalities | Formats | Advanced
  const [activeNavTab, setActiveNavTab] = useState<
    'Overview' | 'Modalities' | 'Formats' | 'Advanced'
  >('Overview');
  const [isAdvancedFiltersOpen, setIsAdvancedFiltersOpen] = useState(false);

  // Filters
  const [internalSearch, setInternalSearch] = useState('');
  const activeSearch = externalSearch || internalSearch;
  const [isFullTextSearch, setIsFullTextSearch] = useState(false);
  const [selectedModality, setSelectedModality] = useState<string>('ALL');
  const [selectedFormat, setSelectedFormat] = useState<string>('ALL');
  const [selectedType, setSelectedType] = useState<string>('ALL');
  const [selectedTask, setSelectedTask] = useState<string>('ALL');
  const [selectedLanguage, setSelectedLanguage] = useState<string>('ALL');
  const [selectedLicense, setSelectedLicense] = useState<string>('ALL');
  const [selectedTag, setSelectedTag] = useState<string | null>(null);
  const [selectedState, setSelectedState] = useState<string>('ALL');

  // Size (rows) range slider: indices 0..7 (< 1K to > 1T)
  const [sizeRange, setSizeRange] = useState<[number, number]>([0, 7]);
  const sizeTrackRef = useRef<HTMLDivElement>(null);
  const [sizeDragging, setSizeDragging] = useState<'min' | 'max' | null>(null);

  const handleSizePointerDown = (handle: 'min' | 'max', e: React.PointerEvent<HTMLDivElement>) => {
    e.preventDefault();
    e.stopPropagation();
    setSizeDragging(handle);
    (e.target as HTMLElement).setPointerCapture(e.pointerId);
  };

  const handleSizePointerMove = (e: React.PointerEvent<HTMLDivElement>) => {
    if (!sizeDragging || !sizeTrackRef.current) return;
    const rect = sizeTrackRef.current.getBoundingClientRect();
    const pct = Math.max(0, Math.min(1, (e.clientX - rect.left) / rect.width));
    const step = Math.round(pct * (SIZE_STEPS.length - 1));

    if (sizeDragging === 'min') {
      const newMin = Math.min(step, sizeRange[1]);
      if (newMin !== sizeRange[0]) {
        setSizeRange([newMin, sizeRange[1]]);
      }
    } else {
      const newMax = Math.max(step, sizeRange[0]);
      if (newMax !== sizeRange[1]) {
        setSizeRange([sizeRange[0], newMax]);
      }
    }
  };

  const handleSizePointerUp = (e: React.PointerEvent<HTMLDivElement>) => {
    if (sizeDragging) {
      try {
        (e.target as HTMLElement).releasePointerCapture(e.pointerId);
      } catch {}
      setSizeDragging(null);
    }
  };

  const handleSizeTrackClick = (e: React.MouseEvent<HTMLDivElement>) => {
    if (!sizeTrackRef.current) return;
    const rect = sizeTrackRef.current.getBoundingClientRect();
    const pct = Math.max(0, Math.min(1, (e.clientX - rect.left) / rect.width));
    const clickedStep = Math.round(pct * (SIZE_STEPS.length - 1));

    const distMin = Math.abs(clickedStep - sizeRange[0]);
    const distMax = Math.abs(clickedStep - sizeRange[1]);

    if (distMin < distMax) {
      setSizeRange([clickedStep, Math.max(clickedStep, sizeRange[1])]);
    } else {
      setSizeRange([Math.min(sizeRange[0], clickedStep), clickedStep]);
    }
  };

  const handleSizeStepClick = (idx: number) => {
    if (sizeRange[0] === 0 && sizeRange[1] === SIZE_STEPS.length - 1) {
      setSizeRange([idx, idx]);
      return;
    }
    if (sizeRange[0] === idx && sizeRange[1] === idx) {
      setSizeRange([0, SIZE_STEPS.length - 1]);
      return;
    }
    if (idx === sizeRange[0] || idx === sizeRange[1]) {
      setSizeRange([idx, idx]);
      return;
    }
    if (idx < sizeRange[0]) {
      setSizeRange([idx, sizeRange[1]]);
    } else if (idx > sizeRange[1]) {
      setSizeRange([sizeRange[0], idx]);
    } else {
      setSizeRange([idx, idx]);
    }
  };

  // View Mode & Mobile Sidebar Toggle
  const [viewMode, setViewMode] = useState<'grid' | 'table'>('grid');
  const [sortBy, setSortBy] = useState<'recent' | 'name' | 'records' | 'updated'>('recent');
  const [isMobileSidebarOpen, setIsMobileSidebarOpen] = useState(false);

  // Modal State
  const [isRegisterModalOpen, setIsRegisterModalOpen] = useState(false);
  const [formData, setFormData] = useState<DatasetCreatePayload>({
    name: '',
    description: '',
    format: 'parquet',
    modality: 'Text',
    dataset_type: 'Instruction',
    language: 'fa',
    license: 'Apache-2.0',
    lakefs_repo: 'persian-nlp',
    tags: ['sovereign', 'persian'],
  });
  const [tagInput, setTagInput] = useState('sovereign, persian');
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [projects, setProjects] = useState<Project[]>([]);
  const [isCreateProjectModalOpen, setIsCreateProjectModalOpen] = useState(false);
  const [dynamicTaskTypes, setDynamicTaskTypes] = useState<TaskTypeItem[]>([]);

  const loadData = async () => {
    setLoading(true);
    try {
      const [datasetList, datasetStats, projList, taskList] = await Promise.all([
        api.getDatasets(),
        api.getDatasetStats(),
        api.getProjects().catch(() => []),
        api.getTaskTypes(true).catch(() => []),
      ]);
      setDatasets(datasetList);
      setStats(datasetStats);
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
      api.getDatasets(),
      api.getDatasetStats(),
      api.getProjects().catch(() => []),
      api.getTaskTypes(true).catch(() => []),
    ]).then(([datasetList, datasetStats, projList, taskList]) => {
      if (isMounted) {
        setDatasets(datasetList);
        setStats(datasetStats);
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

  const allAvailableTasks = useMemo(() => {
    const known = new Set(PRIMARY_TASKS.map((t) => t.id.toLowerCase()));
    const result = [...PRIMARY_TASKS];
    dynamicTaskTypes.forEach((t) => {
      if (!known.has(t.slug.toLowerCase())) {
        known.add(t.slug.toLowerCase());
        result.push({ id: t.slug, label: t.name });
      }
    });
    datasets.forEach((d) => {
      if (d.task_type && !known.has(d.task_type.toLowerCase())) {
        known.add(d.task_type.toLowerCase());
        result.push({ id: d.task_type, label: d.task_type });
      }
    });
    return result;
  }, [dynamicTaskTypes, datasets]);

  const handleRegisterSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (!formData.name) return;

    setIsSubmitting(true);
    try {
      const tags = tagInput
        .split(',')
        .map((t) => t.trim())
        .filter(Boolean);
      await api.createDataset({
        ...formData,
        tags,
      });
      setIsRegisterModalOpen(false);
      setFormData({
        name: '',
        description: '',
        format: 'parquet',
        modality: 'Text',
        dataset_type: 'Instruction',
        language: 'fa',
        license: 'Apache-2.0',
        lakefs_repo: 'persian-nlp',
        tags: ['sovereign', 'persian'],
      });
      await loadData();
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : 'Error registering dataset';
      alert(`Failed to register dataset: ${msg}`);
    } finally {
      setIsSubmitting(false);
    }
  };

  // Scroll to section inside HF sidebar
  const scrollToSection = (sectionId: string) => {
    const container = document.getElementById('hf-dataset-sidebar-scroll-area');
    const target = document.getElementById(sectionId);
    if (container && target) {
      const topOffset = target.offsetTop - container.offsetTop - 10;
      container.scrollTo({ top: Math.max(0, topOffset), behavior: 'smooth' });
    }
  };

  const scrollToTop = () => {
    const container = document.getElementById('hf-dataset-sidebar-scroll-area');
    if (container) {
      container.scrollTo({ top: 0, behavior: 'smooth' });
    }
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

  // Collect unique tags
  const allAvailableTags = useMemo(() => {
    const tagSet = new Set<string>();
    datasets.forEach((d) => {
      (d.tags || []).forEach((t) => tagSet.add(t));
    });
    return Array.from(tagSet).sort();
  }, [datasets]);

  // Is Size Slider Filtered?
  const isSizeFiltered = sizeRange[0] > 0 || sizeRange[1] < 7;

  // Filter & Sort Datasets
  const filteredDatasets = useMemo(() => {
    const res = datasets.filter((d) => {
      // 1. Text Search
      const q = activeSearch.trim().toLowerCase();
      if (q) {
        const matchesName = d.name.toLowerCase().includes(q);
        if (!isFullTextSearch) {
          if (!matchesName) return false;
        } else {
          const matchesDesc = (d.description || '').toLowerCase().includes(q);
          const matchesFormat = d.format.toLowerCase().includes(q);
          const matchesMod = (d.modality || '').toLowerCase().includes(q);
          const matchesType = (d.dataset_type || '').toLowerCase().includes(q);
          const matchesRepo = (d.lakefs_repo || '').toLowerCase().includes(q);
          const matchesTags = (d.tags || []).some((t) => t.toLowerCase().includes(q));
          if (!matchesName && !matchesDesc && !matchesFormat && !matchesMod && !matchesType && !matchesRepo && !matchesTags) {
            return false;
          }
        }
      }

      // 2. Modality
      if (selectedModality !== 'ALL') {
        if ((d.modality || '').toLowerCase() !== selectedModality.toLowerCase()) {
          return false;
        }
      }

      // 3. Format
      if (selectedFormat !== 'ALL') {
        if (d.format.toLowerCase() !== selectedFormat.toLowerCase()) {
          return false;
        }
      }

      // 4. Type
      if (selectedType !== 'ALL') {
        if ((d.dataset_type || '').toLowerCase() !== selectedType.toLowerCase()) {
          return false;
        }
      }

      // 5. Task
      if (selectedTask !== 'ALL') {
        if ((d.task_type || '').toLowerCase() !== selectedTask.toLowerCase()) {
          return false;
        }
      }

      // 6. Language
      if (selectedLanguage !== 'ALL') {
        if ((d.language || '').toLowerCase() !== selectedLanguage.toLowerCase()) {
          return false;
        }
      }

      // 7. License
      if (selectedLicense !== 'ALL') {
        if ((d.license || '').toLowerCase() !== selectedLicense.toLowerCase()) {
          return false;
        }
      }

      // 8. Tag
      if (selectedTag) {
        const tags = (d.tags || []).map((t) => t.toLowerCase());
        if (!tags.includes(selectedTag.toLowerCase())) {
          return false;
        }
      }

      // 9. Lifecycle State
      if (selectedState !== 'ALL') {
        const latestVersion = d.versions?.[0];
        if (!latestVersion || latestVersion.lifecycle_state !== selectedState) {
          return false;
        }
      }

      // 10. Size (rows) Range
      if (isSizeFiltered) {
        const latestVersion = d.versions?.[0];
        const recordCount = latestVersion?.record_count || 0;
        const stepIdx = getRowStepIndex(recordCount);
        if (stepIdx < sizeRange[0] || stepIdx > sizeRange[1]) {
          return false;
        }
      }

      return true;
    });

    // Sorting
    return res.sort((a, b) => {
      if (sortBy === 'name') return a.name.localeCompare(b.name);
      if (sortBy === 'records') {
        const aCount = a.versions?.[0]?.record_count || 0;
        const bCount = b.versions?.[0]?.record_count || 0;
        return bCount - aCount;
      }
      if (sortBy === 'updated') {
        const aTime = new Date(a.versions?.[0]?.created_at || a.created_at).getTime();
        const bTime = new Date(b.versions?.[0]?.created_at || b.created_at).getTime();
        return bTime - aTime;
      }
      return new Date(b.created_at).getTime() - new Date(a.created_at).getTime();
    });
  }, [
    datasets,
    activeSearch,
    isFullTextSearch,
    selectedModality,
    selectedFormat,
    selectedType,
    selectedTask,
    selectedLanguage,
    selectedLicense,
    selectedTag,
    selectedState,
    isSizeFiltered,
    sizeRange,
    sortBy,
  ]);

  // Active Filters Count
  const activeFiltersCount = useMemo(() => {
    let count = 0;
    if (selectedModality !== 'ALL') count++;
    if (selectedFormat !== 'ALL') count++;
    if (selectedType !== 'ALL') count++;
    if (selectedTask !== 'ALL') count++;
    if (selectedLanguage !== 'ALL') count++;
    if (selectedLicense !== 'ALL') count++;
    if (selectedTag) count++;
    if (selectedState !== 'ALL') count++;
    if (isSizeFiltered) count++;
    if (isFullTextSearch) count++;
    if (activeSearch.trim()) count++;
    return count;
  }, [
    selectedModality,
    selectedFormat,
    selectedType,
    selectedTask,
    selectedLanguage,
    selectedLicense,
    selectedTag,
    selectedState,
    isSizeFiltered,
    isFullTextSearch,
    activeSearch,
  ]);

  const activeAdvancedCount = useMemo(() => {
    let count = 0;
    if (selectedLanguage !== 'ALL') count++;
    if (selectedLicense !== 'ALL') count++;
    if (selectedTag) count++;
    if (isSizeFiltered) count++;
    return count;
  }, [selectedLanguage, selectedLicense, selectedTag, isSizeFiltered]);

  const handleResetAllFilters = () => {
    setSelectedModality('ALL');
    setSelectedFormat('ALL');
    setSelectedType('ALL');
    setSelectedTask('ALL');
    setSelectedLanguage('ALL');
    setSelectedLicense('ALL');
    setSelectedTag(null);
    setSelectedState('ALL');
    setSizeRange([0, 7]);
    setInternalSearch('');
    setIsFullTextSearch(false);
  };

  // Helper for Modality metadata
  const getModalityMeta = (modalityName?: string | null) => {
    return PRIMARY_MODALITIES.find(
      (m) => m.id.toLowerCase() === (modalityName || '').toLowerCase()
    );
  };

  return (
    <div className="dataset-catalog-page">
      {/* Two-Column Catalog Layout with Hugging Face Faceted Sidebar */}
      <div className="catalog-layout">
        {/* ================================================================ */}
        {/* AUTHENTIC HUGGING FACE SIDEBAR (PINNED TABS + SCROLLABLE BODY)    */}
        {/* ================================================================ */}
        <aside className={`hf-sidebar ${isMobileSidebarOpen ? 'open' : ''}`}>
          {/* Top Category Tabs Bar: Overview | Modalities | Formats | Advanced */}
          <div className="hf-sidebar-top-tabs-bar">
            <div className="hf-top-tabs">
              <button
                className={`hf-tab-btn ${activeNavTab === 'Overview' ? 'active' : ''}`}
                onClick={() => {
                  setActiveNavTab('Overview');
                  scrollToTop();
                }}
                id="hf-tab-overview"
              >
                <span>Overview</span>
                {activeFiltersCount > 0 && <span className="hf-tab-badge">{activeFiltersCount}</span>}
              </button>

              <button
                className={`hf-tab-btn ${activeNavTab === 'Modalities' ? 'active' : ''}`}
                onClick={() => {
                  setActiveNavTab('Modalities');
                  scrollToSection('section-dataset-modalities');
                }}
                id="hf-tab-modalities"
              >
                <span>Modalities</span>
                {selectedModality !== 'ALL' && <span className="hf-tab-badge">1</span>}
              </button>

              <button
                className={`hf-tab-btn ${activeNavTab === 'Formats' ? 'active' : ''}`}
                onClick={() => {
                  setActiveNavTab('Formats');
                  scrollToSection('section-dataset-formats');
                }}
                id="hf-tab-formats"
              >
                <span>Formats</span>
                {selectedFormat !== 'ALL' && <span className="hf-tab-badge">1</span>}
              </button>

              <button
                className={`hf-tab-btn ${activeNavTab === 'Advanced' ? 'active' : ''}`}
                onClick={() => {
                  setActiveNavTab('Advanced');
                  setIsAdvancedFiltersOpen(true);
                  scrollToSection('section-dataset-advanced');
                }}
                id="hf-tab-advanced"
              >
                <span>Advanced</span>
                {activeAdvancedCount > 0 && <span className="hf-tab-badge">{activeAdvancedCount}</span>}
              </button>
            </div>
          </div>

          {/* Scrollable Sidebar Body with all Facet Sections */}
          <div className="hf-sidebar-scroll-area" id="hf-dataset-sidebar-scroll-area">
            {/* Section 1: Modalities (Matching Screenshot) */}
            <div className="hf-section" id="section-dataset-modalities">
              <div className="hf-section-header">
                <span className="hf-section-title">Modalities</span>
                {selectedModality !== 'ALL' && (
                  <button
                    className="hf-btn-reset"
                    onClick={() => setSelectedModality('ALL')}
                    title="Reset Modality"
                  >
                    <RotateCcw size={12} />
                    <span>Reset</span>
                  </button>
                )}
              </div>
              <div className="hf-pills-wrap">
                {PRIMARY_MODALITIES.map((mod) => {
                  const isSelected = selectedModality.toLowerCase() === mod.id.toLowerCase();
                  const IconComp = mod.icon;
                  return (
                    <button
                      key={mod.id}
                      className={`hf-pill hf-modality-pill ${isSelected ? 'selected' : ''}`}
                      onClick={() => setSelectedModality(isSelected ? 'ALL' : mod.id)}
                      id={`pill-modality-${mod.id.toLowerCase()}`}
                    >
                      <IconComp
                        size={14}
                        strokeWidth={2.2}
                        className="hf-modality-icon"
                        style={{
                          color: isSelected ? '#ffffff' : mod.color,
                          flexShrink: 0,
                        }}
                      />
                      <span className="hf-pill-label">{mod.label}</span>
                      {isSelected && <span className="hf-pill-x">✕</span>}
                    </button>
                  );
                })}
              </div>
            </div>

            {/* Section 2: Format (Matching Screenshot) */}
            <div className="hf-section" id="section-dataset-formats">
              <div className="hf-section-header">
                <span className="hf-section-title">Format</span>
                {selectedFormat !== 'ALL' && (
                  <button
                    className="hf-btn-reset"
                    onClick={() => setSelectedFormat('ALL')}
                    title="Reset Format"
                  >
                    <RotateCcw size={12} />
                    <span>Reset</span>
                  </button>
                )}
              </div>
              <div className="hf-pills-wrap">
                {PRIMARY_FORMATS.map((fmt) => {
                  const isSelected = selectedFormat.toLowerCase() === fmt.id.toLowerCase();
                  const IconComp = fmt.icon;
                  return (
                    <button
                      key={fmt.id}
                      className={`hf-pill ${isSelected ? 'selected' : ''}`}
                      onClick={() => setSelectedFormat(isSelected ? 'ALL' : fmt.id)}
                      id={`pill-format-${fmt.id.toLowerCase()}`}
                    >
                      {IconComp ? (
                        <IconComp size={12} className="hf-pill-icon-svg" />
                      ) : (
                        <span className="hf-pill-symbol">{fmt.symbol}</span>
                      )}
                      <span className="hf-pill-label">{fmt.label}</span>
                      {isSelected && <span className="hf-pill-x">✕</span>}
                    </button>
                  );
                })}
              </div>
            </div>

            {/* Section 3: Type (Matching Screenshot Benchmark & Traces) */}
            <div className="hf-section" id="section-dataset-types">
              <div className="hf-section-header">
                <span className="hf-section-title">Type</span>
                {selectedType !== 'ALL' && (
                  <button
                    className="hf-btn-reset"
                    onClick={() => setSelectedType('ALL')}
                    title="Reset Type"
                  >
                    <RotateCcw size={12} />
                    <span>Reset</span>
                  </button>
                )}
              </div>
              <div className="hf-pills-wrap">
                {PRIMARY_TYPES.map((tp) => {
                  const isSelected = selectedType.toLowerCase() === tp.id.toLowerCase();
                  const IconComp = tp.icon;
                  return (
                    <button
                      key={tp.id}
                      className={`hf-pill ${tp.isAccent ? `hf-type-${tp.isAccent}` : ''} ${
                        isSelected ? 'selected' : ''
                      }`}
                      onClick={() => setSelectedType(isSelected ? 'ALL' : tp.id)}
                      id={`pill-type-${tp.id.toLowerCase()}`}
                    >
                      {IconComp ? (
                        <IconComp size={13} className="hf-type-icon" />
                      ) : (
                        <span className="hf-pill-symbol">{tp.symbol}</span>
                      )}
                      <span className="hf-pill-label">{tp.label}</span>
                      {isSelected && <span className="hf-pill-x">✕</span>}
                    </button>
                  );
                })}
              </div>
            </div>

            {/* Section 4: Tasks (Domain Applications) */}
            <div className="hf-section" id="section-dataset-tasks">
              <div className="hf-section-header">
                <span className="hf-section-title">Tasks</span>
                {selectedTask !== 'ALL' && (
                  <button
                    className="hf-btn-reset"
                    onClick={() => setSelectedTask('ALL')}
                    title="Reset Tasks"
                  >
                    <RotateCcw size={12} />
                    <span>Reset</span>
                  </button>
                )}
              </div>
              <div className="hf-pills-wrap">
                {allAvailableTasks.map((task) => {
                  const isSelected = selectedTask.toLowerCase() === task.id.toLowerCase();
                  return (
                    <button
                      key={task.id}
                      className={`hf-pill ${isSelected ? 'selected' : ''}`}
                      onClick={() => setSelectedTask(isSelected ? 'ALL' : task.id)}
                      id={`pill-task-${task.id}`}
                    >
                      <span>{task.label}</span>
                      {isSelected && <span className="hf-pill-x">✕</span>}
                    </button>
                  );
                })}
              </div>
            </div>

            {/* Section 5: Collapsible Advanced Filters */}
            <div className="hf-section" id="section-dataset-advanced">
              <button
                type="button"
                className="hf-advanced-toggle-btn"
                onClick={() => setIsAdvancedFiltersOpen(!isAdvancedFiltersOpen)}
                id="btn-toggle-advanced-dataset-filters"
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
                  {/* Size (rows) Dual-Handle Range Slider */}
                  <div className="hf-section" id="section-dataset-size" style={{ marginBottom: 0 }}>
                    <div className="hf-section-header">
                      <span className="hf-section-title">Size (rows)</span>
                      {isSizeFiltered && (
                        <button
                          className="hf-btn-reset"
                          onClick={() => setSizeRange([0, 7])}
                          title="Reset Size Filter"
                        >
                          <RotateCcw size={12} />
                          <span>Reset</span>
                        </button>
                      )}
                    </div>

                    <div className="hf-size-slider-container">
                      <div className="hf-slider-labels">
                        <span className={`hf-step-badge ${sizeRange[0] > 0 ? 'custom' : ''}`}>
                          {SIZE_STEPS[sizeRange[0]]}
                        </span>
                        <span className={`hf-step-badge ${sizeRange[1] < 7 ? 'custom' : ''}`}>
                          {SIZE_STEPS[sizeRange[1]]}
                        </span>
                      </div>

                      <div
                        className="hf-slider-track-wrap"
                        ref={sizeTrackRef}
                        onClick={handleSizeTrackClick}
                        onPointerMove={handleSizePointerMove}
                        onPointerUp={handleSizePointerUp}
                        style={{ cursor: 'pointer' }}
                      >
                        <div className="hf-slider-track-bg" />
                        <div
                          className="hf-slider-track-fill"
                          style={{
                            left: `${(sizeRange[0] / (SIZE_STEPS.length - 1)) * 100}%`,
                            width: `${((sizeRange[1] - sizeRange[0]) / (SIZE_STEPS.length - 1)) * 100}%`,
                          }}
                        />

                        {SIZE_STEPS.map((_, idx) => (
                          <div
                            key={idx}
                            className={`hf-slider-tick ${
                              idx >= sizeRange[0] && idx <= sizeRange[1] ? 'tick-active' : ''
                            }`}
                            style={{ left: `${(idx / (SIZE_STEPS.length - 1)) * 100}%` }}
                            onClick={(e) => {
                              e.stopPropagation();
                              handleSizeStepClick(idx);
                            }}
                            title={SIZE_STEPS[idx]}
                          />
                        ))}

                        <div
                          className={`hf-slider-handle handle-min ${sizeDragging === 'min' ? 'dragging' : ''}`}
                          style={{ left: `${(sizeRange[0] / (SIZE_STEPS.length - 1)) * 100}%`, touchAction: 'none' }}
                          onPointerDown={(e) => handleSizePointerDown('min', e)}
                          title={`Min: ${SIZE_STEPS[sizeRange[0]]}`}
                        />
                        <div
                          className={`hf-slider-handle handle-max ${sizeDragging === 'max' ? 'dragging' : ''}`}
                          style={{ left: `${(sizeRange[1] / (SIZE_STEPS.length - 1)) * 100}%`, touchAction: 'none' }}
                          onPointerDown={(e) => handleSizePointerDown('max', e)}
                          title={`Max: ${SIZE_STEPS[sizeRange[1]]}`}
                        />
                      </div>
                    </div>
                  </div>

                  {/* Languages */}
                  <div className="hf-section" id="section-dataset-languages" style={{ marginBottom: 0 }}>
                    <div className="hf-section-header">
                      <span className="hf-section-title">Languages</span>
                      {selectedLanguage !== 'ALL' && (
                        <button
                          className="hf-btn-reset"
                          onClick={() => setSelectedLanguage('ALL')}
                          title="Reset Language"
                        >
                          <RotateCcw size={12} />
                          <span>Reset</span>
                        </button>
                      )}
                    </div>
                    <div className="hf-pills-wrap">
                      {STANDARD_LANGUAGES.map((lang) => {
                        const isSelected = selectedLanguage.toLowerCase() === lang.id.toLowerCase();
                        return (
                          <button
                            key={lang.id}
                            className={`hf-pill ${isSelected ? 'selected' : ''}`}
                            onClick={() => setSelectedLanguage(isSelected ? 'ALL' : lang.id)}
                            id={`pill-lang-${lang.id}`}
                          >
                            <Globe size={11} style={{ opacity: 0.7 }} />
                            <span>{lang.label}</span>
                            {isSelected && <span className="hf-pill-x">✕</span>}
                          </button>
                        );
                      })}
                    </div>
                  </div>

                  {/* Licenses */}
                  <div className="hf-section" id="section-dataset-licenses" style={{ marginBottom: 0 }}>
                    <div className="hf-section-header">
                      <span className="hf-section-title">Licenses</span>
                      {selectedLicense !== 'ALL' && (
                        <button
                          className="hf-btn-reset"
                          onClick={() => setSelectedLicense('ALL')}
                          title="Reset License"
                        >
                          <RotateCcw size={12} />
                          <span>Reset</span>
                        </button>
                      )}
                    </div>
                    <div className="hf-pills-wrap">
                      {STANDARD_LICENSES.map((lic) => {
                        const isSelected = selectedLicense.toLowerCase() === lic.id.toLowerCase();
                        return (
                          <button
                            key={lic.id}
                            className={`hf-pill ${isSelected ? 'selected' : ''}`}
                            onClick={() => setSelectedLicense(isSelected ? 'ALL' : lic.id)}
                            id={`pill-license-${lic.id.toLowerCase()}`}
                          >
                            <FileText size={11} style={{ opacity: 0.7 }} />
                            <span>{lic.label}</span>
                            {isSelected && <span className="hf-pill-x">✕</span>}
                          </button>
                        );
                      })}
                    </div>
                  </div>

                  {/* Other Tags */}
                  <div className="hf-section" id="section-dataset-other" style={{ marginBottom: 0 }}>
                    <div className="hf-section-header">
                      <span className="hf-section-title">Other Tags</span>
                      {selectedTag && (
                        <button
                          className="hf-btn-reset"
                          onClick={() => setSelectedTag(null)}
                          title="Reset Tag"
                        >
                          <RotateCcw size={12} />
                          <span>Reset</span>
                        </button>
                      )}
                    </div>
                    <div className="hf-pills-wrap">
                      {allAvailableTags.slice(0, 15).map((t) => {
                        const isSelected = selectedTag?.toLowerCase() === t.toLowerCase();
                        return (
                          <button
                            key={t}
                            className={`hf-pill ${isSelected ? 'selected' : ''}`}
                            onClick={() => setSelectedTag(isSelected ? null : t)}
                          >
                            <Tag size={10} style={{ opacity: 0.6 }} />
                            <span>{t}</span>
                            {isSelected && <span className="hf-pill-x">✕</span>}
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

        {/* ================================================================ */}
        {/* MAIN DATASET CATALOG CONTENT                                     */}
        {/* ================================================================ */}
        <main className="catalog-content">
          {/* Authentic HF Datasets Header matching Screenshot */}
          <div className="hf-datasets-header">
            <div className="hf-datasets-header-left">
              <div className="hf-datasets-title-group">
                <h1 className="hf-datasets-title">Datasets</h1>
                <span className="hf-datasets-count">
                  {(activeFiltersCount > 0 ? filteredDatasets.length : (stats.totalDatasets || datasets.length)).toLocaleString()}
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
                  id="input-filter-datasets-by-name"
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

            <div className="hf-datasets-header-right">
              {/* Full-text search pill */}
              <button
                className={`hf-pill-toggle ${isFullTextSearch ? 'active' : ''}`}
                onClick={() => setIsFullTextSearch(!isFullTextSearch)}
                title="Toggle full-text search across descriptions, formats, repos, and tags"
                id="btn-fulltext-search"
              >
                <span>Full-text search</span>
              </button>

              {/* Sort dropdown */}
              <div className="hf-sort-wrap">
                <select
                  className="hf-sort-select"
                  value={sortBy}
                  onChange={(e) => setSortBy(e.target.value as any)}
                  id="select-sort-datasets"
                >
                  <option value="recent">⇅ Sort: Trending</option>
                  <option value="records">⇅ Sort: Record Count</option>
                  <option value="name">⇅ Sort: Alphabetical (A-Z)</option>
                  <option value="updated">⇅ Sort: Recently Updated</option>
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

              {/* Register New Dataset Button (PRESERVED AS REQUESTED) */}
              <button
                className="btn btn-primary hf-btn-add-dataset"
                onClick={() => setIsRegisterModalOpen(true)}
                id="btn-register-dataset"
              >
                <Plus size={15} />
                <span>Add Dataset</span>
              </button>
            </div>
          </div>

          {/* Active Filter Pills Bar */}
          {activeFiltersCount > 0 && (
            <div className="hf-active-filters-bar active-filters-bar">
              <span className="active-filters-title">Active Filters:</span>

              {activeSearch && (
                <span className="active-filter-badge">
                  <span>Search: "{activeSearch}"</span>
                  <button onClick={() => setInternalSearch('')}>✕</button>
                </span>
              )}

              {isFullTextSearch && (
                <span className="active-filter-badge">
                  <span>Full-text Search</span>
                  <button onClick={() => setIsFullTextSearch(false)}>✕</button>
                </span>
              )}

              {selectedModality !== 'ALL' && (
                <span className="active-filter-badge">
                  <span>Modality: {selectedModality}</span>
                  <button onClick={() => setSelectedModality('ALL')}>✕</button>
                </span>
              )}

              {selectedFormat !== 'ALL' && (
                <span className="active-filter-badge">
                  <span>Format: {selectedFormat}</span>
                  <button onClick={() => setSelectedFormat('ALL')}>✕</button>
                </span>
              )}

              {selectedType !== 'ALL' && (
                <span className="active-filter-badge">
                  <span>Type: {selectedType}</span>
                  <button onClick={() => setSelectedType('ALL')}>✕</button>
                </span>
              )}

              {selectedTask !== 'ALL' && (
                <span className="active-filter-badge">
                  <span>Task: {selectedTask}</span>
                  <button onClick={() => setSelectedTask('ALL')}>✕</button>
                </span>
              )}

              {selectedLanguage !== 'ALL' && (
                <span className="active-filter-badge">
                  <span>Lang: {selectedLanguage}</span>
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
                  <span>#{selectedTag}</span>
                  <button onClick={() => setSelectedTag(null)}>✕</button>
                </span>
              )}

              {selectedState !== 'ALL' && (
                <span className="active-filter-badge">
                  <span>State: {selectedState}</span>
                  <button onClick={() => setSelectedState('ALL')}>✕</button>
                </span>
              )}

              {isSizeFiltered && (
                <span className="active-filter-badge">
                  <span>Rows: {SIZE_STEPS[sizeRange[0]]} – {SIZE_STEPS[sizeRange[1]]}</span>
                  <button onClick={() => setSizeRange([0, 7])}>✕</button>
                </span>
              )}

              <button
                className="btn-clear-all clear-all-filters-btn"
                onClick={handleResetAllFilters}
                id="btn-clear-all-filters"
              >
                <RotateCcw size={11} />
                <span>Clear all</span>
              </button>
            </div>
          )}

          {/* Main Dataset Content Area */}
          {loading ? (
            <div className="catalog-loading-state glass-panel">
              <div className="loading-spinner" />
              <span>Synchronizing lakeFS repositories & datasets...</span>
            </div>
          ) : filteredDatasets.length === 0 ? (
            <div className="empty-catalog-state glass-panel">
              <Database size={44} className="empty-icon" />
              {datasets.length === 0 ? (
                <>
                  <h3>Dataset catalog is empty</h3>
                  <p>No datasets have been registered yet (Database is at Point Zero).</p>
                  <button
                    className="btn btn-primary"
                    onClick={() => setIsRegisterModalOpen(true)}
                    style={{ marginTop: '0.8rem' }}
                  >
                    <Plus size={15} />
                    <span>Register First Dataset</span>
                  </button>
                </>
              ) : (
                <>
                  <h3>No datasets matched your criteria</h3>
                  <p>Try refining your search terms or filter selections.</p>
                  <button
                    className="btn btn-secondary"
                    onClick={handleResetAllFilters}
                  >
                    Reset All Filters
                  </button>
                </>
              )}
            </div>
          ) : viewMode === 'grid' ? (
            <div className="hf-datasets-grid">
              {filteredDatasets.map((dataset) => {
                const latestVersion = dataset.versions?.[0];
                const repoName = latestVersion?.lakefs_repo || dataset.lakefs_repo || 'sovereign';
                const displayName = dataset.name.includes('/')
                  ? dataset.name
                  : `${repoName}/${dataset.name}`;

                const relativeTime = getRelativeTime(latestVersion?.created_at || dataset.created_at);
                const samplesCount = getDatasetSamplesCount(dataset, latestVersion);

                return (
                  <div
                    key={dataset.id}
                    className="hf-dataset-card"
                    onClick={() => onSelectDataset(dataset)}
                    id={`dataset-card-${dataset.id}`}
                  >
                    <div className="hf-card-top-row">
                      <div className="hf-card-avatar">
                        {getDatasetOrgAvatar(displayName)}
                      </div>
                      <span className="hf-card-dataset-name" title={displayName}>
                        {displayName}
                      </span>
                    </div>

                    <div className="hf-card-bottom-row">
                      <span className={`badge badge-format-${dataset.format.toLowerCase()}`} style={{ fontSize: '0.68rem', padding: '0.1rem 0.35rem' }}>
                        {dataset.format.toUpperCase()}
                      </span>

                      {latestVersion && (
                        <span className={`badge badge-${latestVersion.lifecycle_state.toLowerCase()}`} style={{ fontSize: '0.68rem', padding: '0.1rem 0.35rem' }}>
                          {latestVersion.lifecycle_state}
                        </span>
                      )}

                      <span className="hf-meta-sep">•</span>

                      {/* Samples / Rows count */}
                      <span className="hf-card-meta-samples" title="Record Count">
                        <span className="hf-samples-icon">◫</span>
                        <span>{samplesCount} rows</span>
                      </span>

                      {latestVersion?.size_bytes ? (
                        <>
                          <span className="hf-meta-sep">•</span>
                          <span style={{ fontSize: '0.75rem', color: '#94a3b8', fontFamily: 'var(--font-mono)' }}>
                            {formatBytes(latestVersion.size_bytes)}
                          </span>
                        </>
                      ) : null}

                      <span className="hf-meta-sep">•</span>

                      {/* Updated time */}
                      <span className="hf-card-meta-time">
                        Updated {relativeTime}
                      </span>
                    </div>
                  </div>
                );
              })}
            </div>
          ) : (
            /* Table View */
            <div className="data-table-container">
              <table className="custom-table">
                <thead>
                  <tr>
                    <th>Dataset</th>
                    <th>Modality</th>
                    <th>Format</th>
                    <th>Type</th>
                    <th>lakeFS Branch</th>
                    <th>Samples</th>
                    <th>Size</th>
                    <th>Status</th>
                    <th>Updated</th>
                    <th style={{ textAlign: 'right' }}>Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {filteredDatasets.map((dataset) => {
                    const latestVersion = dataset.versions?.[0];
                    const repoName = latestVersion?.lakefs_repo || dataset.lakefs_repo || 'sovereign';
                    const branch = latestVersion?.lakefs_branch || 'main';
                    const modMeta = getModalityMeta(dataset.modality);
                    const ModIcon = modMeta?.icon;

                    const displayName = dataset.name.includes('/')
                      ? dataset.name
                      : `${repoName}/${dataset.name}`;

                    const relativeTime = getRelativeTime(latestVersion?.created_at || dataset.created_at);

                    return (
                      <tr
                        key={dataset.id}
                        onClick={() => onSelectDataset(dataset)}
                        id={`dataset-row-${dataset.id}`}
                      >
                        <td>
                          <div className="table-entity-cell">
                            <div className="table-entity-avatar">
                              {getDatasetOrgAvatar(displayName)}
                            </div>
                            <div className="table-entity-info">
                              <span className="table-entity-name" title={displayName}>
                                {displayName}
                              </span>
                              <span className="table-entity-sub" title={dataset.description || undefined}>
                                {dataset.description || `Updated ${relativeTime}`}
                              </span>
                            </div>
                          </div>
                        </td>
                        <td>
                          {modMeta && ModIcon ? (
                            <span
                              className="dataset-modality-badge"
                              style={{
                                borderColor: `${modMeta.color}55`,
                                background: `${modMeta.color}15`,
                                padding: '0.15rem 0.5rem',
                                whiteSpace: 'nowrap',
                              }}
                            >
                              <ModIcon size={12} strokeWidth={2.2} style={{ color: modMeta.color, flexShrink: 0 }} />
                              <span style={{ color: modMeta.color, fontSize: '0.72rem', whiteSpace: 'nowrap' }}>
                                {modMeta.label}
                              </span>
                            </span>
                          ) : (
                            <span style={{ color: '#64748b' }}>—</span>
                          )}
                        </td>
                        <td>
                          <span className={`badge badge-format-${dataset.format.toLowerCase()}`} style={{ whiteSpace: 'nowrap' }}>
                            {dataset.format.toUpperCase()}
                          </span>
                        </td>
                        <td>
                          {dataset.dataset_type ? (
                            <span
                              className={`badge badge-type-${dataset.dataset_type.toLowerCase().replace(/\s+/g, '-')}`}
                              style={{ whiteSpace: 'nowrap' }}
                            >
                              {dataset.dataset_type === 'Benchmark' && '🏆 '}
                              {dataset.dataset_type === 'Traces' && '🤖 '}
                              {dataset.dataset_type === 'Instruction' && '💬 '}
                              {dataset.dataset_type === 'Preference' && '⚖️ '}
                              {dataset.dataset_type === 'Synthetic' && '🧪 '}
                              {dataset.dataset_type === 'Pre-training' && '📚 '}
                              {dataset.dataset_type}
                            </span>
                          ) : (
                            <span style={{ color: '#64748b' }}>—</span>
                          )}
                        </td>
                        <td>
                          <span className="dataset-lakefs-chip" style={{ whiteSpace: 'nowrap' }}>
                            <GitBranch size={11} style={{ flexShrink: 0 }} />
                            <span>{repoName}:{branch}</span>
                          </span>
                        </td>
                        <td>
                          <span className="table-param-pill" style={{ whiteSpace: 'nowrap' }}>
                            {latestVersion?.record_count
                              ? formatNumber(latestVersion.record_count)
                              : '—'}
                          </span>
                        </td>
                        <td style={{ fontFamily: 'var(--font-mono)', fontSize: '0.78rem', color: '#cbd5e1', whiteSpace: 'nowrap' }}>
                          {latestVersion?.size_bytes
                            ? formatBytes(latestVersion.size_bytes)
                            : '—'}
                        </td>
                        <td>
                          {latestVersion ? (
                            <span className={`badge badge-${latestVersion.lifecycle_state.toLowerCase()}`} style={{ whiteSpace: 'nowrap' }}>
                              {latestVersion.lifecycle_state}
                            </span>
                          ) : (
                            <span style={{ color: '#64748b', whiteSpace: 'nowrap' }}>UNVERSIONED</span>
                          )}
                        </td>
                        <td>
                          <span style={{ fontSize: '0.78rem', color: 'var(--text-muted)', whiteSpace: 'nowrap' }}>
                            {relativeTime}
                          </span>
                        </td>
                        <td style={{ textAlign: 'right', whiteSpace: 'nowrap' }}>
                          <button
                            className="btn btn-secondary table-inspect-btn"
                            style={{ whiteSpace: 'nowrap' }}
                            onClick={(e) => {
                              e.stopPropagation();
                              onSelectDataset(dataset);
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
        </main>
      </div>

      {/* Modal: Register Dataset */}
      {isRegisterModalOpen && (
        <div className="modal-backdrop" onClick={() => setIsRegisterModalOpen(false)}>
          <div
            className="modal-content glass-panel"
            onClick={(e) => e.stopPropagation()}
            id="modal-register-dataset"
            style={{ maxWidth: '620px' }}
          >
            <div className="modal-header">
              <div style={{ display: 'flex', alignItems: 'center', gap: '0.6rem' }}>
                <Database size={20} className="text-cyan" />
                <h3 style={{ margin: 0, fontSize: '1.2rem', color: '#f8fafc' }}>
                  Register Sovereign Dataset
                </h3>
              </div>
              <button
                className="btn-icon"
                onClick={() => setIsRegisterModalOpen(false)}
                title="Close"
              >
                <X size={18} />
              </button>
            </div>

            <form onSubmit={handleRegisterSubmit}>
              <div className="modal-body">
                {/* Target Project Boundary Selection */}
                <div className="input-group">
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '0.35rem' }}>
                    <label className="input-label" style={{ margin: 0 }}>Target Project Boundary <span className="required-star">*</span></label>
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
                      id="btn-open-create-proj-from-dataset"
                    >
                      <FolderPlus size={12} />
                      <span>+ New Project</span>
                    </button>
                  </div>
                  <select
                    className="text-input select-input"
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

                <div className="input-group">
                  <label className="input-label" htmlFor="input-ds-name">
                    Dataset Name <span className="required-star">*</span>
                  </label>
                  <input
                    id="input-ds-name"
                    type="text"
                    required
                    className="text-input"
                    placeholder="e.g. Sovereign-Persian-Corpus-v3"
                    value={formData.name}
                    onChange={(e) => setFormData({ ...formData, name: e.target.value })}
                  />
                </div>

                <div className="input-group">
                  <label className="input-label" htmlFor="input-ds-desc">
                    Description & Lineage Context
                  </label>
                  <textarea
                    id="input-ds-desc"
                    rows={3}
                    className="textarea-field"
                    placeholder="Describe content sources, filtering criteria, and cleaning pipelines..."
                    value={formData.description}
                    onChange={(e) => setFormData({ ...formData, description: e.target.value })}
                  />
                </div>

                {/* Modality & Format */}
                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '1rem' }}>
                  <div className="input-group">
                    <label className="input-label" htmlFor="select-ds-modality">
                      Modality <span className="required-star">*</span>
                    </label>
                    <select
                      id="select-ds-modality"
                      className="select-field"
                      value={formData.modality || 'Text'}
                      onChange={(e) => setFormData({ ...formData, modality: e.target.value })}
                    >
                      {PRIMARY_MODALITIES.map((m) => (
                        <option key={m.id} value={m.id}>
                          {m.label}
                        </option>
                      ))}
                    </select>
                  </div>

                  <div className="input-group">
                    <label className="input-label" htmlFor="select-ds-format">
                      Storage Format <span className="required-star">*</span>
                    </label>
                    <select
                      id="select-ds-format"
                      className="select-field"
                      value={formData.format}
                      onChange={(e) => setFormData({ ...formData, format: e.target.value })}
                    >
                      <option value="parquet">Apache Parquet (Recommended)</option>
                      <option value="optimized-parquet">Optimized Parquet</option>
                      <option value="jsonl">JSON Lines (JSONL)</option>
                      <option value="json">JSON</option>
                      <option value="arrow">Apache Arrow</option>
                      <option value="csv">CSV / TSV</option>
                      <option value="imagefolder">ImageFolder</option>
                      <option value="soundfolder">SoundFolder</option>
                      <option value="webdataset">WebDataset</option>
                      <option value="text">Raw Text</option>
                    </select>
                  </div>
                </div>

                {/* Type & Language */}
                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '1rem' }}>
                  <div className="input-group">
                    <label className="input-label" htmlFor="select-ds-type">
                      Dataset Type
                    </label>
                    <select
                      id="select-ds-type"
                      className="select-field"
                      value={formData.dataset_type || 'Instruction'}
                      onChange={(e) => setFormData({ ...formData, dataset_type: e.target.value })}
                    >
                      {PRIMARY_TYPES.map((t) => (
                        <option key={t.id} value={t.id}>
                          {t.label}
                        </option>
                      ))}
                    </select>
                  </div>

                  <div className="input-group">
                    <label className="input-label" htmlFor="select-ds-language">
                      Language
                    </label>
                    <select
                      id="select-ds-language"
                      className="select-field"
                      value={formData.language || 'fa'}
                      onChange={(e) => setFormData({ ...formData, language: e.target.value })}
                    >
                      {STANDARD_LANGUAGES.map((l) => (
                        <option key={l.id} value={l.id}>
                          {l.label}
                        </option>
                      ))}
                    </select>
                  </div>
                </div>

                {/* License & lakeFS Repo */}
                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '1rem' }}>
                  <div className="input-group">
                    <label className="input-label" htmlFor="select-ds-license">
                      License
                    </label>
                    <select
                      id="select-ds-license"
                      className="select-field"
                      value={formData.license || 'Apache-2.0'}
                      onChange={(e) => setFormData({ ...formData, license: e.target.value })}
                    >
                      {STANDARD_LICENSES.map((lic) => (
                        <option key={lic.id} value={lic.id}>
                          {lic.label}
                        </option>
                      ))}
                    </select>
                  </div>

                  <div className="input-group">
                    <label className="input-label" htmlFor="input-ds-lakefs-repo">
                      Storage Repository (Namespace) <span className="required-star">*</span>
                    </label>
                    <input
                      id="input-ds-lakefs-repo"
                      type="text"
                      required
                      className="text-input"
                      placeholder="e.g. persian-nlp"
                      value={formData.lakefs_repo || 'persian-nlp'}
                      onChange={(e) => setFormData({ ...formData, lakefs_repo: e.target.value })}
                    />
                  </div>
                </div>

                <div className="input-group">
                  <label className="input-label" htmlFor="input-ds-tags">
                    Domain Tags (comma-separated)
                  </label>
                  <input
                    id="input-ds-tags"
                    type="text"
                    className="text-input"
                    placeholder="e.g. pretraining, persian, c4-cleaned, math"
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
                  id="btn-submit-register-dataset"
                >
                  {isSubmitting ? 'Registering...' : 'Register Dataset'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Modal: Create Project Boundary */}
      <CreateProjectModal
        isOpen={isCreateProjectModalOpen}
        onClose={() => setIsCreateProjectModalOpen(false)}
        onProjectCreated={(newProj) => {
          setProjects((prev) => [newProj, ...prev]);
          setFormData((prev) => ({ ...prev, project_id: newProj.id }));
        }}
      />

      {/* Embedded High-Fidelity Scoped Styles matching Hugging Face */}
      <style>{`
        .dataset-catalog-page {
          display: flex;
          flex-direction: column;
          gap: 1.5rem;
        }

        /* 2-Column Catalog Layout */
        .catalog-layout {
          display: grid;
          grid-template-columns: 295px minmax(0, 1fr);
          gap: 1.25rem;
          align-items: start;
          width: 100%;
          min-width: 0;
        }

        .catalog-content {
          min-width: 0;
          width: 100%;
          display: flex;
          flex-direction: column;
          gap: 1rem;
        }

        @media (max-width: 1024px) {
          .catalog-layout {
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

        /* Modality Pill with Colored Square Box */
        .hf-modality-icon-box {
          width: 16px;
          height: 16px;
          border-radius: 4px;
          display: inline-flex;
          align-items: center;
          justify-content: center;
          flex-shrink: 0;
        }

        .hf-pill-symbol {
          font-family: monospace;
          font-size: 0.78rem;
          opacity: 0.75;
          letter-spacing: -0.05em;
        }

        .hf-pill-icon-svg {
          opacity: 0.75;
        }

        /* Benchmark & Traces Highlights in HF Type section */
        .hf-type-benchmark {
          border-color: rgba(217, 119, 6, 0.45);
          background: rgba(217, 119, 6, 0.12);
          color: #fbbf24;
        }
        .hf-type-benchmark:hover {
          border-color: rgba(217, 119, 6, 0.75);
          background: rgba(217, 119, 6, 0.22);
          color: #fde68a;
        }

        .hf-type-traces {
          border-color: rgba(37, 99, 235, 0.45);
          background: rgba(37, 99, 235, 0.12);
          color: #60a5fa;
        }
        .hf-type-traces:hover {
          border-color: rgba(37, 99, 235, 0.75);
          background: rgba(37, 99, 235, 0.22);
          color: #93c5fd;
        }

        /* ================================================================ */
        /* SIZE (ROWS) RANGE SLIDER STYLING (MATCHING SCREENSHOT)           */
        /* ================================================================ */
        .hf-size-slider-container {
          display: flex;
          flex-direction: column;
          gap: 0.6rem;
          padding: 0.2rem 0.1rem;
        }

        .hf-slider-labels {
          display: flex;
          justify-content: space-between;
          align-items: center;
        }

        .hf-step-badge {
          background: #141c2b;
          border: 1px solid rgba(255, 255, 255, 0.14);
          color: #ffffff;
          font-size: 0.72rem;
          font-weight: 600;
          padding: 0.18rem 0.5rem;
          border-radius: 5px;
          box-shadow: 0 1px 4px rgba(0, 0, 0, 0.3);
          user-select: none;
        }

        .hf-step-badge.custom {
          border-color: #38bdf8;
          color: #38bdf8;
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
          background: #cbd5e1;
          border-radius: 9999px;
          z-index: 2;
        }

        .hf-slider-tick {
          position: absolute;
          width: 7px;
          height: 7px;
          background: #334155;
          border-radius: 50%;
          transform: translateX(-50%);
          cursor: pointer;
          z-index: 3;
          transition: background 0.15s ease;
        }

        .hf-slider-tick:hover {
          background: #94a3b8;
        }

        .hf-slider-tick.tick-active {
          background: #cbd5e1;
        }

        .hf-slider-handle {
          position: absolute;
          width: 15px;
          height: 15px;
          background: #ffffff;
          border: 2px solid #0b0f19;
          border-radius: 50%;
          transform: translateX(-50%);
          z-index: 4;
          box-shadow: 0 0 6px rgba(255, 255, 255, 0.4);
          cursor: grab;
          touch-action: none;
          user-select: none;
          transition: transform 0.1s ease, box-shadow 0.15s ease;
        }

        .hf-slider-handle:hover,
        .hf-slider-handle:active,
        .hf-slider-handle.dragging {
          background: #ffffff;
          transform: translateX(-50%) scale(1.35);
          box-shadow: 0 0 12px rgba(56, 189, 248, 0.9);
          cursor: grabbing;
        }

        /* ================================================================ */
        /* TOOLBAR, ACTIVE FILTERS & CARDS                                  */
        /* ================================================================ */
        .mobile-filter-btn {
          display: none;
          background: #1e293b;
          border: 1px solid rgba(255, 255, 255, 0.12);
          color: #f8fafc;
          padding: 0.45rem 0.8rem;
          border-radius: 8px;
          font-size: 0.8rem;
          font-weight: 500;
          align-items: center;
          gap: 0.4rem;
          cursor: pointer;
        }

        .filter-count-badge {
          background: #38bdf8;
          color: #0b0f19;
          font-size: 0.65rem;
          font-weight: 800;
          padding: 0.1rem 0.35rem;
          border-radius: 9999px;
        }

        .hf-active-filters-bar,
        .active-filters-bar {
          display: flex;
          flex-wrap: wrap;
          align-items: center;
          gap: 0.45rem;
          padding: 0.6rem 0.85rem;
          background: #0f172a;
          border: 1px solid rgba(255, 255, 255, 0.08);
          border-radius: 10px;
        }

        .active-filters-title {
          font-size: 0.75rem;
          font-weight: 600;
          color: #64748b;
          margin-right: 0.25rem;
        }

        .active-filter-badge {
          background: #1e293b;
          border: 1px solid rgba(255, 255, 255, 0.12);
          color: #f1f5f9;
          font-size: 0.73rem;
          font-weight: 500;
          padding: 0.2rem 0.55rem;
          border-radius: 6px;
          display: inline-flex;
          align-items: center;
          gap: 0.35rem;
        }

        .active-filter-badge button {
          background: transparent;
          border: none;
          color: #94a3b8;
          font-size: 0.72rem;
          font-weight: bold;
          cursor: pointer;
          padding: 0;
          display: flex;
          align-items: center;
          justify-content: center;
        }

        .active-filter-badge button:hover {
          color: #ef4444;
        }

        .btn-clear-all,
        .clear-all-filters-btn {
          background: transparent;
          border: none;
          color: #38bdf8;
          font-size: 0.73rem;
          font-weight: 600;
          cursor: pointer;
          padding: 0.2rem 0.45rem;
          border-radius: 4px;
          display: inline-flex;
          align-items: center;
          gap: 0.3rem;
          margin-left: auto;
          transition: background 0.15s ease;
        }

        .btn-clear-all:hover,
        .clear-all-filters-btn:hover {
          background: rgba(56, 189, 248, 0.12);
        }

        /* Active Filters Light Theme Overrides */
        [data-theme="light"] .hf-active-filters-bar,
        [data-theme="light"] .active-filters-bar {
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

        [data-theme="light"] .btn-clear-all,
        [data-theme="light"] .clear-all-filters-btn {
          color: #0284c7 !important;
          font-weight: 600 !important;
        }

        [data-theme="light"] .btn-clear-all:hover,
        [data-theme="light"] .clear-all-filters-btn:hover {
          color: #0369a1 !important;
          background: rgba(2, 132, 199, 0.08) !important;
          text-decoration: underline !important;
        }

        /* Dataset Modality Badge on Card */
        .dataset-modality-badge {
          display: inline-flex;
          align-items: center;
          gap: 0.35rem;
          font-size: 0.72rem;
          font-weight: 600;
          padding: 0.2rem 0.5rem;
          border-radius: 6px;
          border: 1px solid;
        }

        .dataset-modality-badge-box {
          width: 14px;
          height: 14px;
          border-radius: 3px;
          display: inline-flex;
          align-items: center;
          justify-content: center;
        }

        .badge-type-benchmark {
          background: rgba(217, 119, 6, 0.15) !important;
          color: #fbbf24 !important;
          border: 1px solid rgba(217, 119, 6, 0.4) !important;
        }

        .badge-type-traces {
          background: rgba(37, 99, 235, 0.15) !important;
          color: #60a5fa !important;
          border: 1px solid rgba(37, 99, 235, 0.4) !important;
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
          transition: all var(--transition-fast);
        }

        .mobile-sidebar-toggle:hover {
          background: #141c2e;
          border-color: rgba(255, 255, 255, 0.25);
          color: #ffffff;
        }

        @media (max-width: 1024px) {
          .mobile-sidebar-toggle {
            display: inline-flex;
          }
          .hf-sidebar {
            display: none;
            position: fixed;
            top: 0;
            left: 0;
            right: 0;
            bottom: 0;
            max-height: 100vh;
            z-index: 1000;
            border-radius: 0;
          }
          .hf-sidebar.open {
            display: flex;
          }
        }

        /* ================================================================ */
        /* AUTHENTIC HUGGING FACE DATASETS HEADER & CARDS                   */
        /* ================================================================ */
        .hf-datasets-header {
          display: flex;
          align-items: center;
          justify-content: space-between;
          gap: 1rem;
          flex-wrap: wrap;
          padding-bottom: 0.85rem;
          border-bottom: 1px solid rgba(255, 255, 255, 0.08);
        }

        .hf-datasets-header-left {
          display: flex;
          align-items: center;
          gap: 1.25rem;
          flex-wrap: wrap;
          flex: 1;
          min-width: 280px;
        }

        .hf-datasets-title-group {
          display: flex;
          align-items: baseline;
          gap: 0.6rem;
        }

        .hf-datasets-title {
          font-size: 1.35rem;
          font-weight: 700;
          color: #ffffff;
          margin: 0;
          line-height: 1;
          letter-spacing: -0.02em;
        }

        .hf-datasets-count {
          font-size: 1.15rem;
          font-weight: 400;
          color: #64748b;
          line-height: 1;
        }

        .hf-filter-by-name-wrap {
          position: relative;
          display: flex;
          align-items: center;
          flex: 1;
          max-width: 320px;
          min-width: 180px;
        }

        .hf-filter-search-icon {
          position: absolute;
          left: 0.75rem;
          color: #64748b;
          pointer-events: none;
        }

        .hf-filter-by-name-input {
          width: 100%;
          height: 36px;
          background: #0d1322;
          border: 1px solid rgba(255, 255, 255, 0.12);
          border-radius: 9999px;
          padding: 0 2rem 0 2.25rem;
          font-size: 0.82rem;
          color: #f1f5f9;
          outline: none;
          transition: all 0.15s ease;
        }

        .hf-filter-by-name-input:focus {
          border-color: #3b82f6;
          background: #0f172a;
          box-shadow: 0 0 0 3px rgba(59, 130, 246, 0.15);
        }

        .hf-filter-by-name-input::placeholder {
          color: #64748b;
        }

        .hf-search-clear {
          position: absolute;
          right: 0.65rem;
          background: transparent;
          border: none;
          color: #64748b;
          cursor: pointer;
          padding: 0.2rem;
          display: flex;
          align-items: center;
          justify-content: center;
        }

        .hf-search-clear:hover {
          color: #f1f5f9;
        }

        .hf-datasets-header-right {
          display: flex;
          align-items: center;
          gap: 0.5rem;
          flex-wrap: wrap;
        }

        /* Pill Toggle (Full-text search) */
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

        /* Sort Select */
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

        /* View Mode Switcher */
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

        /* Add Dataset Button */
        .hf-btn-add-dataset {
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

        .hf-btn-add-dataset:hover {
          background: #1d4ed8 !important;
          transform: translateY(-1px);
          box-shadow: 0 4px 12px rgba(37, 99, 235, 0.45);
        }

        /* HF Datasets Grid (2 Columns matching screenshot) */
        .hf-datasets-grid {
          display: grid;
          grid-template-columns: repeat(2, 1fr);
          gap: 0.75rem;
          margin-top: 0.5rem;
        }

        @media (max-width: 900px) {
          .hf-datasets-grid {
            grid-template-columns: 1fr;
          }
        }

        .hf-dataset-card {
          background: #0b0f19;
          border: 1px solid rgba(255, 255, 255, 0.08);
          border-radius: 10px;
          padding: 0.85rem 1rem;
          display: flex;
          flex-direction: column;
          gap: 0.45rem;
          cursor: pointer;
          transition: all 0.15s ease;
          min-width: 0;
        }

        .hf-dataset-card:hover {
          border-color: rgba(255, 255, 255, 0.22);
          background: #0f1627;
          transform: translateY(-1px);
        }

        .hf-card-top-row {
          display: flex;
          align-items: center;
          gap: 0.55rem;
          min-width: 0;
        }

        .hf-card-avatar {
          flex-shrink: 0;
          display: flex;
          align-items: center;
          justify-content: center;
        }

        .hf-dataset-avatar-box {
          width: 18px;
          height: 18px;
          border-radius: 4px;
          display: flex;
          align-items: center;
          justify-content: center;
          font-size: 0.65rem;
          font-weight: 700;
          color: #ffffff;
          line-height: 1;
        }

        .hf-card-dataset-name {
          font-size: 0.88rem;
          font-weight: 600;
          color: #f1f5f9;
          white-space: nowrap;
          overflow: hidden;
          text-overflow: ellipsis;
          letter-spacing: -0.01em;
        }

        .hf-dataset-card:hover .hf-card-dataset-name {
          color: #ffffff;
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

        .hf-card-bottom-row {
          display: flex;
          align-items: center;
          gap: 0.4rem;
          font-size: 0.75rem;
          color: #94a3b8;
          white-space: nowrap;
          overflow: hidden;
          text-overflow: ellipsis;
        }

        .hf-viewer-badge {
          display: inline-flex;
          align-items: center;
          gap: 0.25rem;
          font-size: 0.72rem;
          color: #94a3b8;
          background: rgba(255, 255, 255, 0.04);
          padding: 0.08rem 0.35rem;
          border-radius: 4px;
          border: 1px solid rgba(255, 255, 255, 0.06);
          flex-shrink: 0;
        }

        .hf-viewer-icon {
          font-size: 0.7rem;
          opacity: 0.8;
        }

        .hf-meta-sep {
          color: #475569;
          font-size: 0.7rem;
          flex-shrink: 0;
        }

        .hf-card-meta-time {
          color: #94a3b8;
          font-size: 0.75rem;
          flex-shrink: 0;
        }

        .hf-card-meta-samples {
          display: inline-flex;
          align-items: center;
          gap: 0.2rem;
          color: #94a3b8;
          font-size: 0.75rem;
          flex-shrink: 0;
        }

        .hf-samples-icon {
          font-size: 0.75rem;
          opacity: 0.85;
        }

        .hf-card-meta-metric {
          display: inline-flex;
          align-items: center;
          gap: 0.2rem;
          color: #94a3b8;
          font-size: 0.75rem;
          flex-shrink: 0;
        }

        .hf-down-arrow {
          font-size: 0.75rem;
          color: #94a3b8;
        }

        .hf-heart-icon {
          font-size: 0.75rem;
          color: #94a3b8;
        }

        .catalog-loading-state, .empty-catalog-state {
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

        .empty-icon {
          color: var(--text-muted);
          margin-bottom: 0.25rem;
        }

        @keyframes spin {
          to { transform: rotate(360deg); }
        }
      `}</style>
    </div>
  );
}
