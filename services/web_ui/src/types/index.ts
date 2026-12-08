/**
 * TypeScript domain type definitions aligned with ProvenanceHub Platform API schemas.
 */

export type ModelLifecycleState =
  | 'DRAFT'
  | 'TRAINED'
  | 'EVALUATED'
  | 'PENDING_APPROVAL'
  | 'APPROVED'
  | 'REJECTED'
  | 'RELEASED'
  | 'DEPLOYED'
  | 'DEPRECATED'
  | 'ARCHIVED'
  | 'FAILED';

export interface ModelVersion {
  id: string;
  model_id: string;
  version_tag: string;
  lifecycle_state: ModelLifecycleState;
  storage_uri: string;
  weights_checksum_sha256?: string | null;
  parameters_count?: number | null;
  size_bytes?: number | null;
  signature?: Record<string, unknown> | null;
  metadata?: Record<string, unknown>;
  created_by?: string | null;
  created_at: string;
  updated_at?: string;
  storage_provider?: string;
  bucket?: string | null;
  object_key?: string | null;
  status?: 'PENDING' | 'CALCULATING_CHECKSUM' | 'READY' | 'FAILED' | string;
  checksum_calculated_at?: string | null;
  error_message?: string | null;
  training_run_id?: string | null;
  evaluations?: Evaluation[];
}

export interface Model {
  id: string;
  project_id: string;
  name: string;
  description?: string | null;
  model_card?: string | null;
  framework: string;
  architecture_family: string;
  architecture_class?: string | null;
  model_variant?: string | null;
  runtime_engine?: string | null;
  model_format?: string | null;
  architecture?: string;
  task_type?: string | null;
  license?: string | null;
  language?: string | null;
  tags?: string[];
  owner_id?: string | null;
  owner_username?: string | null;
  parameter_count?: number | null;
  parameters_count?: number | null;
  downloads_count?: number | null;
  likes_count?: number | null;
  created_at: string;
  updated_at?: string;
  versions?: ModelVersion[];
}

export interface ModelCreatePayload {
  project_id?: string;
  name: string;
  description?: string;
  model_card?: string;
  framework: string;
  architecture_family: string;
  architecture_class?: string | null;
  model_variant?: string | null;
  runtime_engine?: string | null;
  model_format?: string | null;
  architecture?: string;
  parameter_count?: number | null;
  task_type?: string;
  license?: string;
  language?: string;
  tags?: string[];
}

export interface ModelUpdatePayload {
  name?: string;
  description?: string;
  model_card?: string | null;
  framework?: string;
  architecture_family?: string;
  architecture_class?: string | null;
  model_variant?: string | null;
  runtime_engine?: string | null;
  model_format?: string | null;
  parameter_count?: number | null;
  architecture?: string;
  updated_at?: string;
}

export interface ModelVersionCreatePayload {
  version_tag: string;
  storage_uri?: string;
  weights_checksum_sha256?: string;
  parameters_count?: number;
  size_bytes?: number;
  metadata?: Record<string, unknown>;
  bucket?: string;
  key?: string;
  storage_provider?: string;
  training_run_id?: string | null;
  base_model_version_id?: string | null;
  quantization?: string | null;
}

export interface LineageNode {
  id: string;
  label: string;
  category:
    | 'dataset_version'
    | 'training_run'
    | 'model_version'
    | 'evaluation'
    | 'approval'
    | 'deployment'
    | 'source_code';
  metadata: Record<string, unknown>;
}

export interface LineageEdge {
  source_id: string;
  target_id: string;
  relation_type: string;
}

export interface LineageGraphResponse {
  root_id: string;
  nodes: LineageNode[];
  edges: LineageEdge[];
}

export interface CatalogStats {
  totalModels: number;
  totalVersions: number;
  deployedModels: number;
  inGovernance: number;
}

// ---------------------------------------------------------------------------
// Dataset & lakeFS Domain Types (FR-002, DESIGN Section 2)
// ---------------------------------------------------------------------------

