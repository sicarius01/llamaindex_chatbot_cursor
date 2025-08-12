import logging
import os
from typing import Any, Dict


class _VerbosePrinter:
    def __init__(self, enabled: bool) -> None:
        self.enabled = enabled

    def print(self, msg: str) -> None:
        if self.enabled:
            print(f"[verbose] {msg}")


_verbose = _VerbosePrinter(enabled=False)


def get_verbose() -> _VerbosePrinter:
    return _verbose


def get_logger(config: Dict[str, Any]) -> logging.Logger:
    log_cfg = config.get("logging", {})
    log_level = getattr(logging, log_cfg.get("level", "INFO").upper(), logging.INFO)
    log_file = log_cfg.get("file", "./logs/agent.log")

    os.makedirs(os.path.dirname(log_file), exist_ok=True)

    logger = logging.getLogger("agent")
    logger.setLevel(log_level)
    logger.handlers.clear()

    fmt = logging.Formatter(
        fmt="%(asctime)s [%(levelname)s] %(name)s - %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    file_handler = logging.FileHandler(log_file, encoding="utf-8")
    file_handler.setFormatter(fmt)
    logger.addHandler(file_handler)

    console_handler = logging.StreamHandler()
    console_handler.setFormatter(fmt)
    logger.addHandler(console_handler)

    # 제3자 라이브러리 로거 소음 억제
    noisy_loggers = [
        "llama_index",
        "llama_index.core",
        "llama_index.core.instrumentation",
        "posthog",
        "chromadb",
        "chromadb.telemetry",
    ]
    for name in noisy_loggers:
        logging.getLogger(name).setLevel(logging.CRITICAL)

    # verbose 설정
    agent_cfg = config.get("agent", {})
    verbose_enabled = bool(agent_cfg.get("verbose", False))
    global _verbose
    _verbose = _VerbosePrinter(enabled=verbose_enabled)

    return logger


