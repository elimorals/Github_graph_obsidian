import asyncio
import argparse
import logging

from app.worker.ingestion import IngestionOrchestrator


async def main():
    parser = argparse.ArgumentParser(description="StarGraph Ingestion CLI")
    parser.add_argument(
        "--full",
        action="store_true",
        help="Run a full re-sync instead of incremental",
    )
    parser.add_argument(
        "--reconcile",
        action="store_true",
        help=(
            "Also mark unstarred repos as removed=True. Only takes effect with "
            "--full; ignored on incremental syncs."
        ),
    )
    parser.add_argument(
        "--log-level",
        default="INFO",
        help="Logging level (DEBUG, INFO, WARNING, ERROR)",
    )
    args = parser.parse_args()

    logging.basicConfig(
        level=args.log_level.upper(),
        format="%(asctime)s · %(levelname)-7s · %(name)s · %(message)s",
        datefmt="%Y-%m-%dT%H:%M:%S",
    )

    mode = "full" if args.full else "incremental"
    print(f"Starting {mode} ingestion (reconcile={args.reconcile})…")

    orchestrator = IngestionOrchestrator()
    try:
        await orchestrator.run_sync(
            incremental=not args.full,
            reconcile_removed=args.reconcile,
        )
        print("Ingestion completed successfully.")
    except Exception as e:
        print(f"Ingestion failed: {e}")


if __name__ == "__main__":
    asyncio.run(main())
