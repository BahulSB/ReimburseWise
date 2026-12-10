import argparse
import hashlib
import json
import os
import re
import sys
import time
import uuid
from datetime import date
from pathlib import Path

import numpy as np
import psycopg
from dotenv import load_dotenv
from pgvector.psycopg import register_vector

POLICY_ROLES = ("intern", "full_time", "executive")
EMBEDDING_DIMENSIONS = 384
MODEL_NAME = "BAAI/bge-small-en-v1.5"


def parse_metadata(text):
    title_match = re.search(r"^#\s+(.+)$", text, re.MULTILINE)
    policy_match = re.search(r"\*\*Policy ID:\*\*\s*(.+)", text)
    version_match = re.search(r"\*\*Version:\*\*\s*(.+)", text)
    effective_match = re.search(r"\*\*Effective date:\*\*\s*(\d{4}-\d{2}-\d{2})", text)
    category_match = re.search(r"\*\*Policy category:\*\*\s*(.+)", text)
    roles_match = re.search(r"\*\*Employee roles:\*\*\s*(.+)", text)

    if not all((title_match, policy_match, effective_match, category_match)):
        raise ValueError("Policy metadata is incomplete")

    allowed_roles = list(POLICY_ROLES)
    if roles_match:
        detected_roles = [role for role in POLICY_ROLES if role in roles_match.group(1)]
        if detected_roles:
            allowed_roles = detected_roles

    return {
        "title": title_match.group(1).strip(),
        "policy_id": policy_match.group(1).strip(),
        "version": version_match.group(1).strip() if version_match else "1.0",
        "effective_date": date.fromisoformat(effective_match.group(1).strip()),
        "category": category_match.group(1).strip(),
        "allowed_roles": allowed_roles,
    }


def parse_clauses(text, metadata):
    clauses = []
    current_section = "General"
    current_clauses = []
    for line in text.splitlines():
        heading_match = re.match(r"^##\s+(.+)$", line)
        if heading_match:
            if current_clauses:
                clauses.extend(current_clauses)
                current_clauses = []
            current_section = heading_match.group(1).strip()
            continue

        clause_match = re.match(r"^\[(.+?)\]\s*$", line)
        if clause_match:
            if current_clauses:
                clauses.extend(current_clauses)
            current_clauses = [{
                "clause_id": clause_match.group(1).strip(),
                "section": current_section,
                "lines": [],
            }]
            continue

        if current_clauses:
            current_clauses[-1]["lines"].append(line)

    if current_clauses:
        clauses.extend(current_clauses)

    parsed = []
    seen_ids = set()
    for clause in clauses:
        content = "\n".join(clause["lines"]).strip()
        content = re.sub(r"\n{3,}", "\n\n", content).strip()
        clause_id = clause["clause_id"]
        if not re.fullmatch(r"[A-Z]+-[0-9]+\.[0-9]+", clause_id):
            raise ValueError(f"Invalid clause ID: {clause_id}")
        if clause_id in seen_ids:
            raise ValueError(f"Duplicate clause ID: {clause_id}")
        if not content:
            raise ValueError(f"Clause {clause_id} has no content")
        seen_ids.add(clause_id)

        roles = ", ".join(metadata["allowed_roles"])
        header = (
            f"[Policy: {metadata['title']} | Section: {clause['section']} | "
            f"Clause: {clause_id} | Roles: {roles}]"
        )
        contextual_content = f"{header}\n{content}"
        parsed.append({
            "clause_id": clause_id,
            "section": clause["section"],
            "allowed_roles": metadata["allowed_roles"],
            "content": content,
            "contextual_header": header,
            "contextual_content": contextual_content,
            "chunk_sha256": hashlib.sha256(contextual_content.encode("utf-8")).hexdigest(),
        })
    return parsed


