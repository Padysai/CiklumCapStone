import os
import json
import re
import logging
from typing import Any, Dict, List, Optional

from openai import OpenAI
from qdrant_client import QdrantClient, models
from sentence_transformers import SentenceTransformer
from search_policies_qdrant import QdrantPolicySearcher

# Load .env
try:
    from dotenv import load_dotenv
    load_dotenv()
except Exception:
    pass

logger = logging.getLogger("ecommerce_agent")
logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO").upper())


# ----------------- SETTINGS (ENV) -----------------

AZURE_OPENAI_ENDPOINT = os.getenv("AZURE_OPENAI_ENDPOINT", "").strip()
AZURE_OPENAI_API_KEY = os.getenv("AZURE_OPENAI_API_KEY", "").strip()
AZURE_OPENAI_API_VERSION = os.getenv("AZURE_OPENAI_API_VERSION", "2024-12-01-preview").strip()
AZURE_OPENAI_DEPLOYMENT = os.getenv("AZURE_OPENAI_DEPLOYMENT", "gpt-4.1").strip()

QDRANT_URL = os.getenv("QDRANT_URL", "http://localhost:6333").strip()
QDRANT_COLLECTION = os.getenv("QDRANT_COLLECTION", "ecommerce_policies").strip()

EMBEDDING_MODEL_NAME = os.getenv("EMBEDDING_MODEL_NAME", "sentence-transformers/all-MiniLM-L6-v2").strip()
QDRANT_SCORE_THRESHOLD = float(os.getenv("QDRANT_SCORE_THRESHOLD", "0.30"))
DEFAULT_TOP_K = int(os.getenv("DEFAULT_TOP_K", "3"))
OPENAI_TEMPERATURE = float(os.getenv("OPENAI_TEMPERATURE", "0.2"))


searcher = QdrantPolicySearcher()



def format_citations(results: List[Dict[str, Any]], max_items: int = 3) -> str:
    if not results:
        return "No policy citations available."
    lines = []
    for r in results[:max_items]:
        title = r.get("title") or "Unknown Title"
        section = r.get("section_title") or "Unknown Section"
        score = r.get("score")
        chunk_id = r.get("chunk_id") or "unknown_chunk"
        lines.append(f"- {title} → {section} (score={score:.3f}, chunk={chunk_id})")
    return "\n".join(lines)


def build_policy_query(question: str, intent: str) -> str:
    # Better retrieval prompts than “order status”
    intent_to_query = {
        "order_status": "order status definitions and order lifecycle workflow",
        "cancel_order": "order cancellation eligibility rules and refund timeline",
        "expedite_shipping": "shipping expedite eligibility rules options and fees",
        "returns_refunds": "returns window refund timeline eligibility conditions",
        "escalation": "customer service escalation triggers and steps",
        "policy_question": "e-commerce customer support policy",
    }
    base = intent_to_query.get(intent, "e-commerce policy")
    return f"{base}. User question: {question}"




def _require_env():
    if not (AZURE_OPENAI_ENDPOINT and AZURE_OPENAI_API_KEY and AZURE_OPENAI_DEPLOYMENT):
        raise RuntimeError(
            "Missing AZURE_OPENAI_ENDPOINT / AZURE_OPENAI_API_KEY / AZURE_OPENAI_DEPLOYMENT in environment"
        )


# ----------------- CLIENTS -----------------

def build_openai_client() -> OpenAI:
    _require_env()
    return OpenAI(
        api_key=AZURE_OPENAI_API_KEY,
        base_url=f"{AZURE_OPENAI_ENDPOINT}/openai/deployments/{AZURE_OPENAI_DEPLOYMENT}",
        default_query={"api-version": AZURE_OPENAI_API_VERSION},
    )




# Instantiate shared clients
openai_client = build_openai_client()



# ----------------- CAPSTONE “ORDER SYSTEM” (MOCK) -----------------
# For capstone/demo: in-memory order store. Replace with real API later.

