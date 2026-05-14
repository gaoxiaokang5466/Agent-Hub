import argparse
import asyncio
import csv
import json
import sys
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from statistics import mean
from time import perf_counter


ROOT_DIR = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT_DIR / "src" / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from agentchat.settings import initialize_app_settings
from agentchat.settings import app_settings


RagHandler = None
ChunkModel = None


def load_rag_runtime():
    global RagHandler, ChunkModel

    if RagHandler is not None and ChunkModel is not None:
        return

    from agentchat.schema.chunk import ChunkModel as RuntimeChunkModel
    from agentchat.services.rag.handler import RagHandler as RuntimeRagHandler

    ChunkModel = RuntimeChunkModel
    RagHandler = RuntimeRagHandler


@dataclass
class QueryCase:
    query_id: str
    query: str
    relevant_doc_ids: set[str]


VARIANTS = [
    {
        "name": "vector_top5_no_rewrite_no_rerank",
        "top_k": 5,
        "recall_limit": 20,
        "min_score": 0.0,
        "enable_elasticsearch": False,
        "needs_query_rewrite": False,
        "use_rerank": False,
    },
    {
        "name": "hybrid_top5_no_rewrite_no_rerank",
        "top_k": 5,
        "recall_limit": 20,
        "min_score": 0.0,
        "enable_elasticsearch": True,
        "needs_query_rewrite": False,
        "use_rerank": False,
    },
    {
        "name": "hybrid_top10_no_rewrite_no_rerank",
        "top_k": 10,
        "recall_limit": 40,
        "min_score": 0.0,
        "enable_elasticsearch": True,
        "needs_query_rewrite": False,
        "use_rerank": False,
    },
    {
        "name": "hybrid_top5_rewrite_rerank",
        "top_k": 5,
        "recall_limit": 20,
        "min_score": 0.0,
        "enable_elasticsearch": True,
        "needs_query_rewrite": True,
        "use_rerank": True,
    },
    {
        "name": "routed_by_query_type",
        "route_query": True,
    },
]


def open_text(path: Path):
    try:
        return path.open("r", encoding="utf-8", newline="")
    except UnicodeDecodeError:
        return path.open("r", encoding="utf-8-sig", errors="replace", newline="")


def iter_tsv_rows(path: Path):
    with path.open("r", encoding="utf-8", errors="replace", newline="") as file:
        reader = csv.reader(file, delimiter="\t")
        for row in reader:
            if row:
                yield row


def load_queries(path: Path) -> dict[str, str]:
    queries = {}
    for row in iter_tsv_rows(path):
        if len(row) < 2:
            continue
        queries[row[0]] = row[1]
    return queries


def load_qrels(path: Path) -> dict[str, set[str]]:
    qrels = {}
    for row in iter_tsv_rows(path):
        if len(row) < 4:
            continue
        query_id, _, doc_id, relevance = row[:4]
        try:
            is_relevant = int(relevance) > 0
        except ValueError:
            is_relevant = False
        if is_relevant:
            qrels.setdefault(query_id, set()).add(doc_id)
    return qrels


def load_eval_cases(domain_dir: Path, split: str, limit: int | None) -> list[QueryCase]:
    queries = load_queries(domain_dir / f"{split}.query.txt")
    qrels = load_qrels(domain_dir / f"qrels.{split}.tsv")
    cases = []

    for query_id, relevant_doc_ids in qrels.items():
        query = queries.get(query_id)
        if not query:
            continue
        cases.append(QueryCase(query_id=query_id, query=query, relevant_doc_ids=relevant_doc_ids))
        if limit and len(cases) >= limit:
            break

    return cases


def collect_required_doc_ids(cases: list[QueryCase]) -> set[str]:
    doc_ids = set()
    for case in cases:
        doc_ids.update(case.relevant_doc_ids)
    return doc_ids


