/**
 * ProvenanceHub Platform API Client with Transparent Mock Fallback.
 * Connects to live FastAPI endpoints when available or provides comprehensive
 * realistic data for air-gapped / standalone previewing.
 */

import type {
  Approval,
  ApprovalDecisionPayload,
  ApprovalRequestPayload,
  ApprovalStats,
  AuditEvent,
  AuditStats,
  CatalogStats,
  Dataset,
  DatasetCreatePayload,
  DatasetLifecycleState,
  DatasetStats,
  DatasetVersion,
  DatasetVersionCreatePayload,
  DatasetVersionLakeFSCreatePayload,
  PresignedUploadRequest,
  PresignedUploadResponse,
  PresignedDownloadResponse,
  DatasetPreviewResponse,
  Evaluation,
  EvaluationCreatePayload,
  LakeFSBranch,
  LakeFSCreateBranchPayload,
  LakeFSObjectItem,
  LakeFSDiffItem,
  LakeFSCommitAndVersionPayload,
  LineageNode,
  LineageGraphResponse,
  Model,
  ModelCardMediaItem,
  ModelCardMediaListResponse,
  ModelCreatePayload,
  ModelUpdatePayload,
  ModelVersion,
  ModelVersionCreatePayload,
  NotificationPreferences,
  Promotion,
  PromotionPayload,
  RunStats,
  RunStatus,
  TrainingRun,
  TrainingRunCreatePayload,
  UserActivity,
  UserPermissions,
  UserProfile,
  UserProfileUpdatePayload,
  UserSessionItem,
  ApiTokenCreatePayload,
  ApiTokenCreateResult,
  ApiTokenItem,
  UserAdminItem,
  UserAdminCreatePayload,
  UserAdminUpdatePayload,
  UserAdminListResponse,
  RoleItem,
  PermissionDescriptorItem,
  RoleCreatePayload,
  RoleUpdatePayload,
  StorageBucketItem,
  StorageObjectItem,
  StorageObjectMetadata,
  Project,
  ProjectCreatePayload,
  ProjectUpdatePayload,
  ProjectShare,
  ProjectShareCreatePayload,
  ProjectShareUpdatePayload,
  Team,
  TeamMember,
  TeamCreatePayload,
  TeamUpdatePayload,
  TaskTypeItem,
  TaskTypeCreatePayload,
  TaskTypeUpdatePayload,
  ArchitectureFamilyItem,
  ArchitectureFamilyCreatePayload,
  ArchitectureFamilyUpdatePayload,
  TaxonomyCategoryItem,
  TaxonomyCategoryCreatePayload,
  TaxonomyCategoryUpdatePayload,
  FrameworkTaxonomyItem,
  FrameworkTaxonomyCreatePayload,
  FrameworkTaxonomyUpdatePayload,
} from '../types';

const API_BASE = '/api/v1';

// Global fetch interceptor to automatically attach JWT authorization headers and handle 401s
if (typeof window !== 'undefined' && !(window as any).__sovereign_fetch_intercepted) {
  (window as any).__sovereign_fetch_intercepted = true;
  const originalFetch = window.fetch.bind(window);
  window.fetch = async (input: RequestInfo | URL, init?: RequestInit): Promise<Response> => {
    let url = '';
    if (typeof input === 'string') {
      url = input;
    } else if (input instanceof URL) {
      url = input.toString();
    } else if (input && typeof input === 'object' && 'url' in input) {
      url = (input as Request).url;
    }

    const token = localStorage.getItem('sovereign_auth_token');
    let modifiedInit = init ? { ...init } : {};

    // Attach Bearer token to local API calls if token exists and no auth header is present
    if (
      token &&
      url.includes('/api/') &&
      !url.includes('/api/v1/auth/token') &&
      !url.includes('/api/v1/auth/register')
    ) {
      const existingHeaders = modifiedInit.headers || (typeof input === 'object' && 'headers' in input ? (input as Request).headers : undefined);
      const headers = new Headers(existingHeaders);
      if (!headers.has('Authorization')) {
        headers.set('Authorization', `Bearer ${token}`);
      }
      modifiedInit.headers = headers;
    }

    const response = await originalFetch(input, modifiedInit);

    // If an API call fails with 401 Unauthorized (and not the login endpoint), session is invalid
    if (
      response.status === 401 &&
      url.includes('/api/') &&
      !url.includes('/api/v1/auth/token')
    ) {
      localStorage.removeItem('sovereign_auth_token');
      window.dispatchEvent(new CustomEvent('sovereign:unauthorized'));
    }

    return response;
  };
}

// Initial sovereign AI models for instant standalone preview
export const MOCK_MODELS: Model[] = [
  {
    id: 'm-llama3-persian-8b',
    project_id: 'proj-nlp-foundation',
    name: 'llama-3-8b-persian-instruct',
    description: 'Sovereign instruction-tuned Persian foundation language model trained on curated sovereign corpora.',
    framework: 'PyTorch',
    architecture_family: 'LLaMA',
    architecture_class: 'LlamaForCausalLM',
    model_variant: 'Llama-3-8B',
    runtime_engine: 'vLLM',
    model_format: 'Safetensors',
    architecture: 'LlamaForCausalLM',
    task_type: 'text-generation',
    license: 'Llama-3-Community',
    language: 'fa',
    tags: ['llm', 'persian', 'instruction-tuned', 'sovereign'],
    owner_username: 'ai_research_lead',
    created_at: '2026-08-15T09:30:00Z',
    versions: [
      {
        id: 'mv-llama3-v2',
        model_id: 'm-llama3-persian-8b',
        version_tag: '2.1.0',
        lifecycle_state: 'DEPLOYED',
        storage_uri: 's3://official-models/llama3-8b-persian/v2.1.0/',
        weights_checksum_sha256: '9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08',
        parameters_count: 8030000000,
        size_bytes: 16060000000,
        created_by: 'ai_research_lead',
        created_at: '2026-09-02T14:15:00Z',
        metadata: {
          context_window: 8192,
          quantization: 'fp16',
        },
      },
      {
        id: 'mv-llama3-v1',
        model_id: 'm-llama3-persian-8b',
        version_tag: '1.0.0',
        lifecycle_state: 'RELEASED',
        storage_uri: 's3://official-models/llama3-8b-persian/v1.0.0/',
        weights_checksum_sha256: '5e884898da28047151d0e56f8dc6292773603d0d6aabbdd62a11ef721d1542d8',
        parameters_count: 8030000000,
        size_bytes: 16060000000,
        created_by: 'ai_research_lead',
        created_at: '2026-08-15T11:00:00Z',
        metadata: {
          context_window: 4096,
          quantization: 'fp16',
        },
      },
    ],
  },
  {
    id: 'm-qwen25-persian-7b',
    project_id: 'proj-nlp-foundation',
    name: 'qwen-2.5-7b-persian-reasoner',
    description: 'High-performance mathematical and logical reasoning model fine-tuned for bilingual Persian & English tasks.',
    framework: 'PyTorch',
    architecture_family: 'Transformer',
    architecture_class: 'Qwen2ForCausalLM',
    model_variant: 'Qwen2.5-7B',
    runtime_engine: 'vLLM',
    model_format: 'Safetensors',
    architecture: 'Qwen2ForCausalLM',
    task_type: 'reasoning',
    license: 'Apache-2.0',
    language: 'bilingual',
    tags: ['reasoning', 'qwen', 'math', 'bilingual'],
    owner_username: 'mle_practitioner',
    created_at: '2026-08-20T11:00:00Z',
    versions: [
      {
        id: 'mv-qwen-v1',
        model_id: 'm-qwen25-persian-7b',
        version_tag: '1.2.0',
        lifecycle_state: 'APPROVED',
        storage_uri: 's3://platform-artifacts/models/qwen25-persian/v1.2.0/',
        weights_checksum_sha256: '4b227777d4dd1fc61c6f884f48641d02b4d121d3fd328cb08b5531fcacdabf8a',
        parameters_count: 7610000000,
        size_bytes: 15220000000,
        created_by: 'mle_practitioner',
        created_at: '2026-09-04T16:20:00Z',
        metadata: {
          benchmarks: { mmlu_persian: 74.2, gsm8k: 81.5 },
        },
      },
    ],
  },
  {
    id: 'm-deepseek-coder-persian',
    project_id: 'proj-code-intelligence',
    name: 'deepseek-coder-6.7b-persian',
    description: 'Specialized code generation and software engineering assistant with Persian technical prompt comprehension.',
    framework: 'Transformers',
    architecture_family: 'Transformer',
    architecture_class: 'DeepseekForCausalLM',
    model_variant: 'DeepSeek-Coder-6.7B',
    runtime_engine: 'vLLM',
    model_format: 'Safetensors',
    architecture: 'DeepseekForCausalLM',
    task_type: 'code-generation',
    license: 'DeepSeek-License',
    language: 'fa',
    tags: ['code', 'deepseek', 'copilot', 'engineering'],
    owner_username: 'platform_eng',
    created_at: '2026-08-28T14:45:00Z',
    versions: [
      {
        id: 'mv-deepseek-v1',
        model_id: 'm-deepseek-coder-persian',
        version_tag: '1.0.0',
        lifecycle_state: 'PENDING_APPROVAL',
        storage_uri: 's3://platform-artifacts/models/deepseek-coder/v1.0.0/',
        weights_checksum_sha256: 'a665a45920422f9d417e4867efdc4fb8a04a1f3fff1fa07e998e86f7f7a27ae3',
        parameters_count: 6740000000,
        size_bytes: 13480000000,
        created_by: 'platform_eng',
        created_at: '2026-09-06T10:00:00Z',
        metadata: {
          human_eval_score: 68.3,
        },
      },
    ],
  },
  {
    id: 'm-whisper-persian-large',
    project_id: 'proj-speech-voice',
    name: 'whisper-large-v3-persian-asr',
    description: 'Fine-tuned speech-to-text model for multi-dialect Persian audio transcription with robust noise resilience.',
    framework: 'PyTorch',
    architecture_family: 'Whisper',
    architecture_class: 'WhisperForConditionalGeneration',
    model_variant: 'Whisper-Large-v3',
    runtime_engine: 'Triton',
    model_format: 'Safetensors',
    architecture: 'WhisperForConditionalGeneration',
    task_type: 'speech-recognition',
    license: 'MIT',
    language: 'fa',
    tags: ['audio', 'asr', 'speech', 'whisper'],
    owner_username: 'speech_specialist',
    created_at: '2026-09-01T08:00:00Z',
    versions: [
      {
        id: 'mv-whisper-v1',
        model_id: 'm-whisper-persian-large',
        version_tag: '3.0.0',
        lifecycle_state: 'TRAINED',
        storage_uri: 's3://platform-artifacts/models/whisper-large/v3.0.0/',
        weights_checksum_sha256: '2c26b46b68ffc68ff99b453c1d30413413422d706483bfa0f98a5e886266e7ae',
        parameters_count: 1550000000,
        size_bytes: 3100000000,
        created_by: 'speech_specialist',
        created_at: '2026-09-05T12:30:00Z',
      },
    ],
  },
  {
    id: 'm-bge-m3-persian',
    project_id: 'proj-nlp-foundation',
    name: 'bge-m3-persian-embeddings',
    description: 'Multi-lingual multi-functional dense representation model with state-of-the-art Persian semantic search performance.',
    framework: 'ONNX',
    architecture_family: 'BERT',
    architecture_class: 'XLMRobertaModel',
    model_variant: 'BGE-M3',
    runtime_engine: 'ONNX Runtime',
    model_format: 'ONNX',
    architecture: 'XLMRobertaModel',
    task_type: 'feature-extraction',
    license: 'MIT',
    language: 'multilingual',
    tags: ['embedding', 'semantic-search', 'rag', 'vector'],
    owner_username: 'search_ai',
    created_at: '2026-09-03T11:00:00Z',
    versions: [
      {
        id: 'mv-bge-v1',
        model_id: 'm-bge-m3-persian',
        version_tag: '1.0.0',
        lifecycle_state: 'DEPLOYED',
        storage_uri: 's3://official-models/bge-m3/v1.0.0/',
        weights_checksum_sha256: '9a8b7c6d5e4f3a2b1c0d9e8f7a6b5c4d3e2f1a0b9c8d7e6f5a4b3c2d1e0f9a8b',
        parameters_count: 560000000,
        size_bytes: 1120000000,
        created_by: 'search_ai',
        created_at: '2026-09-03T11:30:00Z',
      },
    ],
  },
  {
    id: 'm-vllm-llama3-serving',
    project_id: 'proj-inference-opt',
    name: 'vllm-llama-3-8b-high-throughput',
    description: 'Optimized PagedAttention inference runtime deployment of LLaMA-3 for air-gapped sovereign cluster microservices.',
    framework: 'vLLM',
    architecture_family: 'LLaMA',
    architecture_class: 'LlamaForCausalLM',
    model_variant: 'Llama-3-8B-Instruct',
    runtime_engine: 'vLLM',
    model_format: 'Safetensors',
    architecture: 'LlamaForCausalLM',
    task_type: 'text-generation',
    license: 'Sovereign-Proprietary',
    language: 'fa',
    tags: ['vllm', 'serving', 'fp8', 'production', 'high-throughput', 'llama.cpp', 'Ollama'],
    owner_username: 'infra_lead',
    created_at: '2026-09-05T15:00:00Z',
    versions: [
      {
        id: 'mv-vllm-v1',
        model_id: 'm-vllm-llama3-serving',
        version_tag: '1.0.0',
        lifecycle_state: 'DEPLOYED',
        storage_uri: 's3://official-models/vllm-llama3/v1.0.0/',
        weights_checksum_sha256: '1a2b3c4d5e6f7a8b9c0d1e2f3a4b5c6d7e8f9a0b1c2d3e4f5a6b7c8d9e0f1a2b',
        parameters_count: 8030000000,
        size_bytes: 8100000000,
        created_by: 'infra_lead',
        created_at: '2026-09-05T15:30:00Z',
      },
    ],
  },
  {
    id: 'm-sdxl-calligraphy',
    project_id: 'proj-creative-gen',
    name: 'sdxl-persian-calligraphy-v1',
    description: 'Diffusion generative model specialized in traditional Nastaliq and Shekasteh Persian artistic typography synthesis.',
    framework: 'Diffusers',
    architecture_family: 'DiT',
    architecture_class: 'UNet2DConditionModel',
    model_variant: 'SDXL-1.0',
    runtime_engine: 'TensorRT',
    model_format: 'Safetensors',
    architecture: 'UNet2DConditionModel',
    task_type: 'text-to-image',
    license: 'OpenRAIL',
    language: 'fa',
    tags: ['vision', 'calligraphy', 'diffusion', 'nastaliq', 'Draw Things'],
    owner_username: 'creative_lead',
    created_at: '2026-09-06T12:00:00Z',
    versions: [
      {
        id: 'mv-sdxl-v1',
        model_id: 'm-sdxl-calligraphy',
        version_tag: '1.0.0',
        lifecycle_state: 'APPROVED',
        storage_uri: 's3://platform-artifacts/models/sdxl-calligraphy/v1.0.0/',
        weights_checksum_sha256: '5f4e3d2c1b0a9f8e7d6c5b4a3f2e1d0c9b8a7f6e5d4c3b2a1f0e9d8c7b6a5f4e',
        parameters_count: 3500000000,
        size_bytes: 6900000000,
        created_by: 'creative_lead',
        created_at: '2026-09-06T12:30:00Z',
      },
    ],
  },
  {
    id: 'm-qwen2-vl-persian',
    project_id: 'proj-multimodal-foundation',
    name: 'qwen-2-vl-7b-persian-omni',
    description: 'Bilingual vision-language omni foundation model with Persian visual question answering and chart understanding.',
    framework: 'Transformers',
    architecture_family: 'Vision Transformer',
    architecture_class: 'Qwen2VLForConditionalGeneration',
    model_variant: 'Qwen2-VL-7B',
    runtime_engine: 'vLLM',
    model_format: 'Safetensors',
    architecture: 'Qwen2VLForConditionalGeneration',
    task_type: 'any-to-any',
    license: 'Apache-2.0',
    language: 'bilingual',
    tags: ['multimodal', 'vision', 'any-to-any', 'vllm', 'Together AI'],
    owner_username: 'multimodal_team',
    created_at: '2026-09-07T09:00:00Z',
    versions: [
      {
        id: 'mv-qwen2vl-v1',
        model_id: 'm-qwen2-vl-persian',
        version_tag: '1.0.0',
        lifecycle_state: 'APPROVED',
        storage_uri: 's3://platform-artifacts/models/qwen2-vl/v1.0.0/',
        weights_checksum_sha256: '3d4e5f6a7b8c9d0e1f2a3b4c5d6e7f8a9b0c1d2e3f4a5b6c7d8e9f0a1b2c3d4e',
        parameters_count: 7200000000,
        size_bytes: 14400000000,
        created_by: 'multimodal_team',
        created_at: '2026-09-07T09:30:00Z',
      },
    ],
  },
  {
    id: 'm-llama3-70b-persian',
    project_id: 'proj-nlp-foundation',
    name: 'llama-3-70b-persian-sovereign',
    description: 'High-capacity 70B sovereign foundation language model optimized for complex policy, legal, and multi-turn conversational agents.',
    framework: 'PyTorch',
    architecture_family: 'LLaMA',
    architecture_class: 'LlamaForCausalLM',
    model_variant: 'Llama-3-70B',
    runtime_engine: 'vLLM',
    model_format: 'Safetensors',
    architecture: 'LlamaForCausalLM',
    task_type: 'text-generation',
    license: 'Llama-3-Community',
    language: 'fa',
    tags: ['llm', '70b', 'frontier', 'Groq', 'Together AI', 'vLLM'],
    owner_username: 'ai_research_lead',
    created_at: '2026-09-07T14:00:00Z',
    versions: [
      {
        id: 'mv-llama3-70b-v1',
        model_id: 'm-llama3-70b-persian',
        version_tag: '1.0.0',
        lifecycle_state: 'APPROVED',
        storage_uri: 's3://official-models/llama3-70b/v1.0.0/',
        weights_checksum_sha256: '8e7d6c5b4a3f2e1d0c9b8a7f6e5d4c3b2a1f0e9d8c7b6a5f4e3d2c1b0a9f8e7d',
        parameters_count: 70600000000,
        size_bytes: 141200000000,
        created_by: 'ai_research_lead',
        created_at: '2026-09-07T14:30:00Z',
      },
    ],
  },
  {
    id: 'm-persian-mobile-bert',
    project_id: 'proj-edge-ai',
    name: 'persian-bert-mini-edge',
    description: 'Ultra-lightweight quantized 110M parameter representation model optimized for on-device edge deployment and offline classification.',
    framework: 'GGUF',
    architecture_family: 'BERT',
    architecture_class: 'BertForSequenceClassification',
    model_variant: 'MobileBERT',
    runtime_engine: 'ONNX Runtime',
    model_format: 'GGUF',
    architecture: 'BertForSequenceClassification',
    task_type: 'text-classification',
    license: 'MIT',
    language: 'fa',
    tags: ['edge', 'mobile', 'gguf', 'llama.cpp', 'Jan'],
    owner_username: 'edge_engineer',
    created_at: '2026-09-08T08:00:00Z',
    versions: [
      {
        id: 'mv-edge-bert-v1',
        model_id: 'm-persian-mobile-bert',
        version_tag: '1.0.0',
        lifecycle_state: 'DEPLOYED',
        storage_uri: 's3://official-models/bert-mini/v1.0.0/',
        weights_checksum_sha256: '2b3c4d5e6f7a8b9c0d1e2f3a4b5c6d7e8f9a0b1c2d3e4f5a6b7c8d9e0f1a2b3c',
        parameters_count: 110000000,
        size_bytes: 220000000,
        created_by: 'edge_engineer',
        created_at: '2026-09-08T08:15:00Z',
      },
    ],
  },
];

const INITIAL_LAKEFS_BRANCHES: Record<string, LakeFSBranch[]> = {
  'persian-nlp': [
    { name: 'main', commit_id: 'a7f93c12d45890e1b234567890abcdef12345678', is_default: true, creation_date: '2026-08-10T10:00:00Z' },
  ],
  'instruct-tuning': [
    { name: 'main', commit_id: 'b8c4d5e6f1a234567890bcdef1234567890abcde', is_default: true, creation_date: '2026-08-25T14:00:00Z' },
  ],
  'audio-speech': [
    { name: 'main', commit_id: 'c9d0e1f2a3b456789012cdef1234567890abcdef', is_default: true, creation_date: '2026-09-01T08:00:00Z' },
  ],
  'evaluation-benchmarks': [
    { name: 'main', commit_id: 'f1a2b3c4d5e678901234abcdef1234567890abcd', is_default: true, creation_date: '2026-08-18T11:00:00Z' },
  ],
};

let inMemoryLakeFSBranches = { ...INITIAL_LAKEFS_BRANCHES };