def load_policies(policies_directory):
    policy_files = sorted(policies_directory.glob("*.md"))
    if not policy_files:
        raise ValueError(f"No Markdown policy files found in {policies_directory}")

    policies = []
    for policy_file in policy_files:
        text = policy_file.read_text(encoding="utf-8")
        metadata = parse_metadata(text)
        clauses = parse_clauses(text, metadata)
        policy_hash = hashlib.sha256(text.encode("utf-8")).hexdigest()
        policies.append({
            "file": policy_file,
            "metadata": metadata,
            "clauses": clauses,
            "policy_hash": policy_hash,
        })
    return policies


def validate_database_url(database_url):
    if not database_url:
        raise ValueError("DATABASE_URL is required")
    if "change_me" in database_url:
        raise ValueError("DATABASE_URL still contains the example placeholder password")


def load_embedding_model():
    try:
        from sentence_transformers import SentenceTransformer

        model = SentenceTransformer(MODEL_NAME)
        if model.get_sentence_embedding_dimension() != EMBEDDING_DIMENSIONS:
            raise RuntimeError(
                f"Model dimension is {model.get_sentence_embedding_dimension()}, "
                f"expected {EMBEDDING_DIMENSIONS}"
            )
        return model
    except Exception as exc:
        raise RuntimeError(f"Could not load embedding model {MODEL_NAME}: {exc}") from exc


def count_tokens(model, text):
    token_ids = model.tokenizer(text, add_special_tokens=True)["input_ids"]
    if isinstance(token_ids[0], list):
        return len(token_ids[0])
    return len(token_ids)


def generate_embeddings(model, clauses):
    contextual_texts = [clause["contextual_content"] for clause in clauses]
    try:
        embeddings = model.encode(
            contextual_texts,
            normalize_embeddings=True,
            convert_to_numpy=True,
            show_progress_bar=False,
        )
    except Exception as exc:
        raise RuntimeError(f"Embedding generation failed: {exc}") from exc

    embeddings = np.asarray(embeddings, dtype=np.float32)
    if embeddings.shape != (len(clauses), EMBEDDING_DIMENSIONS):
        raise RuntimeError(
            f"Expected embedding shape {(len(clauses), EMBEDDING_DIMENSIONS)}, "
            f"got {embeddings.shape}"
        )
    if not np.isfinite(embeddings).all():
        raise RuntimeError("Embedding generation returned invalid values")
    return embeddings


