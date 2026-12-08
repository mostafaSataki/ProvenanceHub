# Model Card Media — Design

Date: 2026-09-23
Status: Proposed implementation contract
Companions: [Requirements](REQUIREMENTS.md), [Tasks](TASKS.md)

## 1. Observed baseline

Inspection includes uncommitted work present on 2026-09-23. Preserve it and inspect
the current diff before implementation; do not reset or replace existing files.

- `services/web_ui/src/components/ModelCardTab.tsx` already has file input, paste,
  drop and image insertion, plus `updated_at` conflict handling.
- `MarkdownRenderer.tsx` uses react-markdown, GFM and sanitization. Its image
  component currently renders ordinary `img src` paths.
- `services/platform_api/src/api/v1/models.py` exposes upload and legacy image
  reads under `/models/{id}/card-images`. The observed read route has no current-user
  dependency and sends `Cache-Control: public`.
- `ModelService.upload_card_image` stores objects at
  `models/{model_id}/card-images/{filename}` without a media metadata record.
  Validation currently trusts MIME and reads the entire file before checking size.
- `api/deps.py:get_current_user` can select a default user when credentials are
  absent and accepts user UUIDs. This is insufficient for private media.
- `api.ts:authFetch` can retry a 401 read without authentication. Do not use this
  behavior for media. There is also mock fallback infrastructure: media must fail
  explicitly instead of presenting fake successful persistence.
- Model access and update methods currently mix role and membership checks.
  `ProjectShare.permission` exists; VIEWER shares must never authorize mutation.

## 2. Components and boundaries

```text
ModelCardTab / MediaGallery / AuthenticatedMediaImage
    | multipart, JSON or authenticated binary fetch
    v
Platform API -> strict identity -> parent Model permission
    |
    +-> ModelCardMediaService -> PostgreSQL (metadata, references, audit)
    |
    +-> existing StorageService -> private RustFS objects
```

Add a focused media router, schemas, service and repository rather than growing
image-specific logic in ModelService. ModelService delegates card validation and
reference synchronization to the new service within its existing transaction.
Reuse the storage adapter and existing audit infrastructure.

Storage layout:

```text
bucket: settings.S3_BUCKET_PLATFORM_ARTIFACTS
key: model-card-media/{model_uuid}/{media_uuid}/original.{detected_extension}
```

Original filenames never determine keys. PostgreSQL stores `bucket` and
`object_key`, not `http(s)://`, `s3://`, an endpoint hostname or API URL. Only the
server constructs keys and resolves object locations from authorized media rows.

## 3. Database contract

### `model_card_media`

| Column | Type / constraint |
| --- | --- |
| id | UUID primary key, server generated |
| model_id | UUID FK models.id, RESTRICT |
| uploaded_by | UUID FK users.id, RESTRICT; immutable uploader/owner |
| original_filename | Unicode string, max 255 characters, no control characters |
| content_type | validated image/png, image/jpeg or image/webp |
| size_bytes | positive bigint; nullable only before validation succeeds |
| sha256 | lowercase 64-character hex; nullable only before validation succeeds |
| width, height | positive integers; nullable only before validation succeeds |
| storage_provider | constrained to rustfs |
| bucket, object_key | non-null strings, unique pair |
| state | UPLOADING, READY, FAILED, DELETE_PENDING, DELETED |
| reserved_bytes | non-negative bigint; quota reservation during upload |
| created_at, updated_at | UTC timestamps |
| deleted_at, deleted_by | nullable UTC timestamp / users FK RESTRICT |
| upload_expires_at | nullable UTC lease expiry for stale upload recovery |
| retry_count, next_retry_at, last_error_code | durable cleanup bookkeeping; no secrets |

READY rows must have complete validated content metadata. Bytes and content
metadata of a READY media item are immutable; replacement creates a new UUID.
Index `(model_id, state, created_at, id)` and `(state, next_retry_at)`; add a
non-unique `(model_id, sha256)` index. Do not deduplicate globally or expose that
another project owns identical bytes. All FK deletion policies are explicit;
parent Model deletion must fail while retained media rows exist, not cascade away
storage metadata. No automated parent deletion workflow is added in v1.

### `model_card_media_references`

