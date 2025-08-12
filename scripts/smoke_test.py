import os
import sqlite3
import subprocess
import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]


def ensure_sample_db(db_path: Path) -> None:
    if db_path.exists():
        return
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    cur = conn.cursor()
    cur.execute(
        """
        CREATE TABLE employees (
            id INTEGER PRIMARY KEY,
            name TEXT,
            department TEXT,
            hired_at TEXT
        );
        """
    )
    cur.executemany(
        "INSERT INTO employees (name, department, hired_at) VALUES (?, ?, ?)",
        [
            ("Alice", "ENG", "2024-01-15"),
            ("Bob", "HR", "2023-11-01"),
        ],
    )
    conn.commit()
    conn.close()


def ensure_sample_docs(docs_dir: Path) -> None:
    docs_dir.mkdir(parents=True, exist_ok=True)
    example = docs_dir / "example_schema.md"
    if not example.exists():
        example.write_text(
            """# 예시 DB 스키마 문서

## 테이블: employees
- 설명: 사원 기본 정보
- 컬럼
  - id (INTEGER, PK)
  - name (TEXT)
  - department (TEXT)
  - hired_at (TEXT)
""",
            encoding="utf-8",
        )


def run_once(question: str) -> int:
    env = os.environ.copy()
    python_bin = PROJECT_ROOT / ".venv" / "Scripts" / "python.exe"
    cmd = [str(python_bin), str(PROJECT_ROOT / "main.py"), "--once"]
    proc = subprocess.Popen(
        cmd,
        cwd=str(PROJECT_ROOT),
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        env=env,
    )
    timeout_s = int(os.environ.get("SMOKE_TIMEOUT_SECONDS", "600"))
    try:
        out, _ = proc.communicate(question + "\n", timeout=timeout_s)
        print(out)
    except subprocess.TimeoutExpired:
        proc.kill()
        print("Timeout")
        return 1
    return proc.returncode


if __name__ == "__main__":
    db_path = PROJECT_ROOT / "data" / "example.db"
    ensure_sample_db(db_path)
    ensure_sample_docs(PROJECT_ROOT / "data" / "schema_docs")

    # 간단 스모크: SQL 과 일반 질문 한 번씩
    rc1 = run_once("SQL: SELECT * FROM employees;")
    rc2 = run_once("employees 테이블의 컬럼은?")
    sys.exit(0 if rc1 == 0 and rc2 == 0 else 1)


