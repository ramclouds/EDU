"""Pure-logic tests for the Oracle port (no Oracle server needed).
Run from backend/:  python -m pytest tests/test_oracle_provisioning.py   (or: python tests/test_oracle_provisioning.py)
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from utils import database as op  # noqa: E402


def test_username_from_database_name():
    assert op.username_for_database("edu_sch_abc123") == "EDU_SCH_ABC123"
    assert op.username_for_database("  EDU_SCH_X ") == "EDU_SCH_X"


def test_username_rejects_bad_names():
    for bad in ["", "1abc", "edu;drop", 'edu"x', "_edu", "edu sch"]:
        try:
            op.username_for_database(bad)
        except op.ProvisioningError:
            continue
        raise AssertionError(f"accepted {bad!r}")


def test_password_policy():
    for _ in range(300):
        p = op.generate_password()
        assert len(p) == 24 and p[0].isalpha()
        assert re.search(r"[A-Z]", p) and re.search(r"[a-z]", p)
        assert re.search(r"[0-9]", p) and re.search(r"[#_\-+=]", p)
        assert not re.search(r"[\"'@ ]", p)


def test_split_statements_handles_triggers_and_comments():
    ddl = """-- header
CREATE TABLE t1 (
  id NUMBER(10) NOT NULL,
  CONSTRAINT pk_t1 PRIMARY KEY (id)
);

CREATE OR REPLACE TRIGGER trg_t1_x
BEFORE UPDATE ON t1
FOR EACH ROW
BEGIN
  :NEW.id := :NEW.id;
END;
/
ALTER TABLE t1 ADD CONSTRAINT fk_t1_1 FOREIGN KEY (id) REFERENCES t1 (id) ON DELETE CASCADE;
"""
    stmts = op.split_sql_statements(ddl)
    assert len(stmts) == 3, stmts
    assert stmts[0].startswith("CREATE TABLE t1") and stmts[0].endswith(")")
    assert stmts[1].startswith("CREATE OR REPLACE TRIGGER") and stmts[1].rstrip().endswith("END")
    assert stmts[2].startswith("ALTER TABLE t1")


def test_real_school_schema_splits_into_72_tables_and_87_fks():
    path = os.path.join(os.path.dirname(HERE), "db", "tenant_schema_oracle.sql")
    stmts = op.split_sql_statements(open(path, encoding="utf-8").read())
    assert sum(s.startswith("CREATE TABLE") for s in stmts) == 72
    assert sum(s.startswith("ALTER TABLE") for s in stmts) == 87
    assert all(s.count("(") == s.count(")") for s in stmts)


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
