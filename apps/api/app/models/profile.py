import uuid
from datetime import date, datetime

from sqlalchemy import CheckConstraint, Date, DateTime, Boolean, ForeignKey, Integer, JSON, String, UniqueConstraint, Uuid, case, func
from sqlalchemy.ext.hybrid import hybrid_property
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class UserProfile(Base):
    __tablename__ = "profiles_user_profiles"
    __table_args__ = (
        UniqueConstraint("account_id", name="uq_profiles_user_profiles_account_id"),
        UniqueConstraint("username", name="uq_profiles_user_profiles_username"),
        CheckConstraint("identity_display IN ('name', 'username', 'both')", name="ck_profiles_identity_display"),
        CheckConstraint("member_activity IN ('active', 'inactive')", name="ck_profile_member_activity"),
        CheckConstraint("presentation_age BETWEEN 12 AND 120", name="ck_profile_presentation_age"),
        CheckConstraint("marital_status IN ('married', 'single', 'widowed', 'divorced')", name="ck_profile_marital_status"),
        CheckConstraint("member_label IN ('member', 'young_man', 'jas', 'mas')", name="ck_profiles_member_label"),
        CheckConstraint(
            "(mission_place IS NULL AND mission_start IS NULL AND mission_end IS NULL) OR "
            "(mission_place IS NOT NULL AND mission_start IS NOT NULL AND mission_end IS NOT NULL "
            "AND mission_start <= mission_end)",
            name="ck_profiles_mission_dates",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    account_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("identity_accounts.id", ondelete="CASCADE"), nullable=False
    )
    display_name: Mapped[str | None] = mapped_column(String(60), nullable=True)
    username: Mapped[str | None] = mapped_column(String(24), nullable=True)
    identity_display: Mapped[str] = mapped_column(String(8), server_default="both")
    bio: Mapped[str | None] = mapped_column(String(280), nullable=True)
    member_activity: Mapped[str | None] = mapped_column(String(8))
    presentation_age: Mapped[int | None] = mapped_column(Integer)
    temple_recommend: Mapped[bool | None] = mapped_column(Boolean)
    marital_status: Mapped[str | None] = mapped_column(String(8))
    calling: Mapped[str | None] = mapped_column(String(100))
    member_label: Mapped[str] = mapped_column(String(16), server_default="member")
    mission_place: Mapped[str | None] = mapped_column(String(120))
    mission_start: Mapped[date | None] = mapped_column(Date)
    mission_end: Mapped[date | None] = mapped_column(Date)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    @hybrid_property
    def visible_name(self) -> str | None:
        return None if self.identity_display == "username" and self.username is not None else self.display_name

    @visible_name.inplace.expression
    @classmethod
    def _visible_name_expression(cls):
        return case(
            ((cls.identity_display == "username") & cls.username.is_not(None), None),
            else_=cls.display_name,
        )

    @hybrid_property
    def visible_username(self) -> str | None:
        return None if self.identity_display == "name" and self.display_name is not None else self.username

    @visible_username.inplace.expression
    @classmethod
    def _visible_username_expression(cls):
        return case(
            ((cls.identity_display == "name") & cls.display_name.is_not(None), None),
            else_=cls.username,
        )


class PeopleSearchHistory(Base):
    __tablename__ = "profiles_people_search_history"

    account_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("identity_accounts.id", ondelete="CASCADE"), primary_key=True)
    terms: Mapped[list[str]] = mapped_column(JSON)
