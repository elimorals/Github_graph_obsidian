import asyncio
import argparse
from app.worker.ingestion import IngestionOrchestrator

async def main():
    parser = argparse.ArgumentParser(description="StarGraph Ingestion CLI")
    parser.add_argument("--full", action="store_true", help="Run full re-sync instead of incremental")
    args = parser.parse_args()

    print(f"Starting {'full' if args.full else 'incremental'} ingestion...")
    orchestrator = IngestionOrchestrator()
    
    try:
        await orchestrator.run_sync(incremental=not args.full)
        print("Ingestion completed successfully.")
    except Exception as e:
        print(f"Ingestion failed: {e}")
    finally:
        await orchestrator.http_client.aclose()

if __name__ == "__main__":
    asyncio.run(main())
