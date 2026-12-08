# Model Card Media — Requirements

Date: 2026-09-23
Status: Specification for implementation; not implemented or verified
Companions: [Design](DESIGN.md), [Tasks](TASKS.md)

## 1. Purpose and scope

Provide governed image attachments for Model Cards: RustFS stores image bytes,
PostgreSQL stores media metadata, and Platform API authenticates and authorizes
every image operation. Users upload through file selection, drag and drop, or
clipboard paste, insert Markdown automatically, and manage images in a gallery.

This feature extends the existing Model Card editor and image upload prototype.
It does not replace the model registry, RustFS adapter, identity provider, or
project/team sharing model. Root REQUIREMENTS.md, DESIGN.md, TESTS.md and
AGENT_RULES.md remain applicable. This specification deliberately requires
strict authentication for media and Model Card writes, despite current development
fallback behavior. No application changes are made by these documents.

### Explicit product decisions

- Media belongs to one Model, matching the current `Model.model_card` field.
- Gallery reuse is within the same Model, across edits of its card. Cross-model
  sharing and an organization-wide media library are out of scope.
- Cards are currently model-level mutable documentation, not versioned release
  artifacts. Do not claim that this feature adds historical card snapshots.
- Support static PNG, JPEG and WebP. SVG, GIF, animated WebP/PNG, documents and
  video are out of scope for new uploads. Legacy files require migration review.
- Do not automatically delete successful uploads when a draft is cancelled.
  They remain available as unused gallery assets until explicitly deleted.
- No Base64/data URLs, public object URLs, presigned S3 access, external image
  embedding, or image URL import in this feature.
- UI labels, errors, tooltips and logs must be English. User filenames and authored
  content may contain Unicode; escape them correctly.

## 2. Functional requirements

| ID | Requirement |
| --- | --- |
| MCM-R01 | Store bytes exclusively in the configured private RustFS `platform-artifacts` bucket. Store a generated object key and bucket separately in PostgreSQL; never store an HTTP storage URL or binary payload there. |
| MCM-R02 | Persist media UUID, model FK, original filename, canonical MIME, byte count, SHA-256, dimensions, uploader FK, timestamps, storage locator and lifecycle state. Hash and size describe the exact stored bytes. |
| MCM-R03 | Upload, list, metadata, content, delete and legacy routes require explicit valid authentication and resource authorization. No anonymous/default-user/UUID-header fallback for these operations or Model Card writes. |
| MCM-R04 | View permission follows parent Model/project access. Mutation additionally requires Model Card edit permission and writable project membership/share. An uploader does not retain access after losing project access. |
| MCM-R05 | Receive one file per multipart request through Platform API. Enforce byte limits while reading, decode and validate content server-side, derive type from content, and reject mismatches and malformed images. Browser checks are advisory. |
| MCM-R06 | Return a media ID and generated relative Platform API path. Insert `![alt](/api/v1/models/{model_id}/media/{media_id}/content)` into Markdown. Do not persist API paths as media table columns. |
| MCM-R07 | File picker, drop and paste use a shared upload queue with per-file pending/success/error/cancel states. Preserve text, selection, upload order, and unrelated edits. Never insert a broken permanent link for a failed upload. |
| MCM-R08 | Persist only completed canonical media references. Disable save while uploads are unresolved; backend independently rejects pending markers, invalid image sources, non-ready/deleted media and references to another Model. |
| MCM-R09 | Preview and read view fetch image bytes with credentials via Platform API, then display temporary browser Blob URLs. Blob URLs are never persisted and are revoked when no longer used. |
| MCM-R10 | Provide a paginated, model-scoped Media Gallery with preview, filename, type, size, dimensions, uploader, upload time, SHA-256, and saved-card usage. Support filename search, used/unused filtering, insert/reuse, copy Markdown and confirmed deletion. |
| MCM-R11 | Deletion of media referenced by the saved card returns conflict. Removing Markdown does not delete the image. Removing all saved references enables explicit deletion. UI also blocks deleting media referenced by its current unsaved draft. |
| MCM-R12 | Saving a card and updating its media-reference index is atomic. Deletion and card save must serialize to prevent a successfully saved card from referring to deleted media. Concurrent stale saves fail without overwriting edits. |
| MCM-R13 | Upload and deletion recover from partial database/storage failures. Pending deletions deny access immediately and retry physical deletion durably. Never report a failed upload as READY. |
| MCM-R14 | Audit successful upload, card reference changes and deletion request/completion; record actor and media/model IDs. Failed operations produce bounded diagnostic records without tokens or file content. |
| MCM-R15 | Existing images and card links have an inventory, dry-run migration, explicit exception report and protected compatibility route. No silent deletion, trust of MIME headers, external download or permanent anonymous legacy route. |
| MCM-R16 | Generic storage endpoints cannot bypass these controls or return presigned URLs for the reserved media namespaces. Bucket listing, prefix listing, read, write, metadata, signing and delete paths are included. |

