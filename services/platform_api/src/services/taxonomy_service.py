"""Business service for Task Types and ML Taxonomies Management."""

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from services.platform_api.src.core.exceptions import (
    ConflictException,
    EntityNotFoundError,
    ForbiddenError,
)
from services.platform_api.src.models.base import Base
from services.platform_api.src.models.dataset import DatasetVersion
from services.platform_api.src.models.enums import AuditAction
from services.platform_api.src.models.model import Model, ModelVersion
from services.platform_api.src.models.taxonomy import (
    ArchitectureFamily,
    FrameworkTaxonomy,
    TaskType,
    TaxonomyCategory,
)
from services.platform_api.src.models.user import User
from services.platform_api.src.schemas.taxonomy import (
    ArchitectureFamilyCreate,
    ArchitectureFamilyUpdate,
    FrameworkTaxonomyCreate,
    FrameworkTaxonomyUpdate,
    TaskTypeCreate,
    TaskTypeUpdate,
    TaxonomyCategoryCreate,
    TaxonomyCategoryUpdate,
)
from services.platform_api.src.services.audit_service import AuditService

DEFAULT_TAXONOMIES: list[dict[str, Any]] = [
    # OCR & Document Intelligence
    {"slug": "ocr", "name": "Optical Character Recognition (OCR)", "category": "ocr", "description": "Extract printed text from scans, PDFs, and photos.", "icon_type": "scan", "sort_order": 1},
    {"slug": "handwriting-recognition", "name": "Handwriting Recognition (HTR)", "category": "ocr", "description": "Transcribe handwritten documents and historical manuscripts.", "icon_type": "edit-3", "sort_order": 2},
    {"slug": "document-question-answering", "name": "Document Question Answering (DocVQA)", "category": "ocr", "description": "Visual and multimodal document QA over layout and typography.", "icon_type": "help-circle", "sort_order": 3},
    {"slug": "document-layout-analysis", "name": "Document Layout Analysis", "category": "ocr", "description": "Detect headers, paragraphs, figures, and bounding zones.", "icon_type": "layout", "sort_order": 4},
    {"slug": "table-extraction", "name": "Table Recognition & Extraction", "category": "ocr", "description": "Structure tabular data from documents into structured JSON/CSV.", "icon_type": "table", "sort_order": 5},
    {"slug": "visual-information-extraction", "name": "Visual Information Extraction (KIE)", "category": "ocr", "description": "Key information extraction from forms, receipts, and invoices.", "icon_type": "file-text", "sort_order": 6},

    # Computer Vision & Multimodal
    {"slug": "image-text-to-text", "name": "Image-Text-to-Text (Vision-Language / VLM)", "category": "computer-vision", "description": "Multimodal reasoning over visual scenes and textual prompts.", "icon_type": "eye", "sort_order": 10},
    {"slug": "image-to-text", "name": "Image-to-Text / Captioning", "category": "computer-vision", "description": "Generate descriptive captions for images.", "icon_type": "image", "sort_order": 11},
    {"slug": "image-classification", "name": "Image Classification", "category": "computer-vision", "description": "Categorize images into discrete taxonomic classes.", "icon_type": "grid", "sort_order": 12},
    {"slug": "object-detection", "name": "Object Detection", "category": "computer-vision", "description": "Detect, label, and localize objects with bounding boxes.", "icon_type": "crosshair", "sort_order": 13},
    {"slug": "image-segmentation", "name": "Image Segmentation", "category": "computer-vision", "description": "Pixel-level semantic or instance segmentation.", "icon_type": "layers", "sort_order": 14},
    {"slug": "text-to-image", "name": "Text-to-Image", "category": "computer-vision", "description": "Generate synthetic images and photorealistic assets from text.", "icon_type": "palette", "sort_order": 15},
    {"slug": "image-to-image", "name": "Image-to-Image", "category": "computer-vision", "description": "Image enhancement, inpainting, super-resolution, and style transfer.", "icon_type": "refresh-cw", "sort_order": 16},
    {"slug": "text-to-video", "name": "Text-to-Video", "category": "computer-vision", "description": "Generate dynamic video sequences from text prompts.", "icon_type": "film", "sort_order": 17},

    # NLP
    {"slug": "text-generation", "name": "Text Generation", "category": "nlp", "description": "Autoregressive generation, instruction-following, and dialogue.", "icon_type": "file-text", "sort_order": 20},
    {"slug": "reasoning", "name": "Reasoning & Math", "category": "nlp", "description": "Chain-of-thought, logical deduction, and mathematical proofs.", "icon_type": "cpu", "sort_order": 21},
    {"slug": "code-generation", "name": "Code Generation", "category": "nlp", "description": "Synthesize source code, docstrings, and software tests.", "icon_type": "code", "sort_order": 22},
    {"slug": "feature-extraction", "name": "Feature Extraction / Embeddings", "category": "nlp", "description": "Dense vector representations for semantic search and retrieval.", "icon_type": "network", "sort_order": 23},
    {"slug": "text-classification", "name": "Text Classification", "category": "nlp", "description": "Sentiment analysis, topic tagging, and spam detection.", "icon_type": "tag", "sort_order": 24},
    {"slug": "translation", "name": "Translation", "category": "nlp", "description": "Cross-lingual neural machine translation.", "icon_type": "globe", "sort_order": 25},
    {"slug": "summarization", "name": "Summarization", "category": "nlp", "description": "Abstractive and extractive summary generation.", "icon_type": "minimize-2", "sort_order": 26},
    {"slug": "any-to-any", "name": "Any-to-Any", "category": "nlp", "description": "Omni-modal multi-directional foundation models.", "icon_type": "sparkles", "sort_order": 27},

    # Audio & Speech
    {"slug": "speech-recognition", "name": "Speech Recognition (ASR)", "category": "audio", "description": "Speech-to-text transcription for voice and audio.", "icon_type": "mic", "sort_order": 30},
    {"slug": "text-to-speech", "name": "Text-to-Speech (TTS)", "category": "audio", "description": "Natural speech synthesis and voice cloning.", "icon_type": "volume-2", "sort_order": 31},
    {"slug": "audio-classification", "name": "Audio Classification", "category": "audio", "description": "Acoustic event detection and audio categorizing.", "icon_type": "radio", "sort_order": 32},

    # Tabular & Time-Series
    {"slug": "tabular", "name": "Tabular Analysis", "category": "tabular", "description": "Structured table classification, regression, and ranking.", "icon_type": "database", "sort_order": 40},
    {"slug": "time-series", "name": "Time Series Forecasting", "category": "tabular", "description": "Predictive temporal analytics and anomaly detection.", "icon_type": "trending-up", "sort_order": 41},
]

