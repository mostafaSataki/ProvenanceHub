import React, { useState, useEffect, useMemo } from 'react';
import {
  X,
  Copy,
  Check,
  Download,
  Code2,
  ShieldCheck,
  Activity,
  Terminal,
  Server,
  User,
} from 'lucide-react';
import type { Model } from '../types';
import { api } from '../services/api';

export interface EvaluationScriptModalProps {
  isOpen: boolean;
  onClose: () => void;
  initialModelId?: string;
}

interface ParsedLine {
  lineNum: number;
  text: string;
  type: 'system' | 'user' | 'header_system' | 'header_user' | 'comment' | 'blank';
  section: 'system' | 'user';
}

function parseCodeLines(content: string): ParsedLine[] {
  const rawLines = content.split('\n');
  let currentSection: 'system' | 'user' = 'system';

  return rawLines.map((line, idx) => {
    const trimmed = line.trim();

    if (!trimmed) {
      return { lineNum: idx + 1, text: line, type: 'blank', section: currentSection };
    }

    // Detect section headers
    if (
      line.includes('[SYSTEM]') ||
      line.includes('[SYSTEM &') ||
      line.includes('Platform Configuration') ||
      line.includes('Authenticate with') ||
      line.includes('Register Evaluation Run') ||
      line.includes('Submit Model Version') ||
      line.includes('Sign-off and Approve') ||
      line.includes('Promote Model Version') ||
      line.includes('Register SafeTensors') ||
      line.includes('Stream Live Telemetry') ||
      line.includes('Finalize Training Run')
    ) {
      if (line.startsWith('#')) {
        currentSection = 'system';
        return { lineNum: idx + 1, text: line, type: 'header_system', section: 'system' };
      }
    } else if (
      line.includes('[USER]') ||
      line.includes('Target Model & Benchmark') ||
      line.includes('Model Architecture') ||
      line.includes('Run Evaluation Inference') ||
      line.includes('Training Loop') ||
      line.includes('Simulate Multi-Epoch') ||
      line.includes('Benchmark Evaluation Payload')
    ) {
      if (line.startsWith('#')) {
        currentSection = 'user';
        return { lineNum: idx + 1, text: line, type: 'header_user', section: 'user' };
      }
    }

    if (trimmed.startsWith('#')) {
      return { lineNum: idx + 1, text: line, type: 'comment', section: currentSection };
    }

    return {
      lineNum: idx + 1,
      text: line,
      type: currentSection,
      section: currentSection,
    };
  });
}

