"""Run a minimal Bangumi subject search from the command line."""

import argparse
import asyncio
import sys
from pathlib import Path

# Make this demo usable directly from a source checkout without installation.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from acg_rag_engine.services import SubjectService


async def main(keyword: str, limit: int) -> None:
    service = SubjectService()
    try:
        result = await service.search_subjects(keyword, limit=limit)
        for subject in result.items:
            display_name = subject.name_cn or subject.name
            print(f"[{subject.id}] {display_name} ({subject.name})")
    finally:
        await service.client.aclose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Search Bangumi subjects.")
    parser.add_argument("keyword", help="Search keyword, for example: 千恋万花")
    parser.add_argument("--limit", type=int, default=10, help="Maximum number of results")
    args = parser.parse_args()
    asyncio.run(main(args.keyword, args.limit))
