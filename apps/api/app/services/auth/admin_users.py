"""Compatibility facade for user-management auth services."""

from app.features.users import service as _impl
from app.features.users.service import create_managed_user, list_managed_users, update_user_status

user_repository = _impl.user_repository
