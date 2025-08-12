import sys
import os

# Disable library telemetries before importing heavy deps
os.environ.setdefault("POSTHOG_DISABLED", "true")
os.environ.setdefault("ANONYMIZED_TELEMETRY", "false")
os.environ.setdefault("CHROMADB_ANONYMIZED_TELEMETRY", "false")
os.environ.setdefault("LLAMA_INDEX_NO_TELEMETRY", "true")
os.environ.setdefault("LLAMA_INDEX_USE_DEFAULT_TELEMETRY", "false")
os.environ.setdefault("DO_NOT_TRACK", "1")

from utils.config_loader import load_config
from utils.logger import get_logger
from agent.core import AgentCore


def main():
    project_root = os.path.dirname(os.path.abspath(__file__))
    config_path = os.path.join(project_root, "config.yaml")

    config = load_config(config_path)
    logger = get_logger(config)

    logger.info("Starting Agent...")

    try:
        agent = AgentCore(config=config, logger=logger)
    except Exception as exc:
        logger.exception("Failed to initialize AgentCore: %s", exc)
        print("에이전트 초기화에 실패했습니다. 로그를 확인하세요.")
        sys.exit(1)

    once_mode = "--once" in sys.argv
    reindex_mode = "--reindex" in sys.argv

    if reindex_mode:
        logger.info("Reindex requested. Rebuilding index...")
        try:
            agent._init_rag_components()
            print("재인덱싱 완료")
            if once_mode:
                return
        except Exception as exc:
            logger.exception("Reindex failed: %s", exc)
            print("재인덱싱 중 오류가 발생했습니다. 로그를 확인하세요.")
            if once_mode:
                return

    print("로컬 LLM 에이전트가 시작되었습니다. 'exit' 입력 시 종료합니다.")

    while True:
        try:
            user_input = input("You> ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\n종료합니다.")
            break

        if user_input.lower() in {"exit", "quit", ":q", "종료"}:
            print("종료합니다.")
            break

        try:
            response = agent.process_input(user_input)
        except Exception as exc:
            logger.exception("Error while processing input: %s", exc)
            response = "오류가 발생했습니다. 로그를 확인해주세요."

        print(f"Agent> {response}")

        if once_mode:
            break


if __name__ == "__main__":
    main()


