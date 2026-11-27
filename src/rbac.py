from typing import List, Dict, Any, Optional
from src.config import ROLE_PERMISSIONS

class AccessControlManager:
    """
    Role-Based Access Control (RBAC) engine enforcing security permissions
    at retrieval time before any context reaches the LLM or UI.
    """

    @staticmethod
    def get_allowed_security_levels(role: str) -> List[str]:
        return ROLE_PERMISSIONS.get(role.lower(), ["public"])

    @staticmethod
    def can_access(role: str, security_level: str) -> bool:
        allowed = AccessControlManager.get_allowed_security_levels(role)
        return security_level in allowed

    @staticmethod
    def filter_documents(documents: List[Dict[str, Any]], role: str) -> List[Dict[str, Any]]:
        """Filters out unauthorized records strictly prior to generation."""
        allowed = set(AccessControlManager.get_allowed_security_levels(role))
        return [doc for doc in documents if doc.get("security_level", "public") in allowed]
