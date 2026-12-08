"""006 Refactor model architecture metadata

Revision ID: 006_refactor_model_architecture_metadata
Revises: 005_add_task_types
Create Date: 2026-09-20 15:00:00.000000

"""

import re

import sqlalchemy as sa
from alembic import op

revision = "006_refactor_model_architecture_metadata"
down_revision = "005_add_task_types"
branch_labels = None
depends_on = None

KNOWN_CLASS_PREFIXES = {
    "llama": "LLaMA",
    "qwen": "Qwen",
    "trocr": "TrOCR",
    "layoutlm": "LayoutLM",
    "bert": "BERT",
    "whisper": "Whisper",
    "mistral": "Mistral",
    "gemma": "Gemma",
}


def _derive_family_and_class(arch_str: str | None) -> tuple[str, str | None]:
    """Deterministically extract (architecture_family, architecture_class) from legacy architecture value."""
    if not arch_str or not arch_str.strip():
        # Documented fallback if an legacy empty record exists
        return "Custom", None

    val = arch_str.strip()
    # Check if value is a specific HuggingFace class pattern (e.g. *ForCausalLM, *ForTokenClassification)
    is_class_pattern = bool(re.search(r"For[A-Z][a-zA-Z0-9]+$", val))

    if is_class_pattern:
        arch_class = val
        val_lower = val.lower()
        derived_family = None
        for prefix, family_name in KNOWN_CLASS_PREFIXES.items():
            if val_lower.startswith(prefix):
                derived_family = family_name
                break
        if not derived_family:
            m = re.match(r"^([A-Za-z0-9_-]+)For[A-Z]", val)
            derived_family = m.group(1) if m else val
        return derived_family, arch_class
    else:
        # Existing value was already a family or general architecture name (e.g. Transformer, YOLO, BERT)
        return val, None


def upgrade() -> None:
    # 1. Add new columns
    with op.batch_alter_table("models") as batch_op:
        batch_op.add_column(sa.Column("architecture_family", sa.String(length=128), nullable=True))
        batch_op.add_column(sa.Column("architecture_class", sa.String(length=128), nullable=True))
        batch_op.add_column(sa.Column("model_variant", sa.String(length=128), nullable=True))
        batch_op.add_column(sa.Column("runtime_engine", sa.String(length=64), nullable=True))
        batch_op.add_column(sa.Column("model_format", sa.String(length=64), nullable=True))

    # 2. Deterministic data migration from legacy architecture column
    bind = op.get_bind()
    models_table = sa.Table(
        "models",
        sa.MetaData(),
        sa.Column("id", sa.UUID(), primary_key=True),
        sa.Column("architecture", sa.String(length=128)),
        sa.Column("architecture_family", sa.String(length=128)),
        sa.Column("architecture_class", sa.String(length=128)),
    )

    rows = bind.execute(sa.select(models_table.c.id, models_table.c.architecture)).fetchall()
    for row in rows:
        m_id, legacy_arch = row[0], row[1]
        family, arch_class = _derive_family_and_class(legacy_arch)
        bind.execute(
            models_table.update()
            .where(models_table.c.id == m_id)
            .values(architecture_family=family, architecture_class=arch_class)
        )

    # 3. Enforce architecture_family NOT NULL and make legacy architecture column nullable
    with op.batch_alter_table("models") as batch_op:
        batch_op.alter_column("architecture_family", nullable=False, existing_type=sa.String(length=128))
        batch_op.alter_column("architecture", nullable=True, existing_type=sa.String(length=128))


def downgrade() -> None:
    # Ensure legacy architecture column is populated before restoring NOT NULL
    bind = op.get_bind()
    models_table = sa.Table(
        "models",
        sa.MetaData(),
        sa.Column("id", sa.UUID(), primary_key=True),
        sa.Column("architecture", sa.String(length=128)),
        sa.Column("architecture_family", sa.String(length=128)),
        sa.Column("architecture_class", sa.String(length=128)),
    )
    bind.execute(
        models_table.update()
        .where(models_table.c.architecture.is_(None))
        .values(
            architecture=sa.case(
                (models_table.c.architecture_class.isnot(None), models_table.c.architecture_class),
                else_=models_table.c.architecture_family,
            )
        )
    )

    with op.batch_alter_table("models") as batch_op:
        batch_op.alter_column("architecture", nullable=False, existing_type=sa.String(length=128))
        batch_op.drop_column("model_format")
        batch_op.drop_column("runtime_engine")
        batch_op.drop_column("model_variant")
        batch_op.drop_column("architecture_class")
        batch_op.drop_column("architecture_family")
