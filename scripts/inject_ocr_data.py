#!/usr/bin/env python3
"""
ProvenanceHub Platform - DEMO Persian OCR Lifecycle Seed with Multi-Tenant RBAC.

This is intentionally a non-production teaching seed. It creates synthetic
metadata, sample text/label records, a placeholder model artifact, and mock
telemetry so that users can explore catalog, lineage, governance and RBAC.
It DOES NOT train or evaluate an OCR model, and its artifacts must never be
used for inference, performance claims, or production promotion.

Key Capabilities:
  1. Three scoped identities:
     - admin: Existing platform administrator (never modified)
     - demo_ocr_researcher: Synthetic OCR catalog walkthrough
     - demo_speech_researcher: Isolated RBAC walkthrough
  2. Organizational Teams & Project Boundaries:
     - Team 1: Demo-Persian-OCR-Vision-Team
       └── Project: Demo-Persian-OCR-Core
     - Team 2: Demo-Speech-Audio-AI-Team
       └── Project: Demo-Persian-Voice-Boundary
  3. Demo Persian OCR Parquet Dataset:
     - 10 synthetic document-label records with metadata (no document images)
     - Stored in S3 (RustFS) under the demo prefix
     - Version-controlled in lakeFS when available (demo-persian-ocr repo)
     - Uploaded and registered strictly by demo_ocr_researcher under Demo-Persian-OCR-Core
  4. Fully Downloadable Artifact:
     - Generates presigned S3 GET URL allowing direct, authenticated download
     - Validated via real HTTP download test in Python
  5. Multi-Tenant RBAC Isolation Enforced & Verified:
     - demo_ocr_researcher: Sees dataset in catalog and can download via presigned URL
     - admin: Sees all datasets and can download via presigned URL
     - demo_speech_researcher: CANNOT see the OCR demo dataset and cannot download it (HTTP 403 Forbidden)
  6. Complete DEMO governance lifecycle:
     - Mock training telemetry and mock quality-gate metrics, explicitly labelled
     - Placeholder artifact registration (not model weights)
     - Separate training and evaluation dataset versions
     - Governance review and official promotion to RELEASED
"""

import argparse
import asyncio
import hashlib
import io
import json
import logging
import math
import os
import sys
import urllib.error
import urllib.request
import uuid
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq

# Terminal Styling
CYAN = "\033[96m"
BLUE = "\033[94m"
GREEN = "\033[92m"
YELLOW = "\033[93m"
MAGENTA = "\033[95m"
RED = "\033[91m"
BOLD = "\033[1m"
DIM = "\033[2m"
RESET = "\033[0m"

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("sovereign.inject_ocr")

DEMO_PROJECT_NAME = "Demo-Persian-OCR-Core"
DEMO_TRAIN_DATASET_NAME = "Demo-Persian-OCR-Train"
DEMO_EVAL_DATASET_NAME = "Demo-Persian-OCR-Benchmark"
DEMO_MODEL_NAME = "Demo-Persian-OCR-VisionEngine"

DEMO_VOICE_PROJECT_NAME = "Demo-Persian-Voice-Boundary"
DEMO_VOICE_TRAIN_DATASET_NAME = "Demo-Persian-Voice-Train"
DEMO_VOICE_EVAL_DATASET_NAME = "Demo-Persian-Voice-Benchmark"
DEMO_VOICE_MODEL_NAME = "Demo-Persian-Voice-ASREngine"


