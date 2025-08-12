import os
import re
import sqlite3
from typing import Any, Dict, List, Tuple, Optional
from tabulate import tabulate


class SqlExecutor:
    """읽기 전용(SELECT) 쿼리만 허용하는 SQLite 실행기."""

    WRITE_KEYWORDS = (
        "INSERT",
        "UPDATE",
        "DELETE",
        "CREATE",
        "DROP",
        "ALTER",
        "TRUNCATE",
        "REPLACE",
        "MERGE",
        "GRANT",
        "REVOKE",
    )

    def __init__(self, sqlite_path: str | None) -> None:
        self.sqlite_path = sqlite_path or ""

    @staticmethod
    def _normalize_sql(sql: str) -> str:
        # 주석 제거 및 공백 정리
        sql_no_comments = re.sub(r"--.*?$", "", sql, flags=re.MULTILINE)
        sql_no_block_comments = re.sub(r"/\*[\s\S]*?\*/", "", sql_no_comments)
        return sql_no_block_comments.strip()

    @classmethod
    def _is_read_only(cls, sql: str) -> bool:
        norm = cls._normalize_sql(sql)
        # 여러 스테이트먼트로 분리
        statements = [s.strip() for s in re.split(r";\s*", norm) if s.strip()]
        if not statements:
            return False

        pattern_select_like = re.compile(r"^(WITH\b|SELECT\b)", re.IGNORECASE)
        # 모든 스테이트먼트가 WITH/SELECT로 시작해야 하며, 쓰기 키워드가 포함되면 안 됨
        for stmt in statements:
            if not pattern_select_like.match(stmt):
                return False
            upper_stmt = stmt.upper()
            if any(kw in upper_stmt for kw in cls.WRITE_KEYWORDS):
                return False
        return True

    def execute_select(self, sql: str) -> str:
        if not self.sqlite_path:
            return "SQL 실행이 비활성화되어 있습니다. config의 sql.sqlite_path를 설정하세요."

        if not self._is_read_only(sql):
            return "허용되지 않은 SQL입니다. SELECT/WITH로 시작하는 조회만 가능합니다."

        # SQLite를 read-only로 열기 (URI 모드)
        db_abspath = os.path.abspath(self.sqlite_path)
        if not os.path.exists(db_abspath):
            return f"SQLite 파일을 찾을 수 없습니다: {db_abspath}"

        uri = f"file:{db_abspath}?mode=ro"
        try:
            with sqlite3.connect(uri, uri=True) as conn:
                conn.row_factory = sqlite3.Row
                cur = conn.execute(sql)
                rows = cur.fetchall()
                if not rows:
                    return "결과가 없습니다."
                headers = rows[0].keys()
                data = [tuple(row[h] for h in headers) for row in rows]
                table = tabulate(data, headers=headers, tablefmt="github")
                return table
        except Exception as exc:
            return f"SQL 실행 중 오류: {exc}"


class MsSqlExecutor:
    """읽기 전용(SELECT/WITH)만 허용하는 MSSQL 실행기.

    pyodbc 연결을 사용한다. Windows 환경을 기준으로 `ODBC Driver 18 for SQL Server` 등을 권장한다.
    """

    WRITE_KEYWORDS = SqlExecutor.WRITE_KEYWORDS

    def __init__(self, conn_string: Optional[str] = None, **kwargs: Any) -> None:
        self.conn_string = conn_string
        self.kwargs = kwargs

    @staticmethod
    def _normalize_sql(sql: str) -> str:
        return SqlExecutor._normalize_sql(sql)

    @classmethod
    def _is_read_only(cls, sql: str) -> bool:
        return SqlExecutor._is_read_only(sql)

    def _build_conn_string(self) -> str:
        if self.conn_string:
            return self.conn_string
        # 구성 요소로부터 DSN-less 연결 문자열 구성
        driver = self.kwargs.get("driver") or "ODBC Driver 18 for SQL Server"
        server = self.kwargs.get("server") or "localhost"
        port = int(self.kwargs.get("port") or 1433)
        database = self.kwargs.get("database") or ""
        username = self.kwargs.get("username") or ""
        password = self.kwargs.get("password") or ""
        encrypt = "yes" if bool(self.kwargs.get("encrypt", True)) else "no"
        trust = "yes" if bool(self.kwargs.get("trust_server_certificate", True)) else "no"

        parts = [
            f"DRIVER={{{driver}}}".format(driver=driver),
            f"SERVER={server},{port}",
        ]
        if database:
            parts.append(f"DATABASE={database}")
        if username:
            parts.append(f"UID={username}")
        if password:
            parts.append(f"PWD={password}")
        parts.append(f"Encrypt={encrypt}")
        parts.append(f"TrustServerCertificate={trust}")
        return ";".join(parts)

    def execute_select(self, sql: str) -> str:
        try:
            import pyodbc  # 지연 임포트
        except Exception as exc:
            return (
                "pyodbc가 설치되어 있지 않습니다. requirements에 pyodbc를 추가하거나 시스템 ODBC 구성을 확인하세요."
            )

        if not self._is_read_only(sql):
            return "허용되지 않은 SQL입니다. SELECT/WITH로 시작하는 조회만 가능합니다."

        conn_str = self._build_conn_string()
        try:
            with pyodbc.connect(conn_str, timeout=30) as conn:
                cur = conn.cursor()
                cur.execute(sql)
                columns = [c[0] for c in cur.description]
                rows = cur.fetchall()
                if not rows:
                    return "결과가 없습니다."
                data = [tuple(getattr(r, col) for col in columns) for r in rows]
                return tabulate(data, headers=columns, tablefmt="github")
        except Exception as exc:
            return f"SQL 실행 중 오류: {exc}"


def create_sql_executor(sql_cfg: Dict[str, Any]):
    engine = (sql_cfg.get("engine") or "sqlite").lower()
    if engine == "sqlite":
        return SqlExecutor(sqlite_path=sql_cfg.get("sqlite_path") or None)
    if engine == "mssql":
        m = sql_cfg.get("mssql", {})
        return MsSqlExecutor(
            conn_string=m.get("connection_string") or None,
            driver=m.get("driver"),
            server=m.get("server"),
            port=m.get("port"),
            database=m.get("database"),
            username=m.get("username"),
            password=m.get("password"),
            encrypt=m.get("encrypt", True),
            trust_server_certificate=m.get("trust_server_certificate", True),
        )
    return SqlExecutor(sqlite_path=None)