One row per distinct media ID referenced by the currently saved card:
`model_id`, `media_id`, `created_at`; primary key `(model_id, media_id)`.
Use a composite FK to a unique `(model_id, id)` pair on media to enforce same-Model
references. FK deletions RESTRICT. References describe current saved content,
not unsaved tabs. Gallery `in_use` is derived from this table, never client input.

### `model_card_media_legacy_aliases`

`model_id`, exact `legacy_filename`, `media_id`; unique `(model_id, legacy_filename)`
and same-Model composite FK. Populated only by migration. This maps old routes to
authorized metadata; never reconstruct arbitrary object keys from request paths.

## 4. Authorization and rendering

Introduce an explicit-credential dependency using existing JWT/API-token validation.
For this feature accept only valid Bearer JWT or personal API token, with active
user checks, expiration and revocation. Do not accept raw UUID identities,
`X-User-ID`, query tokens or anonymous development fallback. Enforce this on all
new media routes, legacy reads/uploads and every route writing Model Card text.
Avoid a global authentication rewrite; share the strict primitive where needed.

Centralize `can_view_model` and `can_edit_model_card` for this feature and existing
card update behavior. Preserve authorized ADMIN and AUDITOR read access. ADMIN
may mutate. Non-admin mutation requires the existing card editor role
(ML_ENGINEER), plus membership in the owning team or a writable project share.
PLATFORM_ENGINEER is not implicitly granted editing by the old upload route.
Inspect actual project permission enum values and use their existing meanings;
VIEWER share is read-only. Return effective `can_upload`, `can_delete` and
`can_edit_card` capabilities so the UI does not guess from global role strings.
Deleting an unused image is allowed to authorized card editors, not only its
uploader; uploader identity remains attribution, not a private ACL.

Check permissions before storage calls and before returning even metadata.
Apply the same policy to compatibility routes. Generic storage routes must deny
direct operations on the new prefix and the legacy card-images namespace, even
for application administrators; administrators use media endpoints. Root/broad
listings must filter these objects too. Internal operator backup access is separate
from browser/API access. No anonymous bucket policy, browser RustFS credentials,
static object mount, S3 redirect or presigning escape hatch.

The browser cannot attach a Bearer header through an ordinary `img src`. Add
`AuthenticatedMediaImage`: validate the canonical route against the current model,
fetch through the strict media API client, read `Response.blob()`, then create
`URL.createObjectURL(blob)` solely for rendering. Abort and revoke on unmount,
source change, logout or identity change. Use lazy loading and bounded fetch
concurrency. Do not persist or share Blob caches between user sessions. Already
delivered bytes cannot be recalled; access revocation takes effect on future
requests, and logout clears displayed media.

Serve validated MIME with `X-Content-Type-Options: nosniff`,
`Cache-Control: private, no-store`, `Vary: Authorization`, safe inline filename and
Content-Length. Do not support conditional 304/public caching in v1. Close upstream
streams on success, exception and client disconnect. Resolve missing objects before
sending 200; a READY row with a missing object is a 503 integrity/storage incident,
not an empty successful image. A later streaming failure terminates the response
and is logged. Offload blocking adapter/decoder work from the async event loop.

## 5. API contract

Base: `/api/v1/models/{model_id}`. All routes require strict authentication.

| Method and path | Result |
| --- | --- |
| GET `/media` | Paginated READY media and effective capabilities/limits |
| POST `/media` | One multipart `file`; 201 with READY media metadata |
| GET `/media/{media_id}` | Authorized READY metadata |
| GET `/media/{media_id}/content` | Authorized binary stream |
| DELETE `/media/{media_id}` | 202, `{id, state: "DELETE_PENDING"}`; 409 if in use |
| PATCH `/api/v1/models/{model_id}` | Existing update API; strict auth and transactional media validation when card supplied |

List parameters: `limit` (default 24, max 100), opaque `cursor`, `search` (filename,
max 128 chars), `usage=all|used|unused`. Stable descending `(created_at,id)` order;
return `items`, `next_cursor`, `capabilities`, `limits`. No object-store listing
per gallery request. Queries must be scoped before search/pagination.

Metadata response fields: `id`, `model_id`, `original_filename`, `content_type`,
`size_bytes`, `sha256`, `width`, `height`, `uploaded_by` (id/display name),
`created_at`, `state`, `in_use`, generated `content_path`, generated
`markdown` with escaped filename-derived alt. Do not return bucket/object_key.
The client may replace alt text with authored text.