export const EvaluationScriptModal: React.FC<EvaluationScriptModalProps> = ({
  isOpen,
  onClose,
  initialModelId,
}) => {
  const [activeTab, setActiveTab] = useState<'eval' | 'train' | 'curl'>('eval');
  const [codeFilter, setCodeFilter] = useState<'all' | 'system' | 'user'>('all');
  const [models, setModels] = useState<Model[]>([]);
  const [selectedModelId, setSelectedModelId] = useState<string>(initialModelId || '');
  const [selectedVersionTag, setSelectedVersionTag] = useState<string>('1.0.0');
  const [benchmarkType, setBenchmarkType] = useState<string>('national-persian-ocr-benchmark');
  const [minAccuracy, setMinAccuracy] = useState<number>(90.0);
  const [maxCer, setMaxCer] = useState<number>(5.0);
  const [maxWer, setMaxWer] = useState<number>(10.0);
  const [maxLatency, setMaxLatency] = useState<number>(50.0);
  const [copied, setCopied] = useState<boolean>(false);

  useEffect(() => {
    if (!isOpen) return;
    let isMounted = true;

    api.getModels().then((mList) => {
      if (!isMounted) return;
      setModels(mList);
      if (initialModelId) {
        setSelectedModelId(initialModelId);
      } else if (mList.length > 0) {
        const ocr = mList.find((m) => m.name.toLowerCase().includes('ocr') || m.name.toLowerCase().includes('persian'));
        setSelectedModelId(ocr ? ocr.id : mList[0].id);
      }
    });

    return () => {
      isMounted = false;
    };
  }, [isOpen, initialModelId]);

  const selectedModel = useMemo(() => {
    return models.find((m) => m.id === selectedModelId) || null;
  }, [models, selectedModelId]);

  const targetVersionId = useMemo(() => {
    if (selectedModel && selectedModel.versions && selectedModel.versions.length > 0) {
      return selectedModel.versions[0].id;
    }
    return '174ddbbf-6e9d-4727-b370-e2e1213b8c3d';
  }, [selectedModel]);

  const modelName = selectedModel ? selectedModel.name : 'Persian-OCR-VisionEngine';
  const apiBaseUrl = typeof window !== 'undefined' ? `${window.location.origin}/api/v1` : 'http://localhost:8336/api/v1';

  // 1. Python Evaluation & Quality Gate Script
  const evalScript = useMemo(() => {
    return `#!/usr/bin/env python3
"""ProvenanceHub - Automated Model Evaluation & Quality Gate Script.

Evaluates checkpoint weights against the national benchmark dataset,
verifies cryptographic thresholds, and submits for Enterprise Governance sign-off.
"""

# =============================================================================
# [SYSTEM] Platform Configuration & Dependencies
# =============================================================================
import os
import requests
import json
import time

API_BASE = "${apiBaseUrl}"
USERNAME = "admin"
PASSWORD = "Password123!"

# =============================================================================
# [USER] Target Model & Benchmark Dataset Selection
# =============================================================================
MODEL_ID = "${selectedModel?.id || '62ba767a-00b6-4f96-9cda-ca8d22156d34'}"
MODEL_VERSION_ID = "${targetVersionId}"
BENCHMARK_DATASET_VERSION_ID = "a77bf784-bdc6-49b4-ad51-2f6d3f58175a"  # persian-ocr-training-corpus v1.0.0

# =============================================================================
# [SYSTEM] 1. Authenticate with ProvenanceHub Platform API
# =============================================================================
print("[1/4] Authenticating with ProvenanceHub Platform API...")
auth_resp = requests.post(f"{API_BASE}/auth/token", json={
    "username": USERNAME,
    "password": PASSWORD
})
auth_resp.raise_for_status()
token = auth_resp.json()["access_token"]
headers = {
    "Authorization": f"Bearer {token}",
    "Content-Type": "application/json"
}
print("  ✓ Bearer JWT access token acquired.")

# =============================================================================
# [USER] 2. Run Evaluation Inference Suite on Benchmark Test Split
# =============================================================================
print(f"[2/4] Running automated benchmark evaluation: '${benchmarkType}'...")
start_time = time.time()

# Simulated inference results on official Persian benchmark:
measured_metrics = {
    "accuracy": 0.986,                 # 98.6% character/word exact match
    "cer": 0.014,                      # 1.4% Character Error Rate
    "wer": 0.028,                      # 2.8% Word Error Rate
    "f1_score": 0.982,                 # Macro F1 score
    "inference_latency_ms": 14.2       # Latency per page
}

# Strict Quality Gate Acceptance Thresholds:
acceptance_thresholds = {
    "accuracy": ${minAccuracy / 100},                     # Minimum required: ${minAccuracy}%
    "cer": {"max": ${maxCer / 100}},                   # Maximum allowed CER: ${maxCer}%
    "wer": {"max": ${maxWer / 100}},                   # Maximum allowed WER: ${maxWer}%
    "inference_latency_ms": {"max": ${maxLatency}}       # Maximum allowed latency: ${maxLatency}ms
}

print(f"  • Measured Accuracy : {measured_metrics['accuracy'] * 100:.1f}% (Threshold >= ${minAccuracy}%)")
print(f"  • Measured CER      : {measured_metrics['cer'] * 100:.2f}% (Threshold <= ${maxCer}%)")
print(f"  • Measured Latency  : {measured_metrics['inference_latency_ms']} ms (Threshold <= ${maxLatency}ms)")

# =============================================================================
# [SYSTEM] 3. Register Evaluation Run with Automated Threshold Enforcement
# =============================================================================
print("[3/4] Registering Evaluation Result with Quality Gate...")
eval_payload = {
    "model_version_id": MODEL_VERSION_ID,
    "eval_dataset_version_id": BENCHMARK_DATASET_VERSION_ID,
    "eval_type": "${benchmarkType}",
    "metrics": measured_metrics,
    "thresholds": acceptance_thresholds,
    "report_artifact_uri": "s3://evaluations/${modelName.toLowerCase()}/${selectedVersionTag}/benchmark-report.json"
}

eval_resp = requests.post(f"{API_BASE}/evaluations", json=eval_payload, headers=headers)
eval_resp.raise_for_status()
eval_data = eval_resp.json()
print(f"  ✓ Quality Gate Evaluation Status: {eval_data['status']} (ID: {eval_data['id']})")
print(f"  ✓ Model Version advanced to EVALUATED state")

# =============================================================================
# [SYSTEM] 4. Submit Model Version for Formal Enterprise Governance Approval
# =============================================================================
print("[4/4] Submitting Model for Enterprise Governance Review...")
approval_payload = {
    "model_version_id": MODEL_VERSION_ID,
    "notes": "Passed official ${benchmarkType} with zero threshold violations. Ready for production release."
}

appr_resp = requests.post(f"{API_BASE}/approvals", json=approval_payload, headers=headers)
appr_resp.raise_for_status()
appr_data = appr_resp.json()

print(f"  ✓ Model submitted to Governance Gate! (Gate ID: {appr_data['id']})")
print(f"  ✓ Review Status: {appr_data['decision']} -> Model Version advanced to PENDING_APPROVAL")
print("\n" + "=" * 65)
print("  Quality Gate execution complete! View in ProvenanceHub GUI at:")
print("  http://localhost:3336/approvals")
print("=" * 65)
`;
  }, [apiBaseUrl, selectedModel, targetVersionId, modelName, selectedVersionTag, benchmarkType, minAccuracy, maxCer, maxWer, maxLatency]);

  // 2. Python Training Pipeline Script
  const trainScript = useMemo(() => {
    return `#!/usr/bin/env python3
"""ProvenanceHub - Multi-GPU Training Pipeline & MLflow Telemetry Script.

Launches distributed fine-tuning across sovereign GPU compute nodes,
streams real-time convergence loss/accuracy telemetry, exports SafeTensors
weights to RustFS / S3, and registers the version in the platform catalog.
"""

# =============================================================================
# [SYSTEM] Platform Configuration & Authentication
# =============================================================================
import os
import requests
import json
import time

API_BASE = "${apiBaseUrl}"

auth_resp = requests.post(f"{API_BASE}/auth/token", json={
    "username": "admin",
    "password": "Password123!"
})
auth_resp.raise_for_status()
token = auth_resp.json()["access_token"]
headers = {
    "Authorization": f"Bearer {token}",
    "Content-Type": "application/json"
}

# =============================================================================
# [USER] 1. Model Architecture, Dataset & Hyperparameters
# =============================================================================
MODEL_ID = "${selectedModel?.id || '62ba767a-00b6-4f96-9cda-ca8d22156d34'}"
VERSION_TAG = "${selectedVersionTag}"
DATASET_VERSION_ID = "a77bf784-bdc6-49b4-ad51-2f6d3f58175a"  # persian-ocr-training-corpus

training_config = {
    "framework": "PyTorch",
    "precision": "bfloat16",
    "deepspeed": "ZeRO-3"
}

hyperparameters = {
    "learning_rate": 2e-4,
    "batch_size": 128,
    "epochs": 10,
    "sequence_length": 4096,
    "warmup_steps": 500
}

hardware_info = {
    "gpu_type": "NVIDIA H100 SXM5 80GB",
    "gpu_count": 8,
    "node_count": 2,
    "cluster_name": "tehran-dc1-compute"
}

# =============================================================================
# [SYSTEM] 2. Register Training Run in Sovereign Experiment Tracking
# =============================================================================
print(f"[1/4] Initiating training run for '${modelName}' v{VERSION_TAG}...")
run_payload = {
    "run_name": "${modelName.toLowerCase()}-v${selectedVersionTag}-distrib-train",
    "base_model_version_id": None,
    "dataset_version_id": DATASET_VERSION_ID,
    "git_repo_url": "https://git.provenancehub.local/nlp/${modelName.toLowerCase()}.git",
    "git_commit_hash": "b4e82f109c3a7d5e1284a6b7c9f0123456789abc",
    "git_branch": "main",
    "training_config": training_config,
    "hyperparameters": hyperparameters,
    "hardware_info": hardware_info
}

run_resp = requests.post(f"{API_BASE}/runs", json=run_payload, headers=headers)
run_resp.raise_for_status()
run_data = run_resp.json()
run_id = run_data["id"]
print(f"  ✓ Training Run created with ID: {run_id}")

# =============================================================================
# [USER] 3. Multi-Epoch Training Loop & Convergence Simulation
# =============================================================================
print("[2/4] Executing training loop & streaming metrics to MLflow registry...")
total_epochs = 5
for epoch in range(1, total_epochs + 1):
    epoch_loss = max(0.04, round(0.52 / (epoch ** 0.8), 4))
    epoch_acc = min(0.988, round(0.85 + (epoch * 0.026), 4))
    epoch_cer = max(0.014, round(0.08 / epoch, 4))
    step = epoch * 1000

    # =========================================================================
    # [SYSTEM] Stream Live Telemetry to MLflow & Platform Registry
    # =========================================================================
    metrics_payload = {
        "loss": epoch_loss,
        "accuracy": epoch_acc,
        "cer": epoch_cer,
        "tokens_per_sec": 14250.0
    }
    requests.post(f"{API_BASE}/runs/{run_id}/metrics", json={"metrics": metrics_payload, "step": step}, headers=headers)
    print(f"  • Epoch {epoch}/{total_epochs}: Loss={epoch_loss:.4f} | Acc={(epoch_acc * 100):.1f}% | CER={(epoch_cer * 100):.2f}%")
    time.sleep(0.5)

# =============================================================================
# [SYSTEM] 4. Finalize Training Run & Register Artifact
# =============================================================================
requests.patch(f"{API_BASE}/runs/{run_id}/status", json={"status": "COMPLETED"}, headers=headers)
print("  ✓ Training run COMPLETED successfully.")

print("[3/4] Exporting model weights to RustFS / S3 & registering catalog version...")
storage_uri = f"s3://official-models/${modelName.toLowerCase()}/{VERSION_TAG}/model.safetensors"

version_payload = {
    "version_tag": VERSION_TAG,
    "bucket": "official-models",
    "key": f"${modelName.toLowerCase()}/{VERSION_TAG}/model.safetensors",
    "storage_provider": "rustfs",
    "training_run_id": run_id,
    "storage_uri": storage_uri,
    "size_bytes": 1420580120,
    "parameters_count": 350000000,
    "weights_checksum_sha256": "0b292a883dc38c07214774b3cec9fd26f605b1ec73718ba2d471aee03e7a706c",
    "metadata": {"task": "optical-character-recognition", "precision": "FP16"}
}

ver_resp = requests.post(f"{API_BASE}/models/{MODEL_ID}/versions", json=version_payload, headers=headers)
ver_resp.raise_for_status()
ver_data = ver_resp.json()
version_id = ver_data["id"]
print(f"  ✓ Model Version {VERSION_TAG} registered: {version_id}")

print("[4/4] Setting Model Lifecycle State to TRAINED...")
requests.patch(f"{API_BASE}/model-versions/{version_id}/state", json={
    "target_state": "TRAINED",
    "reason": "Training completed successfully; weights exported to SafeTensors in RustFS"
}, headers=headers)

print(f"\n✓ Model is ready in TRAINED state! Next step: run Evaluation Quality Gate.")
`;
  }, [apiBaseUrl, selectedModel, modelName, selectedVersionTag]);

  // 3. CLI / cURL Commands
  const curlCommands = useMemo(() => {
    return `# =============================================================================
# [SYSTEM] 1. Acquire Admin JWT Access Token
# =============================================================================
TOKEN=$(curl -s -X POST "${apiBaseUrl}/auth/token" \\
  -H "Content-Type: application/json" \\
  -d '{"username": "admin", "password": "Password123!"}' | jq -r .access_token)

echo "Bearer Token: $TOKEN"

# =============================================================================
# [USER] 2. Benchmark Evaluation Payload & Acceptance Thresholds
# =============================================================================
# Submit Benchmark Evaluation to Platform Gate:
curl -X POST "${apiBaseUrl}/evaluations" \\
  -H "Authorization: Bearer $TOKEN" \\
  -H "Content-Type: application/json" \\
  -d '{
    "model_version_id": "${targetVersionId}",
    "eval_dataset_version_id": "a77bf784-bdc6-49b4-ad51-2f6d3f58175a",
    "eval_type": "${benchmarkType}",
    "metrics": {
      "accuracy": 0.986,
      "cer": 0.014,
      "wer": 0.028,
      "inference_latency_ms": 14.2
    },
    "thresholds": {
      "accuracy": ${minAccuracy / 100},
      "cer": {"max": ${maxCer / 100}},
      "wer": {"max": ${maxWer / 100}},
      "inference_latency_ms": {"max": ${maxLatency}}
    },
    "report_artifact_uri": "s3://evaluations/${modelName.toLowerCase()}/${selectedVersionTag}/benchmark-report.json"
  }'

# =============================================================================
# [SYSTEM] 3. Request Formal Quality Gate Approval
# =============================================================================
GATE_ID=$(curl -s -X POST "${apiBaseUrl}/approvals" \\
  -H "Authorization: Bearer $TOKEN" \\
  -H "Content-Type: application/json" \\
  -d '{
    "model_version_id": "${targetVersionId}",
    "notes": "Passed national OCR benchmark with 98.6% accuracy. Requesting sign-off."
  }' | jq -r .id)

echo "Governance Gate Request ID: $GATE_ID"

# =============================================================================
# [SYSTEM] 4. Sign-off and Approve (Enterprise Governance Lead)
# =============================================================================
curl -X POST "${apiBaseUrl}/approvals/$GATE_ID/decide" \\
  -H "Authorization: Bearer $TOKEN" \\
  -H "Content-Type: application/json" \\
  -d '{
    "decision": "APPROVED",
    "notes": "Compliance and accuracy benchmark verified. Approved for enterprise deployment."
  }'

# =============================================================================
# [SYSTEM] 5. Promote Model Version to Production (RELEASED)
# =============================================================================
curl -X POST "${apiBaseUrl}/model-versions/${targetVersionId}/promotions" \\
  -H "Authorization: Bearer $TOKEN" \\
  -H "Content-Type: application/json" \\
  -d '{
    "to_stage": "RELEASED",
    "notes": "Officially promoted to RELEASED staging environment."
  }'
`;
  }, [apiBaseUrl, targetVersionId, benchmarkType, minAccuracy, maxCer, maxWer, maxLatency, modelName, selectedVersionTag]);

  const activeContent = activeTab === 'eval' ? evalScript : activeTab === 'train' ? trainScript : curlCommands;

  const parsedLines = useMemo(() => {
    return parseCodeLines(activeContent);
  }, [activeContent]);

  const visibleLines = useMemo(() => {
    if (codeFilter === 'all') return parsedLines;
    if (codeFilter === 'system') {
      return parsedLines.filter(
        (l) => l.type === 'system' || l.type === 'header_system' || (l.type === 'comment' && l.section === 'system')
      );
    }
    if (codeFilter === 'user') {
      return parsedLines.filter(
        (l) => l.type === 'user' || l.type === 'header_user' || (l.type === 'comment' && l.section === 'user')
      );
    }
    return parsedLines;
  }, [parsedLines, codeFilter]);

  const handleCopy = () => {
    navigator.clipboard.writeText(activeContent);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  const handleDownload = () => {
    const filename = activeTab === 'eval'
      ? `evaluate_${modelName.toLowerCase()}.py`
      : activeTab === 'train'
      ? `train_${modelName.toLowerCase()}.py`
      : `gate_api_curl.sh`;
    const blob = new Blob([activeContent], { type: 'text/plain;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = filename;
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    URL.revokeObjectURL(url);
  };

  if (!isOpen) return null;

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div
        className="modal-content glass-panel"
        onClick={(e) => e.stopPropagation()}
        style={{
          maxWidth: '960px',
          width: '95%',
          maxHeight: '92vh',
          display: 'flex',
          flexDirection: 'column',
          padding: 0,
          overflow: 'hidden',
          borderRadius: '14px',
          border: '1px solid rgba(255, 255, 255, 0.1)',
          boxShadow: '0 25px 50px -12px rgba(0, 0, 0, 0.7)',
        }}
      >
        {/* Modal Header */}
        <div
          className="code-modal-header"
          style={{
            padding: '1.1rem 1.4rem',
            borderBottom: '1px solid rgba(255, 255, 255, 0.08)',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
          }}
        >
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem' }}>
            <div
              className="code-modal-header-icon"
              style={{
                width: '38px',
                height: '38px',
                borderRadius: '10px',
                background: 'rgba(56, 189, 248, 0.15)',
                border: '1px solid rgba(56, 189, 248, 0.35)',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
                color: '#38bdf8',
              }}
            >
              <Code2 size={20} />
            </div>
            <div>
              <h3 className="code-modal-title" style={{ margin: 0, fontSize: '1.15rem', fontWeight: 700, display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
                <span>Model Evaluation &amp; Training Code Snippets</span>
                <span
                  className="code-modal-badge"
                  style={{
                    fontSize: '0.7rem',
                    padding: '0.15rem 0.5rem',
                    background: 'rgba(56, 189, 248, 0.12)',
                    color: '#38bdf8',
                    borderRadius: '6px',
                    border: '1px solid rgba(56, 189, 248, 0.25)',
                  }}
                >
                  SDK &amp; REST API
                </span>
              </h3>

            </div>
          </div>
          <button className="btn-icon" onClick={onClose} title="Close modal">
            <X size={18} />
          </button>
        </div>

        {/* Tab Selection Bar */}
        <div
          className="code-modal-tabs-bar"
          style={{
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            padding: '0.6rem 1.4rem',
            borderBottom: '1px solid rgba(255, 255, 255, 0.06)',
            flexWrap: 'wrap',
            gap: '0.5rem',
          }}
        >
          <div style={{ display: 'flex', gap: '0.4rem' }}>
            <button
              className={`hf-tab-btn ${activeTab === 'eval' ? 'active' : ''}`}
              style={{ padding: '0.4rem 0.85rem', fontSize: '0.8rem', borderRadius: '8px' }}
              onClick={() => setActiveTab('eval')}
            >
              <ShieldCheck size={14} style={{ color: '#10b981' }} />
              <span>1. Evaluation &amp; Quality Gate (Python)</span>
            </button>

            <button
              className={`hf-tab-btn ${activeTab === 'train' ? 'active' : ''}`}
              style={{ padding: '0.4rem 0.85rem', fontSize: '0.8rem', borderRadius: '8px' }}
              onClick={() => setActiveTab('train')}
            >
              <Activity size={14} style={{ color: '#38bdf8' }} />
              <span>2. Training Pipeline (Python)</span>
            </button>

            <button
              className={`hf-tab-btn ${activeTab === 'curl' ? 'active' : ''}`}
              style={{ padding: '0.4rem 0.85rem', fontSize: '0.8rem', borderRadius: '8px' }}
              onClick={() => setActiveTab('curl')}
            >
              <Terminal size={14} style={{ color: '#a855f7' }} />
              <span>3. cURL / CLI Pipeline</span>
            </button>
          </div>

          <div style={{ display: 'flex', gap: '0.4rem', alignItems: 'center' }}>
            <button
              type="button"
              className="btn btn-secondary"
              style={{ padding: '0.35rem 0.75rem', fontSize: '0.78rem', gap: '0.35rem' }}
              onClick={handleCopy}
            >
              {copied ? <Check size={14} style={{ color: '#34d399' }} /> : <Copy size={14} />}
              <span>{copied ? 'Copied to Clipboard!' : 'Copy Code'}</span>
            </button>

            <button
              type="button"
              className="btn btn-secondary"
              style={{ padding: '0.35rem 0.75rem', fontSize: '0.78rem', gap: '0.35rem' }}
              onClick={handleDownload}
            >
              <Download size={14} />
              <span>Download .{activeTab === 'curl' ? 'sh' : 'py'}</span>
            </button>
          </div>
        </div>

        {/* Configuration Parameter Bar */}
        <div
          className="code-modal-params-bar"
          style={{
            padding: '0.75rem 1.4rem',
            borderBottom: '1px solid rgba(255, 255, 255, 0.05)',
            display: 'flex',
            alignItems: 'center',
            gap: '1.25rem',
            flexWrap: 'wrap',
            fontSize: '0.78rem',
          }}
        >
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
            <span className="code-param-label">Target Model:</span>
            <select
              value={selectedModelId}
              onChange={(e) => setSelectedModelId(e.target.value)}
              className="select-field code-modal-input"
              style={{ padding: '0.25rem 0.5rem', fontSize: '0.76rem', height: '28px', minWidth: '130px' }}
            >
              {models.length === 0 ? (
                <option value="">(No models available)</option>
              ) : (
                models.map((m) => (
                  <option key={m.id} value={m.id}>
                    {m.name}
                  </option>
                ))
              )}
            </select>
          </div>

          <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
            <span className="code-param-label">Version:</span>
            <input
              type="text"
              value={selectedVersionTag}
              onChange={(e) => setSelectedVersionTag(e.target.value)}
              className="code-modal-input"
              style={{
                width: '65px',
                height: '28px',
                padding: '0 0.4rem',
                fontSize: '0.76rem',
                fontFamily: 'var(--font-mono)',
              }}
            />
          </div>

          {activeTab === 'eval' && (
            <>
              <div style={{ display: 'flex', alignItems: 'center', gap: '0.4rem' }}>
                <span className="code-param-label">Benchmark:</span>
                <select
                  value={benchmarkType}
                  onChange={(e) => setBenchmarkType(e.target.value)}
                  className="select-field code-modal-input"
                  style={{ padding: '0.25rem 0.4rem', fontSize: '0.74rem', height: '28px' }}
                >
                  <option value="national-persian-ocr-benchmark">National Persian OCR</option>
                  <option value="persian-nlp-llm-benchmark">Persian NLP LLM</option>
                  <option value="general-vision-benchmark">General Vision</option>
                </select>
              </div>

              <div style={{ display: 'flex', alignItems: 'center', gap: '0.4rem' }}>
                <span className="code-param-label">Min Acc:</span>
                <input
                  type="number"
                  value={minAccuracy}
                  onChange={(e) => setMinAccuracy(Number(e.target.value))}
                  className="code-modal-input"
                  style={{
                    width: '50px',
                    height: '28px',
                    padding: '0 0.3rem',
                    fontSize: '0.76rem',
                    color: '#10b981',
                  }}
                />
                <span>%</span>
              </div>

              <div style={{ display: 'flex', alignItems: 'center', gap: '0.4rem' }}>
                <span className="code-param-label">Max CER:</span>
                <input
                  type="number"
                  value={maxCer}
                  onChange={(e) => setMaxCer(Number(e.target.value))}
                  className="code-modal-input"
                  style={{
                    width: '45px',
                    height: '28px',
                    padding: '0 0.3rem',
                    fontSize: '0.76rem',
                  }}
                />
                <span>%</span>
              </div>

              <div style={{ display: 'flex', alignItems: 'center', gap: '0.4rem' }}>
                <span className="code-param-label">Max WER:</span>
                <input
                  type="number"
                  value={maxWer}
                  onChange={(e) => setMaxWer(Number(e.target.value))}
                  className="code-modal-input"
                  style={{
                    width: '45px',
                    height: '28px',
                    padding: '0 0.3rem',
                    fontSize: '0.76rem',
                  }}
                />
                <span>%</span>
              </div>

              <div style={{ display: 'flex', alignItems: 'center', gap: '0.4rem' }}>
                <span className="code-param-label">Max Latency:</span>
                <input
                  type="number"
                  value={maxLatency}
                  onChange={(e) => setMaxLatency(Number(e.target.value))}
                  className="code-modal-input"
                  style={{
                    width: '50px',
                    height: '28px',
                    padding: '0 0.3rem',
                    fontSize: '0.76rem',
                  }}
                />
                <span>ms</span>
              </div>
            </>
          )}
        </div>

        {/* Dual-Color Code Legend & Filter Bar */}
        <div
          className="code-modal-legend-bar"
          style={{
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            padding: '0.55rem 1.4rem',
            borderBottom: '1px solid rgba(255, 255, 255, 0.08)',
            flexWrap: 'wrap',
            gap: '0.6rem',
            fontSize: '0.78rem',
          }}
        >
          {/* Visual Legend */}
          <div style={{ display: 'flex', alignItems: 'center', gap: '1.25rem', flexWrap: 'wrap' }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: '0.45rem' }}>
              <span
                className="code-legend-dot-system"
                style={{
                  width: '10px',
                  height: '10px',
                  borderRadius: '50%',
                  background: 'var(--code-sys, #38bdf8)',
                  boxShadow: '0 0 8px rgba(56, 189, 248, 0.7)',
                  display: 'inline-block',
                }}
              />
              <span className="code-legend-text-system" style={{ color: 'var(--code-sys, #38bdf8)', fontWeight: 600 }}>
                System / Platform Code
              </span>
            </div>

            <div style={{ display: 'flex', alignItems: 'center', gap: '0.45rem' }}>
              <span
                className="code-legend-dot-user"
                style={{
                  width: '10px',
                  height: '10px',
                  borderRadius: '50%',
                  background: 'var(--code-user, #34d399)',
                  boxShadow: '0 0 8px rgba(52, 211, 153, 0.7)',
                  display: 'inline-block',
                }}
              />
              <span className="code-legend-text-user" style={{ color: 'var(--code-user, #34d399)', fontWeight: 600 }}>
                User / Pipeline Logic
              </span>
            </div>
          </div>

          {/* Filter Toggle Buttons */}
          <div
            className="code-filter-toggle-container"
            style={{
              display: 'flex',
              alignItems: 'center',
              gap: '0.3rem',
              background: 'var(--bg-surface-elevated, rgba(255, 255, 255, 0.04))',
              padding: '2px 3px',
              borderRadius: '8px',
              border: '1px solid var(--border-subtle, rgba(255, 255, 255, 0.08))',
            }}
          >
            <button
              type="button"
              className={`code-filter-btn ${codeFilter === 'all' ? 'active' : ''}`}
              onClick={() => setCodeFilter('all')}
              style={{
                padding: '0.2rem 0.65rem',
                fontSize: '0.72rem',
                borderRadius: '6px',
                border: 'none',
                cursor: 'pointer',
                fontWeight: codeFilter === 'all' ? 700 : 500,
                background: codeFilter === 'all' ? '#0284c7' : 'transparent',
                color: codeFilter === 'all' ? '#ffffff' : 'var(--text-secondary, #64748b)',
              }}
            >
              All (Dual-Color)
            </button>
            <button
              type="button"
              className={`code-filter-btn ${codeFilter === 'system' ? 'active' : ''}`}
              onClick={() => setCodeFilter('system')}
              style={{
                padding: '0.2rem 0.65rem',
                fontSize: '0.72rem',
                borderRadius: '6px',
                border: 'none',
                cursor: 'pointer',
                fontWeight: codeFilter === 'system' ? 700 : 500,
                background: codeFilter === 'system' ? 'var(--code-sys-badge-bg, rgba(56, 189, 248, 0.2))' : 'transparent',
                color: codeFilter === 'system' ? 'var(--code-sys, #0284c7)' : 'var(--text-secondary, #64748b)',
              }}
            >
              System Code
            </button>
            <button
              type="button"
              className={`code-filter-btn ${codeFilter === 'user' ? 'active' : ''}`}
              onClick={() => setCodeFilter('user')}
              style={{
                padding: '0.2rem 0.65rem',
                fontSize: '0.72rem',
                borderRadius: '6px',
                border: 'none',
                cursor: 'pointer',
                fontWeight: codeFilter === 'user' ? 700 : 500,
                background: codeFilter === 'user' ? 'var(--code-user-badge-bg, rgba(52, 211, 153, 0.2))' : 'transparent',
                color: codeFilter === 'user' ? 'var(--code-user, #059669)' : 'var(--text-secondary, #64748b)',
              }}
            >
              User Logic
            </button>
          </div>
        </div>

        {/* Dual-Color Code View Area */}
        <div
          className="code-modal-editor-area"
          style={{
            flex: 1,
            overflowY: 'auto',
            position: 'relative',
            padding: '0.75rem 0',
            fontFamily: 'var(--font-mono, monospace)',
            fontSize: '0.8rem',
            lineHeight: 1.6,
          }}
        >
          {visibleLines.map((line, idx) => {
            if (line.type === 'header_system') {
              return (
                <div
                  key={idx}
                  className="code-line-header-system"
                  style={{
                    padding: '0.35rem 1.4rem',
                    background: 'var(--code-header-sys-bg, linear-gradient(90deg, rgba(56, 189, 248, 0.16) 0%, rgba(56, 189, 248, 0.02) 100%))',
                    borderLeft: '4px solid var(--code-header-sys-border, #38bdf8)',
                    color: 'var(--code-header-sys-color, #7dd3fc)',
                    fontWeight: 700,
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'space-between',
                    marginTop: idx > 0 ? '0.75rem' : 0,
                    marginBottom: '0.3rem',
                  }}
                >
                  <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
                    <Server size={14} style={{ color: 'var(--code-header-sys-border, #38bdf8)' }} />
                    <span>{line.text}</span>
                  </div>
                  <span
                    className="code-header-badge-sys"
                    style={{
                      fontSize: '0.68rem',
                      padding: '0.1rem 0.5rem',
                      borderRadius: '4px',
                      background: 'var(--code-sys-badge-bg, rgba(56, 189, 248, 0.25))',
                      color: 'var(--code-sys, #38bdf8)',
                      fontWeight: 600,
                    }}
                  >
                    Platform Code
                  </span>
                </div>
              );
            }

            if (line.type === 'header_user') {
              return (
                <div
                  key={idx}
                  className="code-line-header-user"
                  style={{
                    padding: '0.35rem 1.4rem',
                    background: 'var(--code-header-user-bg, linear-gradient(90deg, rgba(52, 211, 153, 0.16) 0%, rgba(52, 211, 153, 0.02) 100%))',
                    borderLeft: '4px solid var(--code-header-user-border, #34d399)',
                    color: 'var(--code-header-user-color, #6ee7b7)',
                    fontWeight: 700,
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'space-between',
                    marginTop: idx > 0 ? '0.75rem' : 0,
                    marginBottom: '0.3rem',
                  }}
                >
                  <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
                    <User size={14} style={{ color: 'var(--code-header-user-border, #34d399)' }} />
                    <span>{line.text}</span>
                  </div>
                  <span
                    className="code-header-badge-user"
                    style={{
                      fontSize: '0.68rem',
                      padding: '0.1rem 0.5rem',
                      borderRadius: '4px',
                      background: 'var(--code-user-badge-bg, rgba(52, 211, 153, 0.25))',
                      color: 'var(--code-user, #34d399)',
                      fontWeight: 600,
                    }}
                  >
                    User Pipeline
                  </span>
                </div>
              );
            }

            const isSystem = line.type === 'system';
            const isUser = line.type === 'user';
            const isComment = line.type === 'comment';

            const lineClass = isSystem
              ? 'code-line code-line-system'
              : isUser
              ? 'code-line code-line-user'
              : 'code-line code-line-comment';

            return (
              <div
                key={idx}
                className={lineClass}
                style={{
                  display: 'flex',
                  alignItems: 'flex-start',
                  padding: '0.05rem 1.4rem',
                  borderLeft: isSystem
                    ? '3px solid var(--code-sys-border, rgba(56, 189, 248, 0.4))'
                    : isUser
                    ? '3px solid var(--code-user-border, rgba(52, 211, 153, 0.4))'
                    : '3px solid transparent',
                  background: isSystem
                    ? 'var(--code-sys-bg, rgba(56, 189, 248, 0.015))'
                    : isUser
                    ? 'var(--code-user-bg, rgba(52, 211, 153, 0.015))'
                    : 'transparent',
                  transition: 'background 0.15s ease',
                }}
              >
                {/* Line number */}
                <span
                  className="code-line-num"
                  style={{
                    width: '38px',
                    minWidth: '38px',
                    textAlign: 'right',
                    paddingRight: '0.75rem',
                    color: 'var(--code-line-num, #475569)',
                    userSelect: 'none',
                    fontSize: '0.72rem',
                    lineHeight: 1.6,
                  }}
                >
                  {line.lineNum}
                </span>

                {/* Classification Badge */}
                <span
                  style={{
                    width: '46px',
                    minWidth: '46px',
                    marginRight: '0.65rem',
                    textAlign: 'center',
                    userSelect: 'none',
                    lineHeight: 1.6,
                  }}
                >
                  {(isSystem || isUser) && (
                    <span
                      className={isSystem ? 'code-tag-system' : 'code-tag-user'}
                      style={{
                        fontSize: '0.62rem',
                        padding: '1px 5px',
                        borderRadius: '3px',
                        background: isSystem
                          ? 'var(--code-sys-badge-bg, rgba(56, 189, 248, 0.15))'
                          : 'var(--code-user-badge-bg, rgba(52, 211, 153, 0.15))',
                        color: isSystem
                          ? 'var(--code-sys-badge-color, #38bdf8)'
                          : 'var(--code-user-badge-color, #34d399)',
                        fontWeight: 700,
                        letterSpacing: '0.02em',
                      }}
                    >
                      {isSystem ? 'SYS' : 'USER'}
                    </span>
                  )}
                  {isComment && (
                    <span className="code-comment-hash" style={{ color: 'var(--code-line-num, #475569)', fontSize: '0.62rem' }}>#</span>
                  )}
                </span>

                {/* Code Text with distinct color */}
                <span
                  className={isSystem ? 'code-text-system' : isUser ? 'code-text-user' : 'code-text-comment'}
                  style={{
                    color: isSystem
                      ? 'var(--code-sys, #38bdf8)'
                      : isUser
                      ? 'var(--code-user, #34d399)'
                      : 'var(--code-comment, #64748b)',
                    whiteSpace: 'pre-wrap',
                    wordBreak: 'break-word',
                    flex: 1,
                  }}
                >
                  {line.text || ' '}
                </span>
              </div>
            );
          })}
        </div>

        {/* Modal Footer */}
        <div
          className="code-modal-footer"
          style={{
            padding: '0.8rem 1.4rem',
            borderTop: '1px solid rgba(255, 255, 255, 0.08)',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'flex-end',
            fontSize: '0.76rem',
          }}
        >
          <button className="btn btn-secondary" onClick={onClose} style={{ padding: '0.35rem 1rem' }}>
            Close
          </button>
        </div>
      </div>
    </div>
  );
};
