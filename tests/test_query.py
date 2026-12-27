import duckdb
import pytest

from src.query import QueryService


@pytest.fixture
def service(tmp_path):
    """50 patients: 30 take the drug, 27 of them also have the diagnosis."""
    path = tmp_path / "clean.duckdb"
    with duckdb.connect(str(path)) as con:
        con.execute("CREATE TABLE patients AS SELECT 'P' || i AS Id FROM range(50) t(i)")
        con.execute("CREATE TABLE medications AS SELECT 'P' || i AS PATIENT, "
                    "'metformin' AS generic_name FROM range(30) t(i)")
        con.execute("CREATE TABLE conditions AS SELECT 'P' || i AS PATIENT, "
                    "CASE WHEN i < 27 THEN 'dm' ELSE 'rare' END AS CODE "
                    "FROM range(30) t(i)")
    return QueryService(path, tmp_path / "history.json")


def test_small_group_is_refused(service):
    assert service.count(diagnosis="rare")["count"] is None


def test_differencing_attack_is_blocked(service):
    assert service.count(drug="metformin")["count"] == 30
    # 30 - 27 would reveal a group of 3.
    assert service.count(drug="metformin", diagnosis="dm")["count"] is None


def test_history_survives_a_restart(service):
    service.count(drug="metformin")
    restarted = QueryService(service.db_path, service.history_path)
    assert restarted.count(diagnosis="dm")["count"] is None
