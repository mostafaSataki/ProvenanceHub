{{/*
Expand the name of the chart.
*/}}
{{- define "provenance-hub.name" -}}
{{- default .Chart.Name .Values.nameOverride | trunc 63 | trimSuffix "-" }}
{{- end }}

{{/*
Create a default fully qualified app name.
We truncate at 63 chars because some Kubernetes name fields are limited to this (by the DNS naming spec).
*/}}
{{- define "provenance-hub.fullname" -}}
{{- if .Values.fullnameOverride }}
{{- .Values.fullnameOverride | trunc 63 | trimSuffix "-" }}
{{- else }}
{{- $name := default .Chart.Name .Values.nameOverride }}
{{- if contains $name .Release.Name }}
{{- .Release.Name | trunc 63 | trimSuffix "-" }}
{{- else }}
{{- printf "%s-%s" .Release.Name $name | trunc 63 | trimSuffix "-" }}
{{- end }}
{{- end }}
{{- end }}

{{/*
Create chart name and version as used by the chart label.
*/}}
{{- define "provenance-hub.chart" -}}
{{- printf "%s-%s" .Chart.Name .Chart.Version | replace "+" "_" | trunc 63 | trimSuffix "-" }}
{{- end }}

{{/*
Common labels
*/}}
{{- define "provenance-hub.labels" -}}
helm.sh/chart: {{ include "provenance-hub.chart" . }}
{{ include "provenance-hub.selectorLabels" . }}
{{- if .Chart.AppVersion }}
app.kubernetes.io/version: {{ .Chart.AppVersion | quote }}
{{- end }}
app.kubernetes.io/managed-by: {{ .Release.Service }}
sovereign.ai/air-gapped: {{ .Values.global.airGapped | quote }}
{{- end }}

{{/*
Selector labels
*/}}
{{- define "provenance-hub.selectorLabels" -}}
app.kubernetes.io/name: {{ include "provenance-hub.name" . }}
app.kubernetes.io/instance: {{ .Release.Name }}
{{- end }}

{{/*
Construct full image URI supporting air-gapped private registry and digest pinning.
Avoids duplicating registry segments when repository already contains the registry prefix.
Usage: {{ include "provenance-hub.image" (dict "image" .Values.platformApi.image "global" .Values.global) }}
*/}}
{{- define "provenance-hub.image" -}}
{{- $repo := .image.repository -}}
{{- $registry := "" -}}
{{- if .global.imageRegistry -}}
  {{- $regPrefix := printf "%s/" (trimSuffix "/" .global.imageRegistry) -}}
  {{- if not (hasPrefix $regPrefix $repo) -}}
    {{- if not (eq .global.imageRegistry $repo) -}}
      {{- $registry = $regPrefix -}}
    {{- end -}}
  {{- end -}}
{{- end -}}
{{- if contains "@" $repo -}}
  {{- printf "%s%s" $registry $repo -}}
{{- else if .image.digest -}}
  {{- $digest := trimPrefix "@" .image.digest -}}
  {{- printf "%s%s@%s" $registry $repo $digest -}}
{{- else -}}
  {{- $tag := .image.tag | default "1.0.0" -}}
  {{- printf "%s%s:%s" $registry $repo $tag -}}
{{- end -}}
{{- end }}

{{/*
Compile-time validation for storage configuration.
Rejects obsolete minio configuration and fails when bundled storage is disabled without external endpoint.
*/}}
{{- define "provenance-hub.validateStorage" -}}
{{- if hasKey .Values "minio" -}}
  {{- fail "The 'minio' configuration section has been removed and replaced by 'rustfs' (or 'externalS3'). Please migrate your values to 'rustfs' per D-05." -}}
{{- end -}}
{{- if and (not .Values.rustfs.enabled) (not .Values.externalS3.endpoint) -}}
  {{- fail "Bundled RustFS storage is disabled (.Values.rustfs.enabled=false), but no external S3 endpoint is configured (.Values.externalS3.endpoint)." -}}
{{- end -}}
{{- end }}

{{/*
Resolve the effective S3 endpoint URL.
*/}}
{{- define "provenance-hub.s3Endpoint" -}}
{{- if .Values.rustfs.enabled -}}
  {{- printf "http://%s-rustfs:%d" (include "provenance-hub.fullname" .) (int .Values.rustfs.service.port) -}}
{{- else if .Values.externalS3.endpoint -}}
  {{- .Values.externalS3.endpoint -}}
{{- else -}}
  {{- fail "Bundled RustFS storage is disabled (.Values.rustfs.enabled=false), but no external S3 endpoint is configured (.Values.externalS3.endpoint)." -}}
{{- end -}}
{{- end }}