export type DatasetLifecycleState =
  | 'REGISTERED'
  | 'VERSIONED'
  | 'VALIDATED'
  | 'APPROVED'
  | 'AVAILABLE'
  | 'DEPRECATED'
  | 'ARCHIVED';

export interface LakeFSBranch {
  name: string;
  commit_id: string;
  is_default?: boolean;
  creation_date?: string;
}

export interface LakeFSCommit {
  id: string;
  committer: string;
  message: string;
  creation_date: string;
  version_tag?: string;
  parents: string[];
  metadata?: Record<string, unknown>;
}

export interface LakeFSObject {
  path: string;
  physical_address: string;
  checksum: string;
  size_bytes: number;
  mtime: string;
  content_type?: string;
}

export interface DatasetSchemaField {
  name: string;
  type: string;
  nullable: boolean;
  description: string;
  sample_value?: string;
}

export interface DatasetVersion {
  id: string;
  dataset_id: string;
  version_tag: string;
  storage_uri: string;
  checksum_sha256: string;
  size_bytes: number;
  record_count?: number | null;
  source_model_version_id?: string | null;
  generation_run_id?: string | null;
  lakefs_repo?: string | null;
  lakefs_branch?: string | null;
  lakefs_commit_id?: string | null;
  commit_message?: string | null;
  committer?: string | null;
  lifecycle_state: DatasetLifecycleState;
  is_frozen: boolean;
  metadata?: Record<string, unknown>;
  schema_fields?: DatasetSchemaField[];
  objects?: LakeFSObject[];
  created_by?: string | null;
  created_at: string;
}

export interface Dataset {
  id: string;
  project_id: string;
  name: string;
  description?: string | null;
  format: string;
  modality?: string | null;
  dataset_type?: string | null;
  language?: string | null;
  license?: string | null;
  task_type?: string | null;
  tags?: string[];
  lakefs_repo?: string;
  default_branch?: string;
  created_by?: string | null;
  downloads_count?: number | null;
  likes_count?: number | null;
  samples_count?: number | null;
  created_at: string;
  updated_at?: string;
  versions?: DatasetVersion[];
}

export interface DatasetCreatePayload {
  project_id?: string;
  name: string;
  description?: string;
  format: string;
  modality?: string;
  dataset_type?: string;
  language?: string;
  license?: string;
  task_type?: string;
  tags?: string[];
  lakefs_repo?: string;
}

export interface DatasetVersionCreatePayload {
  version_tag: string;
  storage_uri: string;
  checksum_sha256: string;
  size_bytes: number;
  record_count?: number;
  source_model_version_id?: string | null;
  generation_run_id?: string | null;
  lakefs_repo?: string;
  lakefs_branch?: string;
  lakefs_commit_id?: string;
  commit_message?: string;
  metadata?: Record<string, unknown>;
}

export interface DatasetVersionLakeFSCreatePayload {
  lakefs_repo?: string;
  lakefs_branch: string;
  lakefs_commit_id: string;
  version_tag: string;
  description?: string;
  checksum_sha256?: string;
  record_count?: number;
  size_bytes?: number;
  source_model_version_id?: string | null;
  generation_run_id?: string | null;
  metadata?: Record<string, unknown>;
}

export interface PresignedUploadRequest {
  filename: string;
  version_tag: string;
  file_size?: number;
  content_type?: string;
}

export interface PresignedUploadResponse {
  upload_url: string;
  s3_key: string;
  storage_uri: string;
  expires_in: number;
}

export interface PresignedDownloadResponse {
  download_url: string;
  storage_uri: string;
  filename: string;
  expires_in: number;
}

export interface DatasetPreviewResponse {
  dataset_version_id: string;
  total_records_previewed: number;
  format: string;
  columns: string[];
  records: Record<string, unknown>[];
}

export interface LakeFSCreateBranchPayload {
  name: string;
  source_branch: string;
}

export interface LakeFSObjectItem {
  path: string;
  path_type: string;
  physical_address: string;
  size_bytes: number;
  mtime: number;
  checksum: string;
  content_type: string;
}

export interface LakeFSDiffItem {
  path: string;
  path_type: string;
  type: 'added' | 'removed' | 'changed' | 'conflict';
  size_bytes: number;
}