Deleted/failed/pending content and metadata return 404. Repeated DELETE of an
authorized DELETE_PENDING item returns 202, and of a DELETED tombstone returns 204.
Unknown media returns 404. Error codes include `MEDIA_IN_USE`, `MEDIA_NOT_READY`,
`INVALID_MEDIA_REFERENCE`, `MEDIA_QUOTA_EXCEEDED`, `MODEL_CARD_CONFLICT` and
`MEDIA_STORAGE_UNAVAILABLE`, using the existing problem-details shape.

## 6. Upload consistency

1. Authenticate, authorize, sanitize display filename; begin short transaction,
   lock parent Model row and reserve one slot plus maximum file size against quotas.
   Insert UPLOADING with generated key and lease, then commit. Be conservative:
   reject if the maximum reservation cannot fit. No S3 work while holding DB locks.
2. Stream multipart content to a bounded temporary spool; count bytes and compute
   SHA-256. Enforce limit without trusting Content-Length and configure bounded
   multipart parsing/proxy body limits (allow multipart overhead). Limit temp disk
   use and request duration. Verify full decode, actual format, frames, dimensions
   and pixels with a maintained local decoder. MIME aliases such as image/jpg
   normalize to image/jpeg; MIME/extension disagreement is rejected.
3. Upload validated original bytes through StorageService. No partial data is
   readable through the API because the record is not READY.
4. In a new transaction lock Model then media row, recheck authorization, lease
   and state, record exact metadata, replace reservation with actual size and mark
   READY with audit event. Commit before returning 201.
5. On failure, retain a durable FAILED record and clean any possible object;
   release quota only when absence/deletion is confirmed. Close all temp/stream
   handles. A stale UPLOADING record is recovered by the maintenance command.

Define a bounded upload duration shorter than its lease. Recovery must first
claim stale rows transactionally; late upload finalization cannot turn a claimed
FAILED row READY. Retain failed keys for repeat absence checks beyond the maximum
in-flight storage timeout so a late PUT cannot leave an unnoticed object.
Client retry creates a new upload; v1 offers no idempotency key. A lost successful
response may leave a duplicate unused asset, visible and removable in the gallery.

## 7. Markdown save and reference validation

Use a Markdown AST parser compatible with the supported GFM image subset; do not
extract references with regex alone. Handle inline images, reference definitions,
escaped destinations and ignore fenced/inline code examples. Shared fixture cases
must verify frontend/backend interpretation. Raw HTML images are unsupported and
must not render; reject raw image-bearing HTML on save rather than indexing it.
Never fetch a URL while validating Markdown.

Allow only the exact canonical media route for the same Model. Reject data/blob,
external http(s), protocol-relative, file paths, traversal, queries/fragments,
RustFS URLs and other API routes as image sources. Ordinary safe textual links
are unaffected. Render pre-existing unsupported image references as a local warning
without making a request. Legacy alias paths may be normalized to canonical paths
at save only after authorized alias resolution. Newly saved invalid references
return actionable 422; existing cards are not silently rewritten in read requests.

For any write carrying `model_card`, require its existing `updated_at` precondition
(428 if absent on update). In one transaction: lock parent Model row, compare the
current precondition, parse/resolve media, lock media rows in UUID order, require
READY/same Model, update card, replace distinct reference rows, advance timestamp
and audit. Preserve original Markdown formatting except explicit legacy destination
normalization. Apply validation to creation/import too (new Models cannot reference
pre-existing media). Other Model update fields keep their existing contract.

All media mutations use lock order Model -> media rows. Metadata-only media
operations must not change Model.updated_at and spuriously conflict with card edits.
Keep the current maximum Model Card text limit and enforce it on the server too.

## 8. Delete, recovery and retention

DELETE locks the Model then media, checks saved references, and sets DELETE_PENDING
with actor/audit before committing. All reads and new references now fail. Never
silently edit Markdown to make deletion succeed. A background maintenance command
performs object deletion then marks DELETED; object-not-found is success. Retain
metadata tombstones and audit records. A DB failure after object deletion is safe
to retry. A storage failure retains pending state with backoff and diagnostics.