DEFAULT_ARCHITECTURE_FAMILIES: list[dict[str, Any]] = [
    {
        "slug": "trocr",
        "name": "TrOCR",
        "category": "ocr",
        "description": "Transformer-based Optical Character Recognition with Vision Encoder and Autoregressive Text Decoder.",
        "default_framework": "PyTorch",
        "supported_tasks": ["ocr", "handwriting-recognition"],
        "architecture_classes": ["VisionEncoderDecoderModel", "TrOCRForCTC"],
        "sort_order": 1,
    },
    {
        "slug": "vision-encoder-decoder",
        "name": "VisionEncoderDecoderModel",
        "category": "ocr",
        "description": "Encoder-decoder model mapping visual feature representations directly into target textual sequences.",
        "default_framework": "PyTorch",
        "supported_tasks": ["ocr", "image-to-text"],
        "architecture_classes": ["VisionEncoderDecoderModel"],
        "sort_order": 2,
    },
    {
        "slug": "layoutlmv3",
        "name": "LayoutLMv3",
        "category": "ocr",
        "description": "Multimodal Transformer combining text, layout coordinates, and visual patches for document AI.",
        "default_framework": "PyTorch",
        "supported_tasks": ["visual-information-extraction", "table-extraction", "document-layout-analysis"],
        "architecture_classes": ["LayoutLMv3ForSequenceClassification", "LayoutLMv3ForTokenClassification"],
        "sort_order": 3,
    },
    {
        "slug": "layoutlmv2",
        "name": "LayoutLMv2",
        "category": "ocr",
        "description": "Second-generation multimodal document understanding model with 2D spatial position embeddings.",
        "default_framework": "PyTorch",
        "supported_tasks": ["visual-information-extraction", "document-question-answering"],
        "architecture_classes": ["LayoutLMv2ForTokenClassification"],
        "sort_order": 4,
    },
    {
        "slug": "layoutlm",
        "name": "LayoutLM",
        "category": "ocr",
        "description": "Joint pre-training of text and layout for document image understanding.",
        "default_framework": "PyTorch",
        "supported_tasks": ["visual-information-extraction", "document-question-answering"],
        "architecture_classes": ["LayoutLMForTokenClassification"],
        "sort_order": 5,
    },
    {
        "slug": "yolo",
        "name": "YOLO",
        "category": "computer-vision",
        "description": "You Only Look Once real-time object detection and instance segmentation hybrid convolutional architecture.",
        "default_framework": "PyTorch",
        "supported_tasks": ["object-detection", "image-segmentation", "document-layout-analysis"],
        "architecture_classes": ["YOLOv8x", "YOLOv10x"],
        "sort_order": 6,
    },
    {
        "slug": "detr",
        "name": "DETR",
        "category": "computer-vision",
        "description": "DEtection TRansformer: End-to-end object detection using bipartite matching and transformer encoder-decoders.",
        "default_framework": "PyTorch",
        "supported_tasks": ["object-detection", "document-layout-analysis"],
        "architecture_classes": ["DetrForObjectDetection"],
        "sort_order": 7,
    },
    {
        "slug": "rt-detr",
        "name": "RT-DETR",
        "category": "computer-vision",
        "description": "Real-Time Detection Transformer balancing high throughput and accuracy without non-maximum suppression.",
        "default_framework": "PyTorch",
        "supported_tasks": ["object-detection", "document-layout-analysis"],
        "architecture_classes": ["RTDetrForObjectDetection"],
        "sort_order": 8,
    },
    {
        "slug": "dino",
        "name": "DINO",
        "category": "computer-vision",
        "description": "Self-distillation with no labels: Self-supervised vision transformers with dense representations.",
        "default_framework": "PyTorch",
        "supported_tasks": ["object-detection", "image-classification"],
        "architecture_classes": ["DinoForObjectDetection"],
        "sort_order": 9,
    },
    {
        "slug": "dit",
        "name": "DiT",
        "category": "computer-vision",
        "description": "Diffusion Transformers replacing conventional U-Nets with transformer backbones for generative diffusion.",
        "default_framework": "PyTorch",
        "supported_tasks": ["text-to-image", "document-layout-analysis"],
        "architecture_classes": ["DiTModel"],
        "sort_order": 10,
    },
    {
        "slug": "vision-transformer",
        "name": "Vision Transformer",
        "category": "computer-vision",
        "description": "Pure transformer applied directly to sequences of image patches for visual recognition.",
        "default_framework": "PyTorch",
        "supported_tasks": ["image-classification", "image-text-to-text"],
        "architecture_classes": ["ViTForImageClassification", "ViTModel"],
        "sort_order": 11,
    },
    {
        "slug": "cnn",
        "name": "CNN",
        "category": "computer-vision",
        "description": "Convolutional Neural Networks leveraging spatial 2D/3D convolution kernels.",
        "default_framework": "PyTorch",
        "supported_tasks": ["image-classification", "ocr"],
        "architecture_classes": ["ResNetForImageClassification"],
        "sort_order": 12,
    },
    {
        "slug": "crnn",
        "name": "CRNN",
        "category": "ocr",
        "description": "Convolutional Recurrent Neural Network with CTC loss for end-to-end text line transcription.",
        "default_framework": "PyTorch",
        "supported_tasks": ["ocr", "handwriting-recognition"],
        "architecture_classes": ["CRNNModel"],
        "sort_order": 13,
    },
    {
        "slug": "transformer",
        "name": "Transformer",
        "category": "nlp",
        "description": "Standard multi-head self-attention foundation architecture for sequence modeling.",
        "default_framework": "PyTorch",
        "supported_tasks": ["text-generation", "translation", "summarization"],
        "architecture_classes": ["AutoModelForCausalLM", "AutoModelForSeq2SeqLM"],
        "sort_order": 14,
    },
    {
        "slug": "llama",
        "name": "LLaMA",
        "category": "nlp",
        "description": "Open foundation language model architecture with RoPE, SwiGLU, and RMSNorm.",
        "default_framework": "PyTorch",
        "supported_tasks": ["text-generation", "reasoning", "code-generation"],
        "architecture_classes": ["LlamaForCausalLM"],
        "sort_order": 15,
    },
    {
        "slug": "bert",
        "name": "BERT",
        "category": "nlp",
        "description": "Bidirectional Encoder Representations from Transformers for natural language understanding.",
        "default_framework": "PyTorch",
        "supported_tasks": ["text-classification", "feature-extraction"],
        "architecture_classes": ["BertForSequenceClassification"],
        "sort_order": 16,
    },
    {
        "slug": "whisper",
        "name": "Whisper",
        "category": "audio",
        "description": "End-to-end audio encoder-decoder transformer for multi-lingual speech recognition.",
        "default_framework": "PyTorch",
        "supported_tasks": ["speech-recognition"],
        "architecture_classes": ["WhisperForConditionalGeneration"],
        "sort_order": 17,
    },
]

