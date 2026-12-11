from __future__ import annotations

from typing import Any

from sqlalchemy import Boolean, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, BigIntPK, JSONType, TimestampMixin


class Department(Base, TimestampMixin):
    __tablename__ = "departments"

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    parent_id: Mapped[int | None] = mapped_column(
        BigIntPK, ForeignKey("departments.id", ondelete="SET NULL"), nullable=True, index=True
    )
    code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, comment="部门编码")
    name: Mapped[str] = mapped_column(String(64), nullable=False, comment="部门名称")
    leader: Mapped[str | None] = mapped_column(String(64), nullable=True, comment="负责人")
    sort_order: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true", nullable=False)

    parent: Mapped[Department | None] = relationship(
        "Department", remote_side=[id], back_populates="children"
    )
    children: Mapped[list[Department]] = relationship("Department", back_populates="parent")


class Site(Base, TimestampMixin):
    __tablename__ = "sites"

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, comment="站点编码")
    name: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, comment="站点名称")
    region: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True, comment="所属区域")
    address: Mapped[str | None] = mapped_column(String(255), nullable=True, comment="详细地址")
    contact_person: Mapped[str | None] = mapped_column(String(64), nullable=True)
    contact_phone: Mapped[str | None] = mapped_column(String(32), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true", nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)


class Dictionary(Base, TimestampMixin):
    __tablename__ = "dictionaries"
    __table_args__ = (
        UniqueConstraint("dict_type", "dict_code", name="uq_dictionaries_type_code"),
        Index("ix_dictionaries_type_active_sort", "dict_type", "is_active", "sort_order"),
    )

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    dict_type: Mapped[str] = mapped_column(String(64), nullable=False, comment="字典分类")
    dict_code: Mapped[str] = mapped_column(String(64), nullable=False, comment="字典编码")
    dict_label: Mapped[str] = mapped_column(String(100), nullable=False, comment="字典显示值")
    tag_color: Mapped[str | None] = mapped_column(String(32), nullable=True)
    extra_meta: Mapped[dict[str, Any] | None] = mapped_column(JSONType, nullable=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    is_default: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true", nullable=False)
    description: Mapped[str | None] = mapped_column(String(255), nullable=True)
