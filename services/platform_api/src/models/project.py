"""Project domain model."""

import uuid
from typing import TYPE_CHECKING

from sqlalchemy import Enum as SQLEnum
from sqlalchemy import ForeignKey, Index, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from services.platform_api.src.models.base import Base, TimestampMixin, UUIDMixin
from services.platform_api.src.models.enums import ProjectPermission

if TYPE_CHECKING:
    from services.platform_api.src.models.dataset import Dataset
    from services.platform_api.src.models.experiment import Experiment
    from services.platform_api.src.models.model import Model
    from services.platform_api.src.models.team import Team
    from services.platform_api.src.models.user import User


class Project(Base, UUIDMixin, TimestampMixin):
    """Project entity grouping models, datasets, and experiments under a team."""

    __tablename__ = "projects"

    team_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("teams.id", ondelete="RESTRICT"),
        nullable=False,
    )
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    description: Mapped[str | None] = mapped_column(String, nullable=True)
    created_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )

    team: Mapped["Team"] = relationship("Team", back_populates="projects")
    creator: Mapped["User"] = relationship("User")
    shares: Mapped[list["ProjectShare"]] = relationship(
        "ProjectShare",
        back_populates="project",
        cascade="all, delete-orphan",
        lazy="selectin",
    )
    datasets: Mapped[list["Dataset"]] = relationship(
        "Dataset",
        back_populates="project",
        cascade="all, delete-orphan",
    )
    models: Mapped[list["Model"]] = relationship(
        "Model",
        back_populates="project",
        cascade="all, delete-orphan",
    )
    experiments: Mapped[list["Experiment"]] = relationship(
        "Experiment",
        back_populates="project",
        cascade="all, delete-orphan",
    )

    __table_args__ = (
        UniqueConstraint("team_id", "name", name="uq_team_project_name"),
        Index("idx_projects_team_id", "team_id"),
    )

    def __repr__(self) -> str:
        return f"<Project name={self.name!r} team_id={self.team_id}>"


class ProjectShare(Base, TimestampMixin):
    """Many-to-many relationship mapping Projects to collaborating Teams with specific permissions."""

    __tablename__ = "project_shares"

    project_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("projects.id", ondelete="CASCADE"),
        primary_key=True,
    )
    team_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("teams.id", ondelete="CASCADE"),
        primary_key=True,
    )
    permission: Mapped[ProjectPermission] = mapped_column(
        SQLEnum(ProjectPermission, native_enum=False, length=32),
        default=ProjectPermission.VIEWER,
        nullable=False,
    )
    granted_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )

    project: Mapped["Project"] = relationship("Project", back_populates="shares")
    team: Mapped["Team"] = relationship("Team", lazy="selectin")
    granter: Mapped["User | None"] = relationship("User")

    @property
    def team_name(self) -> str | None:
        return self.team.name if self.team else None

    __table_args__ = (
        Index("idx_project_shares_team_id", "team_id"),
    )

    def __repr__(self) -> str:
        return f"<ProjectShare project_id={self.project_id} team_id={self.team_id} permission={self.permission}>"