export interface LakeFSCommitAndVersionPayload {
  branch: string;
  commit_message: string;
  version_tag: string;
  record_count?: number;
  custom_metadata?: Record<string, unknown>;
}

export interface DatasetStats {
  totalDatasets: number;
  totalVersions: number;
  totalRecords: number;
  availableDatasets: number;
}

// ---------------------------------------------------------------------------
// Training Run & MLflow Domain Types (FR-003, FR-004, DESIGN Section 3)
// ---------------------------------------------------------------------------

export type RunStatus = 'PENDING' | 'RUNNING' | 'COMPLETED' | 'FAILED' | 'KILLED';

export interface MetricPoint {
  step: number;
  loss: number;
  val_loss?: number;
  val_perplexity?: number;
  accuracy?: number;
  val_accuracy?: number;
  learning_rate?: number;
  tokens_per_sec?: number;
  timestamp?: number;
}

export interface TrainingRun {
  id: string;
  experiment_id: string;
  run_name: string;
  mlflow_run_id?: string | null;
  dataset_version_id?: string | null;
  dataset_name?: string;
  dataset_version_tag?: string;
  base_model_version_id?: string | null;
  base_model_name?: string;
  git_repo_url: string;
  git_commit_hash: string;
  git_branch?: string | null;
  training_config: Record<string, unknown>;
  hyperparameters: Record<string, unknown>;
  metrics: {
    history?: MetricPoint[];
    current_loss?: number;
    best_loss?: number;
    val_loss?: number;
    current_accuracy?: number;
    best_accuracy?: number;
    val_accuracy?: number;
    tokens_per_sec?: number;
    current_step?: number;
    total_steps?: number;
    [key: string]: unknown;
  };
  hardware_info: {
    gpu_type?: string;
    gpu_count?: number;
    node_count?: number;
    cluster_name?: string;
    gpu_utilization_pct?: number;
    vram_used_gb?: number;
    vram_total_gb?: number;
    power_watts?: number;
    temperature_c?: number;
    [key: string]: unknown;
  };
  environment_info: Record<string, unknown>;
  status: RunStatus;
  started_at?: string | null;
  ended_at?: string | null;
  created_by?: string | null;
  created_at: string;
}

export interface TrainingRunCreatePayload {
  experiment_id?: string;
  run_name: string;
  dataset_version_id?: string;
  base_model_version_id?: string;
  git_repo_url: string;
  git_commit_hash: string;
  git_branch?: string;
  training_config?: Record<string, unknown>;
  hyperparameters?: Record<string, unknown>;
  hardware_info?: Record<string, unknown>;
  environment_info?: Record<string, unknown>;
}

export interface RunMetricLogPayload {
  metrics: Record<string, number>;
  step?: number;
  timestamp?: number;
}

export interface RunStatusUpdatePayload {
  status: RunStatus;
  reason?: string;
}

export interface RunStats {
  totalRuns: number;
  activeRunning: number;
  completedRuns: number;
  failedRuns: number;
  totalGpuHours: number;
}

// ---------------------------------------------------------------------------
// Model Governance, Quality Gate & Approval Types (FR-005, FR-006, FR-007)
// ---------------------------------------------------------------------------

export type ApprovalDecision = 'PENDING' | 'APPROVED' | 'REJECTED';

export type EvaluationStatus = 'PASSED' | 'FAILED' | 'ERROR';

export interface Evaluation {
  id: string;
  model_version_id: string;
  eval_dataset_version_id: string;
  dataset_name?: string;
  dataset_version_tag?: string;
  evaluator_id: string;
  evaluator_name?: string;
  eval_type: string;
  metrics: Record<string, number | string | boolean>;
  thresholds: Record<string, number | { min?: number; max?: number }>;
  status: EvaluationStatus;
  report_artifact_uri?: string | null;
  created_at: string;
}