DEFAULT_CATEGORIES: list[dict[str, Any]] = [
    {"slug": "ocr", "name": "OCR & Document Intelligence", "description": "Optical Character Recognition, layout parsing, table extraction, and DocVQA.", "color": "#a855f7", "bg_color": "rgba(168, 85, 247, 0.12)", "icon_type": "file-text", "sort_order": 1},
    {"slug": "computer-vision", "name": "Computer Vision", "description": "Vision classification, object detection, segmentation, and text-to-image generation.", "color": "#06b6d4", "bg_color": "rgba(6, 182, 212, 0.12)", "icon_type": "eye", "sort_order": 2},
    {"slug": "nlp", "name": "Natural Language Processing", "description": "Autoregressive LLMs, token classification, summarization, and machine translation.", "color": "#10b981", "bg_color": "rgba(16, 185, 129, 0.12)", "icon_type": "file-text", "sort_order": 3},
    {"slug": "audio", "name": "Audio & Speech", "description": "Speech-to-text recognition, voice cloning, audio classification, and TTS synthesis.", "color": "#f59e0b", "bg_color": "rgba(245, 158, 11, 0.12)", "icon_type": "mic", "sort_order": 4},
    {"slug": "multimodal", "name": "Multimodal & Cross-Modal", "description": "Unified representation and reasoning models spanning vision, text, and speech.", "color": "#8b5cf6", "bg_color": "rgba(139, 92, 246, 0.12)", "icon_type": "sparkles", "sort_order": 5},
    {"slug": "tabular", "name": "Tabular & Forecasting", "description": "Tabular representations, gradient boosting, and time-series forecasting models.", "color": "#ec4899", "bg_color": "rgba(236, 72, 153, 0.12)", "icon_type": "database", "sort_order": 6},
    {"slug": "code", "name": "Code & Software Intelligence", "description": "Code generation, completion, bug repair, and repository understanding models.", "color": "#38bdf8", "bg_color": "rgba(56, 189, 248, 0.12)", "icon_type": "code", "sort_order": 7},
    {"slug": "general", "name": "General Foundation", "description": "General-purpose architectures and domain-agnostic foundation backbones.", "color": "#3b82f6", "bg_color": "rgba(59, 130, 246, 0.12)", "icon_type": "layers", "sort_order": 8},
]

