"""005 Add task types table and seed platform taxonomies

Revision ID: 005_add_task_types
Revises: 004_add_project_shares
Create Date: 2026-09-20 12:00:00.000000

"""

import uuid
from datetime import UTC, datetime

import sqlalchemy as sa
from alembic import op

revision = "005_add_task_types"
down_revision = "004_add_project_shares"
branch_labels = None
depends_on = None

INITIAL_TASKS = [
    # OCR & Document Intelligence
    ("ocr", "Optical Character Recognition (OCR)", "ocr", "Extract printed text from scans, PDFs, and photos.", "scan", 1),
    ("handwriting-recognition", "Handwriting Recognition (HTR)", "ocr", "Transcribe handwritten documents and historical manuscripts.", "edit-3", 2),
    ("document-question-answering", "Document Question Answering (DocVQA)", "ocr", "Visual and multimodal document QA over layout and typography.", "help-circle", 3),
    ("document-layout-analysis", "Document Layout Analysis", "ocr", "Detect headers, paragraphs, figures, and bounding zones.", "layout", 4),
    ("table-extraction", "Table Recognition & Extraction", "ocr", "Structure tabular data from documents into structured JSON/CSV.", "table", 5),
    ("visual-information-extraction", "Visual Information Extraction (KIE)", "ocr", "Key information extraction from forms, receipts, and invoices.", "file-text", 6),

    # Computer Vision & Multimodal
    ("image-text-to-text", "Image-Text-to-Text (Vision-Language / VLM)", "computer-vision", "Multimodal reasoning over visual scenes and textual prompts.", "eye", 10),
    ("image-to-text", "Image-to-Text / Captioning", "computer-vision", "Generate descriptive captions for images.", "image", 11),
    ("image-classification", "Image Classification", "computer-vision", "Categorize images into discrete taxonomic classes.", "grid", 12),
    ("object-detection", "Object Detection", "computer-vision", "Detect, label, and localize objects with bounding boxes.", "crosshair", 13),
    ("image-segmentation", "Image Segmentation", "computer-vision", "Pixel-level semantic or instance segmentation.", "layers", 14),
    ("text-to-image", "Text-to-Image", "computer-vision", "Generate synthetic images and photorealistic assets from text.", "palette", 15),
    ("image-to-image", "Image-to-Image", "computer-vision", "Image enhancement, inpainting, super-resolution, and style transfer.", "refresh-cw", 16),
    ("text-to-video", "Text-to-Video", "computer-vision", "Generate dynamic video sequences from text prompts.", "film", 17),

    # NLP
    ("text-generation", "Text Generation", "nlp", "Autoregressive generation, instruction-following, and dialogue.", "file-text", 20),
    ("reasoning", "Reasoning & Math", "nlp", "Chain-of-thought, logical deduction, and mathematical proofs.", "cpu", 21),
    ("code-generation", "Code Generation", "nlp", "Synthesize source code, docstrings, and software tests.", "code", 22),
    ("feature-extraction", "Feature Extraction / Embeddings", "nlp", "Dense vector representations for semantic search and retrieval.", "network", 23),
    ("text-classification", "Text Classification", "nlp", "Sentiment analysis, topic tagging, and spam detection.", "tag", 24),
    ("translation", "Translation", "nlp", "Cross-lingual neural machine translation.", "globe", 25),
    ("summarization", "Summarization", "nlp", "Abstractive and extractive summary generation.", "minimize-2", 26),
    ("any-to-any", "Any-to-Any", "nlp", "Omni-modal multi-directional foundation models.", "sparkles", 27),

    # Audio & Speech
    ("speech-recognition", "Speech Recognition (ASR)", "audio", "Speech-to-text transcription for voice and audio.", "mic", 30),
    ("text-to-speech", "Text-to-Speech (TTS)", "audio", "Natural speech synthesis and voice cloning.", "volume-2", 31),
    ("audio-classification", "Audio Classification", "audio", "Acoustic event detection and audio categorizing.", "radio", 32),

    # Tabular & Time-Series
    ("tabular", "Tabular Analysis", "tabular", "Structured table classification, regression, and ranking.", "database", 40),
    ("time-series", "Time Series Forecasting", "tabular", "Predictive temporal analytics and anomaly detection.", "trending-up", 41),
]


def upgrade() -> None:
    task_types_table = op.create_table(
        "task_types",
        sa.Column("id", sa.UUID(), primary_key=True, default=uuid.uuid4),
        sa.Column("slug", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=128), nullable=False),
        sa.Column("category", sa.String(length=64), nullable=False),
        sa.Column("description", sa.String(length=512), server_default="", nullable=False),
        sa.Column("icon_type", sa.String(length=64), server_default="generic", nullable=False),
        sa.Column("is_builtin", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default="true", nullable=False),
        sa.Column("sort_order", sa.Integer(), server_default="0", nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )
    op.create_index("idx_task_types_slug", "task_types", ["slug"], unique=True)
    op.create_index("idx_task_types_category", "task_types", ["category"])
    op.create_index("idx_task_types_is_active", "task_types", ["is_active"])

    now_utc = datetime.now(UTC)
    seed_rows = [
        {
            "id": uuid.uuid4(),
            "slug": item[0],
            "name": item[1],
            "category": item[2],
            "description": item[3],
            "icon_type": item[4],
            "is_builtin": True,
            "is_active": True,
            "sort_order": item[5],
            "created_at": now_utc,
            "updated_at": now_utc,
        }
        for item in INITIAL_TASKS
    ]
    op.bulk_insert(task_types_table, seed_rows)


def downgrade() -> None:
    op.drop_index("idx_task_types_is_active", table_name="task_types")
    op.drop_index("idx_task_types_category", table_name="task_types")
    op.drop_index("idx_task_types_slug", table_name="task_types")
    op.drop_table("task_types")
