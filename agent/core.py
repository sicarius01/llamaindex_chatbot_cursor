import os
import re
from typing import Any, Dict, List, Optional

from agent.memory import ConversationMemory
from agent.tools import SqlExecutor, create_sql_executor
from parsers.md_parser import load_markdown_documents, load_markdown_documents_multi
from utils.logger import get_verbose


# LlamaIndex / Chroma 통합
try:
    from llama_index.core import VectorStoreIndex, StorageContext, Document, Settings
    from llama_index.llms.ollama import Ollama
    from llama_index.embeddings.ollama import OllamaEmbedding
    from llama_index.vector_stores.chroma import ChromaVectorStore
    import chromadb
except Exception as _e:  # noqa: N816
    VectorStoreIndex = None  # type: ignore
    StorageContext = None  # type: ignore
    Document = None  # type: ignore
    Settings = None  # type: ignore
    Ollama = None  # type: ignore
    OllamaEmbedding = None  # type: ignore
    ChromaVectorStore = None  # type: ignore
    chromadb = None  # type: ignore


class AgentCore:
    def __init__(self, config: Dict[str, Any], logger) -> None:
        self.config = config
        self.logger = logger

        agent_cfg = config.get("agent", {})
        self.verbose = bool(agent_cfg.get("verbose", False))

        # 메모리
        max_msgs = int(agent_cfg.get("max_context_messages", 5))
        self.memory = ConversationMemory(max_messages=max_msgs)

        # SQL 실행기
        sql_cfg = config.get("sql", {})
        self.sql_executor = create_sql_executor(sql_cfg)

        # RAG/LLM 초기화
        self._init_rag_components()

    # ------------------------------------------------------------------
    # 초기화 로직
    # ------------------------------------------------------------------
    def _init_rag_components(self) -> None:
        if VectorStoreIndex is None:
            raise RuntimeError(
                "필수 패키지가 누락되었습니다. requirements.txt를 설치하세요."
            )

        ollama_cfg = self.config.get("ollama", {})
        host = ollama_cfg.get("host", "http://localhost")
        port = int(ollama_cfg.get("port", 11434))
        model = ollama_cfg.get("model", "llama3")
        embeddings_model = ollama_cfg.get("embeddings_model", "nomic-embed-text")

        base_url = f"{host}:{port}"
        request_timeout = int(ollama_cfg.get("request_timeout", 600))

        # LLM 및 임베딩 모델 설정
        self.llm = Ollama(model=model, base_url=base_url, request_timeout=request_timeout)
        Settings.llm = self.llm
        try:
            Settings.embed_model = OllamaEmbedding(
                model_name=embeddings_model,
                base_url=base_url,
                request_timeout=request_timeout,
            )
        except TypeError:
            # 일부 버전은 request_timeout 미지원
            Settings.embed_model = OllamaEmbedding(
                model_name=embeddings_model,
                base_url=base_url,
            )

        # VectorStore (Chroma)
        vs_cfg = self.config.get("vector_store", {})
        vs_path = vs_cfg.get("path", "./data/chroma_db")
        os.makedirs(vs_path, exist_ok=True)
        chroma_client = chromadb.PersistentClient(path=vs_path)
        chroma_collection = chroma_client.get_or_create_collection(name="schema_docs")
        vector_store = ChromaVectorStore(chroma_collection=chroma_collection)
        storage_context = StorageContext.from_defaults(vector_store=vector_store)

        # 문서 로드 및 인덱싱
        data_cfg = self.config.get("data", {})
        schema_paths = data_cfg.get("schema_paths") or []
        documents: List[Document]
        if schema_paths:
            for p in schema_paths:
                os.makedirs(p, exist_ok=True)
            documents = load_markdown_documents_multi(schema_paths)
        else:
            schema_path = data_cfg.get("schema_path", "./data/schema_docs")
            os.makedirs(schema_path, exist_ok=True)
            documents = load_markdown_documents(schema_path)

        if self.verbose:
            get_verbose().print(f"문서 {len(documents)}개 로드, 인덱스 생성 중...")
        # 문서가 하나도 없으면 placeholder 문서를 생성해 인덱스 초기화를 보장
        if not documents:
            documents = [
                Document(
                    text=(
                        "프로젝트에 등록된 스키마 문서가 없습니다. `data/schema_docs` 폴더에 .md 파일을 추가하세요.\n"
                        "이 문서는 인덱스 초기화를 위한 placeholder 입니다."
                    ),
                    metadata={"source": "placeholder"},
                )
            ]

        self.index = VectorStoreIndex.from_documents(
            documents,
            storage_context=storage_context,
            show_progress=self.verbose,
        )

        agent_cfg = self.config.get("agent", {})
        self.similarity_top_k = int(agent_cfg.get("similarity_top_k", 3))
        self.system_prompt = agent_cfg.get("system_prompt")

        self.query_engine = self.index.as_query_engine(
            similarity_top_k=self.similarity_top_k,
            response_mode="refine",
        )

    # ------------------------------------------------------------------
    # 유틸
    # ------------------------------------------------------------------
    def _sanitize_model_output(self, text: str) -> str:
        agent_cfg = self.config.get("agent", {})
        if not bool(agent_cfg.get("strip_think_block", True)):
            return text
        try:
            # <think>...</think> 제거
            text = re.sub(r"<\s*think\s*>[\s\S]*?<\s*/\s*think\s*>", "", text, flags=re.IGNORECASE)
            # ```think / ```thinking 블록 제거
            text = re.sub(r"```\s*(think|thinking|thought)[\s\S]*?```", "", text, flags=re.IGNORECASE)
            # 과도한 공백 정리
            text = re.sub(r"\n{3,}", "\n\n", text).strip()
            return text
        except Exception:
            return text
    def _fallback_retrieve_answer(self, query_text: str) -> str:
        try:
            retriever = self.index.as_retriever(similarity_top_k=self.similarity_top_k)
            nodes = retriever.retrieve(query_text)
            if not nodes:
                return "검색 결과가 없습니다. Ollama 모델이 설치되어 있거나, 문서가 추가되어 있는지 확인하세요."
            lines: List[str] = ["[LLM 미사용 폴백 답변] 검색된 문서 일부를 제공합니다."]
            for i, node in enumerate(nodes, start=1):
                src = node.metadata.get("source", "unknown") if hasattr(node, "metadata") else "unknown"
                text = str(node.get_content()) if hasattr(node, "get_content") else str(node)
                snippet = text[:500].strip()
                lines.append(f"--- 결과 {i} (source={src}) ---\n{snippet}")
            return "\n\n".join(lines)
        except Exception as exc:  # 최후의 방어선
            self.logger.exception("폴백 검색 중 오류: %s", exc)
            return f"RAG 폴백 중 오류가 발생했습니다: {exc}"
    @staticmethod
    def _looks_like_sql(text: str) -> bool:
        head = text.lstrip()[:20]
        return bool(re.match(r"^(sql:)?\s*(with|select)\b", head, flags=re.IGNORECASE))

    def _build_context_preface(self) -> str:
        if not self.system_prompt and not self.memory.to_list():
            return ""
        parts: List[str] = []
        if self.system_prompt:
            parts.append(f"[System Instruction]\n{self.system_prompt}")
        mem = self.memory.as_text()
        if mem:
            parts.append(f"[Conversation Context]\n{mem}")
        return "\n\n".join(parts)

    # ------------------------------------------------------------------
    # 메인 처리
    # ------------------------------------------------------------------
    def process_input(self, user_input: str) -> str:
        self.memory.add("user", user_input)
        self.logger.info("User: %s", user_input)

        if self._looks_like_sql(user_input):
            if self.verbose:
                get_verbose().print("의도 분석: SQL 조회로 분기")
            sql_text = re.sub(r"^sql:\s*", "", user_input.strip(), flags=re.IGNORECASE)
            result = self.sql_executor.execute_select(sql_text)
            self.memory.add("assistant", result)
            self.logger.info("SQL Result: %s", result)
            return result

        # RAG 검색 경로
        if self.verbose:
            get_verbose().print("의도 분석: RAG 검색 수행")
        preface = self._build_context_preface()
        query_text = user_input if not preface else f"{preface}\n\n[User Question]\n{user_input}"

        try:
            result_obj = self.query_engine.query(query_text)
            # 출처 표시 옵션 처리
            show_sources = bool(self.config.get("agent", {}).get("show_sources", True))
            if show_sources and hasattr(result_obj, "source_nodes"):
                parts: List[str] = [str(result_obj)]
                lines: List[str] = ["\n\n[Sources]"]
                # 중복 제거 및 최대 5개 표시
                seen = set()
                for node in getattr(result_obj, "source_nodes", [])[:5]:
                    meta = getattr(node, "metadata", {}) or {}
                    src = meta.get("source") or meta.get("file_path") or "unknown"
                    if src in seen:
                        continue
                    seen.add(src)
                    lines.append(f"- {src}")
                parts.append("\n".join(lines))
                result_text = "".join(parts)
            else:
                result_text = str(result_obj)
            result_text = self._sanitize_model_output(result_text)
        except Exception as exc:
            self.logger.exception("RAG 쿼리 중 오류: %s", exc)
            # LLM 호출 실패 등일 때 폴백: 벡터 검색 결과 스니펫을 반환
            result_text = self._fallback_retrieve_answer(query_text)

        self.memory.add("assistant", result_text)
        self.logger.info("RAG Answer: %s", result_text)
        return result_text