export interface Approval {
  id: string;
  model_version_id: string;
  model_id?: string;
  model_name?: string;
  version_tag?: string;
  framework?: string;
  task?: string;
  project_id?: string;
  project_name?: string;
  current_lifecycle_state?: ModelLifecycleState;
  requested_by: string;
  requested_by_name?: string;
  approver_id?: string | null;
  approver_name?: string | null;
  decision: ApprovalDecision;
  decision_notes?: string | null;
  decided_at?: string | null;
  created_at: string;
  evaluations?: Evaluation[];
}

export interface Promotion {
  id: string;
  model_version_id: string;
  model_name?: string;
  version_tag?: string;
  from_stage: ModelLifecycleState;
  to_stage: ModelLifecycleState;
  promoted_by: string;
  promoted_by_name?: string;
  notes?: string | null;
  promoted_at: string;
}

export interface ApprovalRequestPayload {
  model_version_id: string;
  notes?: string;
  model_name?: string;
  version_tag?: string;
}

export interface ApprovalDecisionPayload {
  decision: ApprovalDecision;
  notes: string;
}

export interface PromotionPayload {
  to_stage: ModelLifecycleState;
  notes?: string;
}

export interface EvaluationCreatePayload {
  model_version_id: string;
  eval_dataset_version_id: string;
  eval_type: string;
  metrics: Record<string, unknown>;
  thresholds?: Record<string, unknown>;
  report_artifact_uri?: string;
}

export interface ApprovalStats {
  pendingReviews: number;
  approvedModels: number;
  rejectedModels: number;
  productionPromotions: number;
}

// ---------------------------------------------------------------------------
// Audit Trail Domain Types (T-042, Append-Only Cryptographic Log)
// ---------------------------------------------------------------------------

export type AuditAction =
  | 'LOGIN'
  | 'CREATE'
  | 'UPDATE'
  | 'DELETE_REQUEST'
  | 'APPROVE'
  | 'REJECT'
  | 'PROMOTE'
  | 'PUBLISH'
  | 'DEPLOY'
  | 'PERMISSION_CHANGE';

export interface AuditEvent {
  id: number;
  event_timestamp: string;
  action: AuditAction;
  user_id?: string | null;
  user_name?: string | null;
  team_id?: string | null;
  team_name?: string | null;
  resource_type: string;
  resource_id: string;
  request_ip?: string | null;
  user_agent?: string | null;
  details?: Record<string, unknown>;
  tamper_hash?: string;
  chain_verified?: boolean;
}

export interface AuditStats {
  totalEvents: number;
  securityMutations: number;
  approvalsRecorded: number;
  tamperProofChainValid: boolean;
}


// ---------------------------------------------------------------------------
// User Profile & Account Management Domain Types (T-070)
// ---------------------------------------------------------------------------

export interface UserProfile {
  id: string;
  username: string;
  email: string;
  full_name: string;
  avatar_url?: string | null;
  team: string;
  role: string;
  status: string;
  last_login?: string | null;
  created_at: string;
  auth_provider: string;
  is_idp_managed: boolean;
}

export interface UserProfileUpdatePayload {
  full_name?: string;
  avatar_url?: string;
}

export interface UserPermissions {
  team: string;
  role: string;
  projects: string[];
  permissions: Record<string, string>;
}

export interface UserActivity {
  id: number;
  timestamp: string;
  action: string;
  resource_type: string;
  resource_id: string;
  description: string;
  details?: Record<string, unknown>;
}

export interface UserSessionItem {
  id: string;
  client_device: string;
  ip_address_approx?: string | null;
  created_at: string;
  last_active_at: string;
  is_current: boolean;
}

export interface ApiTokenItem {
  id: string;
  name: string;
  token_prefix: string;
  created_at: string;
  expires_at: string;
  last_used_at?: string | null;
  is_revoked: boolean;
  scopes: string[];
}

export interface ApiTokenCreatePayload {
  name: string;
  expires_in_days: number;
  scopes?: string[];
}

export interface ApiTokenCreateResult {
  id: string;
  name: string;
  token: string;
  token_prefix: string;
  created_at: string;
  expires_at: string;
  scopes: string[];
}