{{/*
Resolve the Secret name containing S3 credentials (S3_ACCESS_KEY_ID and S3_SECRET_ACCESS_KEY).
*/}}
{{- define "provenance-hub.s3SecretName" -}}
{{- if .Values.s3.existingSecret -}}
  {{- .Values.s3.existingSecret -}}
{{- else if and (not .Values.rustfs.enabled) .Values.externalS3.existingSecret -}}
  {{- .Values.externalS3.existingSecret -}}
{{- else -}}
  {{- printf "%s-platform-api-secret" (include "provenance-hub.fullname" .) -}}
{{- end -}}
{{- end }}

{{/*
Resolve the Secret name containing RustFS root credentials.
*/}}
{{- define "provenance-hub.s3RootSecretName" -}}
{{- if .Values.s3.rootExistingSecret -}}
  {{- .Values.s3.rootExistingSecret -}}
{{- else -}}
  {{- printf "%s-rustfs-root-secret" (include "provenance-hub.fullname" .) -}}
{{- end -}}
{{- end }}

{{/*
Resolve the Secret name containing MLflow S3 credentials.
*/}}
{{- define "provenance-hub.s3MlflowSecretName" -}}
{{- if .Values.s3.mlflowExistingSecret -}}
  {{- .Values.s3.mlflowExistingSecret -}}
{{- else -}}
  {{- printf "%s-mlflow-secret" (include "provenance-hub.fullname" .) -}}
{{- end -}}
{{- end }}

{{/*
Resolve the Secret name containing lakeFS S3 credentials.
*/}}
{{- define "provenance-hub.s3LakefsSecretName" -}}
{{- if .Values.s3.lakefsExistingSecret -}}
  {{- .Values.s3.lakefsExistingSecret -}}
{{- else -}}
  {{- printf "%s-lakefs-secret" (include "provenance-hub.fullname" .) -}}
{{- end -}}
{{- end }}

{{/*
Resolve the Secret name containing Backup S3 credentials.
*/}}
{{- define "provenance-hub.s3BackupSecretName" -}}
{{- if .Values.s3.backupExistingSecret -}}
  {{- .Values.s3.backupExistingSecret -}}
{{- else -}}
  {{- printf "%s-backup-secret" (include "provenance-hub.fullname" .) -}}
{{- end -}}
{{- end }}

{{/*
Validate secrets configuration.
In production mode, requires distinct external secrets and rejects placeholder credentials or merged root credentials.
*/}}
{{- define "provenance-hub.validateSecrets" -}}
{{- if .Values.global.production -}}
  {{- if not .Values.s3.existingSecret -}}
    {{- fail "Production deployment error: .Values.s3.existingSecret must be set to a pre-existing Kubernetes Secret containing S3_ACCESS_KEY_ID and S3_SECRET_ACCESS_KEY. Generating secrets from values.yaml is forbidden in production." -}}
  {{- end -}}
  {{- if and .Values.rustfs.enabled (not .Values.s3.rootExistingSecret) -}}
    {{- fail "Production deployment error: .Values.s3.rootExistingSecret must be set to a discrete pre-existing Kubernetes Secret containing root credentials. Root credentials cannot be generated or shared with ordinary services in production." -}}
  {{- end -}}
  {{- if and .Values.rustfs.enabled .Values.s3.rootExistingSecret (eq .Values.s3.rootExistingSecret .Values.s3.existingSecret) -}}
    {{- fail "Production deployment error: .Values.s3.rootExistingSecret cannot be the same as .Values.s3.existingSecret. Root credentials must be strictly separated from ordinary services." -}}
  {{- end -}}
{{- end -}}
{{- if and (not .Values.s3.existingSecret) (hasPrefix "sovereign_s3_secret_key_placeholder" (.Values.s3.secretAccessKey | default "")) .Values.global.production -}}
  {{- fail "Production deployment error: Insecure sample credential detected in .Values.s3.secretAccessKey. Please configure an external Kubernetes Secret via .Values.s3.existingSecret." -}}
{{- end -}}
{{- end }}
