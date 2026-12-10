
import re

from app.rag.llm import llm
from app.rag.document_classifier import (
    detect_document_type
)


# =====================================
# CONVERSATION HISTORY
# =====================================

def format_history(chat_history):

    if not chat_history:
        return ""

    history_text = ""

    for msg in chat_history:

        history_text += (
            f"{msg['role'].upper()}: "
            f"{msg['content']}\n"
        )

    return history_text


# =====================================
# BUILD CONTEXT WITH SOURCE IDs
# =====================================

def build_context_and_source_map(docs):

    context = ""
    source_map = {}

    for index, doc in enumerate(docs, start=1):

        source_id = f"S{index}"

        page = doc.metadata.get(
            "page",
            "Unknown"
        )

        filename = doc.metadata.get(
            "filename",
            "Unknown"
        )

        display_page = (
            page + 1
            if isinstance(page, int)
            else page
        )

        source_map[source_id] = {
            "filename": filename,
            "page": display_page
        }

        context += (
            f"\n[Source ID: [{source_id}] | "
            f"File: {filename} | "
            f"Page: {display_page}]\n"
        )

        context += doc.page_content
        context += "\n"

    return context, source_map


# =====================================
# EXTRACT CITED SOURCES
# =====================================

def extract_cited_sources(answer, source_map):

    cited_ids = re.findall(
        r"\[(S\d+)\]",
        answer
    )

    sources = []
    seen = set()

    for source_id in cited_ids:

        source = source_map.get(
            source_id
        )

        if not source:
            continue

        source_key = (
            source["filename"],
            source["page"]
        )

        if source_key not in seen:

            sources.append(source)
            seen.add(source_key)

    return sources


# =====================================
# CITATION INSTRUCTIONS
# =====================================

CITATION_RULES = """
Citation Rules:
- Cite every important factual statement using the provided source IDs.
- Use the exact citation format [S1], [S2], etc.
- Only cite source IDs that appear in the context.
- Never invent citation IDs.
- Place citations immediately after the supported statement.
- If multiple sources support a statement, cite all relevant source IDs.
- Do not cite a source that does not support the statement.
"""


# =====================================
# MAIN QUESTION ANSWERING FUNCTION
# =====================================

def ask_question(
    vectordb,
    question,
    filename=None,
    chat_history=None
):

    question_lower = question.lower().strip()

    history = format_history(
        chat_history
    )

    # =====================================
    # TITLE QUESTIONS
    # =====================================

    if "title" in question_lower:

        docs = vectordb.similarity_search(
            question,
            k=1,
            filter={"filename": filename}
            if filename else None
        )

        if docs:

            title = docs[0].metadata.get(
                "title",
                ""
            )

            if title:

                return {
                    "answer": title,
                    "sources": []
                }

    # =====================================
    # AUTHOR QUESTIONS
    # =====================================

    if "author" in question_lower:

        docs = vectordb.similarity_search(
            question,
            k=1,
            filter={"filename": filename}
            if filename else None
        )

        if docs:

            authors = docs[0].metadata.get(
                "authors",
                ""
            )

            if authors:

                return {
                    "answer": authors,
                    "sources": []
                }

    # =====================================
    # SUMMARY QUESTIONS
    # =====================================

    summary_keywords = [
        "summary",
        "summarize",
        "overview",
        "abstract"
    ]

    if any(
        keyword in question_lower
        for keyword in summary_keywords
    ):

        docs = vectordb.similarity_search(
            "abstract introduction methodology results conclusion",
            k=10,
            filter={"filename": filename}
            if filename else None
        )

        if not docs:

            return {
                "answer": (
                    "The information is not available "
                    "in the document."
                ),
                "sources": []
            }

        # BUILD CONTEXT AND SOURCE MAP

        context, source_map = (
            build_context_and_source_map(docs)
        )

        # DOCUMENT TYPE DETECTION

        document_type = detect_document_type(
            context
        )

        print(
            f"DOCUMENT TYPE: {document_type}"
        )

        # RESEARCH PAPER

        if document_type == "research_paper":

            prompt = f"""
You are an expert research paper assistant.

Conversation History:
{history}

Create a structured summary using ONLY the provided context.

Format:

1. Objective
2. Dataset
3. Methodology
4. Models Used
5. Results
6. Conclusion

{CITATION_RULES}

Context:
{context}

Summary:
"""

        # NOTIFICATION

        elif document_type == "notification":

            prompt = f"""
You are an expert assistant.

Conversation History:
{history}

Create a structured summary using ONLY the provided context.

Format:

1. Purpose
2. Eligibility
3. Important Instructions
4. Important Dates
5. Key Rules
6. Conclusion

{CITATION_RULES}

Context:
{context}

Summary:
"""

        # RESUME

        elif document_type == "resume":

            prompt = f"""
You are an expert assistant.

Conversation History:
{history}

Create a structured summary using ONLY the provided context.

Format:

1. Profile
2. Education
3. Skills
4. Experience
5. Projects
6. Certifications

{CITATION_RULES}

Context:
{context}

Summary:
"""

        # GENERAL DOCUMENT

        else:

            prompt = f"""
You are an expert assistant.

Conversation History:
{history}

Create a concise structured summary using ONLY the provided context.

{CITATION_RULES}

Context:
{context}

Summary:
"""

        response = llm.invoke(
            prompt
        )

        answer = response.content.strip()

        sources = extract_cited_sources(
            answer,
            source_map
        )

        return {
            "answer": answer,
            "sources": sources
        }

    # =====================================
    # NORMAL QUESTION ANSWERING
    # =====================================

    docs = vectordb.similarity_search(
        question,
        k=10,
        filter={"filename": filename}
        if filename else None
    )

    # =====================================
    # NORMAL RAG DEBUGGING
    # =====================================

    print(
        "\n========== NORMAL RAG DEBUG =========="
    )

    print("QUESTION:", question)
    print("SELECTED FILE:", filename)
    print("RETRIEVED CHUNKS:", len(docs))

    for i, doc in enumerate(docs, 1):

        print(f"\n--- CHUNK {i} ---")

        print("METADATA:", doc.metadata)

        print("CONTENT:")

        print(doc.page_content[:2000])

    print(
        "\n========== END NORMAL RAG DEBUG ==========\n"
    )

    # =====================================
    # NO DOCUMENTS FOUND
    # =====================================

    if not docs:

        return {
            "answer": (
                "The information is not available "
                "in the document."
            ),
            "sources": []
        }

    # =====================================
    # BUILD CONTEXT AND SOURCE MAP
    # =====================================

    context, source_map = (
        build_context_and_source_map(docs)
    )

    # =====================================
    # LLM PROMPT
    # =====================================

    prompt = f"""
You are an expert research assistant.

Conversation History:
{history}

Use ONLY the provided context.

Rules:
- Answer directly.
- Be concise but complete.
- Use conversation history to resolve references.
- Do not invent information.
- If the answer is unavailable, reply exactly:

The information is not available in the document.

{CITATION_RULES}

Context:
{context}

Question:
{question}

Answer:
"""

    response = llm.invoke(
        prompt
    )

    # =====================================
    # EXTRACT ANSWER AND SOURCES
    # =====================================

    answer = response.content.strip()

    sources = extract_cited_sources(
        answer,
        source_map
    )

    return {
        "answer": answer,
        "sources": sources
    }