Implement an idempotent CLI (for example `scripts/reconcile_model_card_media.py`)
with dry-run default, explicit `--apply`, bounded batch size and transactionally
claimed work. It recovers stale uploads/failed cleanup and pending deletions.
Run periodically via an existing scheduler or an internal Helm CronJob; also document
manual use for Compose. Do not introduce Redis/Celery as a prerequisite.
Alert/report old pending states and missing READY objects. Never auto-expire unused
READY gallery media; a separate policy would be required.

DB reference checks cover saved cards. Another browser's unsaved draft may contain
a now-deleted item; its save must fail clearly and retain the draft. Removing an
image from a card and saving does not immediately reclaim storage.

## 9. Editor and gallery behavior

Use a common queue for picker, drop and clipboard files. Plain-text paste retains
normal behavior. Image clipboard payload takes precedence when present; do not
fetch images embedded in pasted HTML. Prevent file-drop navigation only for handled
file events and report unsupported files. Reset file input for repeat selection.

Insert unique per-upload placeholders, e.g. `<!-- media-upload:<uuid> -->`, using
the selection captured before opening a picker/gallery. Apply functional state
updates; replace only that exact marker on completion. User edits may delete a
marker: keep the successful asset in the gallery without reinserting it elsewhere.
Never use filename-based replacement or the generic snippet helper's default
`text` selection. Multiple uploads maintain marker order independent of completion.
For drop, use the textarea's active selection, not an unsupported guessed pixel
caret; restore focus. Test this documented behavior.

Save remains disabled while queue items are pending; failed items can be retried
or dismissed, with their markers removed on dismissal. Cancel-edit/model-switch
invalidates the editor session, aborts requests and ignores late callbacks. A
server-completed upload remains unused in the gallery. Prevent state updates from
one Model leaking into another. Respect card length limit after insertion.

Gallery has loading/empty/error states, keyboard navigation, labelled controls and
accessible modal focus management. Lazy previews use the same authenticated image
component. Show `Used in saved card` and `Unused`; locally indicate use in the
current draft. `Insert`/`Copy Markdown` reuse READY assets, and `Delete` requires
confirmation showing the filename. Read-only users may view/copy; mutation controls
follow API capabilities. Refresh after conflicts; do not assume local usage is
authoritative. No storage implementation details in ordinary user-facing flows.

## 10. Migration and rollout

1. Inventory existing card destinations and legacy prefix objects without modifying
   user changes. Record missing, unreferenced, invalid, unsupported and external items.
2. Add schema and protect routes before exposing the gallery. The old upload route
   may delegate to the new service and return `{filename, url: content_path}` during
   compatibility; it must never create another metadata-free object.
3. Provide a rerunnable dry-run/apply migration. Decode/hash valid existing objects,
   register metadata pointing to their existing bucket/key, and create aliases.
   Do not move bytes unnecessarily. Unique locators prevent duplicate imports.
4. The old layout does not encode uploader: use an existing attributable audit actor
   if available; otherwise require an explicitly supplied migration custodian user
   and record that attribution in the migration report/audit. Never guess the uploader.
5. Update card references and reference rows transactionally with preconditions.
   Record before/after card hashes and alias mapping in a protected migration manifest.
   Do not overwrite concurrently edited cards. Block media deletion until reference
   backfill is verified for that Model; simplest rollout keeps deletion disabled
   globally until migration verification succeeds.
6. Legacy aliases proxy authorized content through the same service, without public
   caching. Quarantine unsupported/invalid images logically (no rendering), preserve
   original objects, and report remediation; do not delete them automatically or
   fetch external/data images as part of migration. Report over-quota imports without
   dropping existing files; block further uploads until below quota.
7. Backup includes tables, aliases, references and both object namespaces. Verify a
   restore rehearsal. On application rollback, keep secure media reads and new
   tables: do not roll back to the unauthenticated legacy image endpoint.

## 11. Dependencies and validation boundaries

Inspect installed dependencies before choosing a decoder or Markdown parser. If
missing, a maintained offline-packaged decoder (e.g. Pillow) and AST parser are
implementation dependencies requiring the repository's dependency review, not a
runtime download. Pin/package them through the existing internal build process.
Do not weaken image validation to avoid adding a decoder.

No production GPU or external web research is needed for this feature. Unit tests
cannot prove SQL locking correctness: run save/delete and quota races against real
PostgreSQL, storage tests against disposable RustFS, and browser scenarios with real
authenticated image fetches. The task plan specifies the required evidence.