MOCK_ORDERS: Dict[str, Dict[str, Any]] = {
    "10001": {"order_id": "10001", "status": "CONFIRMED", "is_oversized": False, "shipping_speed": "STANDARD"},
    "10002": {"order_id": "10002", "status": "PACKED", "is_oversized": False, "shipping_speed": "STANDARD"},
    "10003": {"order_id": "10003", "status": "SHIPPED", "is_oversized": True, "shipping_speed": "STANDARD"},
}


# ----------------- TOOL IMPLEMENTATIONS -----------------

def intent_classifier_tool_impl(question: str) -> Dict[str, Any]:
    q = question.lower()

    intent = "policy_question"
    notes: List[str] = []

    if re.search(r"\border\b|\border\s*#|\border\s*number\b", q):
        notes.append("Detected order-related question.")

    if "status" in q or "where is my order" in q:
        intent = "order_status"
    elif "cancel" in q:
        intent = "cancel_order"
    elif "expedite" in q or "express" in q or "faster" in q:
        intent = "expedite_shipping"
    elif "refund" in q or "return" in q:
        intent = "returns_refunds"
    elif "chargeback" in q or "fraud" in q or "not received" in q:
        intent = "escalation"

    return {"intent": intent, "notes": notes}


def search_policies_tool_impl(
    query: str,
    department: Optional[str] = None,
    top_k: int = DEFAULT_TOP_K,
) -> Dict[str, Any]:
    filters: Dict[str, Any] = {}
    if department:
        filters["department"] = department

    try:
        results = searcher.search_policies(query=query, filters=filters, top_k=top_k)
        return {"query": query, "department": department, "results": results}
    except Exception as e:
        logger.exception("Policy search failed: %s", e)
        return {"query": query, "department": department, "results": [], "warning": "Policy search failed."}


def summarize_chunks_tool_impl(guidelines: List[Dict[str, Any]], max_chars: int = 1200) -> Dict[str, Any]:
    if not guidelines:
        return {"summary": "No policy content found."}

    pieces: List[str] = []
    total = 0
    for g in guidelines:
        header = f"{g.get('title','')} – {g.get('section_title','')}"
        text = (g.get("text") or "").strip().replace("\n", " ")
        chunk = f"[{header}] {text}"
        if total + len(chunk) > max_chars:
            break
        pieces.append(chunk)
        total += len(chunk)

    return {"summary": " ".join(pieces)}


def order_id_extractor(question: str) -> Optional[str]:
    # Accept formats: 12345, #12345, order 12345, order number 12345
    m = re.search(r"(?:order\s*(?:number)?\s*#?\s*)?(\d{4,10})", question.lower())
    return m.group(1) if m else None


def get_order_status_tool_impl(order_id: str) -> Dict[str, Any]:
    try:
        order = MOCK_ORDERS.get(order_id)
        if not order:
            return {"found": False, "order_id": order_id, "warning": "Order not found in demo store."}
        return {"found": True, "order": order}
    except Exception as e:
        logger.exception("Order status lookup failed: %s", e)
        return {"found": False, "order_id": order_id, "warning": "Order status tool failed."}


def cancel_order_tool_impl(order_id: str) -> Dict[str, Any]:
    """
    Demo cancels only if current status is PLACED/CONFIRMED/PROCESSING.
    Policy grounding should come from docs; tool returns factual state change.
    """
    try:
        order = MOCK_ORDERS.get(order_id)
        if not order:
            return {"cancelled": False, "order_id": order_id, "reason": "Order not found."}

        if order["status"] not in {"PLACED", "CONFIRMED", "PROCESSING"}:
            return {"cancelled": False, "order_id": order_id, "reason": f"Not cancellable at status={order['status']}"}

        order["status"] = "CANCELLED"
        return {"cancelled": True, "order_id": order_id, "new_status": "CANCELLED"}
    except Exception as e:
        logger.exception("Cancel order failed: %s", e)
        return {"cancelled": False, "order_id": order_id, "reason": "Cancel tool failed."}


