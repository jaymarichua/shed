import pytest

from tare.live import LiveError, _assert_read_only


def test_select_allowed() -> None:
    _assert_read_only("SELECT * FROM system.billing.usage")


def test_insert_rejected() -> None:
    with pytest.raises(LiveError):
        _assert_read_only("INSERT INTO t VALUES (1)")


def test_cte_with_delete_rejected() -> None:
    with pytest.raises(LiveError):
        _assert_read_only("WITH x AS (SELECT 1) DELETE FROM t")