export interface NotificationPreferences {
  training_completed: boolean;
  training_failed: boolean;
  evaluation_completed: boolean;
  model_approval_requested: boolean;
  model_approved: boolean;
  model_rejected: boolean;
  model_deployment_completed: boolean;
  model_deployment_failed: boolean;
  updated_at?: string | null;
}

// ---------------------------------------------------------------------------
// User Management & Administration Types
// ---------------------------------------------------------------------------

export interface UserAdminItem {
  id: string;
  username: string;
  email: string;
  full_name: string;
  role: string;
  status: string;
  is_active: boolean;
  auth_provider: string;
  last_login_at?: string | null;
  created_at: string;
  updated_at?: string | null;
}

export interface UserAdminCreatePayload {
  username: string;
  email: string;
  full_name: string;
  password: string;
  role?: string;
  status?: string;
  is_active?: boolean;
}

export interface UserAdminUpdatePayload {
  email?: string;
  full_name?: string;
  role?: string;
  status?: string;
  is_active?: boolean;
  password?: string;
}

export interface UserAdminListResponse {
  items: UserAdminItem[];
  total: number;
  offset: number;
  limit: number;
}

// ---------------------------------------------------------------------------
// Dynamic Roles & Permissions Types
// ---------------------------------------------------------------------------

export interface PermissionDescriptorItem {
  action: string;
  label: string;
  category: string;
  description: string;
}

export interface RoleItem {
  id: string;
  name: string;
  display_name: string;
  description: string;
  is_system: boolean;
  permissions: string[];
  users_count: number;
  created_at: string;
  updated_at?: string | null;
}

export interface RoleCreatePayload {
  name: string;
  display_name: string;
  description?: string;
  permissions: string[];
}

export interface RoleUpdatePayload {
  display_name?: string;
  description?: string;
  permissions?: string[];
}

// ---------------------------------------------------------------------------
// Storage Browser Types
// ---------------------------------------------------------------------------

export interface StorageBucketItem {
  name: string;
  creation_date?: string | null;
}

export interface StorageObjectItem {
  key: string;
  name: string;
  is_directory?: boolean;
  is_prefix?: boolean;
  size_bytes: number;
  last_modified?: string | null;
  etag?: string | null;
}

export interface StorageObjectMetadata {
  bucket: string;
  key: string;
  size_bytes: number;
  last_modified?: string | null;
  content_type?: string | null;
  etag?: string | null;
  storage_uri: string;
}

// ---------------------------------------------------------------------------
// Team and Project Governance Boundary Types
// ---------------------------------------------------------------------------

export interface Team {
  id: string;
  name: string;
  description?: string | null;
  created_at: string;
  updated_at?: string | null;
}

export interface Project {
  id: string;
  team_id: string;
  name: string;
  description?: string | null;
  created_by?: string;
  created_at: string;
  updated_at?: string | null;
  team_name?: string;
}

export interface ProjectCreatePayload {
  team_id: string;
  name: string;
  description?: string;
}

export interface ProjectUpdatePayload {
  name?: string;
  description?: string | null;
  team_id?: string;
}

export type ProjectPermission = 'viewer' | 'contributor' | 'admin';

export interface ProjectShare {
  project_id: string;
  team_id: string;
  team_name?: string | null;
  permission: ProjectPermission;
  granted_by?: string | null;
  created_at: string;
  updated_at?: string | null;
}

export interface ProjectShareCreatePayload {
  team_id: string;
  permission?: ProjectPermission;
}

export interface ProjectShareUpdatePayload {
  permission: ProjectPermission;
}

export interface TeamCreatePayload {
  name: string;
  description?: string;
}

export interface TeamUpdatePayload {
  name?: string;
  description?: string | null;
}

export interface TeamMember {
  team_id: string;
  user_id: string;
  role: string;
  joined_at: string;
  username?: string | null;
  full_name?: string | null;
  email?: string | null;
}

// ---------------------------------------------------------------------------
// Taxonomy & Task Types Domain Types
// ---------------------------------------------------------------------------

