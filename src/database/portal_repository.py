"""
PMIS Student & Company Portal Persistence Repository
===================================================
Encapsulates database CRUD operations for StudentProfile, InternshipListingRecord,
and StudentPreferenceRecord while preserving tenant and owner scoping.
"""

from __future__ import annotations
from typing import Dict, List, Optional, Tuple

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session, selectinload

from src.database.models import (
    InternshipListingRecord,
    StudentPreferenceRecord,
    StudentProfile,
    utc_now,
)


class StudentRepository:
    """Persistence operations for student profiles and ranked preferences."""

    def __init__(self, session: Session):
        self.session = session

    def get_profile(self, student_id: str) -> Optional[StudentProfile]:
        stmt = select(StudentProfile).where(StudentProfile.student_id == student_id)
        return self.session.execute(stmt).scalar_one_or_none()

    def upsert_profile(self, student_id: str, data: Dict[str, object]) -> StudentProfile:
        now = utc_now()
        existing = self.get_profile(student_id)
        if existing is None:
            profile = StudentProfile(
                student_id=student_id,
                created_at=now,
                updated_at=now,
                **data,
            )
            self.session.add(profile)
            self.session.flush()
            return profile

        for key, value in data.items():
            setattr(existing, key, value)
        existing.updated_at = now
        self.session.flush()
        return existing

    def get_preferences(self, student_id: str) -> List[StudentPreferenceRecord]:
        stmt = (
            select(StudentPreferenceRecord)
            .options(selectinload(StudentPreferenceRecord.internship))
            .where(StudentPreferenceRecord.student_id == student_id)
            .order_by(StudentPreferenceRecord.preference_rank.asc())
        )
        return list(self.session.execute(stmt).scalars().all())

    def replace_preferences(
        self,
        student_id: str,
        ordered_internship_ids: List[str],
    ) -> List[StudentPreferenceRecord]:
        now = utc_now()
        self.session.execute(
            delete(StudentPreferenceRecord).where(StudentPreferenceRecord.student_id == student_id)
        )
        self.session.flush()

        for idx, internship_id in enumerate(ordered_internship_ids, start=1):
            rec = StudentPreferenceRecord(
                student_id=student_id,
                internship_id=internship_id,
                preference_rank=idx,
                created_at=now,
                updated_at=now,
            )
            self.session.add(rec)

        self.session.flush()
        return self.get_preferences(student_id)


class InternshipRepository:
    """Persistence operations for employer-owned internship listings and public catalog queries."""

    def __init__(self, session: Session):
        self.session = session

    def get_by_id(self, internship_id: str) -> Optional[InternshipListingRecord]:
        stmt = select(InternshipListingRecord).where(
            InternshipListingRecord.internship_id == internship_id
        )
        return self.session.execute(stmt).scalar_one_or_none()

    def get_by_ids(self, internship_ids: List[str]) -> Dict[str, InternshipListingRecord]:
        if not internship_ids:
            return {}
        stmt = select(InternshipListingRecord).where(
            InternshipListingRecord.internship_id.in_(internship_ids)
        )
        rows = self.session.execute(stmt).scalars().all()
        return {r.internship_id: r for r in rows}

    def list_active_catalog(
        self,
        *,
        search: Optional[str] = None,
        state: Optional[str] = None,
        remote_only: Optional[bool] = None,
        page: int = 1,
        page_size: int = 25,
    ) -> Tuple[List[InternshipListingRecord], int]:
        stmt = select(InternshipListingRecord).where(InternshipListingRecord.is_active.is_(True))

        if state:
            stmt = stmt.where(func.lower(InternshipListingRecord.work_location_state) == state.lower().strip())
        if remote_only is True:
            stmt = stmt.where(InternshipListingRecord.is_remote.is_(True))

        # Fetch matching rows and apply case-insensitive text filtering consistently across SQLite/PG
        all_rows = list(
            self.session.execute(stmt.order_by(InternshipListingRecord.created_at.desc())).scalars().all()
        )
        if search and search.strip():
            q = search.strip().lower()
            all_rows = [
                r
                for r in all_rows
                if q in r.title.lower()
                or q in r.organization_name.lower()
                or q in r.internship_id.lower()
                or any(q in s.lower() for s in (r.required_skills or []))
            ]

        total = len(all_rows)
        offset = (page - 1) * page_size
        return all_rows[offset : offset + page_size], total

    def list_by_organization(
        self,
        organization_id: str,
        *,
        include_inactive: bool = True,
        page: int = 1,
        page_size: int = 25,
    ) -> Tuple[List[InternshipListingRecord], int]:
        stmt = select(InternshipListingRecord).where(
            InternshipListingRecord.organization_id == organization_id
        )
        if not include_inactive:
            stmt = stmt.where(InternshipListingRecord.is_active.is_(True))

        count_stmt = select(func.count()).select_from(stmt.subquery())
        total = int(self.session.execute(count_stmt).scalar() or 0)

        offset = (page - 1) * page_size
        paged_stmt = (
            stmt.order_by(InternshipListingRecord.created_at.desc())
            .offset(offset)
            .limit(page_size)
        )
        rows = list(self.session.execute(paged_stmt).scalars().all())
        return rows, total

    def create_listing(self, data: Dict[str, object]) -> InternshipListingRecord:
        now = utc_now()
        listing = InternshipListingRecord(
            created_at=now,
            updated_at=now,
            **data,
        )
        self.session.add(listing)
        self.session.flush()
        return listing

    def update_listing(
        self,
        listing: InternshipListingRecord,
        updates: Dict[str, object],
    ) -> InternshipListingRecord:
        for key, value in updates.items():
            setattr(listing, key, value)
        listing.updated_at = utc_now()
        self.session.flush()
        return listing
