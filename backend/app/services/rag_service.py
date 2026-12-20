"""Insurance Document Intelligence (RAG) over authorized prototype documentation.

Only retrieves from authorized demo product catalogue records and prototype
documentation sections. Never invents official insurer policy wordings.
Abstains when no relevant section meets the retrieval threshold.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.insurance import InsuranceProduct, InsuranceProductVersion

SUPPORTED_LANGUAGES: dict[str, str] = {
    "en": "English",
    "ta": "Tamil (தமிழ்)",
    "hi": "Hindi (हिन्दी)",
    "kn": "Kannada (ಕನ್ನಡ)",
    "ml": "Malayalam (മലയാളം)",
    "te": "Telugu (తెలుగు)",
}

_STOPWORDS = frozenset(
    {
        "the", "is", "are", "was", "were", "a", "an", "of", "for", "to", "in", "on", "at",
        "and", "or", "what", "how", "why", "which", "when", "where", "do", "does", "my",
        "i", "me", "we", "you", "your", "can", "could", "would", "should", "this", "that",
        "about", "with", "from", "if", "it", "be", "have", "has", "insurance", "policy",
    }
)


@dataclass(frozen=True)
class DocumentChunk:
    doc_id: str
    title: str
    section: str
    version: str
    source_type: str  # "DEMO_CATALOGUE" | "PROTOTYPE_GUIDE"
    text: str


_PROTOTYPE_GUIDE_CHUNKS: tuple[DocumentChunk, ...] = (
    DocumentChunk(
        doc_id="suraksha-guide-quotes",
        title="Suraksha AI Prototype Quote & Deductible Guide",
        section="Illustrative Premium & Deductible Calculation",
        version="v1.0-prototype",
        source_type="PROTOTYPE_GUIDE",
        text=(
            "Illustrative premiums in Paytm Suraksha AI are computed deterministically from "
            "sum insured, product base rate (basis points), category adjustment, minimum/maximum "
            "premium bounds, and GST tax lines. Deductible is the portion of an eligible loss "
            "borne before any illustrative payable amount is calculated. Quotes are non-binding."
        ),
    ),
    DocumentChunk(
        doc_id="suraksha-guide-claims",
        title="Suraksha AI Prototype Claim Documentation Reference",
        section="Typical Documents Required for Loss Assessment",
        version="v1.0-prototype",
        source_type="PROTOTYPE_GUIDE",
        text=(
            "For real insurance claims handled by a licensed insurer, typical supporting documents "
            "include confirmed purchase invoices, stock registers, incident photographs, fire or "
            "police reports where applicable, and KYC records. Paytm Suraksha AI does not process "
            "real claims or guarantee claim payouts."
        ),
    ),
    DocumentChunk(
        doc_id="suraksha-guide-consent",
        title="Suraksha AI Privacy & Consent Guide",
        section="Merchant Consent & External AI Processing",
        version="v2-multi-ai",
        source_type="PROTOTYPE_GUIDE",
        text=(
            "Merchants control purpose-specific consents for payment event processing, restocking "
            "detection, invoice processing (OpenAI primary, optional Google Gemini fallback under "
            "v2-multi-ai), and insurance offer notifications. Consent can be revoked at any time."
        ),
    ),
    DocumentChunk(
        doc_id="suraksha-guide-stock-vs-bi",
        title="Suraksha AI Protection Concepts Guide",
        section="Stock Protection vs Business Interruption",
        version="v1.0-prototype",
        source_type="PROTOTYPE_GUIDE",
        text=(
            "Stock protection focuses on physical loss or damage to insured shop inventory caused "
            "by covered perils such as fire or burglary. Business interruption addresses temporary "
            "loss of gross profit or fixed expenses when operations pause after an insured loss. "
            "Availability depends on the licensed insurer and current demo catalogue."
        ),
    ),
)


def _tokenize(text: str) -> list[str]:
    tokens = re.findall(r"[a-z0-9]+", text.lower())
    return [t for t in tokens if len(t) > 1 and t not in _STOPWORDS]


def build_authorized_corpus(db: Session) -> list[DocumentChunk]:
    """Build document chunks from authorized demo catalogue versions and prototype guides."""
    chunks: list[DocumentChunk] = list(_PROTOTYPE_GUIDE_CHUNKS)
    rows = list(
        db.execute(
            select(InsuranceProduct, InsuranceProductVersion)
            .join(InsuranceProductVersion, InsuranceProductVersion.product_id == InsuranceProduct.id)
            .where(InsuranceProduct.active.is_(True), InsuranceProductVersion.active.is_(True))
            .order_by(InsuranceProductVersion.effective_from.desc())
        ).all()
    )
    for product, version in rows:
        chunks.append(
            DocumentChunk(
                doc_id=f"catalogue-{product.product_code.lower()}",
                title=f"{version.name} (Demo Catalogue)",
                section="Coverage, Risks & Limits",
                version=version.version,
                source_type="DEMO_CATALOGUE",
                text=(
                    f"Product {version.name} ({product.product_code}, version {version.version}). "
                    f"Category: {version.category}. {version.description} "
                    f"Coverage: {version.coverage_description} "
                    f"Covered risks: {', '.join(version.covered_risks)}. "
                    f"Sum insured range: INR {version.sum_insured_min} to INR {version.sum_insured_max}. "
                    f"Deductible: INR {version.deductible}."
                ),
            )
        )
        chunks.append(
            DocumentChunk(
                doc_id=f"catalogue-{product.product_code.lower()}",
                title=f"{version.name} (Demo Catalogue)",
                section="Exclusions & Demo Limitations",
                version=version.version,
                source_type="DEMO_CATALOGUE",
                text=(
                    f"Exclusions for {version.name} ({product.product_code} {version.version}): "
                    f"{'; '.join(version.exclusions)}. "
                    f"Status: {version.demo_status}. Illustrative only; not an official insurer policy wording."
                ),
            )
        )
    return chunks


def retrieve_relevant_chunks(
    db: Session,
    query: str,
    *,
    top_k: int = 3,
    min_score: float = 0.25,
) -> tuple[list[dict[str, Any]], bool]:
    """Retrieve top-k authorized chunks using BM25-style lexical scoring.

    Returns (retrieved_chunks, abstained). If no chunk meets min_score, abstained=True.
    """
    query_tokens = _tokenize(query)
    if not query_tokens:
        return [], True

    corpus = build_authorized_corpus(db)
    if not corpus:
        return [], True

    doc_freq: dict[str, int] = {}
    tokenized_docs: list[list[str]] = []
    for chunk in corpus:
        doc_tokens = _tokenize(f"{chunk.title} {chunk.section} {chunk.text}")
        tokenized_docs.append(doc_tokens)
        for token in set(doc_tokens):
            doc_freq[token] = doc_freq.get(token, 0) + 1

    num_docs = len(corpus)
    scored: list[tuple[float, DocumentChunk]] = []
    for chunk, doc_tokens in zip(corpus, tokenized_docs, strict=True):
        if not doc_tokens:
            continue
        score = 0.0
        token_counts: dict[str, int] = {}
        for tok in doc_tokens:
            token_counts[tok] = token_counts.get(tok, 0) + 1
        for qt in set(query_tokens):
            tf = token_counts.get(qt, 0)
            if tf == 0:
                continue
            df = doc_freq.get(qt, 0)
            idf = math.log(1.0 + (num_docs - df + 0.5) / (df + 0.5))
            score += idf * (1.0 + math.log(tf))
        if score >= min_score:
            scored.append((round(score, 4), chunk))

    scored.sort(key=lambda item: item[0], reverse=True)
    top = scored[:top_k]
    if not top:
        return [], True

    return [
        {
            "doc_id": chunk.doc_id,
            "title": chunk.title,
            "section": chunk.section,
            "version": chunk.version,
            "source_type": chunk.source_type,
            "score": score,
            "excerpt": chunk.text,
        }
        for score, chunk in top
    ], False
