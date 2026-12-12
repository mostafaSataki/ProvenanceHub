"""Lineage query service for provenance graph traversal and reproducibility verification."""

import hashlib
import json
import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from services.platform_api.src.core.exceptions import EntityNotFoundError
from services.platform_api.src.models.approval import Approval, Promotion
from services.platform_api.src.models.dataset import DatasetVersion
from services.platform_api.src.models.enums import ApprovalDecision, ModelLifecycleState
from services.platform_api.src.models.evaluation import Evaluation
from services.platform_api.src.models.experiment import TrainingRun
from services.platform_api.src.models.model import Model, ModelVersion
from services.platform_api.src.models.project import Project
from services.platform_api.src.schemas.lineage import (
    ApprovalRef,
    BaseModelRef,
    BlastRadiusReport,
    DatasetVersionRef,
    EvaluationRef,
    GitCommitRef,
    ImpactedModelRef,
    LineageEdge,
    LineageEdgeType,
    LineageExportFormat,
    LineageExportResponse,
    LineageGraphResponse,
    LineageNode,
    LineageNodeType,
    ReproducibilityPackage,
    TrainingRunRef,
)


class LineageService:
    """Service providing backward and forward graph lineage and reproducibility verification."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def _fetch_model_version_with_relations(
        self, model_version_id: uuid.UUID
    ) -> ModelVersion | None:
        """Fetch model version with all provenance relations pre-loaded."""
        stmt = (
            select(ModelVersion)
            .where(ModelVersion.id == model_version_id)
            .options(
                selectinload(ModelVersion.model),
                selectinload(ModelVersion.base_model_version).selectinload(ModelVersion.model),
                selectinload(ModelVersion.training_run)
                .selectinload(TrainingRun.dataset_version)
                .selectinload(DatasetVersion.dataset),
                selectinload(ModelVersion.training_run)
                .selectinload(TrainingRun.base_model_version)
                .selectinload(ModelVersion.model),
                selectinload(ModelVersion.evaluations)
                .selectinload(Evaluation.eval_dataset_version)
                .selectinload(DatasetVersion.dataset),
                selectinload(ModelVersion.approval),
                selectinload(ModelVersion.promotions),
            )
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def _fetch_dataset_version_with_relations(
        self, dataset_version_id: uuid.UUID
    ) -> DatasetVersion | None:
        """Fetch dataset version with dataset and provenance pre-loaded."""
        stmt = (
            select(DatasetVersion)
            .where(DatasetVersion.id == dataset_version_id)
            .options(
                selectinload(DatasetVersion.dataset),
                selectinload(DatasetVersion.source_model_version).selectinload(ModelVersion.model),
                selectinload(DatasetVersion.generation_run),
            )
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    def _create_model_node(self, mv: ModelVersion) -> LineageNode:
        """Create a graph node for a ModelVersion."""
        node_id = f"model_version:{mv.id}"
        model_name = mv.model.name if mv.model else "Model"
        props = {
            "model_id": str(mv.model_id),
            "model_version_id": str(mv.id),
            "model_name": model_name,
            "version_tag": mv.version_tag,
            "weights_checksum_sha256": mv.weights_checksum_sha256,
            "lifecycle_state": mv.lifecycle_state.value,
            "storage_uri": mv.storage_uri,
        }
        return LineageNode(
            id=node_id,
            type=LineageNodeType.MODEL_VERSION,
            label=f"{model_name}:{mv.version_tag}",
            properties=props,
        )

    def _create_dataset_node(self, dv: DatasetVersion) -> LineageNode:
        """Create a graph node for a DatasetVersion."""
        node_id = f"dataset_version:{dv.id}"
        dataset_name = dv.dataset.name if dv.dataset else "Dataset"
        props = {
            "dataset_id": str(dv.dataset_id),
            "dataset_version_id": str(dv.id),
            "dataset_name": dataset_name,
            "version_tag": dv.version_tag,
            "lakefs_repo": dv.lakefs_repo,
            "lakefs_branch": dv.lakefs_branch,
            "lakefs_commit_id": dv.lakefs_commit_id,
            "storage_uri": dv.storage_uri,
            "checksum_sha256": dv.checksum_sha256,
        }
        if dv.source_model_version_id:
            props["source_model_version_id"] = str(dv.source_model_version_id)
        if dv.generation_run_id:
            props["generation_run_id"] = str(dv.generation_run_id)
        return LineageNode(
            id=node_id,
            type=LineageNodeType.DATASET_VERSION,
            label=f"{dataset_name}:{dv.version_tag}",
            properties=props,
        )

    def _create_training_run_node(self, tr: TrainingRun) -> LineageNode:
        """Create a graph node for a TrainingRun."""
        node_id = f"training_run:{tr.id}"
        clean_name = tr.run_name or "training-run"
        if clean_name.lower().startswith("run-") or clean_name.lower().startswith("run_"):
            clean_name = clean_name[4:]
        elif clean_name.lower().startswith("run "):
            clean_name = clean_name[4:]
        label = f"Run {clean_name}"

        mlflow_id = tr.mlflow_run_id or str(tr.id)[:10]

        return LineageNode(
            id=node_id,
            type=LineageNodeType.TRAINING_RUN,
            label=label,
            properties={
                "training_run_id": str(tr.id),
                "run_name": tr.run_name,
                "mlflow_run_id": mlflow_id,
                "status": tr.status.value,
                "hyperparameters": tr.hyperparameters,
                "training_config": tr.training_config,
                "metrics": tr.metrics,
            },
        )

    def _create_source_code_node(self, tr: TrainingRun) -> LineageNode:
        """Create a graph node for Git source code commit."""
        node_id = f"source_code:{tr.git_repo_url}#{tr.git_commit_hash}"
        commit_short = tr.git_commit_hash[:8] if tr.git_commit_hash else "unknown"
        return LineageNode(
            id=node_id,
            type=LineageNodeType.SOURCE_CODE,
            label=f"Git Commit {commit_short}",
            properties={
                "git_repo_url": tr.git_repo_url,
                "git_commit_hash": tr.git_commit_hash,
                "git_branch": tr.git_branch,
            },
        )

    def _create_evaluation_node(self, ev: Evaluation) -> LineageNode:
        """Create a graph node for an Evaluation."""
        node_id = f"evaluation:{ev.id}"
        return LineageNode(
            id=node_id,
            type=LineageNodeType.EVALUATION,
            label=f"Eval {ev.eval_type} ({ev.status.value})",
            properties={
                "evaluation_id": str(ev.id),
                "eval_type": ev.eval_type,
                "status": ev.status.value,
                "metrics": ev.metrics,
                "thresholds": ev.thresholds,
                "evaluator_id": str(ev.evaluator_id),
                "report_artifact_uri": ev.report_artifact_uri,
            },
        )

    def _create_approval_node(self, app: Approval) -> LineageNode:
        """Create a graph node for an Approval."""
        node_id = f"approval:{app.id}"
        return LineageNode(
            id=node_id,
            type=LineageNodeType.APPROVAL,
            label=f"Approval ({app.decision.value})",
            properties={
                "approval_id": str(app.id),
                "decision": app.decision.value,
                "approver_id": str(app.approver_id) if app.approver_id else None,
                "decided_at": app.decided_at.isoformat() if app.decided_at else None,
                "decision_notes": app.decision_notes,
            },
        )

    def _create_promotion_node(self, p: Promotion) -> LineageNode:
        """Create a graph node for a Promotion/Deployment."""
        node_id = f"deployment:{p.id}"
        return LineageNode(
            id=node_id,
            type=LineageNodeType.DEPLOYMENT,
            label=f"Promotion to {p.to_stage.value}",
            properties={
                "promotion_id": str(p.id),
                "from_stage": p.from_stage.value,
                "to_stage": p.to_stage.value,
                "promoted_by": str(p.promoted_by),
                "promoted_at": p.promoted_at.isoformat() if p.promoted_at else None,
            },
        )

    async def _traverse_backward_recursive(
        self,
        mv: ModelVersion,
        nodes_map: dict[str, LineageNode],
        edges_map: dict[tuple[str, str, LineageEdgeType], LineageEdge],
        visited_mv_ids: set[uuid.UUID],
    ) -> None:
        """Recursively traverse backward dependencies for a ModelVersion."""
        if mv.id in visited_mv_ids:
            return
        visited_mv_ids.add(mv.id)

        # 1. Model Version node
        mv_node = self._create_model_node(mv)
        nodes_map[mv_node.id] = mv_node

        # 2. Approval
        if mv.approval:
            app_node = self._create_approval_node(mv.approval)
            nodes_map[app_node.id] = app_node
            edge_key = (mv_node.id, app_node.id, LineageEdgeType.APPROVED_BY)
            edges_map[edge_key] = LineageEdge(
                source=mv_node.id,
                target=app_node.id,
                type=LineageEdgeType.APPROVED_BY,
            )

        # 3. Evaluations
        for ev in mv.evaluations:
            ev_node = self._create_evaluation_node(ev)
            nodes_map[ev_node.id] = ev_node
            edge_key = (mv_node.id, ev_node.id, LineageEdgeType.EVALUATED_BY)
            edges_map[edge_key] = LineageEdge(
                source=mv_node.id,
                target=ev_node.id,
                type=LineageEdgeType.EVALUATED_BY,
            )

            # Link eval dataset version if present
            if ev.eval_dataset_version:
                edv_node = self._create_dataset_node(ev.eval_dataset_version)
                nodes_map[edv_node.id] = edv_node
                edge_eval_ds_key = (edv_node.id, ev_node.id, LineageEdgeType.EVALUATED_WITH)
                edges_map[edge_eval_ds_key] = LineageEdge(
                    source=edv_node.id,
                    target=ev_node.id,
                    type=LineageEdgeType.EVALUATED_WITH,
                )

        # 4. Promotions / Deployments
        for p in mv.promotions:
            p_node = self._create_promotion_node(p)
            nodes_map[p_node.id] = p_node
            p_edge_key = (mv_node.id, p_node.id, LineageEdgeType.PROMOTED_TO)
            edges_map[p_edge_key] = LineageEdge(
                source=mv_node.id,
                target=p_node.id,
                type=LineageEdgeType.PROMOTED_TO,
            )

        # 5. Training Run
        if mv.training_run:
            tr = mv.training_run
            tr_node = self._create_training_run_node(tr)
            nodes_map[tr_node.id] = tr_node
            edge_tr_key = (tr_node.id, mv_node.id, LineageEdgeType.PRODUCED_MODEL)
            edges_map[edge_tr_key] = LineageEdge(
                source=tr_node.id,
                target=mv_node.id,
                type=LineageEdgeType.PRODUCED_MODEL,
            )

            # Source code commit
            if tr.git_commit_hash:
                git_node = self._create_source_code_node(tr)
                nodes_map[git_node.id] = git_node
                edge_git_key = (git_node.id, tr_node.id, LineageEdgeType.CODE_COMMITTED)
                edges_map[edge_git_key] = LineageEdge(
                    source=git_node.id,
                    target=tr_node.id,
                    type=LineageEdgeType.CODE_COMMITTED,
                )

            # Consumed dataset version
            if tr.dataset_version:
                dv_node = self._create_dataset_node(tr.dataset_version)
                nodes_map[dv_node.id] = dv_node
                edge_dv_key = (dv_node.id, tr_node.id, LineageEdgeType.CONSUMED_DATASET)
                edges_map[edge_dv_key] = LineageEdge(
                    source=dv_node.id,
                    target=tr_node.id,
                    type=LineageEdgeType.CONSUMED_DATASET,
                )

                # Link synthetic data generator model if present
                if tr.dataset_version.source_model_version:
                    gen_node = self._create_model_node(tr.dataset_version.source_model_version)
                    nodes_map[gen_node.id] = gen_node
                    edge_gen_key = (gen_node.id, dv_node.id, LineageEdgeType.PRODUCES_DATASET)
                    edges_map[edge_gen_key] = LineageEdge(
                        source=gen_node.id,
                        target=dv_node.id,
                        type=LineageEdgeType.PRODUCES_DATASET,
                    )

        # 6. Base Model (from mv or tr)
        base_mv = mv.base_model_version or (
            mv.training_run.base_model_version if mv.training_run else None
        )
        if base_mv:
            # Recursively load and traverse base model version
            target_id = f"training_run:{mv.training_run.id}" if mv.training_run else mv_node.id
            base_node_id = f"model_version:{base_mv.id}"
            edge_type = (
                LineageEdgeType.BASE_MODEL_USED if mv.training_run else LineageEdgeType.DERIVED_FROM
            )
            edge_base_key = (base_node_id, target_id, edge_type)
            edges_map[edge_base_key] = LineageEdge(
                source=base_node_id,
                target=target_id,
                type=edge_type,
            )

            if base_mv.id not in visited_mv_ids:
                # Fully load base model version if needed
                full_base_mv = await self._fetch_model_version_with_relations(base_mv.id)
                if full_base_mv:
                    await self._traverse_backward_recursive(
                        full_base_mv, nodes_map, edges_map, visited_mv_ids
                    )

    def _build_reproducibility_package(self, mv: ModelVersion) -> ReproducibilityPackage:
        """Inspect and construct reproducibility package per TESTS.md Section 17."""
        base_mv = mv.base_model_version or (
            mv.training_run.base_model_version if mv.training_run else None
        )
        base_model_ref: BaseModelRef | None = None
        if base_mv:
            base_model_ref = BaseModelRef(
                model_version_id=base_mv.id,
                model_name=base_mv.model.name if base_mv.model else "BaseModel",
                version_tag=base_mv.version_tag,
            )

        dataset_version_ref: DatasetVersionRef | None = None
        dataset_commit: str | None = None
        if mv.training_run and mv.training_run.dataset_version:
            dv = mv.training_run.dataset_version
            dataset_version_ref = DatasetVersionRef(
                dataset_id=dv.dataset_id,
                dataset_name=dv.dataset.name if dv.dataset else "Dataset",
                dataset_version_id=dv.id,
                version_tag=dv.version_tag,
                lakefs_repo=dv.lakefs_repo,
                lakefs_branch=dv.lakefs_branch,
                lakefs_commit_id=dv.lakefs_commit_id,
                storage_uri=dv.storage_uri,
                checksum_sha256=dv.checksum_sha256,
            )
            dataset_commit = dv.lakefs_commit_id or dv.checksum_sha256

        git_commit_ref: GitCommitRef | None = None
        training_configuration: dict[str, Any] | None = None
        training_run_ref: TrainingRunRef | None = None
        if mv.training_run:
            tr = mv.training_run
            if tr.git_commit_hash:
                git_commit_ref = GitCommitRef(
                    git_repo_url=tr.git_repo_url,
                    git_commit_hash=tr.git_commit_hash,
                    git_branch=tr.git_branch,
                )
            if tr.training_config:
                training_configuration = tr.training_config
            training_run_ref = TrainingRunRef(
                training_run_id=tr.id,
                run_name=tr.run_name,
                mlflow_run_id=tr.mlflow_run_id,
                status=tr.status.value,
            )

        eval_refs: list[EvaluationRef] = []
        for ev in mv.evaluations:
            eval_refs.append(
                EvaluationRef(
                    evaluation_id=ev.id,
                    eval_type=ev.eval_type,
                    status=ev.status.value,
                    evaluator_id=ev.evaluator_id,
                    metrics=ev.metrics,
                )
            )

        approval_ref: ApprovalRef | None = None
        if mv.approval:
            app = mv.approval
            approval_ref = ApprovalRef(
                approval_id=app.id,
                decision=app.decision.value,
                approver_id=app.approver_id,
                decided_at=app.decided_at,
                decision_notes=app.decision_notes,
            )

        missing_elements: list[str] = []

        # 1. Base Model
        has_base = (
            base_model_ref is not None
            or bool(mv.metadata_.get("base_model"))
            or bool(mv.metadata_.get("is_base_model"))
            or bool(mv.metadata_.get("from_scratch"))
        )
        if not has_base:
            missing_elements.append("Base Model")

        # 2. Dataset Version
        if not dataset_version_ref:
            missing_elements.append("Dataset Version")

        # 3. Dataset Commit
        if not dataset_commit:
            missing_elements.append("Dataset Commit")

        # 4. Git Commit
        if not git_commit_ref:
            missing_elements.append("Git Commit")

        # 5. Training Configuration
        if not training_configuration:
            missing_elements.append("Training Configuration")

        # 6. Training Run
        if not training_run_ref:
            missing_elements.append("Training Run")

        # 7. Evaluation
        if not eval_refs or not any(ev.status == "PASSED" for ev in eval_refs):
            missing_elements.append("Evaluation")

        # 8. Artifact Checksum
        if not mv.weights_checksum_sha256:
            missing_elements.append("Artifact Checksum")

        # 9. Approval
        if not approval_ref or approval_ref.decision != ApprovalDecision.APPROVED.value:
            missing_elements.append("Approval")

        is_reproducible = len(missing_elements) == 0

        return ReproducibilityPackage(
            model_version_id=mv.id,
            version_tag=mv.version_tag,
            artifact_checksum=mv.weights_checksum_sha256,
            base_model=base_model_ref,
            dataset_version=dataset_version_ref,
            dataset_commit=dataset_commit,
            git_commit=git_commit_ref,
            training_configuration=training_configuration,
            training_run=training_run_ref,
            evaluation=eval_refs,
            approval=approval_ref,
            is_reproducible=is_reproducible,
            missing_elements=missing_elements,
        )

    async def trace_model_version_backward(
        self,
        model_version_id: uuid.UUID,
        preloaded_mv: ModelVersion | None = None,
    ) -> LineageGraphResponse:
        """Query backward lineage graph and reproducibility for a ModelVersion."""
        mv = preloaded_mv or await self._fetch_model_version_with_relations(model_version_id)
        if not mv:
            raise EntityNotFoundError(f"ModelVersion with ID {model_version_id} does not exist.")

        nodes_map: dict[str, LineageNode] = {}
        edges_map: dict[tuple[str, str, LineageEdgeType], LineageEdge] = {}
        visited: set[uuid.UUID] = set()

        await self._traverse_backward_recursive(mv, nodes_map, edges_map, visited)

        reproducibility = self._build_reproducibility_package(mv)

        return LineageGraphResponse(
            root_id=f"model_version:{mv.id}",
            root_type=LineageNodeType.MODEL_VERSION,
            direction="backward",
            nodes=list(nodes_map.values()),
            edges=list(edges_map.values()),
            reproducibility=reproducibility,
        )

    async def get_model_version_lineage(
        self, model_id: uuid.UUID, version_id: uuid.UUID
    ) -> LineageGraphResponse:
        """Backward lineage traversal ensuring version_id belongs to model_id."""
        mv = await self._fetch_model_version_with_relations(version_id)
        if not mv:
            raise EntityNotFoundError(f"ModelVersion with ID {version_id} does not exist.")
        if mv.model_id != model_id:
            raise EntityNotFoundError(
                f"ModelVersion {version_id} does not belong to Model {model_id}."
            )
        return await self.trace_model_version_backward(version_id, preloaded_mv=mv)

    async def trace_dataset_version_forward(
        self, dataset_version_id: uuid.UUID
    ) -> LineageGraphResponse:
        """Query forward lineage graph from a DatasetVersion to all downstream assets."""
        dv = await self._fetch_dataset_version_with_relations(dataset_version_id)
        if not dv:
            raise EntityNotFoundError(
                f"DatasetVersion with ID {dataset_version_id} does not exist."
            )

        nodes_map: dict[str, LineageNode] = {}
        edges_map: dict[tuple[str, str, LineageEdgeType], LineageEdge] = {}

        # 1. Root DatasetVersion node
        dv_node = self._create_dataset_node(dv)
        nodes_map[dv_node.id] = dv_node

        # 1b. If synthetically generated, include source generator model
        if dv.source_model_version:
            gen_node = self._create_model_node(dv.source_model_version)
            nodes_map[gen_node.id] = gen_node
            edges_map[(gen_node.id, dv_node.id, LineageEdgeType.PRODUCES_DATASET)] = LineageEdge(
                source=gen_node.id,
                target=dv_node.id,
                type=LineageEdgeType.PRODUCES_DATASET,
            )

        # 2. Downstream Training Runs that consumed this dataset version
        stmt_runs = select(TrainingRun).where(TrainingRun.dataset_version_id == dataset_version_id)
        runs = (await self.session.execute(stmt_runs)).scalars().all()

        for run in runs:
            tr_node = self._create_training_run_node(run)
            nodes_map[tr_node.id] = tr_node
            edges_map[(dv_node.id, tr_node.id, LineageEdgeType.CONSUMED_DATASET)] = LineageEdge(
                source=dv_node.id,
                target=tr_node.id,
                type=LineageEdgeType.CONSUMED_DATASET,
            )

            # Code commit for this run
            if run.git_commit_hash:
                git_node = self._create_source_code_node(run)
                nodes_map[git_node.id] = git_node
                edges_map[(git_node.id, tr_node.id, LineageEdgeType.CODE_COMMITTED)] = LineageEdge(
                    source=git_node.id,
                    target=tr_node.id,
                    type=LineageEdgeType.CODE_COMMITTED,
                )

            # Query ModelVersions produced by this run
            stmt_models = (
                select(ModelVersion)
                .where(ModelVersion.training_run_id == run.id)
                .options(
                    selectinload(ModelVersion.model),
                    selectinload(ModelVersion.evaluations),
                    selectinload(ModelVersion.approval),
                    selectinload(ModelVersion.promotions),
                )
            )
            models = (await self.session.execute(stmt_models)).scalars().all()

            for mv in models:
                mv_node = self._create_model_node(mv)
                nodes_map[mv_node.id] = mv_node
                edges_map[(tr_node.id, mv_node.id, LineageEdgeType.PRODUCED_MODEL)] = LineageEdge(
                    source=tr_node.id,
                    target=mv_node.id,
                    type=LineageEdgeType.PRODUCED_MODEL,
                )

                # Evaluations of produced model
                for ev in mv.evaluations:
                    ev_node = self._create_evaluation_node(ev)
                    nodes_map[ev_node.id] = ev_node
                    edges_map[(mv_node.id, ev_node.id, LineageEdgeType.EVALUATED_BY)] = LineageEdge(
                        source=mv_node.id,
                        target=ev_node.id,
                        type=LineageEdgeType.EVALUATED_BY,
                    )

                # Approval of produced model
                if mv.approval:
                    app_node = self._create_approval_node(mv.approval)
                    nodes_map[app_node.id] = app_node
                    edges_map[(mv_node.id, app_node.id, LineageEdgeType.APPROVED_BY)] = LineageEdge(
                        source=mv_node.id,
                        target=app_node.id,
                        type=LineageEdgeType.APPROVED_BY,
                    )

                # Promotions of produced model
                for p in mv.promotions:
                    p_node = self._create_promotion_node(p)
                    nodes_map[p_node.id] = p_node
                    edges_map[(mv_node.id, p_node.id, LineageEdgeType.PROMOTED_TO)] = LineageEdge(
                        source=mv_node.id,
                        target=p_node.id,
                        type=LineageEdgeType.PROMOTED_TO,
                    )

                # Child models derived from this model as base
                stmt_children = (
                    select(ModelVersion)
                    .where(ModelVersion.base_model_version_id == mv.id)
                    .options(selectinload(ModelVersion.model))
                )
                children = (await self.session.execute(stmt_children)).scalars().all()
                for child in children:
                    child_node = self._create_model_node(child)
                    nodes_map[child_node.id] = child_node
                    edges_map[(mv_node.id, child_node.id, LineageEdgeType.DERIVED_FROM)] = (
                        LineageEdge(
                            source=mv_node.id,
                            target=child_node.id,
                            type=LineageEdgeType.DERIVED_FROM,
                        )
                    )

        # 3. Downstream Evaluations that evaluated against this dataset version
        stmt_evals = (
            select(Evaluation)
            .where(Evaluation.eval_dataset_version_id == dataset_version_id)
            .options(selectinload(Evaluation.model_version).selectinload(ModelVersion.model))
        )
        evals = (await self.session.execute(stmt_evals)).scalars().all()
        for ev in evals:
            ev_node = self._create_evaluation_node(ev)
            nodes_map[ev_node.id] = ev_node
            edges_map[(dv_node.id, ev_node.id, LineageEdgeType.EVALUATED_WITH)] = LineageEdge(
                source=dv_node.id,
                target=ev_node.id,
                type=LineageEdgeType.EVALUATED_WITH,
            )
            if ev.model_version:
                mv_node = self._create_model_node(ev.model_version)
                nodes_map[mv_node.id] = mv_node
                edges_map[(mv_node.id, ev_node.id, LineageEdgeType.EVALUATED_BY)] = LineageEdge(
                    source=mv_node.id,
                    target=ev_node.id,
                    type=LineageEdgeType.EVALUATED_BY,
                )

        return LineageGraphResponse(
            root_id=dv_node.id,
            root_type=LineageNodeType.DATASET_VERSION,
            direction="forward",
            nodes=list(nodes_map.values()),
            edges=list(edges_map.values()),
            reproducibility=None,
        )

    @staticmethod
    def _compute_digest(payload: dict[str, Any] | str) -> str:
        """Compute deterministic SHA-256 hex digest of an exported lineage artifact."""
        raw = (
            payload.encode("utf-8")
            if isinstance(payload, str)
            else json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str).encode(
                "utf-8"
            )
        )
        return hashlib.sha256(raw).hexdigest()

    @staticmethod
    def _to_mermaid(graph: LineageGraphResponse) -> str:
        """Render a LineageGraphResponse as a Mermaid flowchart LR diagram."""
        lines = ["flowchart LR"]
        id_map: dict[str, str] = {}
        for idx, node in enumerate(sorted(graph.nodes, key=lambda n: n.id)):
            safe_id = f"n{idx}"
            id_map[node.id] = safe_id
            escaped_label = f"{node.type.value}: {node.label}".replace('"', "'")
            lines.append(f'    {safe_id}["{escaped_label}"]')

        for edge in sorted(graph.edges, key=lambda e: (e.source, e.target, e.type.value)):
            src = id_map.get(edge.source)
            dst = id_map.get(edge.target)
            if src and dst:
                lines.append(f'    {src} -->|"{edge.type.value}"| {dst}')
        return "\n".join(lines) + "\n"

    @staticmethod
    def _to_cyclonedx(
        mv: ModelVersion, graph: LineageGraphResponse
    ) -> dict[str, Any]:
        """Build a CycloneDX 1.5 ML-BOM JSON document from backward lineage."""
        repro = graph.reproducibility
        model_name = mv.model.name if mv.model else "unknown-model"
        root_ref = f"model_version:{mv.id}"

        primary_component: dict[str, Any] = {
            "type": "machine-learning-model",
            "bom-ref": root_ref,
            "name": model_name,
            "version": mv.version_tag,
            "properties": [
                {"name": "provenancehub:model_version_id", "value": str(mv.id)},
                {"name": "provenancehub:lifecycle_state", "value": mv.lifecycle_state.value},
            ],
        }
        if mv.weights_checksum_sha256:
            primary_component["hashes"] = [
                {"alg": "SHA-256", "content": mv.weights_checksum_sha256}
            ]

        if repro and repro.evaluation:
            metrics_list = []
            for ev in repro.evaluation:
                for metric_name, metric_val in sorted(ev.metrics.items()):
                    metrics_list.append(
                        {
                            "type": f"{ev.eval_type}:{metric_name}",
                            "value": str(metric_val),
                        }
                    )
            if metrics_list:
                primary_component["modelCard"] = {
                    "quantitativeAnalysis": {"performanceMetrics": metrics_list}
                }

        components: list[dict[str, Any]] = []
        for node in sorted(graph.nodes, key=lambda n: n.id):
            if node.id == root_ref:
                continue
            comp_type = "library"
            if node.type == LineageNodeType.MODEL_VERSION:
                comp_type = "machine-learning-model"
            elif node.type == LineageNodeType.DATASET_VERSION:
                comp_type = "data"
            elif node.type in (LineageNodeType.TRAINING_RUN, LineageNodeType.SOURCE_CODE):
                comp_type = "application"

            comp: dict[str, Any] = {
                "type": comp_type,
                "bom-ref": node.id,
                "name": node.label,
            }
            checksum = node.properties.get("checksum_sha256") or node.properties.get(
                "weights_checksum_sha256"
            )
            if checksum:
                comp["hashes"] = [{"alg": "SHA-256", "content": str(checksum)}]
            if node.type == LineageNodeType.SOURCE_CODE and node.properties.get("git_repo_url"):
                comp["externalReferences"] = [
                    {
                        "type": "vcs",
                        "url": str(node.properties["git_repo_url"]),
                        "comment": f"commit:{node.properties.get('git_commit_hash', '')}",
                    }
                ]
            components.append(comp)

        dep_map: dict[str, list[str]] = {}
        for edge in graph.edges:
            dep_map.setdefault(edge.target, []).append(edge.source)
        dependencies = [
            {"ref": ref, "dependsOn": sorted(set(deps))}
            for ref, deps in sorted(dep_map.items())
        ]

        properties = []
        if repro is not None:
            properties.extend(
                [
                    {
                        "name": "provenancehub:is_reproducible",
                        "value": str(repro.is_reproducible).lower(),
                    },
                    {
                        "name": "provenancehub:missing_elements",
                        "value": ",".join(repro.missing_elements),
                    },
                ]
            )
            if repro.approval:
                properties.append(
                    {
                        "name": "provenancehub:approval_decision",
                        "value": repro.approval.decision,
                    }
                )

        return {
            "bomFormat": "CycloneDX",
            "specVersion": "1.5",
            "serialNumber": f"urn:uuid:{uuid.uuid5(uuid.NAMESPACE_URL, root_ref)}",
            "version": 1,
            "metadata": {
                "timestamp": datetime.now(UTC).isoformat(),
                "tools": [
                    {
                        "vendor": "ProvenanceHub",
                        "name": "ProvenanceHub Lineage Exporter",
                        "version": "0.1.0",
                    }
                ],
                "component": primary_component,
            },
            "components": components,
            "dependencies": dependencies,
            "properties": properties,
        }

    @staticmethod
    def _to_bundle(mv: ModelVersion, graph: LineageGraphResponse) -> dict[str, Any]:
        """Build a deterministic JSON provenance bundle for offline air-gapped verification."""
        return {
            "schema_version": "1.0",
            "model_id": str(mv.model_id),
            "model_version_id": str(mv.id),
            "version_tag": mv.version_tag,
            "root_id": graph.root_id,
            "direction": graph.direction,
            "reproducibility": (
                graph.reproducibility.model_dump(mode="json")
                if graph.reproducibility is not None
                else None
            ),
            "nodes": [
                n.model_dump(mode="json") for n in sorted(graph.nodes, key=lambda item: item.id)
            ],
            "edges": [
                e.model_dump(mode="json")
                for e in sorted(
                    graph.edges, key=lambda item: (item.source, item.target, item.type.value)
                )
            ],
        }

    async def export_model_version_lineage(
        self,
        model_version_id: uuid.UUID,
        export_format: LineageExportFormat = LineageExportFormat.BUNDLE,
    ) -> LineageExportResponse:
        """Export backward lineage for a model version in CycloneDX, Mermaid, or Bundle format."""
        mv = await self._fetch_model_version_with_relations(model_version_id)
        if not mv:
            raise EntityNotFoundError(f"ModelVersion with ID {model_version_id} does not exist.")

        graph = await self.trace_model_version_backward(model_version_id, preloaded_mv=mv)

        if export_format == LineageExportFormat.CYCLONEDX:
            content: dict[str, Any] | str = self._to_cyclonedx(mv, graph)
            content_type = "application/vnd.cyclonedx+json"
        elif export_format == LineageExportFormat.MERMAID:
            content = self._to_mermaid(graph)
            content_type = "text/vnd.mermaid"
        else:
            content = self._to_bundle(mv, graph)
            content_type = "application/json"

        return LineageExportResponse(
            model_version_id=mv.id,
            format=export_format,
            content_type=content_type,
            digest_sha256=self._compute_digest(content),
            content=content,
        )

    @staticmethod
    def _compute_risk_level(total_models: int, critical_count: int) -> str:
        if total_models == 0:
            return "NONE"
        if critical_count >= 3:
            return "HIGH"
        if critical_count >= 1:
            return "MEDIUM"
        return "LOW"

    async def _expand_from_model_version(
        self,
        source_mv_id: uuid.UUID,
        depth: int,
        mv_queue: list[tuple[uuid.UUID, int]],
        dv_queue: list[tuple[uuid.UUID, int]],
        visited_mv_ids: set[uuid.UUID],
        visited_dv_ids: set[uuid.UUID],
        impacted_models: dict[uuid.UUID, ImpactedModelRef],
        affected_run_ids: set[uuid.UUID],
        exclude_mv_id: uuid.UUID | None = None,
    ) -> None:
        """Expand downstream derived models, runs, and synthetic datasets from a ModelVersion."""
        # 1. Direct child ModelVersions via base_model_version_id
        child_stmt = (
            select(ModelVersion)
            .where(ModelVersion.base_model_version_id == source_mv_id)
            .options(
                selectinload(ModelVersion.model)
                .selectinload(Model.project)
                .selectinload(Project.team)
            )
        )
        child_mvs = (await self.session.execute(child_stmt)).scalars().all()

        # 2. TrainingRuns that used this ModelVersion as base_model_version_id
        run_stmt = select(TrainingRun).where(TrainingRun.base_model_version_id == source_mv_id)
        runs = (await self.session.execute(run_stmt)).scalars().all()
        for run in runs:
            affected_run_ids.add(run.id)
            produced_stmt = (
                select(ModelVersion)
                .where(ModelVersion.training_run_id == run.id)
                .options(
                    selectinload(ModelVersion.model)
                    .selectinload(Model.project)
                    .selectinload(Project.team)
                )
            )
            child_mvs.extend((await self.session.execute(produced_stmt)).scalars().all())

        for child in child_mvs:
            if child.id == exclude_mv_id:
                continue
            self._record_impacted_model(child, depth, impacted_models)
            if child.id not in visited_mv_ids:
                visited_mv_ids.add(child.id)
                mv_queue.append((child.id, depth + 1))

        # 3. Synthetic DatasetVersions generated by this ModelVersion
        synth_stmt = select(DatasetVersion).where(
            DatasetVersion.source_model_version_id == source_mv_id
        )
        synth_dvs = (await self.session.execute(synth_stmt)).scalars().all()
        for sdv in synth_dvs:
            if sdv.id not in visited_dv_ids:
                visited_dv_ids.add(sdv.id)
                dv_queue.append((sdv.id, depth))

    @staticmethod
    def _record_impacted_model(
        mv: ModelVersion,
        depth: int,
        impacted_models: dict[uuid.UUID, ImpactedModelRef],
    ) -> None:
        if mv.id in impacted_models:
            return
        model = mv.model
        project = model.project if model else None
        team = project.team if project else None
        is_critical = mv.lifecycle_state in (
            ModelLifecycleState.APPROVED,
            ModelLifecycleState.RELEASED,
        )
        impacted_models[mv.id] = ImpactedModelRef(
            model_id=mv.model_id,
            model_name=model.name if model else "Model",
            model_version_id=mv.id,
            version_tag=mv.version_tag,
            lifecycle_state=mv.lifecycle_state.value,
            project_id=model.project_id if model else uuid.UUID(int=0),
            project_name=project.name if project else None,
            team_id=project.team_id if project else None,
            team_name=team.name if team else None,
            is_production_critical=is_critical,
            depth=depth,
        )

    async def _collect_downstream_impact(
        self,
        *,
        source_type: LineageNodeType,
        source_id: uuid.UUID,
        source_label: str,
        initial_mv_id: uuid.UUID | None = None,
        initial_dv_id: uuid.UUID | None = None,
    ) -> BlastRadiusReport:
        """Breadth-first traversal collecting all transitively impacted downstream assets."""
        visited_mv_ids: set[uuid.UUID] = set()
        visited_dv_ids: set[uuid.UUID] = set()
        mv_queue: list[tuple[uuid.UUID, int]] = []
        dv_queue: list[tuple[uuid.UUID, int]] = []
        impacted_models: dict[uuid.UUID, ImpactedModelRef] = {}
        affected_run_ids: set[uuid.UUID] = set()

        if initial_mv_id is not None:
            visited_mv_ids.add(initial_mv_id)
            mv_queue.append((initial_mv_id, 1))
        if initial_dv_id is not None:
            visited_dv_ids.add(initial_dv_id)
            dv_queue.append((initial_dv_id, 1))

        while mv_queue or dv_queue:
            while dv_queue:
                dv_id, depth = dv_queue.pop(0)
                run_stmt = select(TrainingRun).where(TrainingRun.dataset_version_id == dv_id)
                runs = (await self.session.execute(run_stmt)).scalars().all()
                for run in runs:
                    affected_run_ids.add(run.id)
                    mv_stmt = (
                        select(ModelVersion)
                        .where(ModelVersion.training_run_id == run.id)
                        .options(
                            selectinload(ModelVersion.model)
                            .selectinload(Model.project)
                            .selectinload(Project.team)
                        )
                    )
                    produced = (await self.session.execute(mv_stmt)).scalars().all()
                    for mv in produced:
                        if mv.id == initial_mv_id:
                            continue
                        self._record_impacted_model(mv, depth, impacted_models)
                        if mv.id not in visited_mv_ids:
                            visited_mv_ids.add(mv.id)
                            mv_queue.append((mv.id, depth + 1))

            while mv_queue:
                mv_id, depth = mv_queue.pop(0)
                await self._expand_from_model_version(
                    source_mv_id=mv_id,
                    depth=depth,
                    mv_queue=mv_queue,
                    dv_queue=dv_queue,
                    visited_mv_ids=visited_mv_ids,
                    visited_dv_ids=visited_dv_ids,
                    impacted_models=impacted_models,
                    affected_run_ids=affected_run_ids,
                    exclude_mv_id=initial_mv_id,
                )

        models_list = sorted(
            impacted_models.values(),
            key=lambda item: (item.depth, item.model_name, item.version_tag),
        )
        critical_count = sum(1 for item in models_list if item.is_production_critical)
        project_ids = sorted({item.project_id for item in models_list}, key=str)
        team_ids = sorted(
            {item.team_id for item in models_list if item.team_id is not None},
            key=str,
        )
        extra_datasets = len(visited_dv_ids) - (1 if initial_dv_id is not None else 0)

        return BlastRadiusReport(
            source_type=source_type,
            source_id=source_id,
            source_label=source_label,
            total_downstream_models=len(models_list),
            production_critical_count=critical_count,
            affected_training_runs=len(affected_run_ids),
            affected_datasets=max(0, extra_datasets),
            affected_project_ids=project_ids,
            affected_team_ids=team_ids,
            risk_level=self._compute_risk_level(len(models_list), critical_count),
            impacted_models=models_list,
        )

    async def analyze_dataset_blast_radius(
        self, dataset_version_id: uuid.UUID
    ) -> BlastRadiusReport:
        """Analyze downstream blast radius for a DatasetVersion."""
        dv = await self._fetch_dataset_version_with_relations(dataset_version_id)
        if not dv:
            raise EntityNotFoundError(
                f"DatasetVersion with ID {dataset_version_id} does not exist."
            )
        ds_name = dv.dataset.name if dv.dataset else "Dataset"
        return await self._collect_downstream_impact(
            source_type=LineageNodeType.DATASET_VERSION,
            source_id=dv.id,
            source_label=f"{ds_name} v{dv.version_tag}",
            initial_dv_id=dv.id,
        )

    async def analyze_model_blast_radius(
        self, model_version_id: uuid.UUID
    ) -> BlastRadiusReport:
        """Analyze downstream blast radius for a ModelVersion."""
        mv = await self._fetch_model_version_with_relations(model_version_id)
        if not mv:
            raise EntityNotFoundError(
                f"ModelVersion with ID {model_version_id} does not exist."
            )
        model_name = mv.model.name if mv.model else "Model"
        return await self._collect_downstream_impact(
            source_type=LineageNodeType.MODEL_VERSION,
            source_id=mv.id,
            source_label=f"{model_name} v{mv.version_tag}",
            initial_mv_id=mv.id,
        )