def expedite_shipping_tool_impl(order_id: str) -> Dict[str, Any]:
    """
    Demo expedite only if status is PLACED or CONFIRMED and not oversized.
    """
    try:
        order = MOCK_ORDERS.get(order_id)
        if not order:
            return {"expedited": False, "order_id": order_id, "reason": "Order not found."}

        if order.get("is_oversized"):
            return {"expedited": False, "order_id": order_id, "reason": "Oversized item not eligible."}

        if order["status"] not in {"PLACED", "CONFIRMED"}:
            return {"expedited": False, "order_id": order_id, "reason": f"Not eligible at status={order['status']}"}

        order["shipping_speed"] = "EXPRESS"
        return {"expedited": True, "order_id": order_id, "new_shipping_speed": "EXPRESS", "fee": 9.99}
    except Exception as e:
        logger.exception("Expedite shipping failed: %s", e)
        return {"expedited": False, "order_id": order_id, "reason": "Expedite tool failed."}


def compliance_reflection_tool_impl(question: str, policy_summary: str, draft_answer: str) -> Dict[str, Any]:
    """
    Ensures the final answer is grounded in policy_summary (no free-hallucination).
    """
    system_msg = (
        "You are a strict compliance reviewer for an e-commerce policy assistant.\n"
        "- The final answer MUST be supported by the policy summary.\n"
        "- Do NOT invent rules, timelines, fees, or eligibility.\n"
        "- If info is missing, ask for required details or say it is not available in policies.\n"
        "- End with disclaimer: 'This response is based on internal policies and may require human review.'"
    )

    user_msg = (
        f"User question:\n{question}\n\n"
        f"Policy summary:\n{policy_summary}\n\n"
        f"Draft answer:\n{draft_answer}\n\n"
        "Task: Return a final answer that is safe, precise, and fully supported by the policy summary."
    )

    try:
        resp = openai_client.chat.completions.create(
            model=AZURE_OPENAI_DEPLOYMENT,
            messages=[
                {"role": "system", "content": system_msg},
                {"role": "user", "content": user_msg},
            ],
            temperature=0.1,
        )
        final = resp.choices[0].message.content or ""
        return {"final_answer": final}
    except Exception as e:
        logger.exception("Compliance reflection failed: %s", e)
        # Fallback: return the draft with disclaimer
        return {
            "final_answer": draft_answer.strip()
            + "\n\nThis response is based on internal policies and may require human review."
        }


def audit_log_tool_impl(question: str, tools_used: List[str], final_answer_preview: str) -> Dict[str, Any]:
    print("\n[AUDIT LOG] ---")
    print(f"Question   : {question}")
    print(f"Tools used : {tools_used}")
    print(f"Answer preview: {final_answer_preview[:200]!r}")
    print("[AUDIT LOG] ---\n")
    return {"logged": True}


