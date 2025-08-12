## 로컬 LLM 에이전트 (Ollama + LlamaIndex + Chroma)

### 1) 준비물
- Python 3.10+
- Ollama 서버와 모델/임베딩 준비
  - 서버 기동: `ollama serve`
  - LLM: `qwen3:4b`
  - 임베딩: `nomic-embed-text`

### 2) 설치
```bash
python -m venv .venv
.venv\\Scripts\\activate  # Windows PowerShell
pip install -r requirements.txt
```

### 3) 설정 (`config.yaml`)
- `ollama.model: qwen3:4b`
- `ollama.embeddings_model: nomic-embed-text`
- `ollama.request_timeout`: Ollama HTTP 요청 타임아웃(초). 기본 600(10분)
- `vector_store.path`: ChromaDB 저장 경로 (기본: `./data/chroma_db`)
- `data.schema_path`: 단일 Markdown 루트 경로 (기본: `./data/schema_docs`)
- `data.schema_paths`: 다중 경로 배열. 지정 시 `schema_path` 대신 사용됨
- `agent.verbose`: 처리 단계 출력 on/off
- `agent.max_context_messages`: 대화 메모리 최근 n회
- `agent.similarity_top_k`: 검색 상위 k
- `agent.strip_think_block`: 모델이 `<think>...</think>` 사고흐름을 출력할 경우 제거 여부(기본 true)
- `agent.show_sources`: 최종 답변에 참조 문서 경로를 함께 표시(기본 true)
- `sql.sqlite_path`: 조회 전용 SQLite 경로 (기본: `./data/example.db`)

### 4) 실행
```bash
.venv\\Scripts\\python main.py
```
- 종료: `exit`
- 비대화형 1회 실행: `--once` 플래그 지원
  - 예) `.venv\\Scripts\\python main.py --once`
- 재인덱싱: `--reindex` 플래그 지원 (문서 변경 시 인덱스 재구성)
  - 예) `.venv\\Scripts\\python main.py --reindex --once`

### 5) 스모크 테스트(자동)
샘플 DB/문서를 자동 생성하고 SQL/RAG 질의를 1회씩 실행합니다.
```bash
.venv\\Scripts\\python scripts\\smoke_test.py
```

### 6) 사용 방법
- 일반 질문: 문서 기반 RAG 검색 후 LLM(`qwen3:4b`)으로 답변 생성
  - LLM 호출 실패 시 폴백: 검색 스니펫을 그대로 반환(모델 미설치/서버 미기동 대비)
- SQL 조회: 입력이 `SELECT ...` 또는 `WITH ...`로 시작하거나 `SQL: SELECT ...` 형식이면 SQL Tool 실행
  - 쓰기 연산(INSERT/UPDATE/DELETE/DDL)은 사전 검사로 차단됨
  - DBMS 설정: `config.yaml` → `sql.engine`
    - `sqlite` (기본): `sql.sqlite_path` 사용
    - `mssql`: `sql.mssql.connection_string`(권장) 또는 개별 항목(`driver/server/port/database/username/password/encrypt/trust_server_certificate`) 설정
    - 예시
```yaml
sql:
  engine: "mssql"
  allow_write: false
  mssql:
    connection_string: "DRIVER={ODBC Driver 18 for SQL Server};SERVER=localhost,1433;DATABASE=demo;UID=sa;PWD=your_password;Encrypt=yes;TrustServerCertificate=yes"
```
  - Windows 환경에서 `ODBC Driver 18 for SQL Server`가 설치되어 있어야 합니다. (pyodbc 사용)

### 7) 버전 고정 및 주의사항
- LlamaIndex/Chroma 호환성 이슈를 피하기 위해 버전 고정
  - `llama-index==0.10.68`
  - `chromadb==0.5.4`
- Ollama 포트(기본 11434) 점유 에러가 보이면, 기존 프로세스가 이미 실행 중입니다. 새로 `ollama serve`를 실행하지 말고 그대로 사용하세요.
- 텔레메트리 차단: 로컬/사내 환경을 위해 주요 텔레메트리를 비활성화했습니다.
  - 코드 내 환경변수: `POSTHOG_DISABLED=true`, `CHROMADB_ANONYMIZED_TELEMETRY=false`, `LLAMA_INDEX_NO_TELEMETRY=true`, 등

### 8) 디렉터리 구조 요약
```
project_root/
├── config.yaml               # 환경설정
├── main.py                   # CLI 진입점 (--once 지원)
├── agent/
│   ├── core.py               # 에이전트 코어 (RAG/LLM/폴백)
│   ├── tools.py              # SQL 읽기 전용 실행기
│   └── memory.py             # 대화 메모리
├── parsers/md_parser.py      # .md → Document 변환
├── data/
│   ├── schema_docs/          # 스키마 .md 파일
│   ├── chroma_db/            # ChromaDB 로컬 저장소
│   └── example.db            # 스모크용 SQLite (자동 생성)
├── scripts/smoke_test.py     # 자동 스모크 테스트
├── logs/                     # 로그
├── requirements.txt          # 의존성 (버전 고정)
└── README.md
```

### 9) 자주 묻는 질문(FAQ)
- 포트 충돌: `ollama serve` 시 "bind" 에러 → 이미 서버가 떠 있습니다. 추가 실행 불필요.
- 문서가 없을 때: 인덱스는 placeholder로 초기화됩니다. `data/schema_docs`에 `.md`를 추가하세요.
- 모델 교체: `config.yaml`의 `ollama.model`, `ollama.embeddings_model`을 교체 후 재실행

### 10) 실제 문서 적용 예시
1) 단일 폴더에 배치하는 경우
- 실제 `.md` 파일들을 `./data/schema_docs`에 복사합니다.
- 예시
```bash
data/
  schema_docs/
    employees.md
    departments.md
```
- 재인덱싱 후 실행
```bash
.venv\Scripts\python main.py --reindex --once
.venv\Scripts\python main.py
```

2) 여러 폴더를 묶어 쓰는 경우
- `config.yaml`에 `data.schema_paths`를 지정합니다 (`schema_path` 대신 사용).
```yaml
data:
  schema_paths:
    - "D:/docs/db_schemas"
    - "D:/docs/service_A"
    - "./data/schema_docs"
```
- 재인덱싱 후 실행
```bash
.venv\Scripts\python main.py --reindex --once
.venv\Scripts\python main.py
```

3) 권장 마크다운 템플릿(선택)
- 파서는 `.md` 전체 본문을 인덱싱합니다. 아래와 같이 테이블/컬럼을 명시하면 검색·응답 품질이 좋아집니다.
```markdown
# 테이블: employees
- 설명: 사원 기본 정보
- 컬럼
  - id (INTEGER, PK)
  - name (TEXT)
  - department (TEXT)
  - hired_at (TEXT)

# 테이블: departments
- 설명: 부서 정보
- 컬럼
  - id (INTEGER, PK)
  - name (TEXT)
```

4) 결과에서 출처(문서 경로) 함께 보기/숨기기
- `config.yaml` → `agent.show_sources: true|false`

5) 변경사항 반영 순서 요약
- `.md` 추가/수정 → `main.py --reindex` → `main.py`로 대화 시작