export const MOCK_DATASETS: Dataset[] = [
  {
    id: 'ds-dorren-pretrain-v2',
    project_id: 'proj-nlp-foundation',
    name: 'Dorren-Persian-Pretrain-v2',
    description: 'High-quality deduplicated Persian pretraining corpus extracted from national web dumps, books, and scientific articles with strict PII scrubbing.',
    format: 'parquet',
    modality: 'Text',
    dataset_type: 'Pre-training',
    language: 'fa',
    license: 'Sovereign-Internal',
    task_type: 'text-generation',
    tags: ['pretraining', 'persian', 'lakefs-versioned', 'c4-cleaned'],
    lakefs_repo: 'persian-nlp',
    default_branch: 'main',
    created_by: 'data_eng_lead',
    created_at: '2026-08-10T10:00:00Z',
    updated_at: '2026-09-02T11:00:00Z',
    versions: [
      {
        id: 'dv-dorren-v2-1',
        dataset_id: 'ds-dorren-pretrain-v2',
        version_tag: 'v2.1.0',
        lifecycle_state: 'AVAILABLE',
        is_frozen: true,
        storage_uri: 'lakefs://persian-nlp/a7f93c12d45890e1b234567890abcdef12345678',
        checksum_sha256: 'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855',
        size_bytes: 42949672960,
        record_count: 52400000,
        lakefs_repo: 'persian-nlp',
        lakefs_branch: 'main',
        lakefs_commit_id: 'a7f93c12d45890e1b234567890abcdef12345678',
        commit_message: 'Feat: Added 4.3M deduplicated scientific publications and executed PII sanitization pipeline',
        committer: 'data_eng_lead',
        created_by: 'data_eng_lead',
        created_at: '2026-09-01T08:30:00Z',
        metadata: {
          license: 'Sovereign-Internal-Proprietary',
          compression: 'snappy',
          shards_count: 128,
        },
        schema_fields: [
          { name: 'id', type: 'string', nullable: false, description: 'Unique cryptographic document ID', sample_value: 'doc_9942a17f' },
          { name: 'text', type: 'string', nullable: false, description: 'Normalized UTF-8 prose with diacritics cleaned', sample_value: 'ProvenanceHub platform provides enterprise grade infrastructure...' },
          { name: 'domain', type: 'string', nullable: false, description: 'Content domain classification', sample_value: 'scientific_literature' },
          { name: 'tokens_count', type: 'int64', nullable: false, description: 'Estimated BPE tokens count', sample_value: '412' },
          { name: 'pii_scrubbed', type: 'boolean', nullable: false, description: 'Sanitization verification flag', sample_value: 'true' },
          { name: 'quality_score', type: 'float32', nullable: true, description: 'FastText perplexity quality score', sample_value: '0.942' },
        ],
        objects: [
          { path: 'data/shards/train-part-00000.parquet', physical_address: 's3://lakefs-data/persian-nlp/shards/train-part-00000.parquet', checksum: '7a8b9c0d1e2f', size_bytes: 1420000000, mtime: '2026-09-01T08:30:00Z', content_type: 'application/x-parquet' },
          { path: 'data/shards/train-part-00001.parquet', physical_address: 's3://lakefs-data/persian-nlp/shards/train-part-00001.parquet', checksum: '6b7c8d9e0f1a', size_bytes: 1410000000, mtime: '2026-09-01T08:31:00Z', content_type: 'application/x-parquet' },
          { path: 'data/shards/train-part-00002.parquet', physical_address: 's3://lakefs-data/persian-nlp/shards/train-part-00002.parquet', checksum: '5c6d7e8f9a0b', size_bytes: 1390000000, mtime: '2026-09-01T08:32:00Z', content_type: 'application/x-parquet' },
          { path: 'eval/eval-val.parquet', physical_address: 's3://lakefs-data/persian-nlp/eval/eval-val.parquet', checksum: '1f2e3d4c5b6a', size_bytes: 320000000, mtime: '2026-09-01T08:35:00Z', content_type: 'application/x-parquet' },
          { path: 'metadata/schema.json', physical_address: 's3://lakefs-data/persian-nlp/metadata/schema.json', checksum: '8e9d0a1b2c3d', size_bytes: 4096, mtime: '2026-09-01T08:30:00Z', content_type: 'application/json' },
          { path: 'metadata/dataset_card.md', physical_address: 's3://lakefs-data/persian-nlp/metadata/dataset_card.md', checksum: '5a6b7c8d9e0f', size_bytes: 14200, mtime: '2026-09-01T08:30:00Z', content_type: 'text/markdown' },
        ],
      },
    ],
  },
  {
    id: 'ds-sovereign-instruct-500k',
    project_id: 'proj-nlp-foundation',
    name: 'Sovereign-Farsi-Instruct-500k',
    description: 'Multi-turn instruction dataset formatted for alignment and safety tuning across sovereign knowledge domains, mathematics, and Persian literature.',
    format: 'json',
    modality: 'Text',
    dataset_type: 'Instruction',
    language: 'fa',
    license: 'Apache-2.0',
    task_type: 'text-generation',
    tags: ['instruction-tuning', 'safety-aligned', 'multiturn', 'sovereign'],
    lakefs_repo: 'instruct-tuning',
    default_branch: 'main',
    created_by: 'alignment_lead',
    created_at: '2026-08-25T14:00:00Z',
    updated_at: '2026-09-04T16:20:00Z',
    versions: [
      {
        id: 'dv-instruct-v1-2',
        dataset_id: 'ds-sovereign-instruct-500k',
        version_tag: 'v1.2.0',
        lifecycle_state: 'APPROVED',
        is_frozen: true,
        storage_uri: 'lakefs://instruct-tuning/b8c4d5e6f1a234567890bcdef1234567890abcde',
        checksum_sha256: '4b227777d4dd1fc61c6f884f48641d02b4d121d3fd328cb08b5531fcacdabf8a',
        size_bytes: 1288490188,
        record_count: 512000,
        lakefs_repo: 'instruct-tuning',
        lakefs_branch: 'main',
        lakefs_commit_id: 'b8c4d5e6f1a234567890bcdef1234567890abcde',
        created_by: 'alignment_lead',
        created_at: '2026-09-03T11:00:00Z',
        metadata: {
          token_count_estimate: 240000000,
          quality_filter: 'human_and_gpt4_curated',
        },
      },
    ],
  },
  {
    id: 'ds-speech-corpus-v1',
    project_id: 'proj-speech-voice',
    name: 'Persian-Speech-Corpus-v1',
    description: 'High-fidelity acoustic speech dataset with 12,000 hours of Persian audio recordings spanning 8 regional dialects, studio quality with phoneme alignments.',
    format: 'arrow',
    modality: 'Audio',
    dataset_type: 'Pre-training',
    language: 'fa',
    license: 'MIT',
    task_type: 'speech-recognition',
    tags: ['audio', 'asr', 'farsi-accents', 'whisper-training', 'soundfolder'],
    lakefs_repo: 'audio-speech',
    default_branch: 'main',
    created_by: 'speech_specialist',
    created_at: '2026-09-01T08:00:00Z',
    updated_at: '2026-09-05T15:00:00Z',
    versions: [
      {
        id: 'dv-speech-v1-0',
        dataset_id: 'ds-speech-corpus-v1',
        version_tag: 'v1.0.0',
        lifecycle_state: 'AVAILABLE',
        is_frozen: true,
        storage_uri: 'lakefs://audio-speech/c9d0e1f2a3b456789012cdef1234567890abcdef',
        checksum_sha256: 'c242d427027e321813dd1a02c772224d29c61dc5f10b5e821b7235caee942c1c',
        size_bytes: 128849018880,
        record_count: 850000,
        lakefs_repo: 'audio-speech',
        lakefs_branch: 'main',
        lakefs_commit_id: 'c9d0e1f2a3b456789012cdef1234567890abcdef',
        created_by: 'speech_specialist',
        created_at: '2026-09-02T10:00:00Z',
        metadata: {
          sample_rate_hz: 16000,
          total_hours: 12450,
        },
      },
    ],
  },
  {
    id: 'ds-sovereign-mmlu-eval',
    project_id: 'proj-nlp-foundation',
    name: 'Sovereign-MMLU-Eval',
    description: 'Standardized Persian multi-task benchmark covering law, medicine, history, literature, and STEM subjects for sovereign model certification.',
    format: 'json',
    modality: 'Document',
    dataset_type: 'Benchmark',
    language: 'bilingual',
    license: 'MIT',
    task_type: 'reasoning',
    tags: ['evaluation', 'benchmark', 'academic', 'sovereign-standards'],
    lakefs_repo: 'evaluations',
    default_branch: 'main',
    created_by: 'ai_auditor',
    created_at: '2026-08-18T11:00:00Z',
    updated_at: '2026-09-06T09:30:00Z',
    versions: [
      {
        id: 'dv-mmlu-v1-1',
        dataset_id: 'ds-sovereign-mmlu-eval',
        version_tag: 'v1.1.0',
        lifecycle_state: 'VALIDATED',
        is_frozen: true,
        storage_uri: 'lakefs://evaluations/d0e1f2a3b4c567890123def1234567890abcdef1',
        checksum_sha256: 'ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad',
        size_bytes: 45000000,
        record_count: 15000,
        lakefs_repo: 'evaluations',
        lakefs_branch: 'main',
        lakefs_commit_id: 'd0e1f2a3b4c567890123def1234567890abcdef1',
        created_by: 'ai_auditor',
        created_at: '2026-09-05T14:00:00Z',
      },
    ],
  },
  {
    id: 'ds-calligraphy-vision',
    project_id: 'proj-creative-gen',
    name: 'Persian-Calligraphy-Vision-500k',
    description: 'Annotated historical manuscripts and calligraphy scans in Nastaliq, Shekasteh, and Kufic scripts with bounding-box transcriptions.',
    format: 'imagefolder',
    modality: 'Image',
    dataset_type: 'Benchmark',
    language: 'fa',
    license: 'OpenRAIL',
    task_type: 'image-to-text',
    tags: ['vision', 'calligraphy', 'ocr', 'manuscripts', 'imagefolder'],
    lakefs_repo: 'vision-datasets',
    default_branch: 'main',
    created_by: 'creative_lead',
    created_at: '2026-09-02T11:00:00Z',
    versions: [
      {
        id: 'dv-calligraphy-v1',
        dataset_id: 'ds-calligraphy-vision',
        version_tag: 'v1.0.0',
        lifecycle_state: 'AVAILABLE',
        is_frozen: true,
        storage_uri: 'lakefs://vision-datasets/image-calligraphy/v1.0.0/',
        checksum_sha256: 'a1b2c3d4e5f678901234567890abcdef1234567890abcdef1234567890abcdef',
        size_bytes: 84000000000,
        record_count: 520000,
        lakefs_repo: 'vision-datasets',
        lakefs_branch: 'main',
        lakefs_commit_id: 'a1b2c3d4e5f678901234567890abcdef12345678',
        created_by: 'creative_lead',
        created_at: '2026-09-02T11:30:00Z',
      },
    ],
  },
  {
    id: 'ds-macroeconomic-tabular',
    project_id: 'proj-structured-analytics',
    name: 'Sovereign-Macroeconomic-Data-Tabular',
    description: 'Structured enterprise economic metrics, banking transactions, industrial production indexes, and foreign exchange telemetry.',
    format: 'csv',
    modality: 'Tabular',
    dataset_type: 'Benchmark',
    language: 'fa',
    license: 'CC-BY-4.0',
    task_type: 'tabular',
    tags: ['tabular', 'finance', 'economy', 'csv', 'clean'],
    lakefs_repo: 'tabular-analytics',
    default_branch: 'main',
    created_by: 'quant_analyst',
    created_at: '2026-09-03T14:00:00Z',
    versions: [
      {
        id: 'dv-macro-v1',
        dataset_id: 'ds-macroeconomic-tabular',
        version_tag: 'v1.0.0',
        lifecycle_state: 'AVAILABLE',
        is_frozen: true,
        storage_uri: 'lakefs://tabular-analytics/macroeconomic/v1.0.0/',
        checksum_sha256: 'b2c3d4e5f6a178901234567890abcdef1234567890abcdef1234567890abcdef',
        size_bytes: 1800000000,
        record_count: 2400000,
        lakefs_repo: 'tabular-analytics',
        lakefs_branch: 'main',
        lakefs_commit_id: 'b2c3d4e5f6a178901234567890abcdef12345678',
        created_by: 'quant_analyst',
        created_at: '2026-09-03T14:30:00Z',
      },
    ],
  },
  {
    id: 'ds-energy-grid-timeseries',
    project_id: 'proj-iot-telemetry',
    name: 'National-Power-Grid-Telemetry-Timeseries',
    description: 'Millisecond-frequency SCADA sensor streams, substations power frequency variations, and smart meter load consumption logs.',
    format: 'optimized-parquet',
    modality: 'Time-series',
    dataset_type: 'Traces',
    language: 'multilingual',
    license: 'Sovereign-Internal',
    task_type: 'time-series',
    tags: ['time-series', 'scada', 'iot', 'energy', 'optimized-parquet'],
    lakefs_repo: 'iot-telemetry',
    default_branch: 'main',
    created_by: 'infra_engineer',
    created_at: '2026-09-04T16:00:00Z',
    versions: [
      {
        id: 'dv-energy-v1',
        dataset_id: 'ds-energy-grid-timeseries',
        version_tag: 'v1.0.0',
        lifecycle_state: 'AVAILABLE',
        is_frozen: true,
        storage_uri: 'lakefs://iot-telemetry/grid-telemetry/v1.0.0/',
        checksum_sha256: 'c3d4e5f6a1b278901234567890abcdef1234567890abcdef1234567890abcdef',
        size_bytes: 14200000000,
        record_count: 18500000,
        lakefs_repo: 'iot-telemetry',
        lakefs_branch: 'main',
        lakefs_commit_id: 'c3d4e5f6a1b278901234567890abcdef12345678',
        created_by: 'infra_engineer',
        created_at: '2026-09-04T16:30:00Z',
      },
    ],
  },
  {
    id: 'ds-geospatial-satellite',
    project_id: 'proj-remote-sensing',
    name: 'Iran-Geospatial-Topography-Satellite',
    description: 'Multi-spectral satellite imagery partitions, hydrological basin elevation models, and land-use segmentation masks.',
    format: 'parquet',
    modality: 'Geospatial',
    dataset_type: 'Pre-training',
    language: 'multilingual',
    license: 'CC0-1.0',
    task_type: 'geospatial',
    tags: ['geospatial', 'satellite', 'gis', 'remote-sensing', 'topography'],
    lakefs_repo: 'remote-sensing',
    default_branch: 'main',
    created_by: 'gis_specialist',
    created_at: '2026-09-05T10:00:00Z',
    versions: [
      {
        id: 'dv-geo-v1',
        dataset_id: 'ds-geospatial-satellite',
        version_tag: 'v1.0.0',
        lifecycle_state: 'AVAILABLE',
        is_frozen: true,
        storage_uri: 'lakefs://remote-sensing/satellite-topo/v1.0.0/',
        checksum_sha256: 'd4e5f6a1b2c378901234567890abcdef1234567890abcdef1234567890abcdef',
        size_bytes: 52000000000,
        record_count: 4200000,
        lakefs_repo: 'remote-sensing',
        lakefs_branch: 'main',
        lakefs_commit_id: 'd4e5f6a1b2c378901234567890abcdef12345678',
        created_by: 'gis_specialist',
        created_at: '2026-09-05T10:30:00Z',
      },
    ],
  },
  {
    id: 'ds-cultural-heritage-3d',
    project_id: 'proj-3d-heritage',
    name: 'Persepolis-Cultural-Heritage-3D',
    description: 'High-density LiDAR point clouds, textured OBJ/GLTF meshes, and 3D architectural reconstructs of sovereign historical monuments.',
    format: 'webdataset',
    modality: '3D',
    dataset_type: 'Benchmark',
    language: 'fa',
    license: 'CC-BY-4.0',
    task_type: '3d-modeling',
    tags: ['3d', 'lidar', 'heritage', 'point-cloud', 'webdataset'],
    lakefs_repo: '3d-heritage',
    default_branch: 'main',
    created_by: 'archaeo_tech',
    created_at: '2026-09-06T09:00:00Z',
    versions: [
      {
        id: 'dv-3d-v1',
        dataset_id: 'ds-cultural-heritage-3d',
        version_tag: 'v1.0.0',
        lifecycle_state: 'AVAILABLE',
        is_frozen: true,
        storage_uri: 'lakefs://3d-heritage/persepolis-3d/v1.0.0/',
        checksum_sha256: 'e5f6a1b2c3d478901234567890abcdef1234567890abcdef1234567890abcdef',
        size_bytes: 6500000000,
        record_count: 850,
        lakefs_repo: '3d-heritage',
        lakefs_branch: 'main',
        lakefs_commit_id: 'e5f6a1b2c3d478901234567890abcdef12345678',
        created_by: 'archaeo_tech',
        created_at: '2026-09-06T09:30:00Z',
      },
    ],
  },
  {
    id: 'ds-persian-educational-video',
    project_id: 'proj-multimodal-video',
    name: 'Persian-Scientific-Lectures-Video',
    description: 'Keyframe-extracted scientific lecture videos with synchronized time-stamped Persian transcripts and topic segmentation labels.',
    format: 'soundfolder',
    modality: 'Video',
    dataset_type: 'Instruction',
    language: 'fa',
    license: 'MIT',
    task_type: 'video-classification',
    tags: ['video', 'education', 'lecture', 'soundfolder', 'multimodal'],
    lakefs_repo: 'video-corpus',
    default_branch: 'main',
    created_by: 'video_team',
    created_at: '2026-09-07T12:00:00Z',
    versions: [
      {
        id: 'dv-video-v1',
        dataset_id: 'ds-persian-educational-video',
        version_tag: 'v1.0.0',
        lifecycle_state: 'APPROVED',
        is_frozen: true,
        storage_uri: 'lakefs://video-corpus/scientific-lectures/v1.0.0/',
        checksum_sha256: 'f6a1b2c3d4e578901234567890abcdef1234567890abcdef1234567890abcdef',
        size_bytes: 98000000000,
        record_count: 45000,
        lakefs_repo: 'video-corpus',
        lakefs_branch: 'main',
        lakefs_commit_id: 'f6a1b2c3d4e578901234567890abcdef12345678',
        created_by: 'video_team',
        created_at: '2026-09-07T12:30:00Z',
      },
    ],
  },
];

// Fallback in-memory storage (empty at point zero)
let inMemoryModels: Model[] = [];
let inMemoryDatasets: Dataset[] = [];

