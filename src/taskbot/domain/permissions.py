from taskbot.domain.enums import Role


MANAGER_ROLES = {Role.OWNER, Role.ADMIN}


def can_change_occurrence(*, role: Role | None, is_assignee: bool) -> bool:
    if role in MANAGER_ROLES:
        return True
    return bool(role == Role.MEMBER and is_assignee)


def can_manage_workspace(role: Role | None) -> bool:
    return role in MANAGER_ROLES