def load_corpus_chunks(
    domain_dir: Path,
    knowledge_id: str,
    limit: int | None,
    required_doc_ids: set[str],
) -> list[ChunkModel]:
    chunks = []
    seen = set()
    corpus_path = domain_dir / "corpus.tsv"

    for index, row in enumerate(iter_tsv_rows(corpus_path)):
        if len(row) < 2:
            continue

        doc_id, content = row[0], row[1]
        should_include = doc_id in required_doc_ids or limit is None or len(chunks) < limit
        if not should_include:
            continue
        if doc_id in seen:
            continue

        seen.add(doc_id)
        chunks.append(
            ChunkModel(
                chunk_id=doc_id,
                content=content,
                file_id=doc_id,
                file_name=f"{knowledge_id}_corpus.tsv",
                update_time=datetime.now().isoformat(),
                knowledge_id=knowledge_id,
                summary=content[:300],
                chunk_index=index,
                char_count=len(content),
            )
        )

        if limit and len(chunks) >= limit and required_doc_ids.issubset(seen):
            break

    missing = required_doc_ids - seen
    if missing:
        raise ValueError(f"{len(missing)} qrels documents were not found in corpus.tsv.")

    return chunks


def chunk_batches(items, batch_size: int):
    for start in range(0, len(items), batch_size):
        yield items[start:start + batch_size]


async def index_chunks(knowledge_id: str, chunks: list[ChunkModel], batch_size: int, index_elasticsearch: bool):
    for batch_no, batch in enumerate(chunk_batches(chunks, batch_size), start=1):
        await RagHandler.index_milvus_documents(knowledge_id, batch)
        if index_elasticsearch:
            await RagHandler.index_es_documents(knowledge_id, batch)
        print(f"Indexed batch {batch_no}, chunks={len(batch)}")


async def evaluate_variant(knowledge_id: str, cases: list[QueryCase], variant: dict, domain: str):
    results = []
    retrieval_config = {
        key: variant[key]
        for key in ("top_k", "min_score", "recall_limit", "rrf_k", "vector_weight", "keyword_weight")
        if key in variant and variant[key] is not None
    }

    for case in cases:
        start = perf_counter()
        documents = await RagHandler.retrieve_ranked_document_models(
            query=case.query,
            collection_names=[knowledge_id],
            index_names=[knowledge_id],
            top_k=variant.get("top_k"),
            min_score=variant.get("min_score"),
            needs_query_rewrite=variant.get("needs_query_rewrite", False),
            retrieval_config=retrieval_config,
            enable_elasticsearch=variant.get("enable_elasticsearch"),
            use_rerank=variant.get("use_rerank", False),
            route_query=variant.get("route_query", False),
            route_domain=domain if variant.get("route_query") else None,
            return_route=True,
        )
        documents, route_decision = documents
        latency_ms = round((perf_counter() - start) * 1000, 2)
        retrieved_ids = [document.chunk_id for document in documents]
        relevant_hits = [doc_id for doc_id in retrieved_ids if doc_id in case.relevant_doc_ids]

        results.append(
            {
                "query_id": case.query_id,
                "query": case.query,
                "expected_doc_ids": sorted(case.relevant_doc_ids),
                "retrieved_doc_ids": retrieved_ids,
                "hit": bool(relevant_hits),
                "hit_count": len(relevant_hits),
                "recall": len(relevant_hits) / len(case.relevant_doc_ids) if case.relevant_doc_ids else 0.0,
                "latency_ms": latency_ms,
                "route": route_decision.to_dict() if route_decision else None,
                "references": [document.to_dict() for document in documents],
            }
        )

    return summarize_variant(variant, results)


def summarize_variant(variant: dict, results: list[dict]):
    total = len(results)
    hit_count = sum(1 for item in results if item["hit"])
    recalls = [item["recall"] for item in results]
    latencies = [item["latency_ms"] for item in results]

    return {
        "variant": variant,
        "total": total,
        "hit_count": hit_count,
        "hit_rate": hit_count / total if total else 0.0,
        "mean_recall": mean(recalls) if recalls else 0.0,
        "average_latency_ms": mean(latencies) if latencies else 0.0,
        "results": results,
    }