DEFAULT_FRAMEWORKS: list[dict[str, Any]] = [
    {"slug": "pytorch", "name": "PyTorch", "description": "Leading open-source machine learning framework developed by Meta AI.", "website_url": "https://pytorch.org", "color": "#ee4c2c", "icon_type": "flame", "sort_order": 1},
    {"slug": "huggingface", "name": "HuggingFace", "description": "State-of-the-art transformers and pretrained model ecosystem.", "website_url": None, "color": "#ff9d00", "icon_type": "smile", "sort_order": 2},
    {"slug": "onnx", "name": "ONNX", "description": "Open Neural Network Exchange cross-platform runtime accelerator.", "website_url": "https://onnxruntime.ai", "color": "#005ced", "icon_type": "cpu", "sort_order": 3},
    {"slug": "tensorflow", "name": "TensorFlow", "description": "End-to-end open-source machine learning platform by Google.", "website_url": "https://tensorflow.org", "color": "#ff6f00", "icon_type": "grid", "sort_order": 4},
    {"slug": "jax", "name": "JAX", "description": "Composable transformations of Python+NumPy programs with XLA compilation.", "website_url": "https://github.com/google/jax", "color": "#10b981", "icon_type": "zap", "sort_order": 5},
    {"slug": "vllm", "name": "vLLM", "description": "High-throughput and memory-efficient LLM serving and inference engine.", "website_url": "https://github.com/vllm-project/vllm", "color": "#8b5cf6", "icon_type": "rocket", "sort_order": 6},
    {"slug": "deepspeed", "name": "DeepSpeed", "description": "Extreme-scale deep learning optimization library by Microsoft.", "website_url": "https://www.deepspeed.ai", "color": "#06b6d4", "icon_type": "fast-forward", "sort_order": 7},
    {"slug": "tensorrt", "name": "TensorRT", "description": "High-performance deep learning inference optimizer by NVIDIA.", "website_url": "https://developer.nvidia.com/tensorrt", "color": "#76b900", "icon_type": "shield", "sort_order": 8},
    {"slug": "paddlepaddle", "name": "PaddlePaddle", "description": "Parallel Distributed Deep Learning platform with rich OCR toolkits.", "website_url": "https://www.paddlepaddle.org.cn", "color": "#0084ff", "icon_type": "layers", "sort_order": 9},
]