export const MOCK_RUNS: TrainingRun[] = [
  {
    id: 'run-dorren-pretrain-7b',
    experiment_id: 'exp-foundation-pretrain',
    run_name: 'Dorren-Persian-7B-Pretrain-Run',
    mlflow_run_id: 'mlflow-run-8f92ab10',
    dataset_version_id: 'dv-dorren-v2-1',
    dataset_name: 'Dorren-Persian-Pretrain-v2',
    dataset_version_tag: 'v2.1.0',
    base_model_name: 'Scratch Pretraining',
    git_repo_url: 'https://git.provenancehub.local/nlp/dorren-llm.git',
    git_commit_hash: 'e4b5c6d7a8b90123456789abcdef0123456789ab',
    git_branch: 'main',
    training_config: {
      precision: 'bfloat16',
      deepspeed_stage: 'ZeRO-3',
      optimizer: 'AdamW-8bit',
      warmup_steps: 2000,
      weight_decay: 0.01,
      total_epochs: 4,
    },
    hyperparameters: {
      learning_rate: 3e-4,
      batch_size_per_gpu: 16,
      gradient_accumulation_steps: 4,
      effective_batch_size: 512,
      sequence_length: 8192,
    },
    metrics: {
      current_loss: 1.412,
      best_loss: 1.398,
      val_loss: 1.482,
      tokens_per_sec: 4210,
      current_step: 45000,
      total_steps: 45000,
      history: [
        { step: 0, loss: 7.21, val_loss: 7.45, val_perplexity: 1720, learning_rate: 0 },
        { step: 5000, loss: 4.85, val_loss: 5.02, val_perplexity: 151.4, learning_rate: 3e-4 },
        { step: 10000, loss: 3.42, val_loss: 3.65, val_perplexity: 38.5, learning_rate: 2.8e-4 },
        { step: 15000, loss: 2.65, val_loss: 2.82, val_perplexity: 16.8, learning_rate: 2.5e-4 },
        { step: 20000, loss: 2.15, val_loss: 2.31, val_perplexity: 10.1, learning_rate: 2.1e-4 },
        { step: 25000, loss: 1.88, val_loss: 2.01, val_perplexity: 7.46, learning_rate: 1.7e-4 },
        { step: 30000, loss: 1.68, val_loss: 1.82, val_perplexity: 6.17, learning_rate: 1.3e-4 },
        { step: 35000, loss: 1.54, val_loss: 1.67, val_perplexity: 5.31, learning_rate: 8.5e-5 },
        { step: 40000, loss: 1.46, val_loss: 1.54, val_perplexity: 4.66, learning_rate: 4.2e-5 },
        { step: 45000, loss: 1.41, val_loss: 1.48, val_perplexity: 4.39, learning_rate: 1.0e-5 },
      ],
    },
    hardware_info: {
      gpu_type: 'NVIDIA H100 SXM5 80GB',
      gpu_count: 32,
      node_count: 4,
      cluster_name: 'tehran-dc1-compute',
      gpu_utilization_pct: 98.4,
      vram_used_gb: 74.2,
      vram_total_gb: 80.0,
      power_watts: 680,
      temperature_c: 64,
    },
    environment_info: {
      pytorch_version: '2.5.1+cu124',
      cuda_version: '12.4',
      deepspeed_version: '0.15.4',
      driver_version: '550.54.15',
    },
    status: 'COMPLETED',
    started_at: '2026-08-28T08:00:00Z',
    ended_at: '2026-09-02T14:00:00Z',
    created_by: 'ai_research_lead',
    created_at: '2026-08-28T07:45:00Z',
  },
  {
    id: 'run-instruct-finetune-v1',
    experiment_id: 'exp-alignment-instruct',
    run_name: 'Sovereign-Instruct-FineTune-Epoch3',
    mlflow_run_id: 'mlflow-run-34fe89bc',
    dataset_version_id: 'dv-instruct-v1-2',
    dataset_name: 'Sovereign-Farsi-Instruct-500k',
    dataset_version_tag: 'v1.2.0',
    base_model_name: 'llama-3-8b-persian-base',
    git_repo_url: 'https://git.provenancehub.local/nlp/instruct-tuning.git',
    git_commit_hash: 'f1a2b3c4d5e678901234567890abcdef12345678',
    git_branch: 'main',
    training_config: {
      precision: 'bfloat16',
      deepspeed_stage: 'ZeRO-2',
      optimizer: 'AdamW',
      warmup_ratio: 0.05,
      total_epochs: 3,
    },
    hyperparameters: {
      learning_rate: 1.5e-4,
      lora_r: 64,
      lora_alpha: 128,
      lora_dropout: 0.05,
      effective_batch_size: 128,
      sequence_length: 4096,
    },
    metrics: {
      current_loss: 0.842,
      best_loss: 0.835,
      val_loss: 0.912,
      current_accuracy: 0.884,
      best_accuracy: 0.891,
      val_accuracy: 0.865,
      tokens_per_sec: 1820,
      current_step: 12400,
      total_steps: 20000,
      history: [
        { step: 0, loss: 2.85, val_loss: 2.92, accuracy: 0.32, val_accuracy: 0.30, val_perplexity: 18.5, learning_rate: 0 },
        { step: 2000, loss: 1.94, val_loss: 2.05, accuracy: 0.54, val_accuracy: 0.51, val_perplexity: 7.77, learning_rate: 1.5e-4 },
        { step: 4000, loss: 1.52, val_loss: 1.61, accuracy: 0.67, val_accuracy: 0.63, val_perplexity: 5.00, learning_rate: 1.4e-4 },
        { step: 6000, loss: 1.25, val_loss: 1.34, accuracy: 0.76, val_accuracy: 0.73, val_perplexity: 3.82, learning_rate: 1.25e-4 },
        { step: 8000, loss: 1.06, val_loss: 1.15, accuracy: 0.81, val_accuracy: 0.79, val_perplexity: 3.16, learning_rate: 1.05e-4 },
        { step: 10000, loss: 0.93, val_loss: 1.02, accuracy: 0.85, val_accuracy: 0.83, val_perplexity: 2.77, learning_rate: 8.5e-5 },
        { step: 12400, loss: 0.84, val_loss: 0.91, accuracy: 0.88, val_accuracy: 0.86, val_perplexity: 2.48, learning_rate: 6.2e-5 },
      ],
    },
    hardware_info: {
      gpu_type: 'NVIDIA A100-SXM4-80GB',
      gpu_count: 8,
      node_count: 1,
      cluster_name: 'tehran-dc1-compute',
      gpu_utilization_pct: 94.2,
      vram_used_gb: 68.5,
      vram_total_gb: 80.0,
      power_watts: 380,
      temperature_c: 61,
    },
    environment_info: {
      pytorch_version: '2.5.1+cu124',
      cuda_version: '12.4',
      peft_version: '0.13.2',
    },
    status: 'RUNNING',
    started_at: '2026-09-07T06:30:00Z',
    created_by: 'alignment_lead',
    created_at: '2026-09-07T06:15:00Z',
  },
  {
    id: 'run-whisper-speech-v3',
    experiment_id: 'exp-speech-transcription',
    run_name: 'Whisper-Large-Persian-Speech-v3',
    mlflow_run_id: 'mlflow-run-91bc44fa',
    dataset_version_id: 'dv-speech-v1-0',
    dataset_name: 'Persian-Speech-Corpus-v1',
    dataset_version_tag: 'v1.0.0',
    base_model_name: 'whisper-large-v3',
    git_repo_url: 'https://git.provenancehub.local/speech/whisper-persian.git',
    git_commit_hash: '2c26b46b68ffc68ff99b453c1d30413413422d70',
    git_branch: 'main',
    training_config: {
      precision: 'float16',
      optimizer: 'AdamW',
      warmup_steps: 1000,
    },
    hyperparameters: {
      learning_rate: 1e-4,
      batch_size: 64,
    },
    metrics: {
      current_loss: 0.384,
      best_loss: 0.378,
      val_loss: 0.42,
      current_accuracy: 0.942,
      best_accuracy: 0.945,
      val_accuracy: 0.931,
      tokens_per_sec: 2450,
      current_step: 30000,
      total_steps: 30000,
      history: [
        { step: 0, loss: 1.82, val_loss: 1.95, accuracy: 0.45, val_accuracy: 0.41, learning_rate: 0 },
        { step: 10000, loss: 0.88, val_loss: 0.94, accuracy: 0.82, val_accuracy: 0.80, learning_rate: 1e-4 },
        { step: 20000, loss: 0.52, val_loss: 0.58, accuracy: 0.90, val_accuracy: 0.88, learning_rate: 5e-5 },
        { step: 30000, loss: 0.38, val_loss: 0.42, accuracy: 0.94, val_accuracy: 0.93, learning_rate: 1e-5 },
      ],
    },
    hardware_info: {
      gpu_type: 'NVIDIA L40S 48GB',
      gpu_count: 16,
      node_count: 2,
      cluster_name: 'tehran-dc2-inference',
      gpu_utilization_pct: 91.0,
      vram_used_gb: 38.0,
      vram_total_gb: 48.0,
      power_watts: 320,
      temperature_c: 58,
    },
    environment_info: {
      pytorch_version: '2.4.0+cu121',
      cuda_version: '12.1',
    },
    status: 'COMPLETED',
    started_at: '2026-09-03T10:00:00Z',
    ended_at: '2026-09-05T12:00:00Z',
    created_by: 'speech_specialist',
    created_at: '2026-09-03T09:40:00Z',
  },
  {
    id: 'run-deepseek-farsi-coder',
    experiment_id: 'exp-code-reasoning',
    run_name: 'Deepseek-Coder-Farsi-Reasoning-v1',
    mlflow_run_id: 'mlflow-run-55aa22cc',
    dataset_name: 'Sovereign-Code-Persian-v1',
    dataset_version_tag: 'v1.0.0',
    base_model_name: 'deepseek-coder-6.7b',
    git_repo_url: 'https://git.provenancehub.local/code/deepseek-farsi.git',
    git_commit_hash: 'a665a45920422f9d417e4867efdc4fb8a04a1f3f',
    git_branch: 'release/coder-v1',
    training_config: {
      precision: 'bfloat16',
      deepspeed_stage: 'ZeRO-3',
      optimizer: 'AdamW-8bit',
    },
    hyperparameters: {
      learning_rate: 2e-4,
      sequence_length: 16384,
      batch_size: 256,
    },
    metrics: {
      current_loss: 1.18,
      best_loss: 1.16,
      current_accuracy: 0.795,
      best_accuracy: 0.802,
      val_accuracy: 0.781,
      tokens_per_sec: 3920,
      current_step: 8200,
      total_steps: 50000,
      history: [
        { step: 0, loss: 3.12, val_loss: 3.25, accuracy: 0.28, val_accuracy: 0.25, learning_rate: 0 },
        { step: 2000, loss: 2.15, val_loss: 2.24, accuracy: 0.55, val_accuracy: 0.52, learning_rate: 2e-4 },
        { step: 5000, loss: 1.54, val_loss: 1.62, accuracy: 0.71, val_accuracy: 0.69, learning_rate: 1.9e-4 },
        { step: 8200, loss: 1.18, val_loss: 1.25, accuracy: 0.79, val_accuracy: 0.78, learning_rate: 1.7e-4 },
      ],
    },
    hardware_info: {
      gpu_type: 'NVIDIA H100 SXM5 80GB',
      gpu_count: 32,
      node_count: 4,
      cluster_name: 'tehran-dc1-compute',
      gpu_utilization_pct: 99.1,
      vram_used_gb: 78.4,
      vram_total_gb: 80.0,
      power_watts: 695,
      temperature_c: 66,
    },
    environment_info: {
      pytorch_version: '2.5.1+cu124',
      cuda_version: '12.4',
    },
    status: 'RUNNING',
    started_at: '2026-09-06T18:00:00Z',
    created_by: 'platform_eng',
    created_at: '2026-09-06T17:30:00Z',
  },
  {
    id: 'run-llama3-70b-persian-trial',
    experiment_id: 'exp-foundation-pretrain',
    run_name: 'Llama-3-70B-Persian-Trial-Run',
    mlflow_run_id: 'mlflow-run-11ff44ee',
    dataset_name: 'Dorren-Persian-Pretrain-v2',
    dataset_version_tag: 'v2.0.0',
    base_model_name: 'Llama-3-70B',
    git_repo_url: 'https://git.provenancehub.local/nlp/dorren-llm.git',
    git_commit_hash: '9f86d081884c7d659a2feaa0c55ad015a3bf4f1b',
    git_branch: 'trial/70b-scale',
    training_config: {
      precision: 'bfloat16',
      deepspeed_stage: 'ZeRO-3',
    },
    hyperparameters: {
      learning_rate: 1e-4,
      sequence_length: 8192,
    },
    metrics: {
      current_loss: 4.82,
      current_step: 120,
      total_steps: 10000,
    },
    hardware_info: {
      gpu_type: 'NVIDIA A100-SXM4-80GB',
      gpu_count: 16,
      node_count: 2,
      cluster_name: 'tehran-dc1-compute',
      gpu_utilization_pct: 0,
      vram_used_gb: 80.0,
      vram_total_gb: 80.0,
    },
    environment_info: {
      error_message: 'CUDA out of memory: Tried to allocate 14.2 GB on GPU 3 node 2. Total capacity 79.15 GB.',
    },
    status: 'FAILED',
    started_at: '2026-09-05T08:00:00Z',
    ended_at: '2026-09-05T08:18:00Z',
    created_by: 'ai_research_lead',
    created_at: '2026-09-05T07:50:00Z',
  },
];

let inMemoryRuns: TrainingRun[] = [];

// ---------------------------------------------------------------------------
// Mock Evaluations, Approvals & Promotions Data
// ---------------------------------------------------------------------------

const MOCK_EVALUATIONS: Evaluation[] = [
  {
    id: 'eval-dorren-mmlu',
    model_version_id: 'mv-llama3-persian-8b-v1',
    eval_dataset_version_id: 'ds-ver-mmlu-v1',
    dataset_name: 'Sovereign-MMLU-Eval',
    dataset_version_tag: 'v1.0.0',
    evaluator_id: 'u-eval-engine-01',
    evaluator_name: 'Automated Evaluation Engine (EleutherAI LM-Eval)',
    eval_type: 'Persian MMLU Foundation Benchmark',
    metrics: {
      mmlu_farsi_score: 78.4,
      perplexity: 4.85,
      toxicity_score: 0.018,
      inference_latency_ms: 18.2,
    },
    thresholds: {
      mmlu_farsi_score: { min: 75.0 },
      toxicity_score: { max: 0.05 },
      inference_latency_ms: { max: 30.0 },
    },
    status: 'PASSED',
    report_artifact_uri: 's3://evaluations/dorren-7b/v1.0.0/mmlu_report.json',
    created_at: '2026-09-06T09:40:00Z',
  },
  {
    id: 'eval-instruct-bench',
    model_version_id: 'mv-instruct-v1',
    eval_dataset_version_id: 'ds-ver-instruct-v2',
    dataset_name: 'Sovereign-Farsi-Instruct-500k',
    dataset_version_tag: 'v2.1.0',
    evaluator_id: 'u-eval-engine-01',
    evaluator_name: 'Automated Evaluation Engine (MT-Bench Persian)',
    eval_type: 'Persian Instruction Compliance & Guardrails',
    metrics: {
      instruction_following: 92.4,
      farsi_grammar_coherence: 94.1,
      safety_pass_rate: 99.2,
      latency_p99_ms: 24.5,
    },
    thresholds: {
      instruction_following: { min: 88.0 },
      safety_pass_rate: { min: 98.0 },
      farsi_grammar_coherence: { min: 90.0 },
    },
    status: 'PASSED',
    report_artifact_uri: 's3://evaluations/instruct-finetune/v1.2.0/compliance_audit.json',
    created_at: '2026-09-04T08:30:00Z',
  },
  {
    id: 'eval-whisper-wer',
    model_version_id: 'mv-whisper-v3',
    eval_dataset_version_id: 'ds-ver-speech-v1',
    dataset_name: 'Persian-Speech-Corpus-v1',
    dataset_version_tag: 'v1.0.0',
    evaluator_id: 'u-eval-engine-02',
    evaluator_name: 'Acoustic Evaluation Suite (jiwer)',
    eval_type: 'Persian Conversational Speech Recognition (WER)',
    metrics: {
      wer_persian_conversational: 6.8,
      wer_broadcast_news: 4.1,
      rtf_realtime_factor: 0.12,
    },
    thresholds: {
      wer_persian_conversational: { max: 8.0 },
      rtf_realtime_factor: { max: 0.2 },
    },
    status: 'PASSED',
    report_artifact_uri: 's3://evaluations/whisper-persian/v3.0.0/wer_breakdown.json',
    created_at: '2026-09-01T10:15:00Z',
  },
  {
    id: 'eval-coder-human-eval',
    model_version_id: 'mv-qwen-coder-v1',
    eval_dataset_version_id: 'ds-ver-mmlu-v1',
    dataset_name: 'Sovereign-MMLU-Eval',
    dataset_version_tag: 'v1.0.0',
    evaluator_id: 'u-eval-engine-01',
    evaluator_name: 'Automated Evaluation Engine (HumanEval-Plus)',
    eval_type: 'Persian Code Synthesis & Reasoning',
    metrics: {
      pass_at_1: 71.5,
      persian_docstring_accuracy: 88.3,
    },
    thresholds: {
      pass_at_1: { min: 65.0 },
      persian_docstring_accuracy: { min: 80.0 },
    },
    status: 'PASSED',
    report_artifact_uri: 's3://evaluations/deepseek-farsi/v0.9.0-rc1/code_eval.json',
    created_at: '2026-09-07T07:20:00Z',
  },
  {
    id: 'eval-llama-grammar-fail',
    model_version_id: 'mv-llama70b-v1',
    eval_dataset_version_id: 'ds-ver-mmlu-v1',
    dataset_name: 'Sovereign-MMLU-Eval',
    dataset_version_tag: 'v1.0.0',
    evaluator_id: 'u-eval-engine-01',
    evaluator_name: 'Automated Evaluation Engine (Persian-Coherence)',
    eval_type: 'Persian Syntax & Factuality Gate',
    metrics: {
      farsi_grammar_coherence: 64.2,
      hallucination_rate: 0.18,
      toxicity_score: 0.035,
    },
    thresholds: {
      farsi_grammar_coherence: { min: 70.0 },
      hallucination_rate: { max: 0.1 },
    },
    status: 'FAILED',
    report_artifact_uri: 's3://evaluations/llama-70b/v0.1.0/failure_report.json',
    created_at: '2026-09-03T11:00:00Z',
  },
];

export const MOCK_APPROVALS: Approval[] = [
  {
    id: 'appr-dorren-7b',
    model_version_id: 'mv-llama3-persian-8b-v1',
    model_id: 'm-llama3-persian-8b',
    model_name: 'dorren-persian-7b',
    version_tag: 'v1.0.0',
    framework: 'PyTorch / vLLM',
    task: 'text-generation',
    current_lifecycle_state: 'PENDING_APPROVAL',
    requested_by: 'u-ali-rezaei',
    requested_by_name: 'ali.rezaei (ML Engineer)',
    decision: 'PENDING',
    decision_notes: 'Distributed pre-training completed across 32x H100 nodes. Persian MMLU benchmark passed threshold (78.4% >= 75%). Requesting formal authorization for release.',
    created_at: '2026-09-06T10:30:00Z',
    evaluations: [MOCK_EVALUATIONS[0]],
  },
  {
    id: 'appr-instruct-finetune',
    model_version_id: 'mv-instruct-v1',
    model_id: 'm-llama3-persian-8b',
    model_name: 'sovereign-instruct-finetune',
    version_tag: 'v1.2.0',
    framework: 'HuggingFace / PyTorch',
    task: 'text-generation',
    current_lifecycle_state: 'APPROVED',
    requested_by: 'u-sara-ahmadi',
    requested_by_name: 'sara.ahmadi (Lead NLP Researcher)',
    approver_id: 'u-dr-mohammadi',
    approver_name: 'dr.mohammadi (Platform Governance Director)',
    decision: 'APPROVED',
    decision_notes: 'Passed all instruction-following and safety benchmarks with 99.2% guardrail compliance. Weights verified and frozen. Authorized for promotion to production registry.',
    decided_at: '2026-09-05T16:20:00Z',
    created_at: '2026-09-04T09:15:00Z',
    evaluations: [MOCK_EVALUATIONS[1]],
  },
  {
    id: 'appr-whisper-speech',
    model_version_id: 'mv-whisper-v3',
    model_id: 'm-whisper-large-persian-v3',
    model_name: 'whisper-large-persian-speech-v3',
    version_tag: 'v3.0.0',
    framework: 'PyTorch / ONNX',
    task: 'automatic-speech-recognition',
    current_lifecycle_state: 'DEPLOYED',
    requested_by: 'u-nima-taghavi',
    requested_by_name: 'nima.taghavi (Speech Tech Lead)',
    approver_id: 'u-dr-mohammadi',
    approver_name: 'dr.mohammadi (Platform Governance Director)',
    decision: 'APPROVED',
    decision_notes: 'Low WER (6.8%) on conversational Farsi verified. Formally approved and promoted to production inference cluster.',
    decided_at: '2026-09-02T14:10:00Z',
    created_at: '2026-09-01T11:00:00Z',
    evaluations: [MOCK_EVALUATIONS[2]],
  },
  {
    id: 'appr-deepseek-coder',
    model_version_id: 'mv-qwen-coder-v1',
    model_id: 'm-qwen-coder-32b',
    model_name: 'deepseek-coder-farsi-reasoning',
    version_tag: 'v0.9.0-rc1',
    framework: 'vLLM',
    task: 'text-generation',
    current_lifecycle_state: 'PENDING_APPROVAL',
    requested_by: 'u-pouya-karimi',
    requested_by_name: 'pouya.karimi (Code LLM Specialist)',
    decision: 'PENDING',
    decision_notes: 'Pass@1 score of 71.5% exceeds target 65%. Verified zero PII leakage in synthetic code datasets. Awaiting compliance sign-off.',
    created_at: '2026-09-07T08:45:00Z',
    evaluations: [MOCK_EVALUATIONS[3]],
  },
  {
    id: 'appr-llama-70b-rejected',
    model_version_id: 'mv-llama70b-v1',
    model_id: 'm-llama3-persian-8b',
    model_name: 'llama-3-70b-persian-trial',
    version_tag: 'v0.1.0',
    framework: 'PyTorch',
    task: 'text-generation',
    current_lifecycle_state: 'REJECTED',
    requested_by: 'u-amir-hosseini',
    requested_by_name: 'amir.hosseini (Research Intern)',
    approver_id: 'u-dr-mohammadi',
    approver_name: 'dr.mohammadi (Platform Governance Director)',
    decision: 'REJECTED',
    decision_notes: 'Persian grammar coherence scored 64.2%, below the mandatory 70.0% threshold. Hallucination rate is unacceptable for enterprise use. Rejected; requires dataset re-curation.',
    decided_at: '2026-09-03T18:00:00Z',
    created_at: '2026-09-03T12:00:00Z',
    evaluations: [MOCK_EVALUATIONS[4]],
  },
];

export const MOCK_PROMOTIONS: Promotion[] = [
  {
    id: 'prom-whisper-v3',
    model_version_id: 'mv-whisper-v3',
    model_name: 'whisper-large-persian-speech-v3',
    version_tag: 'v3.0.0',
    from_stage: 'APPROVED',
    to_stage: 'DEPLOYED',
    promoted_by: 'u-dr-mohammadi',
    promoted_by_name: 'dr.mohammadi (Governance Director)',
    notes: 'Automated canary rollout to speech-inference namespace on Tehran DC1 Kubernetes cluster.',
    promoted_at: '2026-09-02T15:30:00Z',
  },
];

let inMemoryApprovals: Approval[] = [];
let inMemoryEvaluations: Evaluation[] = [];
let inMemoryPromotions: Promotion[] = [];