class SovereignAPIClient:
    """Lightweight HTTP API client using Python standard library."""

    def __init__(self, base_url: str):
        self.base_url = base_url.rstrip("/")
        self.token: str | None = None

    def _request(
        self,
        method: str,
        endpoint: str,
        data: dict[str, Any] | None = None,
        auth: bool = True,
    ) -> dict[str, Any]:
        url = f"{self.base_url}/{endpoint.lstrip('/')}"
        body_bytes = json.dumps(data).encode("utf-8") if data is not None else None

        headers = {"Content-Type": "application/json", "Accept": "application/json"}
        if auth and self.token:
            headers["Authorization"] = f"Bearer {self.token}"

        req = urllib.request.Request(url, data=body_bytes, headers=headers, method=method)

        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                status_code = resp.getcode()
                raw = resp.read().decode("utf-8")
                if not raw.strip():
                    return {"status_code": status_code}
                return json.loads(raw)
        except urllib.error.HTTPError as e:
            raw_err = e.read().decode("utf-8")
            try:
                err_json = json.loads(raw_err)
                msg = err_json.get("detail") or err_json.get("message") or raw_err
            except Exception:
                msg = raw_err
            raise RuntimeError(f"HTTP {e.code} on {method} {endpoint}: {msg}") from e
        except urllib.error.URLError as e:
            raise ConnectionError(
                f"Failed to connect to Sovereign API at '{url}': {e.reason}"
            ) from e

    def request_safe(
        self,
        method: str,
        endpoint: str,
        data: dict[str, Any] | None = None,
        auth: bool = True,
    ) -> tuple[int, Any]:
        """Execute request and return (status_code, response_data_or_error) without throwing on HTTP errors."""
        url = f"{self.base_url}/{endpoint.lstrip('/')}"
        body_bytes = json.dumps(data).encode("utf-8") if data is not None else None
        headers = {"Content-Type": "application/json", "Accept": "application/json"}
        if auth and self.token:
            headers["Authorization"] = f"Bearer {self.token}"

        req = urllib.request.Request(url, data=body_bytes, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                raw = resp.read().decode("utf-8")
                return resp.getcode(), json.loads(raw) if raw.strip() else {}
        except urllib.error.HTTPError as e:
            raw = e.read().decode("utf-8")
            try:
                err_obj = json.loads(raw)
            except Exception:
                err_obj = {"raw": raw}
            return e.code, err_obj
        except Exception as e:
            return 500, {"error": str(e)}

    def login(self, username: str, password: str) -> str:
        """Authenticate and retrieve JWT access token."""
        res = self._request(
            "POST",
            "/auth/token",
            {"username": username, "password": password},
            auth=False,
        )
        token = res.get("access_token")
        if not token:
            raise ValueError(f"No access_token returned in login response: {res}")
        self.token = token
        return token

    def get(self, endpoint: str) -> dict[str, Any]:
        return self._request("GET", endpoint)

    def post(self, endpoint: str, data: dict[str, Any]) -> dict[str, Any]:
        return self._request("POST", endpoint, data)

    def patch(self, endpoint: str, data: dict[str, Any]) -> dict[str, Any]:
        return self._request("PATCH", endpoint, data)


def ensure_user(
    client: SovereignAPIClient,
    username: str,
    password: str,
    email: str,
    full_name: str,
    role: str,
) -> str:
    """Ensure user exists with specified credentials and role. Returns user UUID string."""
    code, resp = client.request_safe("GET", f"/users?search={username}")
    user_id = None
    if code == 200:
        for u in resp.get("items", []):
            if u.get("username") == username:
                user_id = u["id"]
                break

    if user_id:
        # A demo must never overwrite a real user's password or role.
        return user_id

    # Create new user
    payload = {
        "username": username,
        "email": email,
        "full_name": full_name,
        "password": password,
        "role": role,
        "status": "ACTIVE",
        "is_active": True,
    }
    code, create_resp = client.request_safe("POST", "/users", payload)
    if code in (200, 201) and "id" in create_resp:
        return create_resp["id"]

    # Re-query if conflict
    code, resp = client.request_safe("GET", f"/users?search={username}")
    if code == 200:
        for u in resp.get("items", []):
            if u.get("username") == username:
                return u["id"]

    raise RuntimeError(f"Failed to provision user '{username}': HTTP {code} ({create_resp})")


def ensure_team(
    client: SovereignAPIClient,
    name: str,
    description: str,
) -> tuple[str, str]:
    """Ensure organizational team exists and return (team_id, team_name)."""
    code, resp = client.request_safe("GET", "/teams?limit=100")
    if code == 200:
        for t in resp.get("items", []):
            if t.get("name") == name:
                return t["id"], t["name"]

    code, resp = client.request_safe("POST", "/teams", {"name": name, "description": description})
    if code in (200, 201) and "id" in resp:
        return resp["id"], resp["name"]

    # Fallback search
    code, resp = client.request_safe("GET", "/teams?limit=100")
    for t in resp.get("items", []):
        if t.get("name") == name:
            return t["id"], t["name"]

    raise RuntimeError(f"Failed to provision team '{name}': HTTP {code} ({resp})")


def ensure_project(
    client: SovereignAPIClient,
    team_id: str,
    name: str,
    description: str,
) -> tuple[str, str]:
    """Ensure project exists under specified team and return (project_id, project_name)."""
    code, resp = client.request_safe("GET", f"/projects?team_id={team_id}&limit=100")
    if code == 200:
        for p in resp.get("items", []):
            if p.get("name") == name:
                return p["id"], p["name"]

    code, resp = client.request_safe("POST", "/projects", {
        "team_id": team_id,
        "name": name,
        "description": description,
    })
    if code in (200, 201) and "id" in resp:
        return resp["id"], resp["name"]

    # Fallback search
    code, resp = client.request_safe("GET", f"/projects?team_id={team_id}&limit=100")
    for p in resp.get("items", []):
        if p.get("name") == name:
            return p["id"], p["name"]

    raise RuntimeError(f"Failed to provision project '{name}': HTTP {code} ({resp})")


def check_demo_already_seeded(client: SovereignAPIClient, project_id: str) -> bool:
    """Check whether demo entities already exist in the given project."""
    try:
        datasets = client.get(f"/datasets?project_id={project_id}&limit=100").get("items", [])
        models = client.get(f"/models?project_id={project_id}&limit=100").get("items", [])
        present = {item.get("name") for item in [*datasets, *models]}
        demo_names = {DEMO_TRAIN_DATASET_NAME, DEMO_EVAL_DATASET_NAME, DEMO_MODEL_NAME}
        return bool(present & demo_names)
    except Exception:
        return False


def clean_demo_records(project_ids: list[str]) -> None:
    """Safely cleans previous demo datasets, models, runs, evaluations, and approvals for re-seeding."""
    from sqlalchemy import delete, select, update
    from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

    from services.platform_api.src.core.config import get_settings
    from services.platform_api.src.models.approval import Approval, Promotion
    from services.platform_api.src.models.dataset import Dataset, DatasetVersion
    from services.platform_api.src.models.evaluation import Evaluation
    from services.platform_api.src.models.experiment import Experiment, TrainingRun
    from services.platform_api.src.models.model import Model, ModelVersion

    async def _clean():
        db_url = get_settings().DATABASE_URL
        connect_args = {}
        if db_url.startswith("sqlite"):
            connect_args["check_same_thread"] = False
        engine = create_async_engine(db_url, connect_args=connect_args)
        async_session = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
        async with async_session() as s:
            p_uuids = [uuid.UUID(p) for p in project_ids]

            # Find models
            model_res = await s.execute(select(Model.id).where(Model.project_id.in_(p_uuids)))
            m_ids = model_res.scalars().all()
            mv_ids = []
            if m_ids:
                mv_res = await s.execute(select(ModelVersion.id).where(ModelVersion.model_id.in_(m_ids)))
                mv_ids = mv_res.scalars().all()

            # Find experiments
            exp_res = await s.execute(select(Experiment.id).where(Experiment.project_id.in_(p_uuids)))
            exp_ids = exp_res.scalars().all()

            # Find datasets
            ds_res = await s.execute(select(Dataset.id).where(Dataset.project_id.in_(p_uuids)))
            ds_ids = ds_res.scalars().all()
            dsv_ids = []
            if ds_ids:
                dsv_res = await s.execute(select(DatasetVersion.id).where(DatasetVersion.dataset_id.in_(ds_ids)))
                dsv_ids = dsv_res.scalars().all()

            # 1. Approvals, Promotions, Evaluations
            if mv_ids:
                await s.execute(delete(Promotion).where(Promotion.model_version_id.in_(mv_ids)))
                await s.execute(delete(Approval).where(Approval.model_version_id.in_(mv_ids)))
                await s.execute(delete(Evaluation).where(Evaluation.model_version_id.in_(mv_ids)))

            if dsv_ids:
                await s.execute(delete(Evaluation).where(Evaluation.eval_dataset_version_id.in_(dsv_ids)))

            # 2. Break circular / FK references
            if exp_ids:
                await s.execute(
                    update(TrainingRun)
                    .where(TrainingRun.experiment_id.in_(exp_ids))
                    .values(dataset_version_id=None, base_model_version_id=None)
                )

            if mv_ids:
                await s.execute(
                    update(ModelVersion)
                    .where(ModelVersion.id.in_(mv_ids))
                    .values(training_run_id=None, base_model_version_id=None)
                )

            # 3. Delete runs & experiments
            if exp_ids:
                await s.execute(delete(TrainingRun).where(TrainingRun.experiment_id.in_(exp_ids)))
                await s.execute(delete(Experiment).where(Experiment.id.in_(exp_ids)))

            # 4. Delete model versions & models
            if mv_ids:
                await s.execute(delete(ModelVersion).where(ModelVersion.id.in_(mv_ids)))
            if m_ids:
                await s.execute(delete(Model).where(Model.id.in_(m_ids)))

            # 5. Delete dataset versions & datasets
            if dsv_ids:
                await s.execute(delete(DatasetVersion).where(DatasetVersion.id.in_(dsv_ids)))
            if ds_ids:
                await s.execute(delete(Dataset).where(Dataset.id.in_(ds_ids)))

            await s.commit()
        await engine.dispose()

    asyncio.run(_clean())


def ensure_team_member(
    client: SovereignAPIClient,
    team_id: str,
    user_id: str,
    role: str = "MEMBER",
) -> None:
    """Ensure user is assigned as member of team."""
    client.request_safe("POST", f"/teams/{team_id}/members", {
        "user_id": user_id,
        "role": role,
    })


def ensure_experiment(
    project_id: str,
    creator_user_id: str,
    name: str = "persian-ocr-experiments",
    description: str = "Dedicated training and fine-tuning experiments for Persian AI model.",
) -> str:
    """Ensure dedicated experiment exists for project training runs."""
    from sqlalchemy import select
    from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

    from services.platform_api.src.core.config import get_settings
    from services.platform_api.src.models.experiment import Experiment

    async def _ensure():
        db_url = get_settings().DATABASE_URL
        connect_args = {}
        if db_url.startswith("sqlite"):
            connect_args["check_same_thread"] = False
        engine = create_async_engine(db_url, connect_args=connect_args)
        async_session = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
        async with async_session() as s:
            stmt = select(Experiment).where(
                (Experiment.project_id == uuid.UUID(project_id)) & (Experiment.name == name)
            )
            res = await s.execute(stmt)
            exp = res.scalars().first()
            if exp:
                exp_id = str(exp.id)
            else:
                new_id = uuid.uuid4()
                new_exp = Experiment(
                    id=new_id,
                    project_id=uuid.UUID(project_id),
                    name=name,
                    description=description,
                    created_by=uuid.UUID(creator_user_id),
                )
                s.add(new_exp)
                await s.commit()
                exp_id = str(new_id)
        await engine.dispose()
        return exp_id

    return asyncio.run(_ensure())


def generate_persian_ocr_dataset_parquet(start: int, limit: int) -> tuple[bytes, str, int]:
    """Generate a synthetic text/label sample; it deliberately contains no images."""
    samples = [
        {
            "image_id": "DOC-FA-0001",
            "document_type": "نامه اداری",
            "title": "ابلاغیه توسعه سامانه هوش مصنوعی مستقل",
            "text": "جمهوری اسلامی ایران - نهاد ریاست جمهوری: عطف به مصوبه شماره ۱۴۰۳/۷۶۴، بدین‌وسیله دستورالعمل اجرایی استقرار زیرساخت ملی بازشناسی نویسه‌ها (OCR) و پردازش اسناد اداری ابلاغ می‌گردد.",
            "character_count": 184,
            "word_count": 28,
            "font_family": "B Nazanin",
            "font_size_pt": 14,
            "dpi": 300,
            "resolution": "2480x3508",
            "scan_quality": "ultra",
            "language": "fa",
            "status": "verified",
        },
        {
            "image_id": "DOC-FA-0002",
            "document_type": "قرارداد رسمی",
            "title": "قرارداد ارتقا و نگهداری کلاستر پردازش تصویر",
            "text": "ماده ۴: مشخصات فنی مدل. مجری متعهد می‌گردد مدل VisionEncoderDecoder را با خطای کاراکتر (CER) کمتر از ۲ درصد و با پوشش کامل فونت‌های استاندارد فارسی، تحویل ناظر فنی نماید.",
            "character_count": 177,
            "word_count": 28,
            "font_family": "IRANSans",
            "font_size_pt": 12,
            "dpi": 300,
            "resolution": "2480x3508",
            "scan_quality": "high",
            "language": "fa",
            "status": "verified",
        },
        {
            "image_id": "DOC-FA-0003",
            "document_type": "صورتحساب مالیاتی",
            "title": "فاکتور الکترونیکی خرید سرورهای محاسباتی هوش مصنوعی",
            "text": "شماره منحصر‌به‌فرد مالیاتی: ۱۸۴۹۲۰۳۸۴۷۵۶۰. فروشنده: شرکت مهندسی رایانش امن. شرح: ۴ دستگاه سرور شتاب‌دهنده NVIDIA A100. مبلغ کل نهایی: ۲۴,۸۰۰,۰۰۰,۰۰۰ ریال. وضعیت: تسویه قطعی.",
            "character_count": 182,
            "word_count": 25,
            "font_family": "B Yekan",
            "font_size_pt": 11,
            "dpi": 300,
            "resolution": "2480x3508",
            "scan_quality": "high",
            "language": "fa",
            "status": "verified",
        },
        {
            "image_id": "DOC-FA-0004",
            "document_type": "حکم کارگزینی",
            "title": "حکم ارتقای رتبه سازمانی پژوهشگر بینایی ماشین",
            "text": "به استناد آیین‌نامه استخدامی هیئت علمی و پژوهشی، سرکار خانم مهندس زهرا مرادی با توجه به دستاوردهای ممتاز در آموزش مدل Persian-OCR به رتبه دانشیار پژوهشی ارتقا می‌یابند.",
            "character_count": 172,
            "word_count": 28,
            "font_family": "B Lotus",
            "font_size_pt": 13,
            "dpi": 300,
            "resolution": "2480x3508",
            "scan_quality": "high",
            "language": "fa",
            "status": "verified",
        },
        {
            "image_id": "DOC-FA-0005",
            "document_type": "صورتجلسه",
            "title": "صورتجلسه نهایی کارگروه تأیید گیت کیفیت OCR",
            "text": "جلسه ارزیابی عملکرد مدل بینایی نویسه‌خوان TrOCR-Persian با حضور نمایندگان امنیت و حاکمیت داده برگزار گردید. مدل با دستیابی به دقت ۹۸.۶٪ و CER ۱.۴٪ با اتفاق آرا مورد تأیید قرار گرفت.",
            "character_count": 187,
            "word_count": 31,
            "font_family": "B Nazanin",
            "font_size_pt": 12,
            "dpi": 300,
            "resolution": "2480x3508",
            "scan_quality": "ultra",
            "language": "fa",
            "status": "verified",
        },
        {
            "image_id": "DOC-FA-0006",
            "document_type": "گواهی تأییدیه",
            "title": "گواهینامه تطابق امنیتی و امضای دیجیتال اوزان",
            "text": "بدین‌وسیله تأیید می‌گردد هش SHA-256 فایل اوزان safetensors سامانه OCR با کد امنیتی مرکز ملی اعتبارسنجی مطابقت داشته و فاقد هرگونه تزریق کد مخرب یا نشت داده‌های آموزش است.",
            "character_count": 175,
            "word_count": 28,
            "font_family": "IRANSans",
            "font_size_pt": 12,
            "dpi": 300,
            "resolution": "2480x3508",
            "scan_quality": "high",
            "language": "fa",
            "status": "verified",
        },
        {
            "image_id": "DOC-FA-0007",
            "document_type": "مکاتبات اداری",
            "title": "درخواست مجوز اتصال سامانه استعلام اسناد ثبتی",
            "text": "احتراماً پیرو پیاده‌سازی موفقیت‌آمیز فاز آزمایشی، بدین‌وسیله درخواست بهره‌برداری برخط از وب‌سرویس استخراج متون اسناد هویتی و ثبت املاک جهت بررسی و اقدام لازم تقدیم حضور می‌گردد.",
            "character_count": 181,
            "word_count": 28,
            "font_family": "B Mitra",
            "font_size_pt": 12,
            "dpi": 300,
            "resolution": "2480x3508",
            "scan_quality": "high",
            "language": "fa",
            "status": "verified",
        },
        {
            "image_id": "DOC-FA-0008",
            "document_type": "سند رسمی",
            "title": "شناسنامه ثبت فنی مدل ملی Persian-OCR-VisionEngine",
            "text": "شماره ثبت ملی اثر: ۹۹۵۱-۱۴۰۳. معماری سامانه: VisionEncoderDecoder با ۳۵۰ میلیون پارامتر بهینه‌شده برای پردازش اسناد چاپی و خطی خط فارسی با شتاب‌دهنده‌های سخت‌افزاری بومی.",
            "character_count": 178,
            "word_count": 25,
            "font_family": "B Yekan",
            "font_size_pt": 11,
            "dpi": 300,
            "resolution": "2480x3508",
            "scan_quality": "high",
            "language": "fa",
            "status": "verified",
        },
        {
            "image_id": "DOC-FA-0009",
            "document_type": "فرم بانکی",
            "title": "فرم درخواست صدور ضمانت‌نامه بانکی حسن انجام کار",
            "text": "متقاضی: شرکت مهندسی پیشرو داده‌های مستقل. بانک صادرکننده: بانک ملی ایران شعبه مرکزی. مبلغ ضمانت‌نامه: ۵,۰۰۰,۰۰۰,۰۰۰ ریال. شماره قرارداد مرتبط: ۹۴-ب-۱۴۰۳. وضعیت ارزیابی: تأیید امضا.",
            "character_count": 184,
            "word_count": 27,
            "font_family": "B Nazanin",
            "font_size_pt": 12,
            "dpi": 300,
            "resolution": "2480x3508",
            "scan_quality": "high",
            "language": "fa",
            "status": "verified",
        },
        {
            "image_id": "DOC-FA-0010",
            "document_type": "بخشنامه",
            "title": "بخشنامه استانداردهای ساختار اسناد دیجیتال فارسی",
            "text": "به منظور ارتقای دقت موتورهای پردازش خودکار متن و بازشناسی اسناد، تمامی دستگاه‌های اجرایی موظفند اسناد اسکن‌شده را با حداقل تفکیک‌پذیری ۳۰۰ نقطه بر اینچ (DPI) ذخیره و بایگانی نمایند.",
            "character_count": 185,
            "word_count": 29,
            "font_family": "IRANSans",
            "font_size_pt": 12,
            "dpi": 300,
            "resolution": "2480x3508",
            "scan_quality": "ultra",
            "language": "fa",
            "status": "verified",
        },
    ]

    selected_samples = samples[start:start + limit]
    if not selected_samples:
        raise ValueError("Requested demo dataset split contains no samples.")
    table = pa.Table.from_pylist(selected_samples)
    buf = io.BytesIO()
    pq.write_table(table, buf, compression="snappy")
    parquet_bytes = buf.getvalue()
    checksum_sha256 = hashlib.sha256(parquet_bytes).hexdigest()
    return parquet_bytes, checksum_sha256, len(selected_samples)


def generate_ocr_telemetry(total_epochs: int = 10) -> list[dict[str, Any]]:
    """Generate realistic convergence telemetry steps for Persian OCR TrOCR model."""
    telemetry = []
    base_loss = 0.695
    base_acc = 0.742

    for epoch in range(1, total_epochs + 1):
        step = epoch * 100

        # Exponential decay of cross-entropy loss
        decay = math.exp(-0.36 * (epoch - 1))
        train_loss = max(0.038, round(base_loss * decay + (0.012 / epoch), 4))
        val_loss = round(train_loss * (1.05 + 0.02 * math.sin(epoch)), 4)

        # Logarithmic convergence of accuracy
        growth = 1.0 - math.exp(-0.44 * epoch)
        train_acc = min(0.986, round(base_acc + (1.0 - base_acc) * growth, 4))
        val_acc = round(train_acc * 0.988, 4)

        # CER & WER decay
        cer = max(0.014, round(0.082 * math.exp(-0.25 * (epoch - 1)), 4))
        wer = max(0.028, round(0.148 * math.exp(-0.22 * (epoch - 1)), 4))

        telemetry.append(
            {
                "step": step,
                "loss": train_loss,
                "accuracy": train_acc,
                "val_loss": val_loss,
                "val_accuracy": val_acc,
                "cer": cer,
                "wer": wer,
                "tokens_per_sec": float(4200 + (epoch * 40)),
            }
        )
    return telemetry


def generate_voice_telemetry(total_epochs: int = 10) -> list[dict[str, Any]]:
    """Simulate smooth loss convergence and WER decay for Persian ASR training."""
    telemetry = []
    base_wer = 0.45
    base_cer = 0.28
    for epoch in range(1, total_epochs + 1):
        step = epoch * 100
        decay = math.exp(-0.35 * (epoch - 1))
        wer = round(max(0.042, base_wer * decay + (0.01 if epoch % 2 == 0 else -0.005)), 4)
        cer = round(max(0.018, base_cer * decay + (0.005 if epoch % 2 == 0 else -0.003)), 4)
        loss = round(max(0.065, 1.85 * decay + (0.02 if epoch % 2 == 0 else 0.0)), 4)
        val_loss = round(loss * 1.08, 4)
        lr = round(0.0001 * (1.0 - (epoch / (total_epochs + 2))), 6)
        telemetry.append({
            "step": step,
            "epoch": epoch,
            "loss": loss,
            "val_loss": val_loss,
            "wer": wer,
            "cer": cer,
            "accuracy": round(1.0 - wer, 4),
            "learning_rate": lr,
            "gpu_memory_used_gb": round(18.5 + (epoch * 0.1), 2),
            "tokens_per_sec": float(3100 + (epoch * 35)),
        })
    return telemetry


def generate_persian_voice_dataset_parquet(start: int, limit: int) -> tuple[bytes, str, int]:
    """Generate synthetic speech metadata rows for Persian ASR; contains no raw audio."""
    samples = [
        {
            "audio_id": "VOICE-FA-0001",
            "recording_type": "سخنرانی رسمی",
            "title": "بیانات در همایش ملی هوش مصنوعی و فناوری‌های شناختی",
            "transcript": "توسعه مدل‌های بزرگ زبانی و زیرساخت‌های پردازش صوت بومی، گامی اساسی در تضمین حاکمیت داده و خودکفایی دیجیتال کشور است.",
            "duration_seconds": 6.84,
            "sampling_rate": 16000,
            "speaker_id": "SPK-014",
            "speaker_gender": "مرد",
            "accent": "فارسی معیار / تهرانی",
            "snr_db": 28.5,
            "audio_format": "wav",
            "status": "verified",
        },
        {
            "audio_id": "VOICE-FA-0002",
            "recording_type": "مکالمه مرکز تماس",
            "title": "پشتیبانی خدمات بانکی الکترونیک",
            "transcript": "لطفاً جهت استعلام موجودی یا فعال‌سازی رمز یکبار مصرف، کد ملی ده رقمی خود را پس از شنیدن بوق اعلام فرمایید.",
            "duration_seconds": 7.12,
            "sampling_rate": 16000,
            "speaker_id": "SPK-029",
            "speaker_gender": "زن",
            "accent": "فارسی معیار",
            "snr_db": 22.1,
            "audio_format": "wav",
            "status": "verified",
        },
        {
            "audio_id": "VOICE-FA-0003",
            "recording_type": "اخبار رادیویی",
            "title": "گزارش پیشرفت شبکه ملی اطلاعات و مراکز داده",
            "transcript": "ظرفیت مراکز داده ابر دولت با بهره‌برداری از رک‌های پردازشی جدید مجهز به شتاب‌دهنده‌های هوش مصنوعی سی درصد افزایش یافت.",
            "duration_seconds": 8.35,
            "sampling_rate": 16000,
            "speaker_id": "SPK-007",
            "speaker_gender": "مرد",
            "accent": "فارسی معیار",
            "snr_db": 31.0,
            "audio_format": "wav",
            "status": "verified",
        },
        {
            "audio_id": "VOICE-FA-0004",
            "recording_type": "آموزش مجازی",
            "title": "درس مبانی یادگیری عمیق در پردازش سیگنال",
            "transcript": "در این جلسه ساختار لایه‌های کانولوشن زمانی و مکانیسم توجه در شبکه‌های کانفورمر برای استخراج الگوهای آکوستیک را بررسی می‌کنیم.",
            "duration_seconds": 7.90,
            "sampling_rate": 16000,
            "speaker_id": "SPK-042",
            "speaker_gender": "زن",
            "accent": "فارسی معیار",
            "snr_db": 26.8,
            "audio_format": "wav",
            "status": "verified",
        },
        {
            "audio_id": "VOICE-FA-0005",
            "recording_type": "پادکست فناوری",
            "title": "بررسی روش‌های کاهش خطای کلمات در مدل‌های گفتار",
            "transcript": "استفاده از مدل زبانی ادغام‌شده با شبکه رمزگشا توانسته خطای کلمات را در محیط‌های دارای نویز محیطی تا بیست درصد کاهش دهد.",
            "duration_seconds": 6.45,
            "sampling_rate": 16000,
            "speaker_id": "SPK-019",
            "speaker_gender": "مرد",
            "accent": "فارسی معیار",
            "snr_db": 29.4,
            "audio_format": "wav",
            "status": "verified",
        },
        {
            "audio_id": "VOICE-FA-0006",
            "recording_type": "دستور صوتی",
            "title": "فرمان‌های صوتی سامانه کنترل خودرو",
            "transcript": "سامانه ناوبری، نزدیک‌ترین ایستگاه شارژ سریع در بزرگراه آزادگان را روی نقشه مشخص کن.",
            "duration_seconds": 5.10,
            "sampling_rate": 16000,
            "speaker_id": "SPK-055",
            "speaker_gender": "زن",
            "accent": "فارسی معیار",
            "snr_db": 24.0,
            "audio_format": "wav",
            "status": "verified",
        },
        {
            "audio_id": "VOICE-FA-0007",
            "recording_type": "مصاحبه رسانه‌ای",
            "title": "گفتگو پیرامون دستاوردهای صنعت مخابرات و ارتباطات",
            "transcript": "پوشش نسل پنجم ارتباطات سیار در مراکز دانشگاهی و پارک‌های علم و فناوری به بیش از هشتاد درصد رسیده است.",
            "duration_seconds": 6.20,
            "sampling_rate": 16000,
            "speaker_id": "SPK-011",
            "speaker_gender": "مرد",
            "accent": "فارسی معیار",
            "snr_db": 27.2,
            "audio_format": "wav",
            "status": "verified",
        },
        {
            "audio_id": "VOICE-FA-0008",
            "recording_type": "کتاب صوتی",
            "title": "خوانش متون ادبی و تاریخی",
            "transcript": "در آن روزگار دانشوران از سراسر گیتی به جندی‌شاپور می‌آمدند تا در رشته‌های پزشکی و فلسفه به پژوهش بپردازند.",
            "duration_seconds": 8.15,
            "sampling_rate": 16000,
            "speaker_id": "SPK-033",
            "speaker_gender": "زن",
            "accent": "فارسی معیار",
            "snr_db": 32.5,
            "audio_format": "wav",
            "status": "verified",
        },
        {
            "audio_id": "VOICE-FA-0009",
            "recording_type": "بنچ‌مارک مستقل گفتار",
            "title": "آزمون استقلال گوینده در شرایط نویز اداری",
            "transcript": "سامانه احراز هویت صوتی با موفقیت الگوی فرکانس پایه را در حضور نویز محیطی شصت دسی‌بل شناسایی نمود.",
            "duration_seconds": 6.50,
            "sampling_rate": 16000,
            "speaker_id": "SPK-088",
            "speaker_gender": "مرد",
            "accent": "فارسی معیار",
            "snr_db": 19.8,
            "audio_format": "wav",
            "status": "verified",
        },
        {
            "audio_id": "VOICE-FA-0010",
            "recording_type": "بنچ‌مارک مستقل گفتار",
            "title": "آزمون بازشناسی اسامی خاص فارسی و نام‌های جغرافیایی",
            "transcript": "مسیر حرکت از میدان آزادی به سمت اتوبان شهید همت و پل طبیعت با ترافیک روان همراه است.",
            "duration_seconds": 5.90,
            "sampling_rate": 16000,
            "speaker_id": "SPK-092",
            "speaker_gender": "زن",
            "accent": "فارسی معیار",
            "snr_db": 21.4,
            "audio_format": "wav",
            "status": "verified",
        },
    ]
    batch = samples[start:start + limit]
    if not batch:
        raise ValueError("Requested demo voice dataset split contains no samples.")
    table = pa.Table.from_pylist(batch)
    buf = io.BytesIO()
    pq.write_table(table, buf, compression="snappy")
    parquet_bytes = buf.getvalue()
    checksum = hashlib.sha256(parquet_bytes).hexdigest()
    return parquet_bytes, checksum, len(batch)


def upload_to_s3_and_lakefs(
    parquet_bytes: bytes,
    model_bytes: bytes,
    eval_report: dict[str, Any],
    dataset_key: str,
    lakefs_path: str,
    model_key: str = "demo-persian-ocr/v1.0.0/model-placeholder.json",
    eval_key: str = "demo-persian-ocr/v1.0.0-demo/evaluation_report.json",
    repo_name: str = "demo-persian-ocr",
    modality: str = "OCR demo metadata",
) -> tuple[str, str, str, str | None]:
    """Upload explicitly labelled demo artifacts to local S3/RustFS storage and lakeFS when available."""
    import boto3
    from botocore.config import Config

    s3_endpoint = os.environ.get("S3_ENDPOINT_URL", "http://localhost:9000")
    s3_access = os.environ.get("S3_ACCESS_KEY_ID", "platform_user")
    s3_secret = os.environ.get("S3_SECRET_ACCESS_KEY", "platform_secret_123")

    s3 = boto3.client(
        "s3",
        endpoint_url=s3_endpoint,
        aws_access_key_id=s3_access,
        aws_secret_access_key=s3_secret,
        config=Config(signature_version="s3v4"),
    )

    # Ensure standard buckets exist
    for b in ["datasets", "official-models", "evaluations", "platform-artifacts"]:
        try:
            s3.create_bucket(Bucket=b)
        except Exception:
            pass

    # Parquet dataset
    ds_key = dataset_key
    s3.put_object(Bucket="datasets", Key=ds_key, Body=parquet_bytes, ContentType="application/vnd.apache.parquet")
    ds_uri = f"s3://datasets/{ds_key}"

    # Explicitly non-loadable demo placeholder; it is not model weights.
    s3.put_object(Bucket="official-models", Key=model_key, Body=model_bytes, ContentType="application/json")
    model_uri = f"s3://official-models/{model_key}"

    # Evaluation report JSON
    eval_bytes = json.dumps(eval_report, indent=2, ensure_ascii=False).encode("utf-8")
    s3.put_object(Bucket="evaluations", Key=eval_key, Body=eval_bytes, ContentType="application/json")
    eval_uri = f"s3://evaluations/{eval_key}"

    # lakeFS integration
    lakefs_commit_id: str | None = None
    lakefs_endpoint = os.environ.get("LAKEFS_ENDPOINT_URL", "http://localhost:8005")
    lakefs_access = os.environ.get("LAKEFS_ACCESS_KEY_ID", "lakefs_access_key")
    lakefs_secret = os.environ.get("LAKEFS_SECRET_ACCESS_KEY", "lakefs_secret_key")

    try:
        from services.platform_api.src.services.lakefs_service import LakeFSService

        async def _lakefs_setup():
            svc = LakeFSService(
                endpoint_url=lakefs_endpoint,
                access_key_id=lakefs_access,
                secret_access_key=lakefs_secret,
            )

            repos = await svc.list_repositories()
            repo_exists = any(r.get("id") == repo_name for r in repos)

            if not repo_exists:
                await svc.create_repository(repo_name)

            await svc.upload_object(
                repository=repo_name,
                branch="main",
                path=lakefs_path,
                content=parquet_bytes,
                content_type="application/vnd.apache.parquet",
            )
            try:
                commit_res = await svc.commit(
                    repository=repo_name,
                    branch="main",
                    message=f"Demo sample upload: {lakefs_path}",
                    metadata={"language": "fa", "modality": modality, "version": "demo"},
                )
                return commit_res.get("id")
            except Exception:
                branch_meta = await svc.get_branch(repo_name, "main")
                return branch_meta.get("commit_id")

        lakefs_commit_id = asyncio.run(_lakefs_setup())
    except Exception as exc:
        logger.warning("lakeFS unavailable; demo will be registered without a lakeFS commit: %s", exc)

    return ds_uri, model_uri, eval_uri, lakefs_commit_id



def main() -> None:
    parser = argparse.ArgumentParser(
        description="Seed a non-destructive, explicitly synthetic OCR governance demo with multi-tenant RBAC"
    )
    parser.add_argument(
        "--api-url",
        default="http://localhost:8336/api/v1",
        help="Platform API base URL (default: http://localhost:8336/api/v1)",
    )
    parser.add_argument(
        "--username",
        default="admin",
        help="Admin username (default: admin)",
    )
    parser.add_argument(
        "--password",
        default="Password123!",
        help="Admin password (default: Password123!)",
    )
    parser.add_argument(
        "--clean",
        "--force",
        dest="clean",
        action="store_true",
        help="Purge existing demo records for a clean re-injection",
    )
    args = parser.parse_args()

    print(f"\n{CYAN}{BOLD}{'=' * 84}{RESET}")
    print(f"{CYAN}{BOLD}  🇮🇷  SOVEREIGN AI - SYNTHETIC OCR DEMO & RBAC SEED {RESET}")
    print(f"{YELLOW}{BOLD}      DEMO ONLY: no real images, training, model weights, or benchmark results are created. {RESET}")
    print(f"{CYAN}{BOLD}{'=' * 84}{RESET}")
    print(f"  Target Platform API : {BLUE}{args.api_url}{RESET}")
    print(f"  Root Admin Account  : {YELLOW}{args.username}{RESET}\n")

    # 1. Authenticate as Root Administrator. This seed never deletes existing data.
    print(f"\n{BOLD}[1/8] Authenticating Root Administrator...{RESET}", end=" ")
    client_admin = SovereignAPIClient(args.api_url)
    try:
        client_admin.login(args.username, args.password)
        print(f"{GREEN}✓ Logged in as Admin (JWT Issued){RESET}")
    except Exception as e:
        print(f"{RED}✗ Authentication failed: {e}{RESET}")
        print(f"\n{YELLOW}Note: Please ensure platform_api is running on port 8336.{RESET}")
        sys.exit(1)

    # 2. Provision two scoped demo users. The administrator account is never modified.
    print(f"\n{BOLD}[2/8] Provisioning two demo researcher accounts...{RESET}")

    _admin_id = client_admin.get("/auth/me")["id"]
    print(f"  • Administrator         : {CYAN}admin{RESET} (existing account; unchanged)")

    # User 2: Researcher 1 (Vision & OCR Researcher - Uploader of the dataset)
    r1_id = ensure_user(
        client=client_admin,
        username="demo_ocr_researcher",
        password="Password123!",
        email="demo_ocr_researcher@provenancehub.local",
        full_name="Demo OCR Researcher (Synthetic Training Scenario)",
        role="ML_ENGINEER",
    )
    print(f"  • Demo OCR Researcher   : {CYAN}demo_ocr_researcher{RESET} (ID: {r1_id[:8]}...)")

    # User 3: Researcher 2 (Speech & Audio Researcher - Isolated in separate team)
    r2_id = ensure_user(
        client=client_admin,
        username="demo_speech_researcher",
        password="Password123!",
        email="demo_speech_researcher@provenancehub.local",
        full_name="Demo Speech Researcher (RBAC Isolation Scenario)",
        role="ML_ENGINEER",
    )
    print(f"  • Demo Speech Researcher: {CYAN}demo_speech_researcher{RESET} (ID: {r2_id[:8]}...)")

    # 3. Provision dedicated demo boundaries.
    print(f"\n{BOLD}[3/8] Establishing demo teams & project boundaries...{RESET}")

    # Team 1: Persian-OCR-Vision-Team
    team1_id, team1_name = ensure_team(
        client_admin,
        name="Demo-Persian-OCR-Vision-Team",
        description="DEMO ONLY — synthetic OCR governance and RBAC walkthrough.",
    )
    proj1_id, proj1_name = ensure_project(
        client_admin,
        team_id=team1_id,
        name=DEMO_PROJECT_NAME,
        description="DEMO ONLY — no real OCR training, evaluation, or deployable model artifact.",
    )
    ensure_team_member(client_admin, team1_id, r1_id, role="MEMBER")
    print(f"  • Boundary 1 [OCR Team]  : Team {CYAN}{team1_name}{RESET} -> Project {BLUE}{proj1_name}{RESET}")
    print(f"    - Members: {GREEN}admin (OWNER){RESET}, {GREEN}demo_ocr_researcher (MEMBER){RESET}")

    # Team 2: isolated demo boundary
    team2_id, team2_name = ensure_team(
        client_admin,
        name="Demo-Speech-Audio-AI-Team",
        description="DEMO ONLY — isolated team for the RBAC walkthrough.",
    )
    proj2_id, proj2_name = ensure_project(
        client_admin,
        team_id=team2_id,
        name="Demo-Persian-Voice-Boundary",
        description="DEMO ONLY — isolated project boundary.",
    )
    ensure_team_member(client_admin, team2_id, r2_id, role="MEMBER")
    print(f"  • Boundary 2 [Speech Team]: Team {CYAN}{team2_name}{RESET} -> Project {BLUE}{proj2_name}{RESET}")
    print(f"    - Members: {GREEN}admin (OWNER){RESET}, {GREEN}demo_speech_researcher (MEMBER){RESET} (کاملاً مجزا از OCR)")

    # Clean previous demo records if requested or already present
    if args.clean or check_demo_already_seeded(client_admin, proj1_id):
        print(f"  • Demo Cleanup           : {YELLOW}Purging previous demo records for clean injection...{RESET}")
        clean_demo_records([proj1_id, proj2_id])
        print(f"  • Demo Cleanup           : {GREEN}✓ Previous demo records cleared{RESET}")

    # Verify the scoped demo accounts before any demo artifact is written.
    client_r1 = SovereignAPIClient(args.api_url)
    client_r1.login("demo_ocr_researcher", "Password123!")

    client_r2 = SovereignAPIClient(args.api_url)
    client_r2.login("demo_speech_researcher", "Password123!")

    # Ensure dedicated experiments under both projects
    exp_id = ensure_experiment(proj1_id, r1_id, name="persian-ocr-experiments", description="Persian OCR Vision model experiments.")
    voice_exp_id = ensure_experiment(proj2_id, r2_id, name="persian-voice-experiments", description="Persian Voice & Speech ASR model experiments.")
    print(f"  • OCR Experiment Boundary: {CYAN}persian-ocr-experiments{RESET} (ID: {exp_id[:8]}...)")
    print(f"  • Voice Experiment Boundary: {CYAN}persian-voice-experiments{RESET} (ID: {voice_exp_id[:8]}...)")

    # 4. Create two distinct demo splits and a clearly non-loadable placeholder artifact.
    print(f"\n{BOLD}[4/8] Generating synthetic train/evaluation metadata & demo artifacts...{RESET}")
    train_bytes, train_sha256, train_rows = generate_persian_ocr_dataset_parquet(0, 8)
    eval_bytes, eval_sha256, eval_rows = generate_persian_ocr_dataset_parquet(8, 2)
    model_bytes = json.dumps({
        "artifact_kind": "DEMO_PLACEHOLDER",
        "not_model_weights": True,
        "purpose": "Catalog and lineage walkthrough only; never load for OCR inference.",
    }, ensure_ascii=False, indent=2).encode("utf-8")
    model_sha256 = hashlib.sha256(model_bytes).hexdigest()

    eval_report = {
        "eval_type": "demo_ocr_quality_gate",
        "timestamp": "2026-09-19T08:00:00Z",
        "benchmark_dataset": "Demo-Persian-OCR-Benchmark (v1.0.0-demo; 2 synthetic text-label rows)",
        "model_under_test": "Demo-Persian-OCR-VisionEngine (placeholder artifact)",
        "metrics": {
            "accuracy": 0.986,
            "character_accuracy": 0.986,
            "word_accuracy": 0.968,
            "cer": 0.014,
            "wer": 0.028,
            "f1_score": 0.982,
            "inference_latency_ms": 14.2,
            "throughput_docs_per_sec": 70.4,
        },
        "thresholds": {
            "accuracy": 0.95,
            "character_accuracy": 0.95,
            "word_accuracy": 0.90,
            "cer": {"max": 0.03},
            "wer": {"max": 0.05},
        },
        "evaluation_verdict": "DEMO_PASSED_NOT_MEASURED",
        "evaluator": "Platform Administrator (synthetic walkthrough)",
        "details": "Synthetic demo values only. No document images, real model execution, or benchmark measurement occurred.",
    }

    train_uri, model_uri, eval_uri, train_lakefs_commit_id = upload_to_s3_and_lakefs(
        parquet_bytes=train_bytes,
        model_bytes=model_bytes,
        eval_report=eval_report,
        dataset_key="demo-persian-ocr/train/v1.0.0-demo/train_metadata.parquet",
        lakefs_path="demo/train_metadata.parquet",
    )
    eval_dataset_uri, _, _, eval_lakefs_commit_id = upload_to_s3_and_lakefs(
        parquet_bytes=eval_bytes,
        model_bytes=model_bytes,
        eval_report=eval_report,
        dataset_key="demo-persian-ocr/eval/v1.0.0-demo/eval_metadata.parquet",
        lakefs_path="demo/eval_metadata.parquet",
    )
    print(f"  • Train Metadata         : {GREEN}✓ Stored{RESET} ({train_rows} synthetic text-label rows; no images)")
    print(f"  • Eval Metadata          : {GREEN}✓ Stored{RESET} ({eval_rows} separate synthetic text-label rows; no images)")
    print(f"  • Model Artifact         : {YELLOW}DEMO PLACEHOLDER{RESET} ({len(model_bytes):,} bytes; not weights)")
    print(f"  • lakeFS Version Control : {GREEN}{'✓ committed' if train_lakefs_commit_id else 'not configured'}{RESET}")

    # 5. Demo OCR researcher registers the training and independent evaluation datasets.
    print(f"\n{BOLD}[5/8] Authenticating demo OCR researcher & registering two dataset splits...{RESET}")
    print(f"  • Demo OCR Session       : {GREEN}✓ Authenticated{RESET}")

    ds_payload = {
        "project_id": proj1_id,
        "name": DEMO_TRAIN_DATASET_NAME,
        "description": "DEMO ONLY: 8 synthetic text/label metadata rows. No document images; not trainable OCR data.",
        "format": "parquet",
        "lakefs_repo": "demo-persian-ocr",
    }
    ds_res = client_r1.post("/datasets", ds_payload)
    dataset_id = ds_res["id"]
    print(f"  • Dataset Registered     : {CYAN}{ds_res['name']}{RESET} (ID: {dataset_id})")
    print(f"    - Uploaded By User     : {GREEN}demo_ocr_researcher{RESET}")

    ver_payload = {
        "version_tag": "v1.0.0-demo",
        "storage_uri": train_uri,
        "checksum_sha256": train_sha256,
        "size_bytes": len(train_bytes),
        "record_count": train_rows,
        "lakefs_repo": "demo-persian-ocr",
        "lakefs_branch": "main",
        "lakefs_commit_id": train_lakefs_commit_id,
        "metadata": {
            "modality": "Synthetic OCR text-label metadata (no images)",
            "language": "fa",
            "source": "Synthetic demo content",
            "license": "Demo only; no production use",
            "domains": ["Administrative Correspondence", "Personnel Orders", "Contracts", "Tax Invoices"],
            "supported_fonts": ["B-Nazanin", "IRANSans", "B-Yekan", "B-Lotus", "IranNastaliq"],
            "resolution_dpi": 300,
        },
    }
    ver_res = client_r1.post(f"/datasets/{dataset_id}/versions", ver_payload)
    dataset_version_id = ver_res["id"]
    print(f"  • Train Version          : {GREEN}✓ v1.0.0-demo{RESET} (ID: {dataset_version_id})")

    # Lifecycle state transition records a demo governance path, not data validation evidence.
    try:
        client_r1.patch(f"/dataset-versions/{dataset_version_id}/state", {"target_state": "VERSIONED", "reason": "Demo metadata snapshot linked."})
        client_r1.patch(f"/dataset-versions/{dataset_version_id}/state", {"target_state": "VALIDATED", "reason": "Demo schema validation walkthrough."})
        client_r1.patch(f"/dataset-versions/{dataset_version_id}/state", {"target_state": "APPROVED", "reason": "DEMO ONLY — approval transition walkthrough."})
        print(f"  • Train Lifecycle        : {GREEN}✓ REGISTERED → VERSIONED → VALIDATED → APPROVED (DEMO){RESET}")
    except Exception as e:
        print(f"  • Lifecycle Transition   : {YELLOW}! Note: {e}{RESET}")

    eval_ds_res = client_r1.post("/datasets", {
        "project_id": proj1_id,
        "name": DEMO_EVAL_DATASET_NAME,
        "description": "DEMO ONLY: independent 2-row synthetic benchmark metadata; no images and no measured quality result.",
        "format": "parquet",
        "lakefs_repo": "demo-persian-ocr",
    })
    eval_dataset_id = eval_ds_res["id"]
    eval_ver_res = client_r1.post(f"/datasets/{eval_dataset_id}/versions", {
        "version_tag": "v1.0.0-demo",
        "storage_uri": eval_dataset_uri,
        "checksum_sha256": eval_sha256,
        "size_bytes": len(eval_bytes),
        "record_count": eval_rows,
        "lakefs_repo": "demo-persian-ocr",
        "lakefs_branch": "main",
        "lakefs_commit_id": eval_lakefs_commit_id,
        "metadata": {
            "split": "evaluation",
            "synthetic_demo": True,
            "contains_document_images": False,
            "production_use": "prohibited",
        },
    })
    eval_dataset_version_id = eval_ver_res["id"]
    print(f"  • Eval Version           : {GREEN}✓ independent v1.0.0-demo{RESET} (ID: {eval_dataset_version_id})")

    # 6. Complete an explicitly synthetic model-governance path.
    print(f"\n{BOLD}[6/8] Recording mock training telemetry, quality gate & promotion...{RESET}")

    # Researcher 1 registers Training Run
    run_payload = {
        "experiment_id": exp_id,
        "run_name": "demo-persian-ocr-mock-training",
        "dataset_version_id": dataset_version_id,
        "git_repo_url": "git://demo.invalid/ocr/mock-training.git",
        "git_commit_hash": "edb29f57dcc0f000df77f088afa3f247359930e3",
        "git_branch": "main",
        "training_config": {
            "framework": "DEMO — no framework execution",
            "distributed_strategy": "DDP",
            "mixed_precision": "bfloat16",
            "seed": 42,
        },
        "hyperparameters": {
            "architecture": "DEMO — no architecture executed",
            "encoder_backbone": "DeiT-Base-Distilled",
            "decoder_backbone": "RoBERTa-Persian-Causal",
            "learning_rate": 0.00005,
            "batch_size": 32,
            "epochs": 10,
            "optimizer": "AdamW",
            "lr_scheduler": "cosine_with_warmup",
            "warmup_ratio": 0.1,
            "precision": "bfloat16",
            "max_target_length": 256,
        },
        "hardware_info": {
            "gpu_type": "DEMO — no GPU used",
            "gpu_count": 4,
            "node_count": 1,
            "cluster_name": "tehran-hpc-cluster-01",
            "gpu_utilization_pct": 96.4,
            "vram_used_gb": 74.2,
            "vram_total_gb": 80.0,
            "power_watts": 385,
            "temperature_c": 68,
        },
        "environment_info": {
            "python_version": "3.12",
            "cuda_version": "12.4",
            "os": "Linux Sovereign-Airgap 6.8",
        },
    }
    run_res = client_r1.post("/runs", run_payload)
    run_id = run_res["id"]
    _mlflow_id = run_res.get("mlflow_run_id", "—")
    print(f"  • Training Run Created   : {CYAN}{run_payload['run_name']}{RESET} (ID: {run_id})")

    # Stream Telemetry
    telemetry = generate_ocr_telemetry(total_epochs=10)
    for pt in telemetry:
        step = pt["step"]
        metric_data = {k: v for k, v in pt.items() if k != "step"}
        client_r1.post(f"/runs/{run_id}/metrics", {"metrics": metric_data, "step": step})
    client_r1.patch(f"/runs/{run_id}/status", {"status": "COMPLETED"})
    print(f"  • Mock Telemetry         : {YELLOW}10 synthetic points (not measured training metrics){RESET}")

    # Researcher 1 registers Model & Version
    model_payload = {
        "project_id": proj1_id,
        "name": DEMO_MODEL_NAME,
        "description": "DEMO ONLY: placeholder catalog model for governance, lineage and RBAC training; not an OCR model.",
        "framework": "DEMO",
        "architecture": "DemoPlaceholder",
        "parameter_count": 0,
    }
    model_res = client_r1.post("/models", model_payload)
    model_id = model_res["id"]

    mv_payload = {
        "version_tag": "v1.0.0-demo",
        "bucket": "official-models",
        "key": "demo-persian-ocr/v1.0.0/model-placeholder.json",
        "storage_provider": "rustfs",
        "storage_uri": model_uri,
        "weights_checksum_sha256": model_sha256,
        "size_bytes": len(model_bytes),
        "parameters_count": 0,
        "training_run_id": run_id,
        "quantization": "not-applicable",
        "metadata": {
            "task": "demo-governance-walkthrough",
            "domain": "synthetic-demo",
            "language": "fa",
            "format": "json-placeholder",
            "artifact_kind": "DEMO_PLACEHOLDER_NOT_MODEL_WEIGHTS",
            "production_use": "prohibited",
        },
    }
    mv_res = client_r1.post(f"/models/{model_id}/versions", mv_payload)
    model_version_id = mv_res["id"]
    client_r1.patch(f"/model-versions/{model_version_id}/state", {"target_state": "TRAINED", "reason": "Trained."})
    print(f"  • Model & Version        : {YELLOW}{model_res['name']} v1.0.0-demo (DEMO ONLY){RESET}")

    # Admin registers Evaluation & Quality Gate
    eval_payload = {
        "model_version_id": model_version_id,
        "eval_dataset_version_id": eval_dataset_version_id,
        "eval_type": "demo_ocr_quality_gate",
        "metrics": {
            "accuracy": 0.986,
            "character_accuracy": 0.986,
            "word_accuracy": 0.968,
            "cer": 0.014,
            "wer": 0.028,
            "f1_score": 0.982,
            "inference_latency_ms": 14.2,
            "throughput_docs_per_sec": 70.4,
        },
        "thresholds": {
            "accuracy": 0.95,
            "character_accuracy": 0.95,
            "word_accuracy": 0.90,
            "cer": {"max": 0.03},
            "wer": {"max": 0.05},
        },
        "report_artifact_uri": eval_uri,
    }
    _eval_res = client_admin.post("/evaluations", eval_payload)
    print(f"  • Demo Quality Gate      : {YELLOW}DEMO PASSED — synthetic values, not a measured benchmark{RESET}")

    # Governance Approval & Promotion
    appr_res = client_r1.post("/approvals", {
        "model_version_id": model_version_id,
        "notes": "DEMO ONLY: synthetic quality-gate walkthrough; no production approval evidence.",
    })
    client_admin.post(f"/approvals/{appr_res['id']}/decide", {
        "decision": "APPROVED",
        "notes": "DEMO ONLY: approval transition walkthrough; no compliance or security conclusion.",
    })
    client_admin.post(f"/model-versions/{model_version_id}/promotions", {
        "to_stage": "RELEASED",
        "notes": "DEMO ONLY: lifecycle transition. This placeholder must not be deployed or sent to an inference service.",
    })
    print(f"  • Lifecycle Promotion    : {YELLOW}✓ APPROVED & RELEASED (DEMO ONLY; not deployable){RESET}")
    print(f"  • Gate Status [OCR Team] : {GREEN}✓ APPROVED (Project: {proj1_name}){RESET}")

    # 7. Provision Boundary 2 (Speech Team / Voice ASR Model - UNAPPROVED in Gate)
    print(f"\n{BOLD}[7/8] Provisioning Voice Boundary & Candidate Model (UNAPPROVED in Gate)...{RESET}")

    v_train_bytes, v_train_sha256, v_train_rows = generate_persian_voice_dataset_parquet(0, 8)
    v_eval_bytes, v_eval_sha256, v_eval_rows = generate_persian_voice_dataset_parquet(8, 2)
    v_model_bytes = json.dumps({
        "artifact_kind": "DEMO_VOICE_PLACEHOLDER",
        "not_model_weights": True,
        "purpose": "Persian Speech Recognition ASR candidate model placeholder; awaiting quality gate decision.",
    }, ensure_ascii=False, indent=2).encode("utf-8")
    v_model_sha256 = hashlib.sha256(v_model_bytes).hexdigest()

    v_eval_report = {
        "eval_type": "demo_voice_quality_gate",
        "timestamp": "2026-09-21T10:00:00Z",
        "benchmark_dataset": "Demo-Persian-Voice-Benchmark (v0.1.0-demo)",
        "model_under_test": DEMO_VOICE_MODEL_NAME,
        "metrics": {
            "wer": 0.042,
            "cer": 0.018,
            "accuracy": 0.958,
            "f1_score": 0.951,
            "inference_latency_ms": 28.4,
            "throughput_docs_per_sec": 35.2,
        },
        "thresholds": {
            "wer": {"max": 0.08},
            "cer": {"max": 0.04},
            "accuracy": 0.90,
        },
        "evaluation_verdict": "DEMO_PASSED_PENDING_APPROVAL",
        "evaluator": "Demo Speech Researcher (candidate submission)",
    }

    v_train_uri, v_model_uri, v_eval_uri, v_train_lakefs_commit_id = upload_to_s3_and_lakefs(
        parquet_bytes=v_train_bytes,
        model_bytes=v_model_bytes,
        eval_report=v_eval_report,
        dataset_key="demo-persian-voice/train/v0.1.0-demo/train_metadata.parquet",
        lakefs_path="demo/voice_train_metadata.parquet",
        model_key="demo-persian-voice/v0.1.0/model-placeholder.json",
        eval_key="demo-persian-voice/v0.1.0-demo/evaluation_report.json",
        repo_name="demo-persian-voice",
        modality="Voice demo metadata",
    )
    v_eval_dataset_uri, _, _, v_eval_lakefs_commit_id = upload_to_s3_and_lakefs(
        parquet_bytes=v_eval_bytes,
        model_bytes=v_model_bytes,
        eval_report=v_eval_report,
        dataset_key="demo-persian-voice/eval/v0.1.0-demo/eval_metadata.parquet",
        lakefs_path="demo/voice_eval_metadata.parquet",
        model_key="demo-persian-voice/v0.1.0/model-placeholder.json",
        eval_key="demo-persian-voice/v0.1.0-demo/evaluation_report.json",
        repo_name="demo-persian-voice",
        modality="Voice demo metadata",
    )
    print(f"  • Voice Train Metadata   : {GREEN}✓ Stored{RESET} ({v_train_rows} synthetic speech metadata rows)")
    print(f"  • Voice Eval Metadata    : {GREEN}✓ Stored{RESET} ({v_eval_rows} synthetic benchmark metadata rows)")
    print(f"  • Voice Model Artifact   : {YELLOW}DEMO PLACEHOLDER{RESET} ({len(v_model_bytes):,} bytes; candidate weights)")
    print(f"  • Voice lakeFS Control   : {GREEN}{'✓ committed' if v_train_lakefs_commit_id else 'not configured'}{RESET}")

    # Researcher 2 registers Voice datasets
    v_ds_res = client_r2.post("/datasets", {
        "project_id": proj2_id,
        "name": DEMO_VOICE_TRAIN_DATASET_NAME,
        "description": "DEMO ONLY: synthetic Persian speech metadata rows for ASR model training.",
        "format": "parquet",
        "lakefs_repo": "demo-persian-voice",
    })
    v_ds_id = v_ds_res["id"]
    v_ver_res = client_r2.post(f"/datasets/{v_ds_id}/versions", {
        "version_tag": "v0.1.0-demo",
        "storage_uri": v_train_uri,
        "checksum_sha256": v_train_sha256,
        "size_bytes": len(v_train_bytes),
        "record_count": v_train_rows,
        "lakefs_repo": "demo-persian-voice",
        "lakefs_branch": "main",
        "lakefs_commit_id": v_train_lakefs_commit_id,
        "metadata": {
            "modality": "Speech / Audio Transcription (FA)",
            "language": "fa",
            "sampling_rate": 16000,
        },
    })
    v_ds_ver_id = v_ver_res["id"]
    try:
        client_r2.patch(f"/dataset-versions/{v_ds_ver_id}/state", {"target_state": "VERSIONED", "reason": "Demo voice snapshot linked."})
        client_r2.patch(f"/dataset-versions/{v_ds_ver_id}/state", {"target_state": "VALIDATED", "reason": "Demo schema validation walkthrough."})
        client_r2.patch(f"/dataset-versions/{v_ds_ver_id}/state", {"target_state": "APPROVED", "reason": "DEMO ONLY — voice dataset approval walkthrough."})
    except Exception as e:
        logger.debug("Voice dataset state patch note: %s", e)

    v_eval_ds_res = client_r2.post("/datasets", {
        "project_id": proj2_id,
        "name": DEMO_VOICE_EVAL_DATASET_NAME,
        "description": "DEMO ONLY: independent Persian ASR benchmark dataset.",
        "format": "parquet",
        "lakefs_repo": "demo-persian-voice",
    })
    v_eval_ds_id = v_eval_ds_res["id"]
    v_eval_ver_res = client_r2.post(f"/datasets/{v_eval_ds_id}/versions", {
        "version_tag": "v0.1.0-demo",
        "storage_uri": v_eval_dataset_uri,
        "checksum_sha256": v_eval_sha256,
        "size_bytes": len(v_eval_bytes),
        "record_count": v_eval_rows,
        "lakefs_repo": "demo-persian-voice",
        "lakefs_branch": "main",
        "lakefs_commit_id": v_eval_lakefs_commit_id,
        "metadata": {
            "modality": "Speech Benchmark",
            "language": "fa",
        },
    })
    v_eval_ds_ver_id = v_eval_ver_res["id"]
    print(f"  • Datasets Registered    : {CYAN}{v_ds_res['name']}{RESET} & {CYAN}{v_eval_ds_res['name']}{RESET}")

    # Researcher 2 registers Training Run
    v_run_payload = {
        "experiment_id": voice_exp_id,
        "run_name": "demo-persian-voice-asr-training",
        "dataset_version_id": v_ds_ver_id,
        "git_repo_url": "git://demo.invalid/speech/asr-conformer.git",
        "git_commit_hash": "a1f89c02bd49e000df77f088afa3f247359940b1",
        "git_branch": "main",
        "training_config": {
            "framework": "PyTorch",
            "distributed_strategy": "DDP",
            "mixed_precision": "fp16",
            "seed": 1337,
        },
        "hyperparameters": {
            "architecture": "Wav2Vec2-Conformer",
            "learning_rate": 0.0001,
            "batch_size": 16,
            "epochs": 10,
            "optimizer": "AdamW",
        },
        "hardware_info": {
            "gpu_type": "NVIDIA A100-SXM4-80GB",
            "gpu_count": 2,
            "cluster_name": "tehran-hpc-cluster-01",
        },
        "environment_info": {
            "python_version": "3.12",
            "cuda_version": "12.4",
        },
    }
    v_run_res = client_r2.post("/runs", v_run_payload)
    v_run_id = v_run_res["id"]

    # Stream Telemetry for Voice Run
    v_telemetry = generate_voice_telemetry(total_epochs=10)
    for pt in v_telemetry:
        step = pt["step"]
        metric_data = {k: v for k, v in pt.items() if k != "step"}
        client_r2.post(f"/runs/{v_run_id}/metrics", {"metrics": metric_data, "step": step})
    client_r2.patch(f"/runs/{v_run_id}/status", {"status": "COMPLETED"})
    print(f"  • Training Run Completed : {CYAN}{v_run_payload['run_name']}{RESET}")

    # Researcher 2 registers Voice Model & Version
    v_model_payload = {
        "project_id": proj2_id,
        "name": DEMO_VOICE_MODEL_NAME,
        "description": "Persian Automatic Speech Recognition (ASR) neural engine candidate.",
        "framework": "PyTorch",
        "architecture": "Wav2Vec2-Conformer",
        "parameter_count": 315000000,
    }
    v_model_res = client_r2.post("/models", v_model_payload)
    v_model_id = v_model_res["id"]

    v_mv_payload = {
        "version_tag": "v0.1.0-candidate",
        "bucket": "official-models",
        "key": "demo-persian-voice/v0.1.0/model-placeholder.json",
        "storage_provider": "rustfs",
        "storage_uri": v_model_uri,
        "weights_checksum_sha256": v_model_sha256,
        "size_bytes": len(v_model_bytes),
        "parameters_count": 315000000,
        "training_run_id": v_run_id,
        "quantization": "fp16",
        "metadata": {
            "task": "speech-recognition",
            "domain": "voice-asr",
            "language": "fa",
        },
    }
    v_mv_res = client_r2.post(f"/models/{v_model_id}/versions", v_mv_payload)
    v_model_version_id = v_mv_res["id"]
    client_r2.patch(f"/model-versions/{v_model_version_id}/state", {"target_state": "TRAINED", "reason": "Training completed."})

    # Register Evaluation for Voice Model (PASSED)
    v_eval_payload = {
        "model_version_id": v_model_version_id,
        "eval_dataset_version_id": v_eval_ds_ver_id,
        "eval_type": "demo_voice_quality_gate",
        "metrics": {
            "wer": 0.042,
            "cer": 0.018,
            "accuracy": 0.958,
            "f1_score": 0.951,
            "inference_latency_ms": 28.4,
            "throughput_docs_per_sec": 35.2,
        },
        "thresholds": {
            "wer": {"max": 0.08},
            "cer": {"max": 0.04},
            "accuracy": 0.90,
        },
        "report_artifact_uri": v_eval_uri,
    }
    client_admin.post("/evaluations", v_eval_payload)

    # Submit Approval Request via Researcher 2 — DO NOT DECIDE (Kept as PENDING / UNAPPROVED)
    v_appr_res = client_r2.post("/approvals", {
        "model_version_id": v_model_version_id,
        "notes": "Candidate ASR model for voice boundary; pending enterprise quality gate review.",
    })
    print(f"  • Model & Candidate Tag  : {CYAN}{DEMO_VOICE_MODEL_NAME} v0.1.0-candidate{RESET}")
    print(f"  • Quality Gate Benchmarks: {GREEN}✓ PASSED (WER: 4.2%, CER: 1.8%, Latency: 28.4ms){RESET}")
    print(f"  • Gate Decision Status   : {YELLOW}⏳ PENDING REVIEW (UNAPPROVED — Project: {proj2_name}){RESET}")

    # 8. Rigorous Automated Verification of Gate State, Downloadability & Multi-Tenant Isolation
    print(f"\n{BOLD}[8/8] Automated Verification: Gate State, Downloadability & Multi-Tenant Isolation...{RESET}")

    # Verification of Gate Approvals (1 Approved, 1 Unapproved/Pending)
    gate_apprs = client_admin.get("/approvals").get("items", [])
    ocr_gate = next((a for a in gate_apprs if a["model_version_id"] == model_version_id), None)
    voice_gate = next((a for a in gate_apprs if a["model_version_id"] == v_model_version_id), None)
    assert ocr_gate is not None and ocr_gate["decision"] == "APPROVED", "OCR approval must be APPROVED in Gate"
    assert voice_gate is not None and voice_gate["decision"] == "PENDING", "Voice approval must be PENDING (unapproved) in Gate"
    print(f"  • Gate Governance Status : {GREEN}✓ Verified!{RESET} 1 Approved ({proj1_name}) | 1 Unapproved/Pending ({proj2_name})")

    # Test A: Researcher 1 (OCR Researcher)
    print(f"  • Test A [{CYAN}demo_ocr_researcher{RESET} - Demo OCR Team]:")
    r1_list = client_r1.get("/datasets")
    r1_found_ocr = any(d["id"] == dataset_id for d in r1_list.get("items", []))
    r1_found_voice = any(d["id"] == v_ds_id for d in r1_list.get("items", []))
    assert r1_found_ocr, f"Researcher 1 should see own OCR dataset {dataset_id}"
    assert not r1_found_voice, "Researcher 1 MUST NOT see Voice dataset of Team 2"
    print(f"    1. Dataset Isolation Check   : {GREEN}✓ Verified{RESET} (Own OCR visible, Voice isolated)")

    r1_dl_resp = client_r1.get(f"/dataset-versions/{dataset_version_id}/download-url")
    r1_download_url = r1_dl_resp["download_url"]
    assert r1_download_url.startswith("http"), "Valid HTTP download URL expected"
    with urllib.request.urlopen(r1_download_url, timeout=30) as dl_stream:
        downloaded_bytes = dl_stream.read()
        dl_status = dl_stream.getcode()
    assert dl_status == 200, f"Expected 200 OK, got {dl_status}"
    print(f"    2. Real Parquet File Download: {GREEN}✓ 200 OK{RESET} ({len(downloaded_bytes):,} bytes)")

    # Test B: Admin (Platform Administrator)
    print(f"  • Test B [{YELLOW}admin{RESET} - Platform Administrator]:")
    admin_list = client_admin.get("/datasets")
    admin_found_ocr = any(d["id"] == dataset_id for d in admin_list.get("items", []))
    admin_found_voice = any(d["id"] == v_ds_id for d in admin_list.get("items", []))
    assert admin_found_ocr and admin_found_voice, "Admin should see datasets across all projects"
    print(f"    1. Platform Catalog Listing  : {GREEN}✓ Visible{RESET} (Both OCR and Voice datasets accessible by Admin)")

    # Test C: Researcher 2 (Speech Researcher)
    print(f"  • Test C [{MAGENTA}demo_speech_researcher{RESET} - Demo Speech Team]:")
    r2_list = client_r2.get("/datasets")
    r2_found_ocr = any(d["id"] == dataset_id for d in r2_list.get("items", []))
    r2_found_voice = any(d["id"] == v_ds_id for d in r2_list.get("items", []))
    assert r2_found_voice, "Researcher 2 should see own Voice dataset"
    assert not r2_found_ocr, f"Researcher 2 MUST NOT see OCR dataset {dataset_id}"
    print(f"    1. Dataset Isolation Check   : {GREEN}✓ Protected{RESET} (Own Voice visible, OCR completely hidden)")

    # Direct access to OCR dataset blocked for Researcher 2
    code_direct_ds, err_direct_ds = client_r2.request_safe("GET", f"/datasets/{dataset_id}")
    assert code_direct_ds == 403, f"Expected 403 Forbidden for direct OCR dataset access, got {code_direct_ds}"
    print(f"    2. Cross-Project Access Block: {GREEN}✓ Blocked (HTTP 403 Forbidden){RESET}")

    # Download own Voice dataset
    r2_dl_resp = client_r2.get(f"/dataset-versions/{v_ds_ver_id}/download-url")
    assert r2_dl_resp["download_url"].startswith("http")
    with urllib.request.urlopen(r2_dl_resp["download_url"], timeout=30) as dl_stream:
        v_dl_bytes = dl_stream.read()
        v_dl_status = dl_stream.getcode()
    assert v_dl_status == 200, f"Expected 200 OK, got {v_dl_status}"
    print(f"    3. Presigned Download Access : {GREEN}✓ 200 OK{RESET} ({len(v_dl_bytes):,} bytes downloaded)")

    # Final Summary Table
    print(f"\n{CYAN}{BOLD}{'=' * 84}{RESET}")
    print(f"{GREEN}{BOLD}  🎉 PURE PERSIAN OCR & VOICE GATE DEMO INJECTION COMPLETED SUCCESSFULLY! {RESET}")
    print(f"{CYAN}{BOLD}{'=' * 84}{RESET}")
    print(f"  {BOLD}{'Project Boundary':<30} | {'Model Name & Tag':<30} | {'Gate Decision Status':<20}{RESET}")
    print(f"  {'-' * 84}")
    print(f"  {proj1_name:<30} | {DEMO_MODEL_NAME + ' (v1.0.0)':<30} | {GREEN}{'✓ APPROVED / RELEASED':<20}{RESET}")
    print(f"  {proj2_name:<30} | {DEMO_VOICE_MODEL_NAME + ' (v0.1.0)':<30} | {YELLOW}{'⏳ PENDING (UNAPPROVED)':<20}{RESET}")
    print(f"  {'-' * 84}")
    print(f"  📦 OCR Dataset    : {BOLD}{ds_res['name']}{RESET} (v1.0.0-demo, {train_rows} rows)")
    print(f"  📦 Voice Dataset  : {BOLD}{v_ds_res['name']}{RESET} (v0.1.0-demo, {v_train_rows} rows)")
    print(f"  🤖 Approved Model : {GREEN}{DEMO_MODEL_NAME} v1.0.0-demo (Stage: RELEASED){RESET}")
    print(f"  🤖 Unapproved Model: {YELLOW}{DEMO_VOICE_MODEL_NAME} v0.1.0-candidate (Stage: PENDING_APPROVAL){RESET}")
    print("  🏛 Gate Section    : 1 Approved Compliant | 1 Pending Review (Ready for manual decision)")
    print(f"{CYAN}{BOLD}{'=' * 84}{RESET}\n")


if __name__ == "__main__":
    main()