class TaxonomyService:
    """Service managing task taxonomies, categories, and dynamic catalog metadata."""

    def __init__(
        self,
        session: AsyncSession,
        audit_service: AuditService | None = None,
    ) -> None:
        self.session = session
        self.audit_service = audit_service or AuditService(session)

    async def ensure_default_task_types(self) -> None:
        """Seed default system task types if the table is completely empty."""
        stmt = select(func.count(TaskType.id))
        res = await self.session.execute(stmt)
        count = res.scalar_one()
        if count == 0:
            now_utc = datetime.now(UTC)
            for item in DEFAULT_TAXONOMIES:
                record = TaskType(
                    slug=item["slug"],
                    name=item["name"],
                    category=item["category"],
                    description=item["description"],
                    icon_type=item["icon_type"],
                    is_builtin=True,
                    is_active=True,
                    sort_order=item["sort_order"],
                    created_at=now_utc,
                    updated_at=now_utc,
                )
                self.session.add(record)
            await self.session.commit()

    async def list_task_types(
        self,
        active_only: bool = False,
        category: str | None = None,
    ) -> list[TaskType]:
        """Retrieve all configured task types, ordered by sort weight and name."""
        stmt_count = select(func.count(TaskType.id))
        res_count = await self.session.execute(stmt_count)
        if res_count.scalar_one() == 0:
            await self.ensure_default_task_types()

        stmt = select(TaskType)
        if active_only:
            stmt = stmt.where(TaskType.is_active.is_(True))
        if category:
            stmt = stmt.where(TaskType.category == category)

        stmt = stmt.order_by(TaskType.sort_order.asc(), TaskType.name.asc())
        res = await self.session.execute(stmt)
        return list(res.scalars().all())

    async def get_task_type(self, task_id: uuid.UUID) -> TaskType:
        """Retrieve a specific task type by ID."""
        task = await self.session.get(TaskType, task_id)
        if not task:
            raise EntityNotFoundError(f"TaskType with ID '{task_id}' not found.")
        return task

    async def get_task_type_by_slug(self, slug: str) -> TaskType | None:
        """Retrieve a specific task type by unique slug."""
        stmt = select(TaskType).where(TaskType.slug == slug)
        res = await self.session.execute(stmt)
        return res.scalar_one_or_none()

    async def create_task_type(self, data: TaskTypeCreate, current_user: User) -> TaskType:
        """Register a new custom task type."""
        existing = await self.get_task_type_by_slug(data.slug)
        if existing:
            raise ConflictException(f"Task type with slug '{data.slug}' already exists.")

        now_utc = datetime.now(UTC)
        new_task = TaskType(
            slug=data.slug,
            name=data.name,
            category=data.category,
            description=data.description,
            icon_type=data.icon_type,
            sort_order=data.sort_order,
            is_active=data.is_active,
            is_builtin=False,
            created_at=now_utc,
            updated_at=now_utc,
        )
        self.session.add(new_task)
        await self.session.flush()

        await self.audit_service.record_event(
            action=AuditAction.CREATE,
            resource_type="TAXONOMY",
            resource_id=str(new_task.id),
            user_id=current_user.id,
            user_name=current_user.username,
            details={
                "slug": new_task.slug,
                "name": new_task.name,
                "category": new_task.category,
                "is_active": new_task.is_active,
            },
        )
        await self.session.commit()
        await self.session.refresh(new_task)
        return new_task

    async def update_task_type(
        self,
        task_id: uuid.UUID,
        data: TaskTypeUpdate,
        current_user: User,
    ) -> TaskType:
        """Update an existing task type definition."""
        task = await self.get_task_type(task_id)

        update_dict = data.model_dump(exclude_unset=True)
        if not update_dict:
            return task

        for field, value in update_dict.items():
            setattr(task, field, value)

        task.updated_at = datetime.now(UTC)
        self.session.add(task)
        await self.session.flush()

        await self.audit_service.record_event(
            action=AuditAction.UPDATE,
            resource_type="TAXONOMY",
            resource_id=str(task.id),
            user_id=current_user.id,
            user_name=current_user.username,
            details={
                "slug": task.slug,
                "updated_fields": list(update_dict.keys()),
            },
        )
        await self.session.commit()
        await self.session.refresh(task)
        return task

    async def delete_task_type(self, task_id: uuid.UUID, current_user: User) -> None:
        """Permanently delete a custom task type if not in active use."""
        task = await self.get_task_type(task_id)

        if task.is_builtin:
            raise ForbiddenError(
                f"Built-in task type '{task.slug}' cannot be deleted. You can deactivate it instead."
            )

        # Check for model version references
        m_stmt = select(func.count(ModelVersion.id)).where(
            ModelVersion.metadata_["task_type"].as_string() == task.slug
        )
        m_res = await self.session.execute(m_stmt)
        m_count = m_res.scalar_one()

        # Check for dataset version references
        d_stmt = select(func.count(DatasetVersion.id)).where(
            DatasetVersion.metadata_["task_type"].as_string() == task.slug
        )
        d_res = await self.session.execute(d_stmt)
        d_count = d_res.scalar_one()

        if m_count > 0 or d_count > 0:
            raise ConflictException(
                f"Cannot delete task type '{task.slug}': referenced by {m_count} model version(s) and {d_count} dataset version(s). Deactivate it instead."
            )

        task_slug = task.slug
        await self.session.delete(task)

        await self.audit_service.record_event(
            action=AuditAction.DELETE,
            resource_type="TAXONOMY",
            resource_id=str(task_id),
            user_id=current_user.id,
            user_name=current_user.username,
            details={"deleted_slug": task_slug},
        )
        await self.session.commit()

    # -------------------------------------------------------------------------
    # Architecture Family Management Methods
    # -------------------------------------------------------------------------

    async def ensure_default_architecture_families(self) -> None:
        """Seed default system architecture families if table is empty."""
        conn = await self.session.connection()
        await conn.run_sync(Base.metadata.create_all)

        stmt = select(func.count(ArchitectureFamily.id))
        res = await self.session.execute(stmt)
        count = res.scalar_one()
        if count == 0:
            now_utc = datetime.now(UTC)
            for item in DEFAULT_ARCHITECTURE_FAMILIES:
                record = ArchitectureFamily(
                    slug=item["slug"],
                    name=item["name"],
                    category=item.get("category", "general"),
                    description=item.get("description", ""),
                    default_framework=item.get("default_framework", "PyTorch"),
                    supported_tasks=item.get("supported_tasks", []),
                    architecture_classes=item.get("architecture_classes", []),
                    is_builtin=True,
                    is_active=True,
                    sort_order=item.get("sort_order", 0),
                    created_at=now_utc,
                    updated_at=now_utc,
                )
                self.session.add(record)
            await self.session.commit()

    async def list_architecture_families(
        self,
        active_only: bool = False,
        category: str | None = None,
        framework: str | None = None,
    ) -> list[ArchitectureFamily]:
        """Retrieve architecture families with optional category/framework filters."""
        await self.ensure_default_architecture_families()

        stmt = select(ArchitectureFamily)
        if active_only:
            stmt = stmt.where(ArchitectureFamily.is_active.is_(True))
        if category:
            stmt = stmt.where(ArchitectureFamily.category == category)
        if framework:
            stmt = stmt.where(ArchitectureFamily.default_framework == framework)

        stmt = stmt.order_by(ArchitectureFamily.sort_order.asc(), ArchitectureFamily.name.asc())
        res = await self.session.execute(stmt)
        return list(res.scalars().all())

    async def get_architecture_family(self, family_id: uuid.UUID) -> ArchitectureFamily:
        """Retrieve an architecture family by UUID."""
        stmt = select(ArchitectureFamily).where(ArchitectureFamily.id == family_id)
        res = await self.session.execute(stmt)
        family = res.scalar_one_or_none()
        if not family:
            raise EntityNotFoundError(f"Architecture family with ID '{family_id}' not found.")
        return family

    async def create_architecture_family(
        self,
        data: ArchitectureFamilyCreate,
        current_user: User,
    ) -> ArchitectureFamily:
        """Create a new custom architecture family."""
        await self.ensure_default_architecture_families()

        slug_stmt = select(func.count(ArchitectureFamily.id)).where(ArchitectureFamily.slug == data.slug)
        res = await self.session.execute(slug_stmt)
        if res.scalar_one() > 0:
            raise ConflictException(f"Architecture family with slug '{data.slug}' already exists.")

        name_stmt = select(func.count(ArchitectureFamily.id)).where(
            func.lower(ArchitectureFamily.name) == data.name.strip().lower()
        )
        res_name = await self.session.execute(name_stmt)
        if res_name.scalar_one() > 0:
            raise ConflictException(f"Architecture family with name '{data.name}' already exists.")

        now_utc = datetime.now(UTC)
        record = ArchitectureFamily(
            slug=data.slug,
            name=data.name.strip(),
            category=data.category.strip(),
            description=data.description.strip(),
            default_framework=data.default_framework.strip(),
            supported_tasks=data.supported_tasks,
            architecture_classes=data.architecture_classes,
            is_builtin=False,
            is_active=data.is_active,
            sort_order=data.sort_order,
            created_at=now_utc,
            updated_at=now_utc,
        )
        self.session.add(record)
        await self.session.flush()

        await self.audit_service.record_event(
            action=AuditAction.CREATE,
            resource_type="TAXONOMY",
            resource_id=str(record.id),
            user_id=current_user.id,
            user_name=current_user.username,
            details={"created_architecture_family": record.name, "slug": record.slug},
        )
        await self.session.commit()
        await self.session.refresh(record)
        return record

    async def update_architecture_family(
        self,
        family_id: uuid.UUID,
        data: ArchitectureFamilyUpdate,
        current_user: User,
    ) -> ArchitectureFamily:
        """Update an existing architecture family."""
        family = await self.get_architecture_family(family_id)

        if data.name is not None and data.name.strip():
            new_name = data.name.strip()
            if new_name.lower() != family.name.lower():
                name_stmt = select(func.count(ArchitectureFamily.id)).where(
                    func.lower(ArchitectureFamily.name) == new_name.lower(),
                    ArchitectureFamily.id != family_id,
                )
                res_name = await self.session.execute(name_stmt)
                if res_name.scalar_one() > 0:
                    raise ConflictException(f"Another architecture family with name '{new_name}' already exists.")
            family.name = new_name

        if data.category is not None:
            family.category = data.category.strip()
        if data.description is not None:
            family.description = data.description.strip()
        if data.default_framework is not None:
            family.default_framework = data.default_framework.strip()
        if data.supported_tasks is not None:
            family.supported_tasks = data.supported_tasks
        if data.architecture_classes is not None:
            family.architecture_classes = data.architecture_classes
        if data.sort_order is not None:
            family.sort_order = data.sort_order
        if data.is_active is not None:
            family.is_active = data.is_active

        family.updated_at = datetime.now(UTC)

        await self.audit_service.record_event(
            action=AuditAction.UPDATE,
            resource_type="TAXONOMY",
            resource_id=str(family.id),
            user_id=current_user.id,
            user_name=current_user.username,
            details={"updated_family": family.name, "slug": family.slug},
        )
        await self.session.commit()
        await self.session.refresh(family)
        return family

    async def delete_architecture_family(
        self,
        family_id: uuid.UUID,
        current_user: User,
    ) -> None:
        """Permanently delete a custom architecture family if not referenced by models."""
        family = await self.get_architecture_family(family_id)

        if family.is_builtin:
            raise ForbiddenError(
                f"Built-in architecture family '{family.name}' cannot be deleted. You can deactivate it instead."
            )

        # Check for model references
        m_stmt = select(func.count(Model.id)).where(
            (Model.architecture_family == family.name)
            | (Model.architecture_family == family.slug)
        )
        m_res = await self.session.execute(m_stmt)
        m_count = m_res.scalar_one()

        if m_count > 0:
            raise ConflictException(
                f"Cannot delete architecture family '{family.name}': referenced by {m_count} model(s). Deactivate it instead."
            )

        family_name = family.name
        await self.session.delete(family)

        await self.audit_service.record_event(
            action=AuditAction.DELETE,
            resource_type="TAXONOMY",
            resource_id=str(family_id),
            user_id=current_user.id,
            user_name=current_user.username,
            details={"deleted_family": family_name},
        )
        await self.session.commit()

    # -------------------------------------------------------------------------
    # Domain & Category Management Methods
    # -------------------------------------------------------------------------

    async def ensure_default_categories(self) -> None:
        """Seed default system domains and categories if table is empty."""
        conn = await self.session.connection()
        await conn.run_sync(Base.metadata.create_all)

        stmt = select(func.count(TaxonomyCategory.id))
        res = await self.session.execute(stmt)
        count = res.scalar_one()
        if count == 0:
            now_utc = datetime.now(UTC)
            for item in DEFAULT_CATEGORIES:
                record = TaxonomyCategory(
                    slug=item["slug"],
                    name=item["name"],
                    description=item.get("description", ""),
                    color=item.get("color", "#3b82f6"),
                    bg_color=item.get("bg_color", "rgba(59, 130, 246, 0.12)"),
                    icon_type=item.get("icon_type", "layers"),
                    is_builtin=True,
                    is_active=True,
                    sort_order=item.get("sort_order", 0),
                    created_at=now_utc,
                    updated_at=now_utc,
                )
                self.session.add(record)
            await self.session.commit()

    async def list_categories(self, active_only: bool = False) -> list[TaxonomyCategory]:
        """List all taxonomy categories ordered by sort_order and name."""
        await self.ensure_default_categories()

        stmt = select(TaxonomyCategory)
        if active_only:
            stmt = stmt.where(TaxonomyCategory.is_active.is_(True))

        stmt = stmt.order_by(TaxonomyCategory.sort_order.asc(), TaxonomyCategory.name.asc())
        res = await self.session.execute(stmt)
        return list(res.scalars().all())

    async def get_category(self, category_id_or_slug: uuid.UUID | str) -> TaxonomyCategory:
        """Retrieve a specific category by UUID or slug identifier."""
        await self.ensure_default_categories()

        if isinstance(category_id_or_slug, uuid.UUID):
            stmt = select(TaxonomyCategory).where(TaxonomyCategory.id == category_id_or_slug)
        else:
            try:
                parsed_uuid = uuid.UUID(category_id_or_slug)
                stmt = select(TaxonomyCategory).where(TaxonomyCategory.id == parsed_uuid)
            except ValueError:
                stmt = select(TaxonomyCategory).where(TaxonomyCategory.slug == category_id_or_slug)

        res = await self.session.execute(stmt)
        category = res.scalar_one_or_none()
        if not category:
            raise EntityNotFoundError(f"Taxonomy category '{category_id_or_slug}' not found.")
        return category

    async def create_category(
        self,
        data: TaxonomyCategoryCreate,
        current_user: User,
    ) -> TaxonomyCategory:
        """Register a new custom domain / category."""
        await self.ensure_default_categories()

        dup_stmt = select(TaxonomyCategory).where(TaxonomyCategory.slug == data.slug)
        dup_res = await self.session.execute(dup_stmt)
        if dup_res.scalar_one_or_none():
            raise ConflictException(f"Category slug '{data.slug}' already exists.")

        now_utc = datetime.now(UTC)
        new_cat = TaxonomyCategory(
            slug=data.slug,
            name=data.name,
            description=data.description,
            color=data.color,
            bg_color=data.bg_color,
            icon_type=data.icon_type,
            is_builtin=False,
            is_active=data.is_active,
            sort_order=data.sort_order,
            created_at=now_utc,
            updated_at=now_utc,
        )
        self.session.add(new_cat)
        await self.session.flush()

        await self.audit_service.record_event(
            action=AuditAction.CREATE,
            resource_type="TAXONOMY",
            resource_id=str(new_cat.id),
            user_id=current_user.id,
            user_name=current_user.username,
            details={
                "category_slug": new_cat.slug,
                "name": new_cat.name,
                "is_active": new_cat.is_active,
            },
        )
        await self.session.commit()
        await self.session.refresh(new_cat)
        return new_cat

    async def update_category(
        self,
        category_id: uuid.UUID,
        data: TaxonomyCategoryUpdate,
        current_user: User,
    ) -> TaxonomyCategory:
        """Update an existing taxonomy category."""
        category = await self.get_category(category_id)

        update_dict = data.model_dump(exclude_unset=True)
        if not update_dict:
            return category

        for field, val in update_dict.items():
            setattr(category, field, val)

        category.updated_at = datetime.now(UTC)
        self.session.add(category)
        await self.session.flush()

        await self.audit_service.record_event(
            action=AuditAction.UPDATE,
            resource_type="TAXONOMY",
            resource_id=str(category.id),
            user_id=current_user.id,
            user_name=current_user.username,
            details={"updated_category": category.name, "slug": category.slug},
        )
        await self.session.commit()
        await self.session.refresh(category)
        return category

    async def delete_category(
        self,
        category_id: uuid.UUID,
        current_user: User,
    ) -> None:
        """Permanently delete a custom category if not referenced."""
        category = await self.get_category(category_id)

        if category.is_builtin:
            raise ForbiddenError(
                f"Built-in category '{category.name}' cannot be deleted. You can deactivate it instead."
            )

        # Check references in TaskType and ArchitectureFamily
        t_stmt = select(func.count(TaskType.id)).where(TaskType.category == category.slug)
        t_res = await self.session.execute(t_stmt)
        t_count = t_res.scalar_one()

        a_stmt = select(func.count(ArchitectureFamily.id)).where(ArchitectureFamily.category == category.slug)
        a_res = await self.session.execute(a_stmt)
        a_count = a_res.scalar_one()

        if t_count > 0 or a_count > 0:
            raise ConflictException(
                f"Cannot delete category '{category.name}': referenced by {t_count} task(s) and {a_count} architecture family(s). Deactivate it instead."
            )

        cat_name = category.name
        await self.session.delete(category)

        await self.audit_service.record_event(
            action=AuditAction.DELETE,
            resource_type="TAXONOMY",
            resource_id=str(category_id),
            user_id=current_user.id,
            user_name=current_user.username,
            details={"deleted_category": cat_name},
        )
        await self.session.commit()

    # -------------------------------------------------------------------------
    # Framework Management Methods
    # -------------------------------------------------------------------------

    async def ensure_default_frameworks(self) -> None:
        """Seed default system ML frameworks if table is empty."""
        conn = await self.session.connection()
        await conn.run_sync(Base.metadata.create_all)

        stmt = select(func.count(FrameworkTaxonomy.id))
        res = await self.session.execute(stmt)
        count = res.scalar_one()
        if count == 0:
            now_utc = datetime.now(UTC)
            for item in DEFAULT_FRAMEWORKS:
                record = FrameworkTaxonomy(
                    slug=item["slug"],
                    name=item["name"],
                    description=item.get("description", ""),
                    website_url=item.get("website_url", ""),
                    color=item.get("color", "#3b82f6"),
                    icon_type=item.get("icon_type", "cpu"),
                    is_builtin=True,
                    is_active=True,
                    sort_order=item.get("sort_order", 0),
                    created_at=now_utc,
                    updated_at=now_utc,
                )
                self.session.add(record)
            await self.session.commit()

    async def list_frameworks(self, active_only: bool = False) -> list[FrameworkTaxonomy]:
        """List all machine learning frameworks ordered by sort_order and name."""
        await self.ensure_default_frameworks()

        stmt = select(FrameworkTaxonomy)
        if active_only:
            stmt = stmt.where(FrameworkTaxonomy.is_active.is_(True))

        stmt = stmt.order_by(FrameworkTaxonomy.sort_order.asc(), FrameworkTaxonomy.name.asc())
        res = await self.session.execute(stmt)
        return list(res.scalars().all())

    async def get_framework(self, framework_id_or_slug: uuid.UUID | str) -> FrameworkTaxonomy:
        """Retrieve a specific framework by UUID or slug identifier."""
        await self.ensure_default_frameworks()

        if isinstance(framework_id_or_slug, uuid.UUID):
            stmt = select(FrameworkTaxonomy).where(FrameworkTaxonomy.id == framework_id_or_slug)
        else:
            try:
                parsed_uuid = uuid.UUID(framework_id_or_slug)
                stmt = select(FrameworkTaxonomy).where(FrameworkTaxonomy.id == parsed_uuid)
            except ValueError:
                stmt = select(FrameworkTaxonomy).where(FrameworkTaxonomy.slug == framework_id_or_slug)

        res = await self.session.execute(stmt)
        framework = res.scalar_one_or_none()
        if not framework:
            raise EntityNotFoundError(f"Machine learning framework '{framework_id_or_slug}' not found.")
        return framework

    async def create_framework(
        self,
        data: FrameworkTaxonomyCreate,
        current_user: User,
    ) -> FrameworkTaxonomy:
        """Register a new custom machine learning framework."""
        await self.ensure_default_frameworks()

        dup_stmt = select(FrameworkTaxonomy).where(FrameworkTaxonomy.slug == data.slug)
        dup_res = await self.session.execute(dup_stmt)
        if dup_res.scalar_one_or_none():
            raise ConflictException(f"Framework slug '{data.slug}' already exists.")

        now_utc = datetime.now(UTC)
        new_fw = FrameworkTaxonomy(
            slug=data.slug,
            name=data.name,
            description=data.description,
            website_url=data.website_url,
            color=data.color,
            icon_type=data.icon_type,
            is_builtin=False,
            is_active=data.is_active,
            sort_order=data.sort_order,
            created_at=now_utc,
            updated_at=now_utc,
        )
        self.session.add(new_fw)
        await self.session.flush()

        await self.audit_service.record_event(
            action=AuditAction.CREATE,
            resource_type="TAXONOMY",
            resource_id=str(new_fw.id),
            user_id=current_user.id,
            user_name=current_user.username,
            details={
                "framework_slug": new_fw.slug,
                "name": new_fw.name,
                "is_active": new_fw.is_active,
            },
        )
        await self.session.commit()
        await self.session.refresh(new_fw)
        return new_fw

    async def update_framework(
        self,
        framework_id: uuid.UUID,
        data: FrameworkTaxonomyUpdate,
        current_user: User,
    ) -> FrameworkTaxonomy:
        """Update an existing ML framework definition."""
        framework = await self.get_framework(framework_id)

        update_dict = data.model_dump(exclude_unset=True)
        if not update_dict:
            return framework

        for field, val in update_dict.items():
            setattr(framework, field, val)

        framework.updated_at = datetime.now(UTC)
        self.session.add(framework)
        await self.session.flush()

        await self.audit_service.record_event(
            action=AuditAction.UPDATE,
            resource_type="TAXONOMY",
            resource_id=str(framework.id),
            user_id=current_user.id,
            user_name=current_user.username,
            details={"updated_framework": framework.name, "slug": framework.slug},
        )
        await self.session.commit()
        await self.session.refresh(framework)
        return framework

    async def delete_framework(
        self,
        framework_id: uuid.UUID,
        current_user: User,
    ) -> None:
        """Permanently delete a custom ML framework if not referenced."""
        framework = await self.get_framework(framework_id)

        if framework.is_builtin:
            raise ForbiddenError(
                f"Built-in framework '{framework.name}' cannot be deleted. You can deactivate it instead."
            )

        # Check references in ArchitectureFamily and Model
        af_stmt = select(func.count(ArchitectureFamily.id)).where(
            (ArchitectureFamily.default_framework == framework.name)
            | (ArchitectureFamily.default_framework == framework.slug)
        )
        af_res = await self.session.execute(af_stmt)
        af_count = af_res.scalar_one()

        m_stmt = select(func.count(Model.id)).where(
            (Model.framework == framework.name)
            | (Model.framework == framework.slug)
        )
        m_res = await self.session.execute(m_stmt)
        m_count = m_res.scalar_one()

        if af_count > 0 or m_count > 0:
            raise ConflictException(
                f"Cannot delete framework '{framework.name}': referenced by {af_count} architecture family(s) and {m_count} model(s). Deactivate it instead."
            )

        fw_name = framework.name
        await self.session.delete(framework)

        await self.audit_service.record_event(
            action=AuditAction.DELETE,
            resource_type="TAXONOMY",
            resource_id=str(framework_id),
            user_id=current_user.id,
            user_name=current_user.username,
            details={"deleted_framework": fw_name},
        )
        await self.session.commit()