## 3. Limits and security behavior

Defaults, exposed through application settings and returned as effective upload
limits to the editor:

| Setting | Default |
| --- | --- |
| Maximum file size | 10 MiB (10,485,760 bytes) |
| Maximum width or height | 12,000 pixels |
| Maximum total pixels | 40,000,000 |
| Active media per Model | 200 |
| Stored/reserved media bytes per Model | 500 MiB |
| Gallery page size | 24, maximum 100 |
| Concurrent browser uploads | 2 |
| Maximum files queued per selection/drop/paste | 10 |

Quotas include uploads in progress and deletion-pending files until bytes are
removed. Reserve quota atomically to prevent concurrent bypass. Reject unsupported
types with 415, oversize uploads with 413, invalid image data/references with 422,
quota/conflict/in-use operations with 409, absent/invalid credentials with 401,
and insufficient mutation rights on an accessible Model with 403. Return 404 for
unknown or inaccessible Models/media to avoid disclosing their existence.
Use the existing problem-details error envelope and stable machine-readable codes.

Reject decompression bombs, animated files, path traversal and spoofed content
types. Retain validated original bytes; v1 does not re-encode or strip EXIF.
Do not expose storage credentials, locators, tokens or presigned links to clients.
No inline raw HTML image bypass and no automatic network image fetches.

## 4. Acceptance scenarios

1. Each of picker, drop and Ctrl+V uploads an image, inserts a canonical reference,
   saves the card, and displays it after reload for an authorized reader.
2. PostgreSQL contains metadata only; RustFS contains matching bytes and SHA-256;
   requests visible in browser networking go to Platform API, never RustFS.
3. A reader sees the card/gallery but cannot upload/delete/save. An unrelated
   engineer, revoked member, invalid token and anonymous caller cannot read bytes
   through either new, legacy or generic storage endpoints.
4. The gallery reuses an existing image without another upload or storage object.
   Filenames containing Unicode and Markdown metacharacters cannot inject markup.
5. Parallel uploads finishing out of order preserve insertion order and edits;
   cancellation, navigation, repeated filenames and partial failures do not corrupt
   Markdown or leak Blob URLs into saved content.
6. Saving a reference concurrently with deleting its image produces one valid
   outcome: save wins and delete conflicts, or delete wins and save fails.
7. A referenced image cannot be deleted. An unused image becomes unavailable on
   deletion request even if RustFS is temporarily down, and is eventually purged.
8. Model Card changes made via any API path obey the same validation and reference
   synchronization, including create/import paths that accept `model_card`.
9. Restoring metadata and media from backup preserves API references; migration
   reruns create no duplicate assets and unresolved legacy files are reported.
10. No runtime Internet connection or new external service is required.

## 5. Non-goals

Image editing, crop/compression tools, thumbnails stored as separate objects,
cross-model deduplication, public sharing, CDN, arbitrary file attachments,
historical card versioning and model-serving changes are excluded. Lazy loading
and bounded concurrent fetches suffice for initial gallery previews.
