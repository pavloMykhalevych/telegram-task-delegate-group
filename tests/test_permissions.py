from taskbot.domain.enums import Role
from taskbot.domain.permissions import can_change_occurrence, can_manage_workspace


def test_admin_can_change_any_occurrence() -> None:
    assert can_change_occurrence(role=Role.ADMIN, is_assignee=False) is True


def test_member_can_change_own_occurrence() -> None:
    assert can_change_occurrence(role=Role.MEMBER, is_assignee=True) is True


def test_member_cannot_change_someone_elses_occurrence() -> None:
    assert can_change_occurrence(role=Role.MEMBER, is_assignee=False) is False


def test_only_managers_can_manage_workspace() -> None:
    assert can_manage_workspace(Role.OWNER) is True
    assert can_manage_workspace(Role.ADMIN) is True
    assert can_manage_workspace(Role.MEMBER) is False