# ----------------- TOOL SCHEMA -----------------

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "intent_classifier_tool",
            "description": "Classify the customer question into an intent (order_status, cancel_order, expedite_shipping, returns_refunds, escalation, policy_question).",
            "parameters": {"type": "object", "properties": {"question": {"type": "string"}}, "required": ["question"]},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_policies_tool",
            "description": "Search internal e-commerce policies stored in the vector database.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string"},
                    "department": {"type": "string"},
                    "top_k": {"type": "integer", "default": DEFAULT_TOP_K},
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "summarize_chunks_tool",
            "description": "Summarize retrieved policy chunks into a compact reference text.",
            "parameters": {
                "type": "object",
                "properties": {
                    "guidelines": {"type": "array", "items": {"type": "object"}},
                    "max_chars": {"type": "integer", "default": 1200},
                },
                "required": ["guidelines"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_order_status_tool",
            "description": "Fetch current order status from the order system (demo: in-memory store).",
            "parameters": {"type": "object", "properties": {"order_id": {"type": "string"}}, "required": ["order_id"]},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "cancel_order_tool",
            "description": "Attempt to cancel an order (demo rules; final customer answer must follow policies).",
            "parameters": {"type": "object", "properties": {"order_id": {"type": "string"}}, "required": ["order_id"]},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "expedite_shipping_tool",
            "description": "Attempt to expedite shipping (demo rules; final customer answer must follow policies).",
            "parameters": {"type": "object", "properties": {"order_id": {"type": "string"}}, "required": ["order_id"]},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "compliance_reflection_tool",
            "description": "Review draft answer against policy summary and return final grounded answer.",
            "parameters": {
                "type": "object",
                "properties": {
                    "question": {"type": "string"},
                    "policy_summary": {"type": "string"},
                    "draft_answer": {"type": "string"},
                },
                "required": ["question", "policy_summary", "draft_answer"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "audit_log_tool",
            "description": "Logs tools used and answer preview (demo-only).",
            "parameters": {
                "type": "object",
                "properties": {
                    "question": {"type": "string"},
                    "tools_used": {"type": "array", "items": {"type": "string"}},
                    "final_answer_preview": {"type": "string"},
                },
                "required": ["question", "tools_used", "final_answer_preview"],
            },
        },
    },
]


# ----------------- AGENT LOOP -----------------

SYSTEM_PROMPT_OLD = (
    "You are an internal e-commerce assistant for customer support.\n"
    "- You MUST use tools to answer. Do not answer directly without compliance_reflection_tool.\n"
    "- Typical sequence:\n"
    "  a) intent_classifier_tool\n"
    "  b) If order-specific: extract order_id and call get_order_status_tool\n"
    "  c) search_policies_tool for relevant policy sections\n"
    "  d) summarize_chunks_tool\n"
    "  e) If action requested: cancel_order_tool / expedite_shipping_tool (only after checking status + policy)\n"
    "  f) Write a DRAFT answer grounded in summary + tool outputs\n"
    "  g) Call compliance_reflection_tool; return its final_answer\n"
    "  h) Optionally call audit_log_tool\n"
    "- Always end with: 'This response is based on internal policies and may require human review.'"
)

SYSTEM_PROMPT = (
    "You are an internal e-commerce policy assistant for customer support.\n"
    "- You must NOT answer from memory.\n"
    "- The final answer must be grounded in retrieved internal policy text.\n"
    "- If relevant policy evidence is not available, you must refuse and ask to ingest policies.\n"
    "- Always end with: 'This response is based on internal policies and may require human review.'"
)


def run_agent(question: str) -> str:
    """
    Guardrailed run:
    - Always calls search_policies_tool + summarize_chunks_tool before compliance_reflection_tool.
    - If no policy evidence is found, refuses to answer (except asking for missing info).
    - Adds citations into the final answer.
    """
    messages: List[Dict[str, Any]] = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": question},
    ]

    tools_used: List[str] = []

    # Track evidence explicitly
    last_intent: str = "policy_question"
    last_policy_results: List[Dict[str, Any]] = []
    last_policy_summary: str = ""
    last_order_snapshot: Dict[str, Any] = {}

    # --- Step A: force intent classification (tool call) ---
    intent_out = intent_classifier_tool_impl(question=question)
    tools_used.append("intent_classifier_tool")
    last_intent = intent_out.get("intent", "policy_question")

    # --- Step B: if order-related, extract order_id and fetch status (tool call) ---
    order_id = order_id_extractor(question)
    if last_intent in {"order_status", "cancel_order", "expedite_shipping"}:
        if not order_id:
            # Missing critical info: ask for it (safe)
            return (
                "Please share your order id so I can look up the current status and apply the relevant policy.\n\n"
                "This response is based on internal policies and may require human review."
            )

        order_out = get_order_status_tool_impl(order_id=order_id)
        tools_used.append("get_order_status_tool")
        if not order_out.get("found"):
            return (
                f"I couldn’t find order {order_id} in the order system. Please confirm the order id.\n\n"
                "This response is based on internal policies and may require human review."
            )
        last_order_snapshot = order_out.get("order", {})

    # --- Step C: mandatory policy search ---
    policy_query = build_policy_query(question, last_intent)
    search_out = search_policies_tool_impl(query=policy_query, department=None, top_k=DEFAULT_TOP_K)
    tools_used.append("search_policies_tool")
    last_policy_results = search_out.get("results", []) or []

    # --- Step D: mandatory summarization ---
    summary_out = summarize_chunks_tool_impl(guidelines=last_policy_results, max_chars=800)
    tools_used.append("summarize_chunks_tool")
    last_policy_summary = summary_out.get("summary", "") or ""

    # --- Guardrail: if no evidence, refuse (no hallucination) ---
    if not last_policy_results or "No policy content found" in last_policy_summary:
        return (
            "I can’t answer this safely because I couldn’t retrieve any relevant internal policy content to support a response.\n"
            "Please ensure the policy collection is ingested and try again.\n\n"
            "This response is based on internal policies and may require human review."
        )

    # --- Step E: if action requested, call action tools AFTER we have policy evidence ---
    action_result: Dict[str, Any] = {}
    if last_intent == "cancel_order":
        action_result = cancel_order_tool_impl(order_id=order_id)  # order_id exists here
        tools_used.append("cancel_order_tool")

    elif last_intent == "expedite_shipping":
        action_result = expedite_shipping_tool_impl(order_id=order_id)
        tools_used.append("expedite_shipping_tool")

    # --- Step F: draft answer (STRICTLY from tools + policy summary) ---
    citations_block = format_citations(last_policy_results, max_items=3)

    if last_intent == "order_status":
        status = last_order_snapshot.get("status", "UNKNOWN")
        draft = (
            f"Order {order_id} is currently **{status}**.\n"
            f"Based on the order lifecycle policy, this status indicates the order is queued/being prepared prior to shipment.\n"
        )

    elif last_intent == "cancel_order":
        cancelled = action_result.get("cancelled")
        if cancelled:
            draft = (
                f"Cancellation for order {order_id} was **successful** and the order is now **CANCELLED**.\n"
                "Based on policy, refund initiation is expected within 24 hours and completion typically takes 3–7 business days depending on payment method.\n"
            )
        else:
            reason = action_result.get("reason", "Cancellation not permitted by current status.")
            draft = (
                f"I could not cancel order {order_id}. Reason: {reason}.\n"
                "Based on policy, cancellation is only allowed for PLACED/CONFIRMED/PROCESSING. If the order is already PACKED/SHIPPED, you may need to use the return process after delivery.\n"
            )

    elif last_intent == "expedite_shipping":
        expedited = action_result.get("expedited")
        if expedited:
            fee = action_result.get("fee", 9.99)
            draft = (
                f"Express shipping for order {order_id} was **applied**.\n"
                f"Based on policy, the upgrade fee is ${fee:.2f} and express delivery is typically 1–2 business days after shipment.\n"
            )
        else:
            reason = action_result.get("reason", "Not eligible per policy.")
            draft = (
                f"I could not apply expedited shipping to order {order_id}. Reason: {reason}.\n"
                "Based on policy, expedite is only available for PLACED/CONFIRMED orders and not for oversized items.\n"
            )

    else:
        # policy-only questions
        draft = (
            "Based on the retrieved internal policies, here is what applies:\n"
            f"{last_policy_summary}\n"
        )

    # Always include citations in draft (reflection will keep them or tighten them)
    draft_with_citations = (
        f"{draft}\n"
        "Policy citations used:\n"
        f"{citations_block}\n"
    )

    # --- Step G: mandatory compliance reflection ---
    reflect_out = compliance_reflection_tool_impl(
        question=question,
        policy_summary=last_policy_summary,
        draft_answer=draft_with_citations,
    )
    tools_used.append("compliance_reflection_tool")
    final_answer = (reflect_out.get("final_answer") or "").strip()

    # --- Optional audit log ---
    audit_log_tool_impl(question=question, tools_used=tools_used, final_answer_preview=final_answer)
    tools_used.append("audit_log_tool")

    return final_answer



def main():
    print("E-commerce Policy Assistant (Tool-calling + Qdrant)")
    print("Try examples:")
    print("  1) What is the status of my order 10001?")
    print("  2) Cancel order 10002")
    print("  3) Can you expedite shipping for order 10001?")
    print("  4) What is the refund timeline after cancellation?\n")

    while True:
        q = input("Question> ").strip()
        if not q:
            continue
        if q.lower() in {"exit", "quit", "q"}:
            break

        # light helper: ensure order id is easy for model to find
        # (still tool-driven)
        oid = order_id_extractor(q)
        if oid and "order_id" not in q.lower():
            q = f"{q} (order_id={oid})"

        ans = run_agent(q)
        print("\n=== FINAL ANSWER ===")
        print(ans)
        print("====================\n")


if __name__ == "__main__":
    main()