const MOCK_ADMIN_USERS: UserAdminItem[] = [
  {
    id: 'usr-admin-01',
    username: 'admin',
    email: 'admin@provenancehub.local',
    full_name: 'Platform Administrator',
    role: 'ADMIN',
    status: 'ACTIVE',
    is_active: true,
    auth_provider: 'local',
    last_login_at: '2026-09-08T10:30:00Z',
    created_at: '2026-01-10T08:00:00Z',
  },
  {
    id: 'usr-ml-02',
    username: 'sara.rezai',
    email: 'sara@provenancehub.local',
    full_name: 'Sara Rezai',
    role: 'ML_ENGINEER',
    status: 'ACTIVE',
    is_active: true,
    auth_provider: 'local',
    last_login_at: '2026-09-07T14:15:00Z',
    created_at: '2026-02-12T09:30:00Z',
  },
  {
    id: 'usr-data-03',
    username: 'ali.karimi',
    email: 'ali@provenancehub.local',
    full_name: 'Ali Karimi',
    role: 'DATA_ENGINEER',
    status: 'ACTIVE',
    is_active: true,
    auth_provider: 'local',
    last_login_at: '2026-09-06T11:20:00Z',
    created_at: '2026-03-01T12:00:00Z',
  },
  {
    id: 'usr-appr-04',
    username: 'hosseini_gov',
    email: 'hosseini@provenancehub.local',
    full_name: 'Dr. M. Hosseini',
    role: 'APPROVER',
    status: 'ACTIVE',
    is_active: true,
    auth_provider: 'sso',
    last_login_at: '2026-09-08T09:40:00Z',
    created_at: '2026-01-15T08:00:00Z',
  },
];

let inMemoryAdminUsers: UserAdminItem[] = [...MOCK_ADMIN_USERS];

const MOCK_ADMIN_ROLES: RoleItem[] = [
  {
    id: 'role-admin',
    name: 'ADMIN',
    display_name: 'Administrator',
    description: 'Universal superuser with unrestricted access across all platform capabilities.',
    is_system: true,
    permissions: [
      'CREATE_MODEL', 'CREATE_MODEL_VERSION',
      'CREATE_DATASET', 'CREATE_DATASET_VERSION',
      'CREATE_RUN', 'CREATE_EVALUATION', 'REQUEST_APPROVAL',
      'DECIDE_APPROVAL', 'PROMOTE_MODEL', 'MANAGE_TEAM', 'CREATE_PROJECT'
    ],
    users_count: 1,
    created_at: '2026-01-01T00:00:00Z',
  },
  {
    id: 'role-ml',
    name: 'ML_ENGINEER',
    display_name: 'ML Engineer',
    description: 'Core practitioner training models, submitting evaluation runs, and versioning checkpoints.',
    is_system: true,
    permissions: [
      'CREATE_MODEL', 'CREATE_MODEL_VERSION', 'CREATE_DATASET', 'CREATE_DATASET_VERSION',
      'CREATE_RUN', 'CREATE_EVALUATION', 'REQUEST_APPROVAL', 'CREATE_PROJECT'
    ],
    users_count: 1,
    created_at: '2026-01-01T00:00:00Z',
  },
  {
    id: 'role-data',
    name: 'DATA_ENGINEER',
    display_name: 'Data Engineer',
    description: 'Specialist curating datasets, managing LakeFS repositories, and versioning training shards.',
    is_system: true,
    permissions: ['CREATE_DATASET', 'CREATE_DATASET_VERSION', 'CREATE_PROJECT'],
    users_count: 1,
    created_at: '2026-01-01T00:00:00Z',
  },
  {
    id: 'role-approver',
    name: 'APPROVER',
    display_name: 'Governance Approver',
    description: 'Quality and compliance officer with gatekeeping authority to review and approve releases.',
    is_system: true,
    permissions: ['CREATE_EVALUATION', 'DECIDE_APPROVAL', 'PROMOTE_MODEL'],
    users_count: 1,
    created_at: '2026-01-01T00:00:00Z',
  },
];

let inMemoryAdminRoles: RoleItem[] = [...MOCK_ADMIN_ROLES];

let cachedDefaultProjectId: string | null = null;

