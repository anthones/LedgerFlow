"""Worker entrypoint: a durable polling loop over the Postgres `jobs` table.

Multiple instances can run concurrently — `claim_next_job` uses
`FOR UPDATE SKIP LOCKED` so each job is processed exactly once.
"""

from __future__ import annotations

import logging
import os
import signal
import socket
import time

import psycopg

from . import db
from .classification import build_classifier
from .config import get_settings
from .embeddings import build_embedding_provider
from .extraction import Extractor
from .llm import build_provider
from .observability import build_tracer
from .pipeline import WorkerContext, process_job
from .storage import Storage

logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO"),
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
logger = logging.getLogger("ledgerflow.worker")

_shutdown = False


def _handle_signal(signum, _frame):
    global _shutdown
    logger.info("received signal %s, shutting down after current job", signum)
    _shutdown = True


def build_context() -> WorkerContext:
    settings = get_settings()
    provider = build_provider(settings)
    return WorkerContext(
        settings=settings,
        storage=Storage(settings),
        provider=provider,
        extractor=Extractor(provider, settings),
        embeddings=build_embedding_provider(settings),
        classifier=build_classifier(settings, provider),
        tracer=build_tracer(settings),
    )


def run() -> None:
    signal.signal(signal.SIGINT, _handle_signal)
    signal.signal(signal.SIGTERM, _handle_signal)

    ctx = build_context()
    worker_id = f"{socket.gethostname()}-{os.getpid()}"
    logger.info(
        "worker %s started (provider=%s model=%s poll=%.1fs)",
        worker_id, ctx.provider.name, ctx.settings.llm_model, ctx.settings.poll_interval,
    )

    conn: psycopg.Connection | None = None
    while not _shutdown:
        try:
            if conn is None or conn.closed:
                conn = db.connect(ctx.settings.database_url)

            job = db.claim_next_job(conn, worker_id)
            if job is None:
                time.sleep(ctx.settings.poll_interval)
                continue

            logger.info("claimed job=%s document=%s attempt=%s", job["id"], job["document_id"], job["attempts"])
            try:
                process_job(conn, ctx, job)
                db.succeed_job(conn, job["id"])
            except Exception as exc:  # noqa: BLE001 - isolate per-job failures
                logger.exception("job %s failed", job["id"])
                try:
                    conn.rollback()
                except Exception:  # noqa: BLE001
                    pass
                terminal = db.fail_or_requeue_job(conn, job, str(exc))
                if terminal:
                    db.update_document_status(conn, job["document_id"], "failed", str(exc))
        except psycopg.OperationalError:
            logger.exception("database connection error; reconnecting")
            conn = None
            time.sleep(ctx.settings.poll_interval)
        except Exception:  # noqa: BLE001
            logger.exception("unexpected worker error")
            time.sleep(ctx.settings.poll_interval)

    if conn is not None and not conn.closed:
        conn.close()
    ctx.tracer.flush()
    logger.info("worker %s stopped", worker_id)


def main() -> None:
    run()


if __name__ == "__main__":
    main()