def ingest(database_url, policies_directory, expected_lifetime_queries,
           estimated_cost_per_token):
    started_at = time.monotonic()
    policies = load_policies(policies_directory)
    totals = {
        "total_clauses_processed": 0,
        "new_clauses": 0,
        "modified_clauses": 0,
        "unchanged_clauses_skipped": 0,
        "removed_clauses": 0,
        "total_embedding_tokens": 0,
        "estimated_embedding_cost": 0.0,
    }

    model = None
    with psycopg.connect(database_url) as connection:
        register_vector(connection)
        with connection.transaction():
            for policy in policies:
                metadata = policy["metadata"]
                clauses = policy["clauses"]
                totals["total_clauses_processed"] += len(clauses)

                connection.execute(
                    """
                    INSERT INTO policy_documents
                        (policy_id, title, category, version_hash, effective_date, status)
                    VALUES (%s, %s, %s, %s, %s, 'ACTIVE')
                    ON CONFLICT (policy_id) DO UPDATE SET
                        title = EXCLUDED.title,
                        category = EXCLUDED.category,
                        version_hash = EXCLUDED.version_hash,
                        effective_date = EXCLUDED.effective_date,
                        status = 'ACTIVE'
                    """,
                    (
                        metadata["policy_id"],
                        metadata["title"],
                        metadata["category"],
                        policy["policy_hash"],
                        metadata["effective_date"],
                    ),
                )

                existing_rows = connection.execute(
                    """
                    SELECT clause_id, chunk_sha256
                    FROM policy_chunks
                    WHERE policy_id = %s
                    """,
                    (metadata["policy_id"],),
                ).fetchall()
                existing = {row[0]: row[1] for row in existing_rows}

                changed_clauses = []
                for clause in clauses:
                    previous_hash = existing.get(clause["clause_id"])
                    if previous_hash == clause["chunk_sha256"]:
                        totals["unchanged_clauses_skipped"] += 1
                    else:
                        if previous_hash is None:
                            totals["new_clauses"] += 1
                        else:
                            totals["modified_clauses"] += 1
                        changed_clauses.append(clause)

                if changed_clauses:
                    if model is None:
                        model = load_embedding_model()
                    embeddings = generate_embeddings(model, changed_clauses)
                    for clause, embedding in zip(changed_clauses, embeddings):
                        token_count = count_tokens(model, clause["contextual_content"])
                        totals["total_embedding_tokens"] += token_count
                        chunk_id = str(
                            uuid.uuid5(
                                uuid.NAMESPACE_URL,
                                f"reimbursewise:{metadata['policy_id']}:{clause['clause_id']}",
                            )
                        )
                        connection.execute(
                            """
                            INSERT INTO policy_chunks
                                (chunk_id, policy_id, section, clause_id, allowed_roles,
                                 content, contextual_header, chunk_sha256, token_count, embedding)
                            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                            ON CONFLICT (chunk_id) DO UPDATE SET
                                policy_id = EXCLUDED.policy_id,
                                section = EXCLUDED.section,
                                clause_id = EXCLUDED.clause_id,
                                allowed_roles = EXCLUDED.allowed_roles,
                                content = EXCLUDED.content,
                                contextual_header = EXCLUDED.contextual_header,
                                chunk_sha256 = EXCLUDED.chunk_sha256,
                                token_count = EXCLUDED.token_count,
                                embedding = EXCLUDED.embedding
                            """,
                            (
                                chunk_id,
                                metadata["policy_id"],
                                clause["section"],
                                clause["clause_id"],
                                clause["allowed_roles"],
                                clause["content"],
                                clause["contextual_header"],
                                clause["chunk_sha256"],
                                token_count,
                                embedding,
                            ),
                        )

                current_ids = [clause["clause_id"] for clause in clauses]
                removed = set(existing) - set(current_ids)
                if removed:
                    connection.execute(
                        """
                        DELETE FROM policy_chunks
                        WHERE policy_id = %s AND clause_id = ANY(%s)
                        """,
                        (metadata["policy_id"], list(removed)),
                    )
                    totals["removed_clauses"] += len(removed)

    totals["estimated_embedding_cost"] = round(
        totals["total_embedding_tokens"] * estimated_cost_per_token,
        10,
    )
    expected_lifetime_queries = max(expected_lifetime_queries, 1)
    totals["c_ingest_alloc"] = round(
        totals["estimated_embedding_cost"] / expected_lifetime_queries,
        10,
    )
    totals["execution_time_seconds"] = round(time.monotonic() - started_at, 4)
    return totals


def main():
    parser = argparse.ArgumentParser(description="Incrementally ingest ReimburseWise policies")
    parser.add_argument(
        "--policies-directory",
        type=Path,
        default=Path(__file__).resolve().parent / "policies",
    )
    parser.add_argument("--database-url")
    parser.add_argument("--expected-lifetime-queries", type=int)
    parser.add_argument("--estimated-cost-per-token", type=float)
    args = parser.parse_args()

    load_dotenv(Path(__file__).resolve().parent / ".env")
    database_url = args.database_url or os.getenv("DATABASE_URL")
    expected_lifetime_queries = args.expected_lifetime_queries or int(
        os.getenv("EXPECTED_POLICY_LIFETIME_QUERIES", "100000")
    )
    estimated_cost_per_token = args.estimated_cost_per_token
    if estimated_cost_per_token is None:
        estimated_cost_per_token = float(
            os.getenv("ESTIMATED_EMBEDDING_COST_PER_TOKEN", "0")
        )

    try:
        validate_database_url(database_url)
        totals = ingest(
            database_url,
            args.policies_directory,
            expected_lifetime_queries,
            estimated_cost_per_token,
        )
    except (ValueError, RuntimeError, psycopg.Error) as exc:
        print(json.dumps({"success": False, "error": str(exc)}), file=sys.stderr)
        return 1

    print(json.dumps({"success": True, **totals}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