def write_report(output_dir: Path, domain: str, knowledge_id: str, summaries: list[dict]):
    output_dir.mkdir(parents=True, exist_ok=True)
    json_path = output_dir / f"multi_cpr_{domain}_rag_eval.json"
    md_path = output_dir / f"multi_cpr_{domain}_rag_eval.md"

    payload = {
        "domain": domain,
        "knowledge_id": knowledge_id,
        "generated_at": datetime.now().isoformat(),
        "summaries": summaries,
    }
    json_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    lines = [
        f"# Multi-CPR RAG Evaluation - {domain}",
        "",
        f"- knowledge_id: `{knowledge_id}`",
        f"- generated_at: `{payload['generated_at']}`",
        "",
        "| Variant | HitRate | MeanRecall | AvgLatency(ms) |",
        "| --- | ---: | ---: | ---: |",
    ]
    for summary in summaries:
        variant_name = summary["variant"]["name"]
        lines.append(
            f"| {variant_name} | {summary['hit_rate']:.4f} | "
            f"{summary['mean_recall']:.4f} | {summary['average_latency_ms']:.2f} |"
        )

    md_path.write_text("\n".join(lines), encoding="utf-8")
    return json_path, md_path


async def main():
    parser = argparse.ArgumentParser(description="Run Multi-CPR retrieval evaluation against OmniAgent RAG.")
    parser.add_argument("--domain", choices=["ecom", "medical", "video"], default="ecom")
    parser.add_argument("--split", choices=["dev", "train"], default="dev")
    parser.add_argument("--data-root", default=str(ROOT_DIR / "rag_eval_data" / "Multi-CPR" / "data"))
    parser.add_argument("--knowledge-id", default=None)
    parser.add_argument("--corpus-limit", type=int, default=2000)
    parser.add_argument("--case-limit", type=int, default=50)
    parser.add_argument("--batch-size", type=int, default=50)
    parser.add_argument("--skip-index", action="store_true")
    parser.add_argument("--check-only", action="store_true")
    parser.add_argument("--output-dir", default=str(ROOT_DIR / "rag_eval_data" / "reports"))
    args = parser.parse_args()

    await initialize_app_settings(str(BACKEND_DIR / "agentchat" / "config.yaml"))
    load_rag_runtime()

    domain_dir = Path(args.data_root) / args.domain
    if not domain_dir.exists():
        raise FileNotFoundError(f"Domain directory not found: {domain_dir}")

    knowledge_id = args.knowledge_id or f"multi_cpr_{args.domain}_{args.split}"
    cases = load_eval_cases(domain_dir, args.split, args.case_limit)
    required_doc_ids = collect_required_doc_ids(cases)
    chunks = load_corpus_chunks(domain_dir, knowledge_id, args.corpus_limit, required_doc_ids)

    print(f"Domain: {args.domain}")
    print(f"Knowledge ID: {knowledge_id}")
    print(f"Cases: {len(cases)}")
    print(f"Chunks prepared: {len(chunks)}")
    print(f"Required qrels docs: {len(required_doc_ids)}")

    if args.check_only:
        print("Check only enabled. Data format was checked, retrieval evaluation was not run.")
        return

    if not args.skip_index:
        await index_chunks(
            knowledge_id,
            chunks,
            args.batch_size,
            index_elasticsearch=app_settings.rag.enable_elasticsearch,
        )
    else:
        print("Skip index enabled. Existing Milvus/Elasticsearch indexes will be reused.")

    summaries = []
    for variant in VARIANTS:
        print(f"Evaluating variant: {variant['name']}")
        summaries.append(await evaluate_variant(knowledge_id, cases, variant, args.domain))

    json_path, md_path = write_report(Path(args.output_dir), args.domain, knowledge_id, summaries)
    print(f"JSON report: {json_path}")
    print(f"Markdown report: {md_path}")


if __name__ == "__main__":
    asyncio.run(main())