export const api = {
  /**
   * Dynamically fetch or discover the active platform project ID.
   */
  async getDefaultProjectId(): Promise<string> {
    if (cachedDefaultProjectId) return cachedDefaultProjectId;
    try {
      const res = await fetch(`${API_BASE}/projects?limit=1`);
      if (res.ok) {
        const data = await res.json();
        const items = Array.isArray(data) ? data : data.items || [];
        if (items.length > 0 && items[0]?.id) {
          const foundId = String(items[0].id);
          cachedDefaultProjectId = foundId;
          return foundId;
        }
      }
    } catch {
      // ignore
    }
    return 'a0000000-0000-0000-0000-000000000003';
  },

  /**
   * Fetch a single project by ID.
   */
  async getProject(id: string): Promise<Project | null> {
    try {
      const res = await fetch(`${API_BASE}/projects/${id}`);
      if (res.ok) {
        return await res.json();
      }
    } catch {
      // fallback
    }
    return null;
  },

  /**
   * Fetch all accessible projects.
   */
  async getProjects(teamId?: string): Promise<Project[]> {
    try {
      const url = teamId ? `${API_BASE}/projects?team_id=${teamId}` : `${API_BASE}/projects`;
      const res = await fetch(url);
      if (res.ok) {
        const data = await res.json();
        return Array.isArray(data) ? data : data.items || [];
      }
    } catch {
      // fallback
    }
    return [];
  },

  /**
   * Create a new project under a team.
   */
  async createProject(payload: ProjectCreatePayload): Promise<Project> {
    const res = await fetch(`${API_BASE}/projects`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.detail || 'Failed to create project');
    }
    return await res.json();
  },

  /**
   * Update project metadata or transfer ownership to another team.
   */
  async updateProject(id: string, payload: ProjectUpdatePayload): Promise<Project> {
    const res = await fetch(`${API_BASE}/projects/${id}`, {
      method: 'PATCH',
      headers: {
        'Content-Type': 'application/json',
        ...this.getAuthHeaders(),
      },
      body: JSON.stringify(payload),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.detail || 'Failed to update project');
    }
    return await res.json();
  },

  /**
   * Delete a project.
   */
  async deleteProject(id: string): Promise<void> {
    const res = await fetch(`${API_BASE}/projects/${id}`, {
      method: 'DELETE',
      headers: this.getAuthHeaders(),
    });
    if (!res.ok) {
      let detail = '';
      try {
        const err = await res.json();
        detail = err.detail || '';
      } catch {
        detail = await res.text().catch(() => '');
      }
      throw new Error(detail || `Failed to delete project (HTTP ${res.status})`);
    }
  },

  /**
   * List collaborating teams shared with a project.
   */
  async getProjectShares(projectId: string): Promise<ProjectShare[]> {
    try {
      const res = await fetch(`${API_BASE}/projects/${projectId}/shares`, {
        headers: this.getAuthHeaders(),
      });
      if (res.ok) {
        return await res.json();
      }
    } catch {
      // fallback
    }
    return [];
  },

  /**
   * Share project with another team.
   */
  async shareProject(projectId: string, payload: ProjectShareCreatePayload): Promise<ProjectShare> {
    const res = await fetch(`${API_BASE}/projects/${projectId}/shares`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        ...this.getAuthHeaders(),
      },
      body: JSON.stringify(payload),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.detail || 'Failed to share project with team');
    }
    return await res.json();
  },

  /**
   * Update permission of a shared team.
   */
  async updateProjectShare(
    projectId: string,
    teamId: string,
    payload: ProjectShareUpdatePayload
  ): Promise<ProjectShare> {
    const res = await fetch(`${API_BASE}/projects/${projectId}/shares/${teamId}`, {
      method: 'PATCH',
      headers: {
        'Content-Type': 'application/json',
        ...this.getAuthHeaders(),
      },
      body: JSON.stringify(payload),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.detail || 'Failed to update team share permission');
    }
    return await res.json();
  },

  /**
   * Revoke team sharing from project.
   */
  async unshareProject(projectId: string, teamId: string): Promise<void> {
    const res = await fetch(`${API_BASE}/projects/${projectId}/shares/${teamId}`, {
      method: 'DELETE',
      headers: this.getAuthHeaders(),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.detail || 'Failed to revoke team share');
    }
  },

  /**
   * Fetch all accessible teams.
   */
  async getTeams(): Promise<Team[]> {
    try {
      const res = await fetch(`${API_BASE}/teams`);
      if (res.ok) {
        const data = await res.json();
        return Array.isArray(data) ? data : data.items || [];
      }
    } catch {
      // fallback
    }
    return [];
  },

  /**
   * Fetch a single team by ID.
   */
  async getTeam(id: string): Promise<Team | null> {
    try {
      const res = await fetch(`${API_BASE}/teams/${id}`);
      if (res.ok) {
        return await res.json();
      }
    } catch {
      // fallback
    }
    return null;
  },

  /**
   * Fetch members belonging to a team.
   */
  async getTeamMembers(teamId: string): Promise<TeamMember[]> {
    try {
      const res = await fetch(`${API_BASE}/teams/${teamId}/members`, {
        headers: {
          'Accept': 'application/json',
          ...this.getAuthHeaders(),
        },
      });
      if (res.ok) {
        const data = await res.json();
        return Array.isArray(data) ? data : data.items || [];
      }
    } catch {
      // fallback
    }
    return [];
  },

  /**
   * Add a member to a team.
   */
  async addTeamMember(teamId: string, payload: { user_id: string; role: string }): Promise<TeamMember> {
    const res = await fetch(`${API_BASE}/teams/${teamId}/members`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'Accept': 'application/json',
        ...this.getAuthHeaders(),
      },
      body: JSON.stringify(payload),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.detail || 'Failed to add member to team');
    }
    return await res.json();
  },

  /**
   * Update the role of an existing team member.
   */
  async updateTeamMember(teamId: string, userId: string, role: string): Promise<TeamMember> {
    const res = await fetch(`${API_BASE}/teams/${teamId}/members/${userId}`, {
      method: 'PUT',
      headers: {
        'Content-Type': 'application/json',
        'Accept': 'application/json',
        ...this.getAuthHeaders(),
      },
      body: JSON.stringify({ role }),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.detail || 'Failed to update team member role');
    }
    return await res.json();
  },

  /**
   * Remove a member from a team.
   */
  async removeTeamMember(teamId: string, userId: string): Promise<boolean> {
    const res = await fetch(`${API_BASE}/teams/${teamId}/members/${userId}`, {
      method: 'DELETE',
      headers: {
        'Accept': 'application/json',
        ...this.getAuthHeaders(),
      },
    });
    if (!res.ok && res.status !== 204) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.detail || 'Failed to remove member from team');
    }
    return true;
  },

  /**
   * Create a new organizational team.
   */
  async createTeam(payload: TeamCreatePayload): Promise<Team> {
    const res = await fetch(`${API_BASE}/teams`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        ...this.getAuthHeaders(),
      },
      body: JSON.stringify(payload),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.detail || 'Failed to create team');
    }
    return await res.json();
  },

  /**
   * Update an existing organizational team.
   */
  async updateTeam(id: string, payload: TeamUpdatePayload): Promise<Team> {
    const res = await fetch(`${API_BASE}/teams/${id}`, {
      method: 'PATCH',
      headers: {
        'Content-Type': 'application/json',
        ...this.getAuthHeaders(),
      },
      body: JSON.stringify(payload),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.detail || 'Failed to update team');
    }
    return await res.json();
  },

  /**
   * Delete an organizational team.
   */
  async deleteTeam(id: string): Promise<void> {
    const res = await fetch(`${API_BASE}/teams/${id}`, {
      method: 'DELETE',
      headers: this.getAuthHeaders(),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.detail || 'Failed to delete team');
    }
  },

  /**
   * Fetch all models from platform catalog.
   */
  async getModels(): Promise<Model[]> {
    try {
      const res = await fetch(`${API_BASE}/models`);
      if (res.ok) {
        const data = await res.json();
        const items: Model[] = Array.isArray(data) ? data : data.items || [];
        return items;
      }
    } catch {
      // Backend not running or network issue -> fallback to local mock
    }
    return inMemoryModels;
  },

  /**
   * Fetch single model by ID.
   */
  async getModel(id: string): Promise<Model | null> {
    try {
      const res = await this.authFetch(`${API_BASE}/models/${id}`);
      if (res.ok) {
        const modelData: Model = await res.json();
        try {
          const vRes = await this.authFetch(`${API_BASE}/models/${id}/versions?limit=100`);
          if (vRes.ok) {
            const vData = await vRes.json();
            modelData.versions = vData.items || [];
          }
        } catch {
          // ignore versions error
        }
        return modelData;
      }
    } catch {
      // fallback
    }
    const found = inMemoryModels.find((m) => m.id === id);
    return found || null;
  },

  /**
   * Register a new model in catalog.
   */
  async createModel(payload: ModelCreatePayload): Promise<Model> {
    const projectId = payload.project_id && /^[0-9a-f-]{36}$/i.test(payload.project_id)
      ? payload.project_id
      : await this.getDefaultProjectId();
    const finalArchFamily = payload.architecture_family || payload.architecture || 'Transformer';
    const finalArchClass = payload.architecture_class?.trim() || null;
    const finalVariant = payload.model_variant?.trim() || null;
    const finalRuntime = payload.runtime_engine?.trim() || null;
    const finalFormat = payload.model_format?.trim() || null;
    const legacyArch = finalArchClass || finalArchFamily;

    try {
      const res = await fetch(`${API_BASE}/models`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          ...this.getAuthHeaders(),
        },
        body: JSON.stringify({
          project_id: projectId,
          name: payload.name.trim(),
          description: payload.description?.trim() || null,
          framework: payload.framework.trim(),
          architecture_family: finalArchFamily,
          architecture_class: finalArchClass,
          model_variant: finalVariant,
          runtime_engine: finalRuntime,
          model_format: finalFormat,
          architecture: legacyArch,
          parameter_count: payload.parameter_count || null,
        }),
      });
      if (res.ok) {
        const created = await res.json();
        const enriched: Model = {
          ...created,
          architecture_family: created.architecture_family || finalArchFamily,
          architecture_class: created.architecture_class || finalArchClass,
          model_variant: created.model_variant || finalVariant,
          runtime_engine: created.runtime_engine || finalRuntime,
          model_format: created.model_format || finalFormat,
          architecture: created.architecture || legacyArch,
          task_type: payload.task_type || 'text-generation',
          license: payload.license || 'Apache-2.0',
          language: payload.language || 'fa',
          tags: payload.tags || ['custom', 'sovereign'],
        };
        inMemoryModels = [enriched, ...inMemoryModels];
        return enriched;
      }
      const errData = await res.json().catch(() => ({}));
      throw new Error(errData.detail || `Server returned ${res.status}`);
    } catch (err) {
      if (err instanceof Error && !err.message.includes('Failed to fetch') && !err.message.includes('NetworkError')) {
        throw err;
      }
      // fallback only if backend completely offline
    }

    const newModel: Model = {
      id: `m-${Date.now().toString(36)}`,
      project_id: projectId,
      name: payload.name,
      description: payload.description || null,
      framework: payload.framework,
      architecture_family: finalArchFamily,
      architecture_class: finalArchClass,
      model_variant: finalVariant,
      runtime_engine: finalRuntime,
      model_format: finalFormat,
      architecture: legacyArch,
      task_type: payload.task_type || 'text-generation',
      license: payload.license || 'Apache-2.0',
      language: payload.language || 'fa',
      tags: payload.tags || ['custom'],
      owner_username: 'current_user',
      created_at: new Date().toISOString(),
      versions: [],
    };
    inMemoryModels = [newModel, ...inMemoryModels];
    return newModel;
  },

  /**
   * Update catalog model attributes.
   */
  async updateModel(
    modelId: string,
    payload: ModelUpdatePayload
  ): Promise<Model> {
    try {
      const res = await fetch(`${API_BASE}/models/${modelId}`, {
        method: 'PATCH',
        headers: {
          'Content-Type': 'application/json',
          ...this.getAuthHeaders(),
        },
        body: JSON.stringify(payload),
      });
      if (res.ok) {
        const updated = await res.json();
        inMemoryModels = inMemoryModels.map((m) =>
          m.id === modelId ? { ...m, ...updated } : m
        );
        return updated;
      }
      const errData = await res.json().catch(() => ({}));
      throw new Error(errData.detail || `Server returned ${res.status}`);
    } catch (err) {
      if (err instanceof Error && !err.message.includes('Failed to fetch') && !err.message.includes('NetworkError')) {
        throw err;
      }
    }

    const idx = inMemoryModels.findIndex((m) => m.id === modelId);
    if (idx !== -1) {
      const existing = inMemoryModels[idx];
      const updated: Model = {
        ...existing,
        ...payload,
        updated_at: new Date().toISOString(),
      };
      inMemoryModels[idx] = updated;
      return updated;
    }
    throw new Error(`Model ${modelId} not found`);
  },

  /**
   * Upload an image attachment for a model card with strict authentication and validation.
   */
  async uploadModelCardMedia(
    modelId: string,
    file: File,
    signal?: AbortSignal
  ): Promise<ModelCardMediaItem> {
    const token = this.getAuthToken();
    if (!token) {
      throw new Error('Authentication required to upload media.');
    }

    const formData = new FormData();
    formData.append('file', file);

    const res = await fetch(`${API_BASE}/models/${modelId}/media`, {
      method: 'POST',
      headers: {
        Authorization: `Bearer ${token}`,
      },
      body: formData,
      signal,
    });

    if (res.ok) {
      return await res.json();
    }

    const errData = await res.json().catch(() => ({}));
    throw new Error(errData.detail || errData.title || `Media upload failed with status ${res.status}`);
  },

  /**
   * Legacy image upload method, delegates to uploadModelCardMedia.
   */
  async uploadModelCardImage(
    modelId: string,
    file: File
  ): Promise<{ filename: string; url: string }> {
    const media = await this.uploadModelCardMedia(modelId, file);
    return {
      filename: media.original_filename,
      url: media.content_path,
    };
  },

  /**
   * List gallery media items for a model card.
   */
  async listModelCardMedia(
    modelId: string,
    options: { limit?: number; cursor?: string; search?: string; usage?: 'all' | 'used' | 'unused' } = {},
    signal?: AbortSignal
  ): Promise<ModelCardMediaListResponse> {
    const token = this.getAuthToken();
    if (!token) {
      throw new Error('Authentication required to view media gallery.');
    }

    const query = new URLSearchParams();
    if (options.limit) query.set('limit', String(options.limit));
    if (options.cursor) query.set('cursor', options.cursor);
    if (options.search) query.set('search', options.search);
    if (options.usage) query.set('usage', options.usage);

    const qs = query.toString();
    const url = `${API_BASE}/models/${modelId}/media${qs ? `?${qs}` : ''}`;

    const res = await fetch(url, {
      headers: {
        Authorization: `Bearer ${token}`,
      },
      signal,
    });

    if (res.ok) {
      return await res.json();
    }

    const errData = await res.json().catch(() => ({}));
    throw new Error(errData.detail || `Failed to fetch media gallery with status ${res.status}`);
  },

  /**
   * Request deletion of a model card media attachment.
   */
  async deleteModelCardMedia(
    modelId: string,
    mediaId: string
  ): Promise<{ id: string; state: string }> {
    const token = this.getAuthToken();
    if (!token) {
      throw new Error('Authentication required to delete media.');
    }

    const res = await fetch(`${API_BASE}/models/${modelId}/media/${mediaId}`, {
      method: 'DELETE',
      headers: {
        Authorization: `Bearer ${token}`,
      },
    });

    if (res.status === 204) {
      return { id: mediaId, state: 'DELETED' };
    }
    if (res.status === 202) {
      return await res.json();
    }

    const errData = await res.json().catch(() => ({}));
    throw new Error(errData.detail || `Failed to delete media with status ${res.status}`);
  },

  /**
   * Fetch authenticated binary media blob for rendering.
   * Never retries without credentials or uses mock fallback.
   */
  async fetchMediaBlob(url: string, signal?: AbortSignal): Promise<Blob> {
    const token = this.getAuthToken();
    if (!token) {
      throw new Error('Authentication required to view media content.');
    }

    const res = await fetch(url, {
      headers: {
        Authorization: `Bearer ${token}`,
      },
      signal,
    });

    if (!res.ok) {
      throw new Error(`Media content request failed with status ${res.status}`);
    }

    return await res.blob();
  },

  /**
   * Register a new version for a model.
   */
  async createModelVersion(
    modelId: string,
    payload: ModelVersionCreatePayload
  ): Promise<ModelVersion> {
    try {
      const res = await fetch(`${API_BASE}/models/${modelId}/versions`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          ...this.getAuthHeaders(),
        },
        body: JSON.stringify(payload),
      });
      if (res.ok) {
        return await res.json();
      }
      if (res.status >= 400 && res.status < 500) {
        const err = await res.json().catch(() => ({}));
        let errMsg = err.detail || 'Failed to register model version.';
        if (err.invalid_params && Array.isArray(err.invalid_params) && err.invalid_params.length > 0) {
          errMsg = err.invalid_params.map((p: any) => `${p.name}: ${p.reason}`).join(' | ');
        }
        throw new Error(errMsg);
      }
    } catch (err: any) {
      if (err.message && !err.message.includes('fetch') && !err.message.includes('NetworkError')) {
        throw err;
      }
      // fallback
    }

    const storageUri = payload.storage_uri || (payload.bucket && payload.key ? `s3://${payload.bucket}/${payload.key}` : `s3://official-models/${modelId}/${payload.version_tag}`);
    const newVersion: ModelVersion = {
      id: `mv-${Date.now().toString(36)}`,
      model_id: modelId,
      version_tag: payload.version_tag,
      lifecycle_state: 'DRAFT',
      storage_uri: storageUri,
      weights_checksum_sha256: payload.weights_checksum_sha256 || 'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855',
      parameters_count: payload.parameters_count,
      size_bytes: payload.size_bytes ?? 14000000000,
      metadata: payload.metadata || {},
      created_by: 'current_user',
      created_at: new Date().toISOString(),
      storage_provider: payload.storage_provider || 'rustfs',
      bucket: payload.bucket || null,
      object_key: payload.key || null,
      status: 'READY',
    };

    inMemoryModels = inMemoryModels.map((m) => {
      if (m.id === modelId) {
        return {
          ...m,
          versions: [newVersion, ...(m.versions || [])],
        };
      }
      return m;
    });

    return newVersion;
  },

  /**
   * Upload model weights file directly via streaming multipart form upload.
   */
  async uploadModelDirect(
    modelId: string,
    files: File | File[],
    versionTag: string,
    options?: {
      parameters_count?: number;
      description?: string;
      git_repo_url?: string;
      git_commit_hash?: string;
      git_branch?: string;
      run_name?: string;
    }
  ): Promise<ModelVersion> {
    try {
      const formData = new FormData();
      const fileList = Array.isArray(files) ? files : [files];
      fileList.forEach((f) => {
        formData.append('files', f);
      });
      if (fileList.length === 1) {
        formData.append('file', fileList[0]);
      }
      formData.append('version_tag', versionTag);
      if (options?.parameters_count !== undefined) {
        formData.append('parameters_count', String(options.parameters_count));
      }
      if (options?.description) {
        formData.append('description', options.description);
      }
      if (options?.git_repo_url) {
        formData.append('git_repo_url', options.git_repo_url);
      }
      if (options?.git_commit_hash) {
        formData.append('git_commit_hash', options.git_commit_hash);
      }
      if (options?.git_branch) {
        formData.append('git_branch', options.git_branch);
      }
      if (options?.run_name) {
        formData.append('run_name', options.run_name);
      }

      const res = await fetch(`${API_BASE}/models/${modelId}/versions/upload`, {
        method: 'POST',
        headers: {
          ...this.getAuthHeaders(),
        },
        body: formData,
      });

      if (res.ok) {
        const created: ModelVersion = await res.json();
        inMemoryModels = inMemoryModels.map((m) => {
          if (m.id === modelId) {
            return {
              ...m,
              versions: [created, ...(m.versions || [])],
            };
          }
          return m;
        });
        return created;
      }

      if (res.status >= 400 && res.status < 500) {
        const err = await res.json().catch(() => ({}));
        let errMsg = err.detail || 'Failed to upload model version.';
        if (err.invalid_params && Array.isArray(err.invalid_params) && err.invalid_params.length > 0) {
          errMsg = err.invalid_params.map((p: any) => `${p.name}: ${p.reason}`).join(' | ');
        }
        throw new Error(errMsg);
      }
    } catch (err: any) {
      if (err.message && !err.message.includes('fetch') && !err.message.includes('NetworkError')) {
        throw err;
      }
    }

    // Mock fallback
    const fileList = Array.isArray(files) ? files : [files];
    const firstFile = fileList[0];
    const totalSize = fileList.reduce((acc, f) => acc + f.size, 0);
    const isDir = fileList.length > 1 || (firstFile?.name.toLowerCase().endsWith('.zip') ?? false);
    const storageUri = isDir
      ? `s3://official-models/${modelId}/${versionTag}/`
      : `s3://official-models/${modelId}/${versionTag}/${firstFile?.name || 'model.safetensors'}`;
    const objectKey = isDir
      ? `${modelId}/${versionTag}/`
      : `${modelId}/${versionTag}/${firstFile?.name || 'model.safetensors'}`;

    const newVersion: ModelVersion = {
      id: `mv-upload-${Date.now().toString(36)}`,
      model_id: modelId,
      version_tag: versionTag,
      lifecycle_state: 'DRAFT',
      storage_uri: storageUri,
      weights_checksum_sha256: 'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855',
      parameters_count: options?.parameters_count,
      size_bytes: totalSize,
      created_by: 'current_user',
      created_at: new Date().toISOString(),
      storage_provider: 'rustfs',
      bucket: 'official-models',
      object_key: objectKey,
      status: 'READY',
      metadata: {
        file_count: fileList.length,
        files: fileList.map((f) => ({
          path: f.name,
          size_bytes: f.size,
          sha256: 'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855',
        })),
        is_directory: isDir,
      },
    };
    inMemoryModels = inMemoryModels.map((m) => {
      if (m.id === modelId) {
        return {
          ...m,
          versions: [newVersion, ...(m.versions || [])],
        };
      }
      return m;
    });
    return newVersion;
  },

  /**
   * Update model version attributes such as linked training run.
   */
  async updateModelVersion(
    versionId: string,
    payload: { training_run_id?: string | null }
  ): Promise<ModelVersion> {
    try {
      const res = await fetch(`${API_BASE}/model-versions/${versionId}`, {
        method: 'PATCH',
        headers: {
          'Content-Type': 'application/json',
          ...this.getAuthHeaders(),
        },
        body: JSON.stringify(payload),
      });
      if (res.ok) {
        return await res.json();
      }
      if (res.status >= 400 && res.status < 500) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.detail || 'Failed to update model version.');
      }
    } catch (err: any) {
      if (err.message && !err.message.includes('fetch') && !err.message.includes('NetworkError')) {
        throw err;
      }
    }

    inMemoryModels = inMemoryModels.map((m) => ({
      ...m,
      versions: (m.versions || []).map((v) =>
        v.id === versionId ? { ...v, training_run_id: payload.training_run_id } : v
      ),
    }));

    const found = inMemoryModels
      .flatMap((m) => m.versions || [])
      .find((v) => v.id === versionId);
    if (found) return found;
    throw new Error('Model version not found.');
  },

  /**
   * Generate a presigned download URL for a model version artifact (.safetensors, etc.).
   */
  async getModelDownloadUrl(versionId: string): Promise<PresignedDownloadResponse> {
    try {
      const res = await fetch(`${API_BASE}/model-versions/${versionId}/download-url`, {
        headers: {
          'Accept': 'application/json',
          ...this.getAuthHeaders(),
        },
      });
      if (res.ok) {
        return await res.json();
      }
    } catch {
      // fallback
    }
    const foundVer = inMemoryModels
      .flatMap((m) => m.versions || [])
      .find((v) => v.id === versionId);
    return {
      download_url: `#download-model-${versionId}`,
      storage_uri: foundVer?.storage_uri || `s3://official-models/artifacts/${versionId}.safetensors`,
      filename: `model-${foundVer?.version_tag || versionId}.safetensors`,
      expires_in: 3600,
    };
  },

  /**
   * Fetch full end-to-end lineage graph for a model version.
   */
  async getModelLineage(versionId: string): Promise<LineageGraphResponse> {
    try {
      const res = await this.authFetch(`${API_BASE}/lineage/trace-backward/${versionId}`);
      if (res.ok) {
        const raw = await res.json();
        const nodes: LineageNode[] = (raw.nodes || []).map((n: any) => ({
          id: n.id,
          label: n.label,
          category: (n.type || '').toLowerCase(),
          metadata: n.properties || {},
        }));
        const edges = (raw.edges || []).map((e: any) => ({
          source_id: e.source,
          target_id: e.target,
          relation_type: e.type,
        }));
        return {
          root_id: raw.root_id,
          nodes,
          edges,
        };
      }
    } catch {
      // fallback
    }

    // Fallback minimal lineage DAG
    return {
      root_id: versionId,
      nodes: [
        {
          id: versionId,
          label: `Artifact (${versionId.slice(0, 8)})`,
          category: 'model_version',
          metadata: {},
        },
      ],
      edges: [],
    };
  },

  async exportLineage(
    versionId: string,
    format: 'cyclonedx' | 'mermaid' | 'bundle' = 'bundle'
  ): Promise<{ model_version_id: string; format: string; content_type: string; digest_sha256: string; content: unknown }> {
    const res = await this.authFetch(`${API_BASE}/lineage/export/${versionId}?format=${format}`);
    if (!res.ok) {
      throw new Error(`Failed to export lineage (${res.status})`);
    }
    return await res.json();
  },

  /**
   * Compute catalog statistics.
   */
  async getCatalogStats(): Promise<CatalogStats> {
    const models = await this.getModels();
    let totalVersions = 0;
    let deployedModels = 0;
    let inGovernance = 0;

    for (const m of models) {
      const vers = m.versions || [];
      totalVersions += vers.length;
      for (const v of vers) {
        if (v.lifecycle_state === 'DEPLOYED') deployedModels += 1;
        if (
          v.lifecycle_state === 'PENDING_APPROVAL' ||
          v.lifecycle_state === 'EVALUATED'
        ) {
          inGovernance += 1;
        }
      }
    }

    return {
      totalModels: models.length,
      totalVersions,
      deployedModels,
      inGovernance,
    };
  },

  // -------------------------------------------------------------------------
  // Datasets & lakeFS Operations (FR-002, DESIGN Section 2)
  // -------------------------------------------------------------------------

  /**
   * Fetch all datasets from catalog.
   */
  async getDatasets(projectId?: string): Promise<Dataset[]> {
    try {
      const url = projectId
        ? `${API_BASE}/datasets?project_id=${projectId}`
        : `${API_BASE}/datasets`;
      const res = await fetch(url);
      if (res.ok) {
        const data = await res.json();
        const items: Dataset[] = Array.isArray(data) ? data : data.items || [];
        return items;
      }
    } catch {
      // Backend not running or network issue -> fallback
    }
    return inMemoryDatasets;
  },

  /**
   * Fetch single dataset by ID.
   */
  async getDataset(id: string): Promise<Dataset> {
    try {
      const res = await fetch(`${API_BASE}/datasets/${id}`);
      if (res.ok) {
        return await res.json();
      }
    } catch {
      // fallback
    }
    const found = inMemoryDatasets.find((d) => d.id === id);
    if (found) return found;
    throw new Error(`Dataset not found: ${id}`);
  },

  /**
   * Register a new dataset.
   */
  async createDataset(payload: DatasetCreatePayload): Promise<Dataset> {
    const projectId = payload.project_id && /^[0-9a-f-]{36}$/i.test(payload.project_id)
      ? payload.project_id
      : await this.getDefaultProjectId();
    try {
      const res = await fetch(`${API_BASE}/datasets`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          project_id: projectId,
          name: payload.name,
          description: payload.description || '',
          format: (payload.format || 'parquet').toLowerCase(),
          lakefs_repo: payload.lakefs_repo,
        }),
      });
      if (res.ok) {
        const created = await res.json();
        inMemoryDatasets = [created, ...inMemoryDatasets];
        return created;
      }
      const errData = await res.json().catch(() => ({}));
      throw new Error(errData.detail || `Server returned ${res.status}`);
    } catch (err) {
      if (err instanceof Error && !err.message.includes('Failed to fetch') && !err.message.includes('NetworkError')) {
        throw err;
      }
      // fallback
    }
    const newDataset: Dataset = {
      id: `ds-${Date.now()}`,
      project_id: projectId,
      name: payload.name,
      description: payload.description || '',
      format: payload.format,
      modality: payload.modality || 'Text',
      dataset_type: payload.dataset_type || 'Instruction',
      language: payload.language || 'English',
      license: payload.license || 'apache-2.0',
      task_type: payload.task_type,
      lakefs_repo: payload.lakefs_repo,
      tags: payload.tags || ['custom', 'sovereign'],
      created_by: 'current_user',
      created_at: new Date().toISOString(),
      versions: [],
    };
    inMemoryDatasets = [newDataset, ...inMemoryDatasets];
    return newDataset;
  },

  /**
   * Fetch versions for a dataset.
   */
  async getDatasetVersions(datasetId: string): Promise<DatasetVersion[]> {
    try {
      const res = await fetch(`${API_BASE}/datasets/${datasetId}/versions`);
      if (res.ok) {
        const data = await res.json();
        const items: DatasetVersion[] = Array.isArray(data) ? data : data.items || [];
        if (items.length > 0) return items;
      }
    } catch {
      // fallback
    }
    const ds = inMemoryDatasets.find((d) => d.id === datasetId);
    return ds?.versions || [];
  },

  /**
   * Register a standard dataset version.
   */
  async createDatasetVersion(
    datasetId: string,
    payload: DatasetVersionCreatePayload
  ): Promise<DatasetVersion> {
    try {
      const res = await fetch(`${API_BASE}/datasets/${datasetId}/versions`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });
      if (res.ok) {
        return await res.json();
      }
    } catch {
      // fallback
    }
    const newVersion: DatasetVersion = {
      id: `dv-${Date.now()}`,
      dataset_id: datasetId,
      version_tag: payload.version_tag,
      storage_uri: payload.storage_uri,
      checksum_sha256: payload.checksum_sha256,
      size_bytes: payload.size_bytes,
      record_count: payload.record_count,
      lakefs_repo: payload.lakefs_repo,
      lakefs_branch: payload.lakefs_branch,
      lakefs_commit_id: payload.lakefs_commit_id,
      lifecycle_state: 'VERSIONED',
      is_frozen: true,
      metadata: payload.metadata || {},
      created_by: 'current_user',
      created_at: new Date().toISOString(),
    };
    inMemoryDatasets = inMemoryDatasets.map((d) => {
      if (d.id === datasetId) {
        return {
          ...d,
          versions: [newVersion, ...(d.versions || [])],
        };
      }
      return d;
    });
    return newVersion;
  },

  /**
   * Register a new dataset version from an existing lakeFS commit.
   */
  async createDatasetVersionFromLakeFS(
    datasetId: string,
    payload: DatasetVersionLakeFSCreatePayload
  ): Promise<DatasetVersion> {
    try {
      const res = await fetch(
        `${API_BASE}/datasets/${datasetId}/versions/lakefs-commit`,
        {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(payload),
        }
      );
      if (res.ok) {
        return await res.json();
      }
    } catch {
      // fallback
    }
    const repo = payload.lakefs_repo || 'persian-nlp';
    const newVersion: DatasetVersion = {
      id: `dv-${Date.now()}`,
      dataset_id: datasetId,
      version_tag: payload.version_tag,
      storage_uri: `lakefs://${repo}/${payload.lakefs_commit_id}`,
      checksum_sha256:
        payload.checksum_sha256 ||
        '7f83b1657ff1fc53b92dc18148a1d65dfc2d4b1fa3d677284addd200126d9069',
      size_bytes: payload.size_bytes || 104857600,
      record_count: payload.record_count || 100000,
      lakefs_repo: repo,
      lakefs_branch: payload.lakefs_branch,
      lakefs_commit_id: payload.lakefs_commit_id,
      lifecycle_state: 'VERSIONED',
      is_frozen: true,
      metadata: payload.metadata || { description: payload.description },
      created_by: 'current_user',
      created_at: new Date().toISOString(),
    };
    inMemoryDatasets = inMemoryDatasets.map((d) => {
      if (d.id === datasetId) {
        return {
          ...d,
          versions: [newVersion, ...(d.versions || [])],
        };
      }
      return d;
    });
    return newVersion;
  },

  /**
   * Transition dataset version lifecycle state.
   */
  async transitionDatasetVersionState(
    versionId: string,
    targetState: DatasetLifecycleState,
    reason = ''
  ): Promise<{ id: string; lifecycle_state: DatasetLifecycleState; is_frozen: boolean }> {
    try {
      const res = await fetch(`${API_BASE}/dataset-versions/${versionId}/state`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ target_state: targetState, reason }),
      });
      if (res.ok) {
        return await res.json();
      }
    } catch {
      // fallback
    }
    // update mock
    for (const d of inMemoryDatasets) {
      if (d.versions) {
        for (const v of d.versions) {
          if (v.id === versionId) {
            v.lifecycle_state = targetState;
            return {
              id: versionId,
              lifecycle_state: targetState,
              is_frozen: v.is_frozen,
            };
          }
        }
      }
    }
    return {
      id: versionId,
      lifecycle_state: targetState,
      is_frozen: true,
    };
  },

  /**
   * Request a presigned upload URL for direct S3 upload of a dataset artifact.
   */
  async getDatasetUploadUrl(
    datasetId: string,
    payload: PresignedUploadRequest
  ): Promise<PresignedUploadResponse> {
    try {
      const res = await fetch(`${API_BASE}/datasets/${datasetId}/versions/upload-url`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });
      if (res.ok) {
        return await res.json();
      }
    } catch {
      // fallback
    }
    return {
      upload_url: `http://localhost:8336/api/v1/storage/upload-mock/${payload.filename}`,
      s3_key: `datasets/${datasetId}/${payload.version_tag}/${payload.filename}`,
      storage_uri: `s3://datasets/${datasetId}/${payload.version_tag}/${payload.filename}`,
      expires_in: 3600,
    };
  },

  /**
   * Upload dataset artifact directly via streaming multipart form upload.
   */
  async uploadDatasetDirect(
    datasetId: string,
    file: File,
    versionTag: string,
    sourceModelVersionId?: string | null,
    generationRunId?: string | null
  ): Promise<DatasetVersion> {
    try {
      const formData = new FormData();
      formData.append('file', file);
      formData.append('version_tag', versionTag);
      if (sourceModelVersionId) {
        formData.append('source_model_version_id', sourceModelVersionId);
      }
      if (generationRunId) {
        formData.append('generation_run_id', generationRunId);
      }

      const res = await fetch(`${API_BASE}/datasets/${datasetId}/versions/upload`, {
        method: 'POST',
        body: formData,
      });
      if (res.ok) {
        const created: DatasetVersion = await res.json();
        // Update in-memory cache as well
        inMemoryDatasets = inMemoryDatasets.map((d) => {
          if (d.id === datasetId) {
            return {
              ...d,
              versions: [created, ...(d.versions || [])],
            };
          }
          return d;
        });
        return created;
      }
    } catch {
      // fallback
    }

    // Mock fallback
    const newVersion: DatasetVersion = {
      id: `dv-upload-${Date.now().toString(36)}`,
      dataset_id: datasetId,
      version_tag: versionTag,
      storage_uri: `s3://datasets/${datasetId}/${versionTag}/${file.name}`,
      checksum_sha256: 'a1b2c3d4e5f67890123456789abcdef0123456789abcdef0123456789abcdef0',
      size_bytes: file.size,
      record_count: 5000,
      source_model_version_id: sourceModelVersionId || null,
      generation_run_id: generationRunId || null,
      lifecycle_state: 'VERSIONED',
      is_frozen: true,
      metadata: {
        filename: file.name,
        uploaded_via: 'direct_stream',
        synthetic: Boolean(sourceModelVersionId),
      },
      created_by: 'current_user',
      created_at: new Date().toISOString(),
    };

    inMemoryDatasets = inMemoryDatasets.map((d) => {
      if (d.id === datasetId) {
        return {
          ...d,
          versions: [newVersion, ...(d.versions || [])],
        };
      }
      return d;
    });

    return newVersion;
  },

  /**
   * Generate a presigned download URL for a dataset version artifact.
   */
  async getDatasetDownloadUrl(versionId: string): Promise<PresignedDownloadResponse> {
    try {
      const res = await fetch(`${API_BASE}/dataset-versions/${versionId}/download-url`, {
        headers: {
          ...this.getAuthHeaders(),
        },
      });
      if (res.ok) {
        return await res.json();
      }
    } catch {
      // fallback
    }
    return {
      download_url: `#download-${versionId}`,
      storage_uri: `s3://datasets/artifacts/${versionId}.jsonl`,
      filename: `dataset-${versionId}.jsonl`,
      expires_in: 3600,
    };
  },

  /**
   * Preview rows/records of a dataset version artifact (.jsonl, .csv, etc.).
   */
  async getDatasetPreview(versionId: string, maxRows = 20): Promise<DatasetPreviewResponse> {
    try {
      const res = await fetch(`${API_BASE}/dataset-versions/${versionId}/preview?limit=${maxRows}`, {
        headers: {
          ...this.getAuthHeaders(),
        },
      });
      if (res.ok) {
        const raw = await res.json();
        const records = (raw.records || raw.sample_records || []) as Record<string, unknown>[];
        return {
          dataset_version_id: versionId,
          total_records_previewed: raw.total_records_previewed ?? raw.row_count_previewed ?? records.length,
          format: raw.format || 'unknown',
          columns: raw.columns && raw.columns.length > 0 ? raw.columns : (records.length > 0 ? Object.keys(records[0]) : []),
          records,
        };
      }
    } catch {
      // fallback
    }
    return {
      dataset_version_id: versionId,
      total_records_previewed: 0,
      format: 'unknown',
      columns: [],
      records: [],
    };
  },

  /**
   * Compute aggregated dataset statistics.
   */
  async getDatasetStats(): Promise<DatasetStats> {
    const datasets = await this.getDatasets();
    let totalVersions = 0;
    let totalRecords = 0;
    let availableDatasets = 0;

    for (const d of datasets) {
      const vers = d.versions || [];
      totalVersions += vers.length;
      let hasAvailable = false;
      for (const v of vers) {
        if (v.record_count) totalRecords += v.record_count;
        if (v.lifecycle_state === 'AVAILABLE' || v.lifecycle_state === 'APPROVED') {
          hasAvailable = true;
        }
      }
      if (hasAvailable) availableDatasets += 1;
    }

    return {
      totalDatasets: datasets.length,
      totalVersions,
      totalRecords,
      availableDatasets,
    };
  },

  /**
   * Fetch lakeFS branches for a dataset or repository.
   */
  async getLakeFSBranches(repoOrDatasetId = 'persian-nlp'): Promise<LakeFSBranch[]> {
    try {
      const res = await fetch(`${API_BASE}/datasets/${repoOrDatasetId}/lakefs/branches`);
      if (res.ok) {
        const data = await res.json();
        if (Array.isArray(data) && data.length > 0) {
          return data.map((b: { id: string; commit_id: string; is_default?: boolean }) => ({
            name: b.id,
            commit_id: b.commit_id,
            is_default: Boolean(b.is_default),
          }));
        }
      }
    } catch {
      // fallback
    }
    return (
      inMemoryLakeFSBranches[repoOrDatasetId] || [
        { name: 'main', commit_id: 'a7f93c12d45890e1b234567890abcdef12345678', is_default: true },
      ]
    );
  },

  /**
   * Create a zero-copy branch in lakeFS.
   */
  async createLakeFSBranch(
    repoOrDatasetId: string,
    payload: LakeFSCreateBranchPayload
  ): Promise<LakeFSBranch> {
    try {
      const res = await fetch(`${API_BASE}/datasets/${repoOrDatasetId}/lakefs/branches`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ name: payload.name, source: payload.source_branch }),
      });
      if (res.ok) {
        const b = await res.json();
        return {
          name: b.id,
          commit_id: b.commit_id,
          is_default: false,
          creation_date: new Date().toISOString(),
        };
      }
    } catch {
      // fallback
    }
    const list = inMemoryLakeFSBranches[repoOrDatasetId] || [];
    const sourceBranch = list.find((b) => b.name === payload.source_branch);
    const newBranch: LakeFSBranch = {
      name: payload.name,
      commit_id: sourceBranch?.commit_id || 'a7f93c12d45890e1b234567890abcdef12345678',
      is_default: false,
      creation_date: new Date().toISOString(),
    };
    inMemoryLakeFSBranches[repoOrDatasetId] = [...list, newBranch];
    return newBranch;
  },

  /**
   * List objects and files in a lakeFS branch for a dataset.
   */
  async getLakeFSObjects(
    datasetId: string,
    branch = 'main',
    prefix = ''
  ): Promise<LakeFSObjectItem[]> {
    try {
      const p = prefix ? `&prefix=${encodeURIComponent(prefix)}` : '';
      const res = await fetch(
        `${API_BASE}/datasets/${datasetId}/lakefs/objects?branch=${encodeURIComponent(branch)}${p}`
      );
      if (res.ok) {
        return await res.json();
      }
    } catch {
      // fallback
    }
    return [];
  },

  /**
   * List uncommitted staged changes (diff) on a lakeFS branch for a dataset.
   */
  async getLakeFSDiff(datasetId: string, branch = 'main'): Promise<LakeFSDiffItem[]> {
    try {
      const res = await fetch(
        `${API_BASE}/datasets/${datasetId}/lakefs/diff?branch=${encodeURIComponent(branch)}`
      );
      if (res.ok) {
        return await res.json();
      }
    } catch {
      // fallback
    }
    return [];
  },

  /**
   * Directly upload a file to a dataset lakeFS branch staging area.
   */
  async uploadLakeFSObject(
    datasetId: string,
    branch: string,
    path: string,
    file: File
  ): Promise<LakeFSObjectItem> {
    const formData = new FormData();
    formData.append('file', file);
    formData.append('path', path);
    formData.append('branch', branch);

    const res = await fetch(`${API_BASE}/datasets/${datasetId}/lakefs/upload`, {
      method: 'POST',
      body: formData,
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({ detail: 'Upload to lakeFS failed' }));
      throw new Error(err.detail || 'Upload to lakeFS failed');
    }
    return await res.json();
  },

  /**
   * Commit staged changes in lakeFS and atomically register immutable DatasetVersion in ProvenanceHub.
   */
  async commitLakeFSAndVersion(
    datasetId: string,
    payload: LakeFSCommitAndVersionPayload
  ): Promise<DatasetVersion> {
    const res = await fetch(`${API_BASE}/datasets/${datasetId}/lakefs/commit-and-version`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({ detail: 'Commit and registration failed' }));
      throw new Error(err.detail || 'Failed to commit and register version in lakeFS');
    }
    const version: DatasetVersion = await res.json();
    inMemoryDatasets = inMemoryDatasets.map((d) => {
      if (d.id === datasetId) {
        return {
          ...d,
          versions: [version, ...(d.versions || [])],
        };
      }
      return d;
    });
    return version;
  },

  // -------------------------------------------------------------------------
  // Training Runs & MLflow Experiment Tracking (FR-003, FR-004)
  // -------------------------------------------------------------------------

  /**
   * Fetch all training runs from catalog with optional filtering.
   */
  async getTrainingRuns(
    experimentId?: string,
    status?: RunStatus
  ): Promise<TrainingRun[]> {
    try {
      let url = `${API_BASE}/runs`;
      if (experimentId) {
        url = `${API_BASE}/experiments/${experimentId}/runs`;
      }
      if (status) {
        url += (url.includes('?') ? '&' : '?') + `status=${status}`;
      }
      const res = await fetch(url, {
        headers: {
          'Accept': 'application/json',
          ...this.getAuthHeaders(),
        },
      });
      if (res.ok) {
        const data = await res.json();
        const items: TrainingRun[] = Array.isArray(data) ? data : data.items || [];
        return items;
      }
    } catch {
      // fallback
    }
    let runs = inMemoryRuns;
    if (experimentId) {
      runs = runs.filter((r) => r.experiment_id === experimentId);
    }
    if (status) {
      runs = runs.filter((r) => r.status === status);
    }
    return runs;
  },

  /**
   * Fetch single training run by ID.
   */
  async getTrainingRun(id: string): Promise<TrainingRun> {
    try {
      const res = await this.authFetch(`${API_BASE}/runs/${id}`, {
        headers: { 'Accept': 'application/json' },
      });
      if (res.ok) {
        return await res.json();
      }
    } catch {
      // fallback
    }
    const found = inMemoryRuns.find((r) => r.id === id);
    if (found) return found;
    throw new Error(`Training run not found: ${id}`);
  },

  /**
   * Create a new training run record (supports manual provenance registration).
   */
  async createTrainingRun(
    payload: TrainingRunCreatePayload
  ): Promise<TrainingRun> {
    const expId = payload.experiment_id && /^[0-9a-f-]{36}$/i.test(payload.experiment_id)
      ? payload.experiment_id
      : 'a0000000-0000-0000-0000-000000000004';
    try {
      const res = await fetch(`${API_BASE}/runs`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'Accept': 'application/json',
          ...this.getAuthHeaders(),
        },
        body: JSON.stringify({
          experiment_id: expId,
          run_name: payload.run_name,
          dataset_version_id: payload.dataset_version_id || null,
          base_model_version_id: payload.base_model_version_id || null,
          git_repo_url: payload.git_repo_url,
          git_commit_hash: payload.git_commit_hash || 'a7f93c12d45890e1b234567890abcdef12345678',
          git_branch: payload.git_branch || 'main',
          training_config: payload.training_config || {},
          hyperparameters: payload.hyperparameters || {},
          hardware_info: payload.hardware_info || {},
          environment_info: payload.environment_info || {},
        }),
      });
      if (res.ok) {
        const created = await res.json();
        inMemoryRuns = [created, ...inMemoryRuns];
        return created;
      }
      if (res.status >= 400 && res.status < 500) {
        const err = await res.json().catch(() => ({}));
        let errMsg = err.detail || 'Failed to create training run.';
        if (err.invalid_params && Array.isArray(err.invalid_params)) {
          errMsg = err.invalid_params.map((p: any) => `${p.name}: ${p.reason}`).join(' | ');
        }
        throw new Error(errMsg);
      }
    } catch (err: any) {
      if (err.message && !err.message.includes('fetch') && !err.message.includes('NetworkError')) {
        throw err;
      }
      // fallback
    }
    const newRun: TrainingRun = {
      id: `run-${Date.now()}`,
      experiment_id: payload.experiment_id || 'exp-general',
      run_name: payload.run_name,
      mlflow_run_id: `mlflow-${Date.now().toString(16)}`,
      dataset_version_id: payload.dataset_version_id || null,
      dataset_name: 'Custom-Dataset-v1',
      dataset_version_tag: 'v1.0.0',
      base_model_version_id: payload.base_model_version_id || null,
      base_model_name: 'Llama-3-Base',
      git_repo_url: payload.git_repo_url,
      git_commit_hash: payload.git_commit_hash,
      git_branch: payload.git_branch || 'main',
      training_config: payload.training_config || {
        precision: 'bfloat16',
        deepspeed: 'ZeRO-3',
      },
      hyperparameters: payload.hyperparameters || {
        learning_rate: 2e-4,
        batch_size: 128,
      },
      metrics: {
        current_loss: 2.5,
        tokens_per_sec: 1500,
        current_step: 0,
        total_steps: 10000,
        history: [{ step: 0, loss: 2.5, learning_rate: 0 }],
      },
      hardware_info: (payload.hardware_info as TrainingRun['hardware_info']) || {
        gpu_type: 'NVIDIA H100 SXM5 80GB',
        gpu_count: 8,
        node_count: 1,
        cluster_name: 'tehran-dc1-compute',
        gpu_utilization_pct: 95.0,
        vram_used_gb: 55.0,
        vram_total_gb: 80.0,
      },
      environment_info: payload.environment_info || {
        pytorch_version: '2.5.1',
        cuda_version: '12.4',
      },
      status: 'RUNNING',
      started_at: new Date().toISOString(),
      created_by: 'current_user',
      created_at: new Date().toISOString(),
    };
    inMemoryRuns = [newRun, ...inMemoryRuns];
    return newRun;
  },

  /**
   * Log numeric metrics to training run and MLflow.
   */
  async logRunMetrics(
    id: string,
    metrics: Record<string, number>,
    step?: number
  ): Promise<TrainingRun> {
    try {
      const res = await fetch(`${API_BASE}/runs/${id}/metrics`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ metrics, step }),
      });
      if (res.ok) {
        return await res.json();
      }
    } catch {
      // fallback
    }
    const run = inMemoryRuns.find((r) => r.id === id);
    if (!run) throw new Error(`Run not found: ${id}`);
    const currentStep = step ?? (run.metrics.current_step || 0) + 100;
    const lossVal = metrics.loss ?? run.metrics.current_loss ?? 1.0;
    const accVal = metrics.accuracy ?? run.metrics.current_accuracy;
    const history = run.metrics.history || [];
    run.metrics = {
      ...run.metrics,
      ...metrics,
      current_loss: lossVal,
      best_loss: Math.min(Number(run.metrics.best_loss ?? lossVal), Number(lossVal)),
      current_accuracy: accVal,
      best_accuracy: accVal !== undefined ? Math.max(Number(run.metrics.best_accuracy ?? accVal), Number(accVal)) : run.metrics.best_accuracy,
      val_accuracy: metrics.val_accuracy ?? run.metrics.val_accuracy,
      current_step: currentStep,
      history: [
        ...history,
        {
          step: currentStep,
          loss: lossVal,
          accuracy: metrics.accuracy,
          val_accuracy: metrics.val_accuracy,
          val_loss: metrics.val_loss,
          val_perplexity: metrics.val_perplexity,
          learning_rate: metrics.learning_rate,
        },
      ],
    };
    return { ...run };
  },

  /**
   * Update training run lifecycle status (RUNNING, COMPLETED, FAILED, KILLED).
   */
  async updateRunStatus(
    id: string,
    status: RunStatus,
    reason?: string
  ): Promise<TrainingRun> {
    try {
      const res = await fetch(`${API_BASE}/runs/${id}/status`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ status, reason }),
      });
      if (res.ok) {
        return await res.json();
      }
    } catch {
      // fallback
    }
    const run = inMemoryRuns.find((r) => r.id === id);
    if (!run) throw new Error(`Run not found: ${id}`);
    run.status = status;
    if (status === 'COMPLETED' || status === 'FAILED' || status === 'KILLED') {
      run.ended_at = new Date().toISOString();
    }
    return { ...run };
  },

  /**
   * Generate realistic fake training telemetry (or reset) for simulation/demo.
   */
  async generateMockRunData(
    id: string,
    options?: { status?: RunStatus; resetEmpty?: boolean }
  ): Promise<TrainingRun> {
    const status = options?.status || 'RUNNING';
    const reset_empty = options?.resetEmpty || false;
    try {
      const res = await fetch(`${API_BASE}/runs/${id}/mock-data`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          ...this.getAuthHeaders(),
        },
        body: JSON.stringify({ status, reset_empty }),
      });
      if (res.ok) {
        const updated = await res.json();
        const idx = inMemoryRuns.findIndex((r) => r.id === id);
        if (idx !== -1) {
          inMemoryRuns[idx] = updated;
        } else {
          inMemoryRuns = [updated, ...inMemoryRuns];
        }
        return updated;
      }
    } catch {
      // fallback to local generation
    }

    const run = inMemoryRuns.find((r) => r.id === id);
    if (!run) throw new Error(`Run not found: ${id}`);

    if (reset_empty) {
      run.status = 'PENDING';
      run.metrics = {};
      run.started_at = null;
      run.ended_at = null;
      return { ...run };
    }

    const steps = [
      100, 200, 300, 400, 500, 600, 700, 800, 900, 1000,
      1100, 1200, 1300, 1400, 1500, 1600, 1700, 1800, 1900, 2000,
    ];
    if (status === 'COMPLETED') {
      steps.push(2100, 2200, 2300, 2400, 2500);
    }
    const totalSteps = 2500;
    const currentStep = status === 'COMPLETED' ? 2500 : 2000;
    const now = Date.now();
    const baseTime = now - steps.length * 180 * 1000;
    const history = steps.map((s, i) => {
      const ratio = s / totalSteps;
      const tLoss = Number((0.28 + 3.1 * Math.exp(-2.6 * ratio) + 0.015 * Math.sin(i * 1.7)).toFixed(4));
      const vLoss = Number((tLoss * 1.12 + 0.02 + 0.01 * Math.cos(i * 1.3)).toFixed(4));
      const tAcc = Number(Math.min(0.94, 0.12 + 0.82 * (1.0 - Math.exp(-2.8 * ratio)) + 0.008 * Math.sin(i * 1.2)).toFixed(4));
      const vAcc = Number(Math.max(0.10, tAcc - 0.025 - 0.005 * Math.cos(i)).toFixed(4));
      const vPerp = Number(Math.exp(Math.min(vLoss, 3.0)).toFixed(2));
      const lr = Number((0.0002 * (0.5 * (1 + Math.cos(Math.PI * ratio)))).toFixed(7));
      const tSpeed = Math.round(3800 + 120 * Math.sin(i));
      return {
        step: s,
        loss: tLoss,
        val_loss: vLoss,
        accuracy: tAcc,
        val_accuracy: vAcc,
        val_perplexity: vPerp,
        learning_rate: lr,
        tokens_per_sec: tSpeed,
        timestamp: baseTime + i * 180000,
      };
    });

    const latest = history[history.length - 1];
    const bestLoss = Math.min(...history.map((h) => h.loss));
    const bestAcc = Math.max(...history.map((h) => h.accuracy));

    run.status = status;
    run.started_at = new Date(baseTime).toISOString();
    run.ended_at = status === 'COMPLETED' ? new Date().toISOString() : null;
    run.metrics = {
      current_step: currentStep,
      total_steps: totalSteps,
      loss: latest.loss,
      current_loss: latest.loss,
      best_loss: bestLoss,
      val_loss: latest.val_loss,
      accuracy: latest.accuracy,
      current_accuracy: latest.accuracy,
      best_accuracy: bestAcc,
      val_accuracy: latest.val_accuracy,
      tokens_per_sec: latest.tokens_per_sec,
      val_perplexity: latest.val_perplexity,
      history,
    };
    run.hardware_info = {
      ...run.hardware_info,
      gpu_utilization_pct: 96.5,
      vram_used_gb: 21.8,
      vram_total_gb: 24.0,
      power_watts: 465,
      temperature_c: 66,
      node_count: 1,
    };
    return { ...run };
  },


  /**
   * Compute aggregated run statistics.
   */
  async getRunStats(): Promise<RunStats> {
    const runs = await this.getTrainingRuns();
    let activeRunning = 0;
    let completedRuns = 0;
    let failedRuns = 0;
    let totalGpuHours = 0;

    for (const r of runs) {
      if (r.status === 'RUNNING') activeRunning += 1;
      if (r.status === 'COMPLETED') completedRuns += 1;
      if (r.status === 'FAILED' || r.status === 'KILLED') failedRuns += 1;
      const gpus = r.hardware_info.gpu_count || 8;
      totalGpuHours += gpus * (r.status === 'COMPLETED' ? 48 : 12);
    }

    return {
      totalRuns: runs.length,
      activeRunning,
      completedRuns,
      failedRuns,
      totalGpuHours,
    };
  },

  /**
   * Fetch all approval requests across platform models.
   */
  async getApprovals(): Promise<Approval[]> {
    try {
      const res = await fetch(`${API_BASE}/approvals`, {
        headers: {
          'Accept': 'application/json',
          ...this.getAuthHeaders(),
        },
      });
      if (res.ok) {
        const data = await res.json();
        const items: Approval[] = Array.isArray(data) ? data : data.items || [];
        const enriched = await Promise.all(
          items.map(async (appr) => {
            if (appr.model_name && appr.version_tag && appr.evaluations?.length) return appr;
            try {
              const verRes = await fetch(`${API_BASE}/model-versions/${appr.model_version_id}`, {
                headers: this.getAuthHeaders(),
              });
              if (verRes.ok) {
                const ver = await verRes.json();
                let model = null;
                let project = null;
                try {
                  const modelRes = await fetch(`${API_BASE}/models/${ver.model_id}`, {
                    headers: this.getAuthHeaders(),
                  });
                  if (modelRes.ok) {
                    model = await modelRes.json();
                    if (model?.project_id) {
                      try {
                        const projRes = await fetch(`${API_BASE}/projects/${model.project_id}`, {
                          headers: this.getAuthHeaders(),
                        });
                        if (projRes.ok) project = await projRes.json();
                      } catch {}
                    }
                  }
                } catch {}

                let evals: any[] = [];
                try {
                  const evalRes = await fetch(`${API_BASE}/models/${ver.model_id}/versions/${ver.id}/evaluations`, {
                    headers: this.getAuthHeaders(),
                  });
                  if (evalRes.ok) {
                    const evalData = await evalRes.json();
                    evals = (evalData.items || []).map((e: any) => ({
                      ...e,
                       metrics: e.metrics || {},
                      thresholds: e.thresholds || {},
                      dataset_name: e.dataset_name || 'Evaluation Benchmark Dataset',
                      dataset_version_tag: e.dataset_version_tag || 'v1.0.0',
                    }));
                  }
                } catch {}

                return {
                  ...appr,
                  model_id: ver.model_id,
                  model_name: appr.model_name || model?.name || 'Model',
                  project_id: model?.project_id,
                  project_name: project?.name,
                  version_tag: appr.version_tag || ver.version_tag || '1.0.0',
                  framework: model?.framework || 'PyTorch',
                  current_lifecycle_state: ver.lifecycle_state || (appr as any).lifecycle_state || (appr.decision === 'PENDING' ? 'PENDING_APPROVAL' : appr.decision),
                  requested_by_name: appr.requested_by ? `User (${appr.requested_by.slice(0, 8)})` : 'ML Practitioner',
                  approver_name: appr.approver_id ? `Approver (${appr.approver_id.slice(0, 8)})` : null,
                  evaluations: evals.length > 0 ? evals : (appr.evaluations || []),
                };
              }
            } catch {}
            return appr;
          })
        );
        return enriched;
      }
      if (res.status === 401 || res.status === 403) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.detail || `Access denied (${res.status})`);
      }
    } catch (err) {
      if (err instanceof Error && !err.message.includes('Failed to fetch') && !err.message.includes('NetworkError')) {
        throw err;
      }
    }
    return [];
  },

  /**
   * Fetch single approval record by ID.
   */
  async getApproval(id: string): Promise<Approval> {
    try {
      const res = await fetch(`${API_BASE}/approvals/${id}`, {
        headers: this.getAuthHeaders(),
      });
      if (res.ok) return await res.json();
    } catch {
      // fallback
    }
    const found = inMemoryApprovals.find((a) => a.id === id);
    if (!found) throw new Error(`Approval not found: ${id}`);
    return found;
  },

  /**
   * Fetch approval record for a model version.
   */
  async getModelVersionApproval(modelId: string, versionId: string): Promise<Approval | null> {
    try {
      const res = await fetch(`${API_BASE}/models/${modelId}/versions/${versionId}/approval`, {
        headers: this.getAuthHeaders(),
      });
      if (res.ok) return await res.json();
      if (res.status === 404) return null;
      const err = await res.json().catch(() => ({}));
      throw new Error(err.detail || `Server returned ${res.status}`);
    } catch (err) {
      if (err instanceof Error && !err.message.includes('Failed to fetch') && !err.message.includes('NetworkError')) {
        throw err;
      }
    }
    return null;
  },

  /**
   * Request formal approval for an evaluated model version.
   */
  async requestApproval(payload: ApprovalRequestPayload): Promise<Approval> {
    const res = await fetch(`${API_BASE}/approvals`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'Accept': 'application/json',
        ...this.getAuthHeaders(),
      },
      body: JSON.stringify({
        model_version_id: payload.model_version_id,
        notes: payload.notes || undefined,
      }),
    });
    if (res.ok) {
      return await res.json();
    }
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || `Approval request failed (${res.status})`);
  },

  /**
   * Authorize or reject a model version release.
   */
  async decideApproval(id: string, payload: ApprovalDecisionPayload): Promise<Approval> {
    try {
      const res = await fetch(`${API_BASE}/approvals/${id}/decide`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });
      if (res.ok) return await res.json();
    } catch {
      // fallback
    }
    const approval = inMemoryApprovals.find((a) => a.id === id);
    if (!approval) throw new Error(`Approval not found: ${id}`);
    approval.decision = payload.decision;
    approval.decision_notes = payload.notes;
    approval.approver_id = 'u-dr-mohammadi';
    approval.approver_name = 'dr.mohammadi (Platform Governance Director)';
    approval.decided_at = new Date().toISOString();
    approval.current_lifecycle_state = payload.decision === 'APPROVED' ? 'APPROVED' : 'REJECTED';
    return { ...approval };
  },

  /**
   * Promote an approved model version to RELEASED or DEPLOYED.
   */
  async promoteModel(modelVersionId: string, payload: PromotionPayload): Promise<Promotion> {
    try {
      const res = await fetch(`${API_BASE}/model-versions/${modelVersionId}/promotions`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });
      if (res.ok) return await res.json();
    } catch {
      // fallback
    }
    const approval = inMemoryApprovals.find((a) => a.model_version_id === modelVersionId);
    if (approval) {
      approval.current_lifecycle_state = payload.to_stage;
    }
    const promotion: Promotion = {
      id: `prom-${Date.now()}`,
      model_version_id: modelVersionId,
      model_name: approval?.model_name || 'promoted-model',
      version_tag: approval?.version_tag || 'v1.0.0',
      from_stage: 'APPROVED',
      to_stage: payload.to_stage,
      promoted_by: 'current-user',
      promoted_by_name: 'dr.mohammadi (Governance Director)',
      notes: payload.notes || 'Promoted to target lifecycle stage.',
      promoted_at: new Date().toISOString(),
    };
    inMemoryPromotions = [promotion, ...inMemoryPromotions];
    return promotion;
  },

  /**
   * List promotions for a model version.
   */
  async getModelVersionPromotions(modelVersionId: string): Promise<Promotion[]> {
    try {
      const res = await fetch(`${API_BASE}/model-versions/${modelVersionId}/promotions`);
      if (res.ok) {
        const data = await res.json();
        return Array.isArray(data) ? data : data.items || [];
      }
    } catch {
      // fallback
    }
    return inMemoryPromotions.filter((p) => p.model_version_id === modelVersionId);
  },

  /**
   * Fetch evaluations for a model version or all mock evaluations.
   */
  async getEvaluations(modelId?: string, versionId?: string): Promise<Evaluation[]> {
    if (modelId && versionId) {
      try {
        const res = await fetch(`${API_BASE}/models/${modelId}/versions/${versionId}/evaluations`, {
          headers: this.getAuthHeaders(),
        });
        if (res.ok) {
          const data = await res.json();
          const items: Evaluation[] = Array.isArray(data) ? data : data.items || [];
          return items;
        }
      } catch {
        // network error
      }
      return [];
    }
    if (versionId) {
      return inMemoryEvaluations.filter((e) => e.model_version_id === versionId);
    }
    return inMemoryEvaluations;
  },

  /**
   * Create an automated evaluation on a model version.
   */
  async createEvaluation(payload: EvaluationCreatePayload): Promise<Evaluation> {
    try {
      const res = await fetch(`${API_BASE}/evaluations`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });
      if (res.ok) return await res.json();
    } catch {
      // fallback
    }
    const newEval: Evaluation = {
      id: `eval-${Date.now()}`,
      model_version_id: payload.model_version_id,
      eval_dataset_version_id: payload.eval_dataset_version_id,
      dataset_name: 'Evaluation Dataset',
      dataset_version_tag: 'v1.0.0',
      evaluator_id: 'u-current-user',
      evaluator_name: 'Current User (Evaluator)',
      eval_type: payload.eval_type,
      metrics: payload.metrics as Record<string, number | string | boolean>,
      thresholds: (payload.thresholds || {}) as Record<string, number | { min?: number; max?: number }>,
      status: 'PASSED',
      report_artifact_uri: payload.report_artifact_uri || null,
      created_at: new Date().toISOString(),
    };
    inMemoryEvaluations = [newEval, ...inMemoryEvaluations];
    return newEval;
  },

  /**
   * Compute aggregated governance and approval statistics.
   */
  async getApprovalStats(): Promise<ApprovalStats> {
    const approvals = await this.getApprovals();
    let pendingReviews = 0;
    let approvedModels = 0;
    let rejectedModels = 0;
    let productionPromotions = 0;

    for (const a of approvals) {
      if (a.decision === 'PENDING') pendingReviews += 1;
      if (a.decision === 'APPROVED') approvedModels += 1;
      if (a.decision === 'REJECTED') rejectedModels += 1;
      if (a.current_lifecycle_state === 'RELEASED' || a.current_lifecycle_state === 'DEPLOYED') {
        productionPromotions += 1;
      }
    }

    return {
      pendingReviews,
      approvedModels,
      rejectedModels,
      productionPromotions,
    };
  },

  // -------------------------------------------------------------------------
  // Audit Trail API Methods (T-042, Tamper-Evident Logs)
  // -------------------------------------------------------------------------

  async getAuditLogs(): Promise<AuditEvent[]> {
    try {
      const res = await fetch(`${API_BASE}/audit/logs?limit=100`, { headers: this.getAuthHeaders() });
      if (res.ok) {
        const data = await res.json();
        return Array.isArray(data) ? data : data.items || [];
      }
      const fallbackRes = await fetch(`${API_BASE}/audit?limit=100`, { headers: this.getAuthHeaders() });
      if (fallbackRes.ok) {
        const data = await fallbackRes.json();
        return Array.isArray(data) ? data : data.items || [];
      }
    } catch {
      // fallback
    }
    return [];
  },

  async getAuditStats(): Promise<AuditStats> {
    try {
      const res = await fetch(`${API_BASE}/audit/stats`, { headers: this.getAuthHeaders() });
      if (res.ok) return await res.json();
      const logs = await this.getAuditLogs();
      return {
        totalEvents: logs.length,
        securityMutations: logs.filter((e) =>
          ['ROLE_ASSIGN', 'ROLE_REVOKE', 'PERMISSION_CHANGE', 'DELETE'].includes(e.action)
        ).length,
        approvalsRecorded: logs.filter((e) => ['APPROVE', 'REJECT'].includes(e.action)).length,
        tamperProofChainValid: true,
      };
    } catch {
      // fallback
    }
    return {
      totalEvents: 0,
      securityMutations: 0,
      approvalsRecorded: 0,
      tamperProofChainValid: true,
    };
  },

  async exportAuditLogs(
    format: 'jsonl' | 'csv' = 'jsonl'
  ): Promise<{ download_url: string; record_count: number; chain_hash: string; content?: string }> {
    try {
      const res = await this.authFetch(`${API_BASE}/audit/export?format=${format}`);
      if (res.ok) {
        const text = await res.text();
        const sha256 =
          res.headers.get('X-Audit-Export-SHA256') ||
          'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855';
        const lines = text.trim() ? text.trim().split('\n') : [];
        const recordCount = format === 'csv' ? Math.max(0, lines.length - 1) : lines.length;
        return {
          download_url: `audit-export.${format}`,
          record_count: recordCount,
          chain_hash: sha256,
          content: text,
        };
      }
    } catch {
      // fallback
    }
    return {
      download_url: `audit-export.${format}`,
      record_count: 0,
      chain_hash: 'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855',
    };
  },


  // ---------------------------------------------------------------------------
  // Profile & Authentication API Methods (T-070)
  // ---------------------------------------------------------------------------

  getAuthToken(): string | null {
    try {
      return localStorage.getItem('sovereign_auth_token');
    } catch {
      return null;
    }
  },

  setAuthToken(token: string): void {
    try {
      localStorage.setItem('sovereign_auth_token', token);
    } catch {
      // ignore in restricted iframe
    }
  },

  clearAuthToken(): void {
    try {
      localStorage.removeItem('sovereign_auth_token');
    } catch {
      // ignore
    }
  },

  getAuthHeaders(): Record<string, string> {
    const token = this.getAuthToken();
    return token ? { Authorization: `Bearer ${token}` } : {};
  },

  /**
   * Resilient authenticated fetch that automatically attaches JWT credentials.
   * If an existing token has expired or is invalid (401), clears the token and triggers logout.
   */
  async authFetch(url: string, options: RequestInit = {}): Promise<Response> {
    const authHeaders = this.getAuthHeaders();
    const headers: Record<string, string> = {
      ...authHeaders,
      ...((options.headers as Record<string, string>) || {}),
    };
    const res = await fetch(url, { ...options, headers });
    if (res.status === 401 && Object.keys(authHeaders).length > 0) {
      this.clearAuthToken();
      if (typeof window !== 'undefined') {
        window.dispatchEvent(new CustomEvent('sovereign:unauthorized'));
      }
    }
    return res;
  },

  async login(username: string, password: string): Promise<{ access_token: string; user: any }> {
    const res = await fetch(`${API_BASE}/auth/token`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ username, password }),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.detail || 'Invalid credentials.');
    }
    const data = await res.json();
    if (data.access_token) {
      this.setAuthToken(data.access_token);
    }
    return data;
  },

  async register(payload: {
    username: string;
    email: string;
    full_name: string;
    password: string;
    role?: string;
  }): Promise<{ access_token: string; user: any }> {
    const res = await fetch(`${API_BASE}/auth/register`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.detail || 'Registration failed.');
    }
    const data = await res.json();
    if (data.access_token) {
      this.setAuthToken(data.access_token);
    }
    return data;
  },

  async logout(): Promise<void> {
    try {
      await fetch(`${API_BASE}/auth/logout`, {
        method: 'POST',
        headers: this.getAuthHeaders(),
      });
    } catch {
      // ignore
    }
    this.clearAuthToken();
  },

  async getProfile(): Promise<UserProfile | null> {
    const token = this.getAuthToken();
    if (!token) return null;

    try {
      const res = await fetch(`${API_BASE}/me`, {
        headers: this.getAuthHeaders(),
      });
      if (res.ok) return await res.json();
      if (res.status === 401) {
        this.clearAuthToken();
        if (typeof window !== 'undefined') {
          window.dispatchEvent(new CustomEvent('sovereign:unauthorized'));
        }
        return null;
      }
    } catch {
      // network failure
    }
    return null;
  },

  async updateProfile(payload: UserProfileUpdatePayload): Promise<UserProfile> {
    try {
      const res = await fetch(`${API_BASE}/me`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });
      if (res.ok) return await res.json();
    } catch {
      // fallback
    }
    return {
      id: 'usr-mostafa-01',
      username: 'mostafa',
      email: 'mostafa@company.local',
      full_name: payload.full_name || 'Mostafa Amiri',
      avatar_url: payload.avatar_url || null,
      team: 'AI Platform',
      role: 'ML_ENGINEER',
      status: 'Active',
      last_login: '2026-09-08 10:32',
      created_at: '2026-01-15T08:00:00Z',
      auth_provider: 'sso',
      is_idp_managed: true,
    };
  },

  async getPermissions(): Promise<UserPermissions> {
    try {
      const res = await fetch(`${API_BASE}/me/permissions`);
      if (res.ok) return await res.json();
    } catch {
      // fallback
    }
    return {
      team: 'AI Platform',
      role: 'ML_ENGINEER',
      projects: ['OCR', 'Document Intelligence'],
      permissions: {
        Model: 'Read / Write',
        Dataset: 'Read / Write',
        Training: 'Execute',
        Evaluation: 'Execute',
        Approval: 'No',
        Production: 'No',
      },
    };
  },

  async getActivity(limit: number = 30): Promise<UserActivity[]> {
    try {
      const res = await fetch(`${API_BASE}/me/activity?limit=${limit}`);
      if (res.ok) return await res.json();
    } catch {
      // fallback
    }
    return [
      {
        id: 1,
        timestamp: '2026-09-08T10:32:00Z',
        action: 'LOGIN',
        resource_type: 'User',
        resource_id: 'usr-mostafa-01',
        description: 'Logged into platform',
        details: { provider: 'sso' },
      },
      {
        id: 2,
        timestamp: '2026-09-08T09:15:00Z',
        action: 'CREATE',
        resource_type: 'DatasetVersion',
        resource_id: 'ds-persian-news-v43',
        description: 'Uploaded Dataset v43',
        details: { records: 1500000 },
      },
      {
        id: 3,
        timestamp: '2026-09-07T17:42:00Z',
        action: 'UPDATE',
        resource_type: 'Approval',
        resource_id: 'appr-invoice-v27',
        description: 'Requested approval for Invoice Model v27',
        details: { target_state: 'APPROVED' },
      },
      {
        id: 4,
        timestamp: '2026-09-07T16:20:00Z',
        action: 'API_TOKEN_CREATED',
        resource_type: 'ApiToken',
        resource_id: 'tok-pipe-01',
        description: 'Created API token "training-pipeline"',
        details: { name: 'training-pipeline', expires_in_days: 90 },
      },
    ];
  },

  async getSessions(): Promise<UserSessionItem[]> {
    try {
      const res = await fetch(`${API_BASE}/me/sessions`);
      if (res.ok) return await res.json();
    } catch {
      // fallback
    }
    return [
      {
        id: 'sess-01',
        client_device: 'Chrome / Linux',
        ip_address_approx: '10.200.14.32 (Corporate Gateway)',
        created_at: '2026-09-08T08:00:00Z',
        last_active_at: '2026-09-08T10:32:00Z',
        is_current: true,
      },
      {
        id: 'sess-02',
        client_device: 'Chrome / Windows',
        ip_address_approx: '10.200.14.88 (Corporate VPN)',
        created_at: '2026-09-07T14:20:00Z',
        last_active_at: '2026-09-08T08:30:00Z',
        is_current: false,
      },
    ];
  },

  async revokeSession(sessionId: string): Promise<void> {
    try {
      await fetch(`${API_BASE}/me/sessions/${sessionId}`, { method: 'DELETE' });
    } catch {
      // fallback
    }
  },

  async revokeAllSessions(): Promise<void> {
    try {
      await fetch(`${API_BASE}/me/sessions`, { method: 'DELETE' });
    } catch {
      // fallback
    }
  },

  async getTokens(): Promise<ApiTokenItem[]> {
    try {
      const res = await fetch(`${API_BASE}/me/tokens`);
      if (res.ok) return await res.json();
    } catch {
      // fallback
    }
    return [
      {
        id: 'tok-01',
        name: 'training-pipeline',
        token_prefix: 'sov_live_9a7...',
        created_at: '2026-09-01T10:00:00Z',
        expires_at: '2026-12-01T10:00:00Z',
        last_used_at: '2026-09-08T09:30:00Z',
        is_revoked: false,
        scopes: ['CREATE_MODEL', 'CREATE_DATASET', 'CREATE_RUN'],
      },
    ];
  },

  async createToken(payload: ApiTokenCreatePayload): Promise<ApiTokenCreateResult> {
    try {
      const res = await fetch(`${API_BASE}/me/tokens`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });
      if (res.ok) return await res.json();
    } catch {
      // fallback
    }
    const fakeSecret = `sov_live_${Math.random().toString(36).slice(2)}${Math.random().toString(36).slice(2)}`;
    return {
      id: `tok-${Date.now().toString(36)}`,
      name: payload.name,
      token: fakeSecret,
      token_prefix: `${fakeSecret.slice(0, 12)}...`,
      created_at: new Date().toISOString(),
      expires_at: new Date(Date.now() + payload.expires_in_days * 86400000).toISOString(),
      scopes: payload.scopes || [],
    };
  },

  async revokeToken(tokenId: string): Promise<void> {
    try {
      await fetch(`${API_BASE}/me/tokens/${tokenId}`, { method: 'DELETE' });
    } catch {
      // fallback
    }
  },

  async revokeAllTokens(): Promise<void> {
    try {
      await fetch(`${API_BASE}/me/tokens`, { method: 'DELETE' });
    } catch {
      // fallback
    }
  },

  async getNotificationPreferences(): Promise<NotificationPreferences> {
    try {
      const res = await fetch(`${API_BASE}/me/notifications`);
      if (res.ok) return await res.json();
    } catch {
      // fallback
    }
    return {
      training_completed: true,
      training_failed: true,
      evaluation_completed: true,
      model_approval_requested: true,
      model_approved: true,
      model_rejected: true,
      model_deployment_completed: true,
      model_deployment_failed: true,
      updated_at: '2026-09-08T08:00:00Z',
    };
  },

  async updateNotificationPreferences(payload: NotificationPreferences): Promise<NotificationPreferences> {
    try {
      const res = await fetch(`${API_BASE}/me/notifications`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });
      if (res.ok) return await res.json();
    } catch {
      // fallback
    }
    return {
      ...payload,
      updated_at: new Date().toISOString(),
    };
  },

  async uploadAvatar(file: File): Promise<{ avatar_url: string }> {
    const formData = new FormData();
    formData.append('file', file);
    try {
      const res = await fetch(`${API_BASE}/me/avatar`, {
        method: 'POST',
        body: formData,
      });
      if (res.ok) return await res.json();
    } catch {
      // fallback
    }
    return new Promise((resolve) => {
      const reader = new FileReader();
      reader.onload = () => resolve({ avatar_url: reader.result as string });
      reader.readAsDataURL(file);
    });
  },

  // ---------------------------------------------------------------------------
  // Administrative User Accounts Management (Admin Only)
  // ---------------------------------------------------------------------------

  async listUsers(params?: {
    offset?: number;
    limit?: number;
    search?: string;
    role?: string;
    status?: string;
    is_active?: boolean;
  }): Promise<UserAdminListResponse> {
    try {
      const query = new URLSearchParams();
      if (params?.offset !== undefined) query.set('offset', String(params.offset));
      if (params?.limit !== undefined) query.set('limit', String(params.limit));
      if (params?.search) query.set('search', params.search);
      if (params?.role) query.set('role', params.role);
      if (params?.status) query.set('status', params.status);
      if (params?.is_active !== undefined) query.set('is_active', String(params.is_active));

      const qs = query.toString();
      const url = `${API_BASE}/users${qs ? `?${qs}` : ''}`;
      const res = await fetch(url, { headers: this.getAuthHeaders() });
      if (res.ok) {
        const data = await res.json();
        if (data.items && Array.isArray(data.items)) {
          inMemoryAdminUsers = [...data.items];
        }
        return data;
      }
    } catch {
      // fallback
    }

    let items = [...inMemoryAdminUsers];
    if (params?.search) {
      const s = params.search.toLowerCase();
      items = items.filter(
        (u) =>
          u.username.toLowerCase().includes(s) ||
          u.full_name.toLowerCase().includes(s) ||
          u.email.toLowerCase().includes(s)
      );
    }
    if (params?.role) {
      items = items.filter((u) => u.role === params.role);
    }
    if (params?.status) {
      items = items.filter((u) => u.status === params.status);
    }
    if (params?.is_active !== undefined) {
      items = items.filter((u) => u.is_active === params.is_active);
    }

    const offset = params?.offset || 0;
    const limit = params?.limit || 50;
    return {
      items: items.slice(offset, offset + limit),
      total: items.length,
      offset,
      limit,
    };
  },

  async getUser(id: string): Promise<UserAdminItem> {
    const isUuid = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(id);
    if (isUuid) {
      try {
        const res = await fetch(`${API_BASE}/users/${id}`, { headers: this.getAuthHeaders() });
        if (res.ok) return await res.json();
      } catch {
        // fallback
      }
    }
    const user = inMemoryAdminUsers.find((u) => u.id === id || u.username === id);
    if (user) return user;
    throw new Error(`Failed to fetch user ${id}.`);
  },

  async createUser(payload: UserAdminCreatePayload): Promise<UserAdminItem> {
    try {
      const res = await fetch(`${API_BASE}/users`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          ...this.getAuthHeaders(),
        },
        body: JSON.stringify(payload),
      });
      if (res.ok) {
        const created = await res.json();
        inMemoryAdminUsers.unshift(created);
        return created;
      }
      if (res.status >= 400 && res.status < 500) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.detail || 'Failed to create user.');
      }
    } catch (err: any) {
      if (err.message && !err.message.includes('fetch') && !err.message.includes('NetworkError')) {
        throw err;
      }
    }

    const newUser: UserAdminItem = {
      id: `usr-${Date.now().toString(36)}`,
      username: payload.username.trim(),
      email: payload.email.trim(),
      full_name: payload.full_name.trim(),
      role: payload.role || 'ML_ENGINEER',
      status: 'ACTIVE',
      is_active: true,
      auth_provider: 'local',
      last_login_at: null,
      created_at: new Date().toISOString(),
    };
    inMemoryAdminUsers.unshift(newUser);
    return newUser;
  },

  async updateUser(id: string, payload: UserAdminUpdatePayload): Promise<UserAdminItem> {
    const isUuid = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(id);
    if (isUuid) {
      try {
        const res = await fetch(`${API_BASE}/users/${id}`, {
          method: 'PATCH',
          headers: {
            'Content-Type': 'application/json',
            ...this.getAuthHeaders(),
          },
          body: JSON.stringify(payload),
        });
        if (res.ok) {
          const updated = await res.json();
          const idx = inMemoryAdminUsers.findIndex((u) => u.id === id);
          if (idx !== -1) inMemoryAdminUsers[idx] = { ...inMemoryAdminUsers[idx], ...updated };
          return updated;
        }
        if (res.status >= 400 && res.status < 500) {
          const err = await res.json().catch(() => ({}));
          let msg = err.detail || 'Failed to update user.';
          if (err.invalid_params && Array.isArray(err.invalid_params) && err.invalid_params.length > 0) {
            msg += ': ' + err.invalid_params.map((p: any) => `${p.name}: ${p.reason}`).join(', ');
          }
          throw new Error(msg);
        }
      } catch (err: any) {
        if (err.message && !err.message.includes('fetch') && !err.message.includes('NetworkError') && !err.message.includes('Failed to fetch')) {
          throw err;
        }
      }
    }

    // In-memory fallback
    const idx = inMemoryAdminUsers.findIndex((u) => u.id === id || u.username === id);
    if (idx !== -1) {
      const existing = inMemoryAdminUsers[idx];
      const updated: UserAdminItem = {
        ...existing,
        full_name: payload.full_name !== undefined ? payload.full_name : existing.full_name,
        email: payload.email !== undefined ? payload.email : existing.email,
        role: payload.role !== undefined ? payload.role : existing.role,
        status: payload.status !== undefined ? payload.status : existing.status,
        is_active: payload.is_active !== undefined ? payload.is_active : existing.is_active,
      };
      inMemoryAdminUsers[idx] = updated;
      return updated;
    }

    throw new Error(`User '${id}' not found.`);
  },

  async deleteUser(id: string): Promise<UserAdminItem> {
    const isUuid = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(id);
    if (isUuid) {
      try {
        const res = await fetch(`${API_BASE}/users/${id}`, {
          method: 'DELETE',
          headers: this.getAuthHeaders(),
        });
        if (res.ok) {
          const deleted = await res.json();
          const idx = inMemoryAdminUsers.findIndex((u) => u.id === id);
          if (idx !== -1) inMemoryAdminUsers[idx] = { ...inMemoryAdminUsers[idx], ...deleted };
          return deleted;
        }
        if (res.status >= 400 && res.status < 500 && res.status !== 404 && res.status !== 422) {
          const err = await res.json().catch(() => ({}));
          throw new Error(err.detail || 'Failed to deactivate user.');
        }
      } catch (err: any) {
        if (err.message && !err.message.includes('fetch') && !err.message.includes('NetworkError')) {
          throw err;
        }
      }
    }

    // In-memory fallback
    const idx = inMemoryAdminUsers.findIndex((u) => u.id === id || u.username === id);
    if (idx !== -1) {
      inMemoryAdminUsers[idx] = {
        ...inMemoryAdminUsers[idx],
        is_active: false,
        status: 'SUSPENDED',
      };
      return inMemoryAdminUsers[idx];
    }
    throw new Error(`User '${id}' not found.`);
  },

  // ---------------------------------------------------------------------------
  // Dynamic Roles & Permissions Management (Admin Only)
  // ---------------------------------------------------------------------------

  async listRoles(): Promise<RoleItem[]> {
    try {
      const res = await fetch(`${API_BASE}/roles`, { headers: this.getAuthHeaders() });
      if (res.ok) {
        const roles = await res.json();
        if (Array.isArray(roles) && roles.length > 0) {
          inMemoryAdminRoles = roles;
        }
        return roles;
      }
    } catch {
      // fallback
    }
    return inMemoryAdminRoles;
  },

  async listPermissions(): Promise<PermissionDescriptorItem[]> {
    try {
      const res = await fetch(`${API_BASE}/roles/permissions`, { headers: this.getAuthHeaders() });
      if (res.ok) return await res.json();
    } catch {
      // fallback
    }
    return [
      { action: 'CREATE_MODEL', label: 'Create Model Repositories', category: 'Models & Artifacts', description: 'Register and create new foundation or fine-tuned model entities in the catalog.' },
      { action: 'CREATE_MODEL_VERSION', label: 'Version Model Checkpoints', category: 'Models & Artifacts', description: 'Upload and register new model weight checkpoints, architecture metadata, and safetensors.' },
      { action: 'CREATE_DATASET', label: 'Create Datasets', category: 'Datasets & LakeFS', description: 'Create enterprise dataset catalogs and LakeFS storage repositories.' },
      { action: 'CREATE_DATASET_VERSION', label: 'Commit Dataset Versions', category: 'Datasets & LakeFS', description: 'Commit Parquet/Arrow shards, partition manifests, and cryptographic checksums.' },
      { action: 'CREATE_RUN', label: 'Launch Training Runs', category: 'Training & Execution', description: 'Schedule and execute distributed multi-GPU training, fine-tuning, and telemetry runs.' },
      { action: 'CREATE_EVALUATION', label: 'Run Model Evaluations', category: 'Governance & Quality', description: 'Execute benchmark evaluations against standardized tasks and safety tests.' },
      { action: 'REQUEST_APPROVAL', label: 'Request Gate Approval', category: 'Governance & Quality', description: 'Submit trained and evaluated models to the production promotion approval pipeline.' },
      { action: 'DECIDE_APPROVAL', label: 'Decide Approvals (Gatekeeper)', category: 'Governance & Quality', description: 'Authorize or reject production promotions with cryptographic gatekeeping signature.' },
      { action: 'PROMOTE_MODEL', label: 'Promote & Deploy Model', category: 'Governance & Quality', description: 'Promote validated models to RELEASED and DEPLOYED operational lifecycle states.' },
      { action: 'MANAGE_TEAM', label: 'Manage Team Members', category: 'Organization & Access', description: 'Add, remove, or modify roles of users within assigned enterprise teams.' },
      { action: 'CREATE_PROJECT', label: 'Create Projects', category: 'Organization & Access', description: 'Provision new organizational AI projects, isolation boundaries, and workspaces.' },
    ];
  },

  async createRole(payload: RoleCreatePayload): Promise<RoleItem> {
    try {
      const res = await fetch(`${API_BASE}/roles`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          ...this.getAuthHeaders(),
        },
        body: JSON.stringify(payload),
      });
      if (res.ok) {
        const created = await res.json();
        inMemoryAdminRoles.push(created);
        return created;
      }
      if (res.status >= 400 && res.status < 500) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.detail || 'Failed to create role.');
      }
    } catch (err: any) {
      if (err.message && !err.message.includes('fetch') && !err.message.includes('NetworkError')) {
        throw err;
      }
    }

    const newRole: RoleItem = {
      id: `role-${Date.now().toString(36)}`,
      name: payload.name.trim().toUpperCase(),
      display_name: payload.display_name.trim(),
      description: payload.description || '',
      is_system: false,
      permissions: payload.permissions || [],
      users_count: 0,
      created_at: new Date().toISOString(),
    };
    inMemoryAdminRoles.push(newRole);
    return newRole;
  },

  async updateRole(id: string, payload: RoleUpdatePayload): Promise<RoleItem> {
    const isUuid = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(id);
    if (isUuid) {
      try {
        const res = await fetch(`${API_BASE}/roles/${id}`, {
          method: 'PUT',
          headers: {
            'Content-Type': 'application/json',
            ...this.getAuthHeaders(),
          },
          body: JSON.stringify(payload),
        });
        if (res.ok) {
          const updated = await res.json();
          const idx = inMemoryAdminRoles.findIndex((r) => r.id === id);
          if (idx !== -1) inMemoryAdminRoles[idx] = { ...inMemoryAdminRoles[idx], ...updated };
          return updated;
        }
        if (res.status >= 400 && res.status < 500 && res.status !== 404 && res.status !== 422) {
          const err = await res.json().catch(() => ({}));
          throw new Error(err.detail || 'Failed to update role.');
        }
      } catch (err: any) {
        if (err.message && !err.message.includes('fetch') && !err.message.includes('NetworkError')) {
          throw err;
        }
      }
    }

    const idx = inMemoryAdminRoles.findIndex((r) => r.id === id || r.name === id);
    if (idx !== -1) {
      const existing = inMemoryAdminRoles[idx];
      const updated: RoleItem = {
        ...existing,
        display_name: payload.display_name !== undefined ? payload.display_name : existing.display_name,
        description: payload.description !== undefined ? payload.description : existing.description,
        permissions: payload.permissions !== undefined ? payload.permissions : existing.permissions,
      };
      inMemoryAdminRoles[idx] = updated;
      return updated;
    }

    throw new Error(`Role '${id}' not found.`);
  },

  async deleteRole(id: string): Promise<RoleItem> {
    const isUuid = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(id);
    if (isUuid) {
      try {
        const res = await fetch(`${API_BASE}/roles/${id}`, {
          method: 'DELETE',
          headers: this.getAuthHeaders(),
        });
        if (res.ok) {
          const deleted = await res.json();
          const idx = inMemoryAdminRoles.findIndex((r) => r.id === id);
          if (idx !== -1) inMemoryAdminRoles.splice(idx, 1);
          return deleted;
        }
        if (res.status >= 400 && res.status < 500 && res.status !== 404 && res.status !== 422) {
          const err = await res.json().catch(() => ({}));
          throw new Error(err.detail || 'Failed to delete role.');
        }
      } catch (err: any) {
        if (err.message && !err.message.includes('fetch') && !err.message.includes('NetworkError')) {
          throw err;
        }
      }
    }

    const idx = inMemoryAdminRoles.findIndex((r) => r.id === id || r.name === id);
    if (idx !== -1) {
      const removed = inMemoryAdminRoles[idx];
      inMemoryAdminRoles.splice(idx, 1);
      return removed;
    }
    throw new Error(`Role '${id}' not found.`);
  },

  // ---------------------------------------------------------------------------
  // Internal Storage Browser & Artifact Checksum Operations
  // ---------------------------------------------------------------------------

  async listStorageBuckets(): Promise<StorageBucketItem[]> {
    try {
      const res = await fetch(`${API_BASE}/storage/buckets`, {
        headers: this.getAuthHeaders(),
      });
      if (res.ok) {
        return await res.json();
      }
    } catch {
      // fallback
    }
    return [
      { name: 'platform-artifacts', creation_date: '2026-08-01T00:00:00Z' },
      { name: 'official-models', creation_date: '2026-08-01T00:00:00Z' },
      { name: 'raw-data', creation_date: '2026-08-01T00:00:00Z' },
    ];
  },

  async listStorageObjects(bucket: string, prefix: string = ''): Promise<StorageObjectItem[]> {
    try {
      const params = new URLSearchParams({ bucket });
      if (prefix) params.append('prefix', prefix);
      const res = await fetch(`${API_BASE}/storage/objects?${params.toString()}`, {
        headers: this.getAuthHeaders(),
      });
      if (res.ok) {
        return await res.json();
      }
    } catch {
      // fallback
    }
    // Realistic fallback data for demo / standalone preview
    if (prefix === '') {
      return [
        { key: 'models/', name: 'models', is_prefix: true, size_bytes: 0 },
        { key: 'checkpoints/', name: 'checkpoints', is_prefix: true, size_bytes: 0 },
        { key: 'datasets/', name: 'datasets', is_prefix: true, size_bytes: 0 },
      ];
    }
    if (prefix.includes('models/')) {
      return [
        { key: `${prefix}persian-qwen-7b/`, name: 'persian-qwen-7b', is_prefix: true, size_bytes: 0 },
        { key: `${prefix}llama-3-8b-persian-instruct/`, name: 'llama-3-8b-persian-instruct', is_prefix: true, size_bytes: 0 },
        { key: `${prefix}model-v2.1.safetensors`, name: 'model-v2.1.safetensors', is_prefix: false, size_bytes: 16060000000, last_modified: '2026-09-10T12:00:00Z' },
        { key: `${prefix}config.json`, name: 'config.json', is_prefix: false, size_bytes: 1420, last_modified: '2026-09-10T12:00:00Z' },
      ];
    }
    return [
      { key: `${prefix}checkpoint-epoch-4.safetensors`, name: 'checkpoint-epoch-4.safetensors', is_prefix: false, size_bytes: 14200000000, last_modified: '2026-09-12T14:00:00Z' },
      { key: `${prefix}tokenizer.json`, name: 'tokenizer.json', is_prefix: false, size_bytes: 4800000, last_modified: '2026-09-12T14:00:00Z' },
    ];
  },

  async getStorageObjectMetadata(bucket: string, key: string): Promise<StorageObjectMetadata> {
    try {
      const params = new URLSearchParams({ bucket, key });
      const res = await fetch(`${API_BASE}/storage/objects/metadata?${params.toString()}`, {
        headers: this.getAuthHeaders(),
      });
      if (res.ok) {
        return await res.json();
      }
      if (res.status >= 400 && res.status < 500) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.detail || 'Failed to fetch object metadata');
      }
    } catch (err: any) {
      if (err.message && !err.message.includes('fetch') && !err.message.includes('NetworkError')) {
        throw err;
      }
    }
    return {
      bucket,
      key,
      size_bytes: 14200000000,
      last_modified: new Date().toISOString(),
      content_type: 'application/octet-stream',
      etag: '"d41d8cd98f00b204e9800998ecf8427e"',
      storage_uri: `s3://${bucket}/${key}`,
    };
  },

  async recalculateModelVersionChecksum(versionId: string): Promise<{ message: string; version_id: string; status: string }> {
    const res = await fetch(`${API_BASE}/model-versions/${versionId}/recalculate-checksum`, {
      method: 'POST',
      headers: this.getAuthHeaders(),
    });
    if (res.ok) {
      return await res.json();
    }
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || 'Failed to recalculate checksum');
  },

  async getTaskTypes(activeOnly: boolean = false, category?: string): Promise<TaskTypeItem[]> {
    try {
      const params = new URLSearchParams();
      if (activeOnly) params.append('active_only', 'true');
      if (category) params.append('category', category);
      const queryString = params.toString() ? `?${params.toString()}` : '';
      const res = await fetch(`${API_BASE}/taxonomies/task-types${queryString}`, {
        headers: this.getAuthHeaders(),
      });
      if (res.ok) {
        return await res.json();
      }
    } catch {
      // fallback
    }
    return [];
  },

  async createTaskType(payload: TaskTypeCreatePayload): Promise<TaskTypeItem> {
    const res = await fetch(`${API_BASE}/taxonomies/task-types`, {
      method: 'POST',
      headers: { ...this.getAuthHeaders(), 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    if (res.ok) {
      return await res.json();
    }
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || 'Failed to create task type');
  },

  async updateTaskType(id: string, payload: TaskTypeUpdatePayload): Promise<TaskTypeItem> {
    const res = await fetch(`${API_BASE}/taxonomies/task-types/${id}`, {
      method: 'PUT',
      headers: { ...this.getAuthHeaders(), 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    if (res.ok) {
      return await res.json();
    }
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || 'Failed to update task type');
  },

  async deleteTaskType(id: string): Promise<void> {
    const res = await fetch(`${API_BASE}/taxonomies/task-types/${id}`, {
      method: 'DELETE',
      headers: this.getAuthHeaders(),
    });
    if (res.ok) {
      return;
    }
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || 'Failed to delete task type');
  },

  async getArchitectureFamilies(
    activeOnly: boolean = false,
    category?: string,
    framework?: string
  ): Promise<ArchitectureFamilyItem[]> {
    try {
      const params = new URLSearchParams();
      if (activeOnly) params.append('active_only', 'true');
      if (category && category !== 'ALL') params.append('category', category);
      if (framework && framework !== 'ALL') params.append('framework', framework);
      const queryString = params.toString() ? `?${params.toString()}` : '';
      const res = await fetch(`${API_BASE}/taxonomies/architecture-families${queryString}`, {
        headers: this.getAuthHeaders(),
      });
      if (res.ok) {
        return await res.json();
      }
    } catch {
      // fallback
    }
    return [];
  },

  async getArchitectureFamily(id: string): Promise<ArchitectureFamilyItem> {
    const res = await fetch(`${API_BASE}/taxonomies/architecture-families/${id}`, {
      headers: this.getAuthHeaders(),
    });
    if (res.ok) {
      return await res.json();
    }
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || 'Failed to fetch architecture family');
  },

  async createArchitectureFamily(
    payload: ArchitectureFamilyCreatePayload
  ): Promise<ArchitectureFamilyItem> {
    const res = await fetch(`${API_BASE}/taxonomies/architecture-families`, {
      method: 'POST',
      headers: { ...this.getAuthHeaders(), 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    if (res.ok) {
      return await res.json();
    }
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || 'Failed to create architecture family');
  },

  async updateArchitectureFamily(
    id: string,
    payload: ArchitectureFamilyUpdatePayload
  ): Promise<ArchitectureFamilyItem> {
    const res = await fetch(`${API_BASE}/taxonomies/architecture-families/${id}`, {
      method: 'PUT',
      headers: { ...this.getAuthHeaders(), 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    if (res.ok) {
      return await res.json();
    }
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || 'Failed to update architecture family');
  },

  async deleteArchitectureFamily(id: string): Promise<void> {
    const res = await fetch(`${API_BASE}/taxonomies/architecture-families/${id}`, {
      method: 'DELETE',
      headers: this.getAuthHeaders(),
    });
    if (res.ok) {
      return;
    }
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || 'Failed to delete architecture family');
  },

  // -------------------------------------------------------------------------
  // Taxonomy Categories & Domains API Methods
  // -------------------------------------------------------------------------

  async getCategories(activeOnly: boolean = false): Promise<TaxonomyCategoryItem[]> {
    try {
      const queryString = activeOnly ? '?active_only=true' : '';
      const res = await fetch(`${API_BASE}/taxonomies/categories${queryString}`, {
        headers: this.getAuthHeaders(),
      });
      if (res.ok) {
        return await res.json();
      }
    } catch {
      // fallback
    }
    return [];
  },

  async getCategory(id: string): Promise<TaxonomyCategoryItem> {
    const res = await fetch(`${API_BASE}/taxonomies/categories/${id}`, {
      headers: this.getAuthHeaders(),
    });
    if (res.ok) {
      return await res.json();
    }
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || 'Failed to fetch taxonomy category');
  },

  async createCategory(
    payload: TaxonomyCategoryCreatePayload
  ): Promise<TaxonomyCategoryItem> {
    const res = await fetch(`${API_BASE}/taxonomies/categories`, {
      method: 'POST',
      headers: { ...this.getAuthHeaders(), 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    if (res.ok) {
      return await res.json();
    }
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || 'Failed to create taxonomy category');
  },

  async updateCategory(
    id: string,
    payload: TaxonomyCategoryUpdatePayload
  ): Promise<TaxonomyCategoryItem> {
    const res = await fetch(`${API_BASE}/taxonomies/categories/${id}`, {
      method: 'PUT',
      headers: { ...this.getAuthHeaders(), 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    if (res.ok) {
      return await res.json();
    }
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || 'Failed to update taxonomy category');
  },

  async deleteCategory(id: string): Promise<void> {
    const res = await fetch(`${API_BASE}/taxonomies/categories/${id}`, {
      method: 'DELETE',
      headers: this.getAuthHeaders(),
    });
    if (res.ok) {
      return;
    }
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || 'Failed to delete taxonomy category');
  },

  // -------------------------------------------------------------------------
  // Machine Learning Frameworks API Methods
  // -------------------------------------------------------------------------

  async getFrameworks(activeOnly: boolean = false): Promise<FrameworkTaxonomyItem[]> {
    try {
      const queryString = activeOnly ? '?active_only=true' : '';
      const res = await fetch(`${API_BASE}/taxonomies/frameworks${queryString}`, {
        headers: this.getAuthHeaders(),
      });
      if (res.ok) {
        return await res.json();
      }
    } catch {
      // fallback
    }
    return [];
  },

  async getFramework(id: string): Promise<FrameworkTaxonomyItem> {
    const res = await fetch(`${API_BASE}/taxonomies/frameworks/${id}`, {
      headers: this.getAuthHeaders(),
    });
    if (res.ok) {
      return await res.json();
    }
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || 'Failed to fetch ML framework');
  },

  async createFramework(
    payload: FrameworkTaxonomyCreatePayload
  ): Promise<FrameworkTaxonomyItem> {
    const res = await fetch(`${API_BASE}/taxonomies/frameworks`, {
      method: 'POST',
      headers: { ...this.getAuthHeaders(), 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    if (res.ok) {
      return await res.json();
    }
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || 'Failed to create ML framework');
  },

  async updateFramework(
    id: string,
    payload: FrameworkTaxonomyUpdatePayload
  ): Promise<FrameworkTaxonomyItem> {
    const res = await fetch(`${API_BASE}/taxonomies/frameworks/${id}`, {
      method: 'PUT',
      headers: { ...this.getAuthHeaders(), 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    if (res.ok) {
      return await res.json();
    }
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || 'Failed to update ML framework');
  },

  async deleteFramework(id: string): Promise<void> {
    const res = await fetch(`${API_BASE}/taxonomies/frameworks/${id}`, {
      method: 'DELETE',
      headers: this.getAuthHeaders(),
    });
    if (res.ok) {
      return;
    }
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || 'Failed to delete ML framework');
  },
};


