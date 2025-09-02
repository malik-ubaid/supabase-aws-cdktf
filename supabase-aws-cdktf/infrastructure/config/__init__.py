"""Configuration package for Supabase CDKTF deployment."""

from .environments import get_environment_config, ENVIRONMENTS
from .constants import (
    EKS_ADDON_VERSIONS,
    SUPABASE_SERVICES,
    RESOURCE_NAMING,
    SECURITY_SETTINGS,
    HELM_REPOSITORIES,
    POSTGRES_CONFIG
)

__all__ = [
    "get_environment_config",
    "ENVIRONMENTS", 
    "EKS_ADDON_VERSIONS",
    "SUPABASE_SERVICES",
    "RESOURCE_NAMING",
    "SECURITY_SETTINGS",
    "HELM_REPOSITORIES",
    "POSTGRES_CONFIG"
]