export interface TaskTypeItem {
  id: string;
  slug: string;
  name: string;
  category: string;
  description: string;
  icon_type: string;
  is_builtin: boolean;
  is_active: boolean;
  sort_order: number;
  created_at: string;
  updated_at: string;
}

export interface TaskTypeCreatePayload {
  slug: string;
  name: string;
  category: string;
  description?: string;
  icon_type?: string;
  sort_order?: number;
  is_active?: boolean;
}

export interface TaskTypeUpdatePayload {
  name?: string;
  category?: string;
  description?: string;
  icon_type?: string;
  sort_order?: number;
  is_active?: boolean;
}

export interface ArchitectureFamilyItem {
  id: string;
  slug: string;
  name: string;
  category: string;
  description: string;
  default_framework: string;
  supported_tasks: string[];
  architecture_classes: string[];
  is_builtin: boolean;
  is_active: boolean;
  sort_order: number;
  created_at: string;
  updated_at: string;
}

export interface ArchitectureFamilyCreatePayload {
  slug: string;
  name: string;
  category?: string;
  description?: string;
  default_framework?: string;
  supported_tasks?: string[];
  architecture_classes?: string[];
  sort_order?: number;
  is_active?: boolean;
}

export interface ArchitectureFamilyUpdatePayload {
  name?: string;
  category?: string;
  description?: string;
  default_framework?: string;
  supported_tasks?: string[];
  architecture_classes?: string[];
  sort_order?: number;
  is_active?: boolean;
}

export interface TaxonomyCategoryItem {
  id: string;
  slug: string;
  name: string;
  description: string;
  color: string;
  bg_color: string;
  icon_type: string;
  is_builtin: boolean;
  is_active: boolean;
  sort_order: number;
  created_at: string;
  updated_at: string;
}

export interface TaxonomyCategoryCreatePayload {
  slug: string;
  name: string;
  description?: string;
  color?: string;
  bg_color?: string;
  icon_type?: string;
  sort_order?: number;
  is_active?: boolean;
}

export interface TaxonomyCategoryUpdatePayload {
  name?: string;
  description?: string;
  color?: string;
  bg_color?: string;
  icon_type?: string;
  sort_order?: number;
  is_active?: boolean;
}

export interface FrameworkTaxonomyItem {
  id: string;
  slug: string;
  name: string;
  description: string;
  website_url: string;
  color: string;
  icon_type: string;
  is_builtin: boolean;
  is_active: boolean;
  sort_order: number;
  created_at: string;
  updated_at: string;
}

export interface FrameworkTaxonomyCreatePayload {
  slug: string;
  name: string;
  description?: string;
  website_url?: string;
  color?: string;
  icon_type?: string;
  sort_order?: number;
  is_active?: boolean;
}

export interface FrameworkTaxonomyUpdatePayload {
  name?: string;
  description?: string;
  website_url?: string;
  color?: string;
  icon_type?: string;
  sort_order?: number;
  is_active?: boolean;
}

export interface ModelCardMediaItem {
  id: string;
  model_id: string;
  original_filename: string;
  content_type: string;
  size_bytes?: number | null;
  sha256?: string | null;
  width?: number | null;
  height?: number | null;
  uploaded_by?: string | null;
  created_at: string;
  state: 'UPLOADING' | 'READY' | 'FAILED' | 'DELETE_PENDING' | 'DELETED';
  in_use: boolean;
  content_path: string;
  markdown: string;
}

export interface ModelCardMediaCapabilities {
  can_upload: boolean;
  can_delete: boolean;
  can_edit_card: boolean;
}

export interface ModelCardMediaLimits {
  max_file_size_bytes: number;
  max_width_or_height: number;
  max_total_pixels: number;
  max_media_per_model: number;
  max_stored_bytes_per_model: number;
  gallery_page_size: number;
}

export interface ModelCardMediaQuota {
  active_items: number;
  total_bytes: number;
}

export interface ModelCardMediaListResponse {
  items: ModelCardMediaItem[];
  next_cursor?: string | null;
  capabilities: ModelCardMediaCapabilities;
  limits: ModelCardMediaLimits;
  quota: ModelCardMediaQuota;
}

