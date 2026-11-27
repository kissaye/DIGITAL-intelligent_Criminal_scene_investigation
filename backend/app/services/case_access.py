from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.case import Case, CaseVersion
from app.models.scene_object import CaseAccessGrant
from app.models.user import User

_RANK = {"READ": 1, "EDIT": 2, "OWNER": 3}


def case_access_level(db: Session, case: Case, user: User) -> str | None:
    if case.created_by_id == user.id:
        return "OWNER"
    grant = db.scalar(select(CaseAccessGrant).where(CaseAccessGrant.case_id == case.id, CaseAccessGrant.user_id == user.id))
    return grant.permission if grant else None


def require_case_access(db: Session, case_id: str, user: User, minimum: str = "READ") -> tuple[Case, str]:
    case = db.get(Case, case_id)
    if case is None:
        raise HTTPException(404, "Case not found")
    level = case_access_level(db, case, user)
    if level is None or _RANK[level] < _RANK[minimum]:
        raise HTTPException(403, "Case access is not permitted")
    return case, level


def require_version_access(db: Session, version_id: str, user: User, minimum: str = "READ") -> CaseVersion:
    version = db.get(CaseVersion, version_id)
    if version is None:
        raise HTTPException(404, "Case version not found")
    require_case_access(db, version.case_id, user, minimum)
    return version
