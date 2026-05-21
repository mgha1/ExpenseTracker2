from __future__ import annotations

import json
import os
import re
from datetime import date
from typing import Any, Dict, List

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
import httpx
from huggingface_hub import InferenceClient
from pydantic import BaseModel, Field

from mcp_tools import add_expense, get_summary, list_expenses

load_dotenv()

HF_API_KEY = os.getenv("HF_API_KEY", "")
HF_MODEL = os.getenv("HF_MODEL", "meta-llama/Llama-3.1-8B-Instruct")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4.1-mini")
LLM_PROVIDER = os.getenv("LLM_PROVIDER", "hf").lower()
OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "llama3.1:8b")
SYSTEM_PROMPT = (
    "You are a personal finance advisor. Help users log expenses and\n"
    "analyze their spending. Be concise and use numbers in your insights."
)

app = FastAPI(title="Expense Agent", version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://127.0.0.1:5173", "http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

hf_client = InferenceClient(api_key=HF_API_KEY) if HF_API_KEY else None


class ExpenseInput(BaseModel):
    category: str
    amount: float
    date: str | None = None


class HistoryMessage(BaseModel):
    role: str
    content: str


class ChatInput(BaseModel):
    message: str
    history: List[HistoryMessage] = Field(default_factory=list)


TOOLS = [
    {
        "name": "add_expense",
        "description": "Add an expense record",
        "args": {
            "description": "string",
            "category": "string",
            "amount": "number",
            "date": "string optional (YYYY-MM-DD)",
        },
    },
    {
        "name": "list_expenses",
        "description": "List all expenses",
        "args": {},
    },
    {
        "name": "get_summary",
        "description": "Get spending summary by category",
        "args": {},
    },
]


@app.get("/health")
async def health() -> dict:
    if LLM_PROVIDER == "ollama":
        model = OLLAMA_MODEL
    elif LLM_PROVIDER == "hf":
        model = HF_MODEL
    else:
        model = OPENAI_MODEL
    return {"status": "ok", "provider": LLM_PROVIDER, "model": model}


@app.get("/expenses")
async def expenses() -> dict:
    data = await list_expenses()
    return {"expenses": data if isinstance(data, list) else []}


@app.post("/expenses")
async def create_expense(payload: ExpenseInput) -> dict:
    result = await add_expense(
        payload.category,
        payload.amount,
        payload.date,
        description="Added from REST endpoint",
    )
    return {"expense": result}


@app.post("/chat")
async def chat(payload: ChatInput) -> dict:
    text = payload.message.strip()
    if not text:
        raise HTTPException(status_code=400, detail="Message is required")

    if LLM_PROVIDER == "hf" and not hf_client:
        fallback = await _fallback_response(text)
        return {"reply": fallback, "mode": "fallback"}

    if LLM_PROVIDER == "openai" and not OPENAI_API_KEY:
        fallback = await _fallback_response(text)
        return {"reply": fallback, "mode": "fallback"}

    try:
        response = await run_tool_agent(text, payload.history)
    except Exception as exc:
        fallback = await _fallback_response(text)
        return {
            "reply": fallback,
            "mode": "fallback",
            "warning": f"LLM unavailable ({exc}). Returned fallback response.",
        }

    return {"reply": response, "mode": "hf"}


def _history_to_text(history: List[HistoryMessage]) -> str:
    lines = []
    for item in history:
        role = item.role.strip().lower()
        if role not in {"user", "assistant"}:
            continue
        content = item.content.strip()
        if not content:
            continue
        lines.append(f"{role}: {content}")
    return "\n".join(lines)


def _extract_json(text: str) -> Dict[str, Any]:
    raw = text.strip()
    if raw.startswith("```"):
        raw = raw.strip("`")
        if raw.startswith("json"):
            raw = raw[4:].strip()

    start = raw.find("{")
    end = raw.rfind("}")
    if start != -1 and end != -1 and end > start:
        raw = raw[start : end + 1]

    return json.loads(raw)


def _build_planner_prompt(user_message: str, history_text: str, scratchpad: str) -> str:
    return (
        f"System rules:\n{SYSTEM_PROMPT}\n\n"
        "You can take one action at a time by returning ONLY valid JSON with this schema:\n"
        '{"action":"tool","tool_name":"add_expense|list_expenses|get_summary","arguments":{...}}\n'
        "or\n"
        '{"action":"final","response":"short answer to user"}\n\n'
        "Available tools:\n"
        f"{json.dumps(TOOLS, indent=2)}\n\n"
        "Conversation history:\n"
        f"{history_text or '(none)'}\n\n"
        "Latest user message:\n"
        f"{user_message}\n\n"
        "Tool results so far:\n"
        f"{scratchpad or '(none)'}\n\n"
        "Return only JSON with double quotes. Do not use markdown fences."
    )


async def run_tool_agent(user_message: str, history: List[HistoryMessage]) -> str:
    history_text = _history_to_text(history)
    scratchpad = ""
    add_expense_calls = 0
    last_added_expense: Dict[str, Any] | None = None

    for step in range(6):
        prompt = _build_planner_prompt(user_message, history_text, scratchpad)

        response_text = (await _generate_llm_response(prompt)).strip()

        try:
            action = _extract_json(response_text)
        except Exception:
            if step == 5:
                return await _fallback_response(user_message)
            scratchpad += f"\nModel output was invalid JSON: {response_text}\n"
            continue

        if action.get("action") == "final":
            model_text = str(action.get("response", "No response generated.")).strip()
            return await _grounded_final_response(
                user_message,
                model_text,
                add_expense_calls,
                last_added_expense,
            )

        if action.get("action") != "tool":
            if step == 5:
                return await _fallback_response(user_message)
            scratchpad += f"\nUnknown action format: {action}\n"
            continue

        tool_name = str(action.get("tool_name", ""))
        arguments = action.get("arguments", {}) or {}
        output, add_used = await execute_tool(
            tool_name,
            arguments,
            user_message=user_message,
            add_expense_calls=add_expense_calls,
        )
        if add_used:
            add_expense_calls += 1
            if isinstance(output, dict):
                last_added_expense = output
        scratchpad += (
            f"\nStep {step + 1} tool call: {tool_name}"
            f" with args {json.dumps(arguments)}"
            f" -> result {json.dumps(output)}\n"
        )

    summary = await get_summary()
    return await _grounded_final_response(
        user_message,
        "I completed tool calls but could not produce a final response.",
        add_expense_calls,
        last_added_expense,
    )


async def _generate_llm_response(prompt: str) -> str:
    if LLM_PROVIDER == "openai":
        async with httpx.AsyncClient(timeout=60) as client:
            response = await client.post(
                "https://api.openai.com/v1/chat/completions",
                headers={
                    "Authorization": f"Bearer {OPENAI_API_KEY}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": OPENAI_MODEL,
                    "messages": [{"role": "user", "content": prompt}],
                    "temperature": 0.2,
                },
            )
            response.raise_for_status()
            data = response.json()
            return str(data["choices"][0]["message"]["content"]).strip()

    if LLM_PROVIDER == "ollama":
        async with httpx.AsyncClient(timeout=60) as client:
            response = await client.post(
                f"{OLLAMA_BASE_URL}/api/chat",
                json={
                    "model": OLLAMA_MODEL,
                    "messages": [{"role": "user", "content": prompt}],
                    "stream": False,
                    "options": {"temperature": 0.2},
                },
            )
            response.raise_for_status()
            data = response.json()
            return str(data.get("message", {}).get("content", "")).strip()

    if LLM_PROVIDER == "hf":
        if not hf_client:
            raise RuntimeError("HF_API_KEY is not configured")
        completion = hf_client.chat_completion(
            model=HF_MODEL,
            messages=[{"role": "user", "content": prompt}],
            max_tokens=400,
            temperature=0.2,
        )
        return str(completion.choices[0].message.content).strip()

    raise RuntimeError(f"Unsupported LLM_PROVIDER: {LLM_PROVIDER}")


async def _grounded_final_response(
    user_message: str,
    model_text: str,
    add_expense_calls: int,
    last_added_expense: Dict[str, Any] | None,
) -> str:
    text = user_message.lower()
    summary = await get_summary()
    by_category = summary.get("by_category", {})
    top = max(by_category.items(), key=lambda x: x[1]) if by_category else ("n/a", 0)
    total = float(summary.get("total", 0))
    count = int(summary.get("count", 0))

    if any(k in text for k in ["suggestion", "advice", "analy", "insight", "plan", "reduce"]):
        target_1 = round(total * 0.1, 2)
        target_2 = round(total * 0.07, 2)
        target_3 = round(total * 0.05, 2)
        return (
            f"1) Cut {top[0]} by {target_1} next month (about 10% of total). "
            f"2) Keep weekly discretionary spending under {target_2}. "
            f"3) Set an automatic savings transfer of {target_3} per week."
        )

    if any(k in text for k in ["compare", "difference", "vs", "versus"]):
        cat1, cat2 = _extract_compare_categories(text)
        if cat1 and cat2:
            v1 = float(by_category.get(cat1, 0))
            v2 = float(by_category.get(cat2, 0))
            diff = round(abs(v1 - v2), 2)
            higher = cat1 if v1 >= v2 else cat2
            return (
                f"{cat1.capitalize()}: {v1}, {cat2.capitalize()}: {v2}. "
                f"Difference is {diff}. Higher category is {higher}."
            )

    if _has_add_intent(text) and add_expense_calls > 0:
        category = str(last_added_expense.get("category", "other")) if last_added_expense else "other"
        cat_total = float(by_category.get(category, 0))
        return (
            f"Logged 1 expense. {category.capitalize()} total is now {cat_total}. "
            f"Overall total is {total} across {count} expenses."
        )

    if any(k in text for k in ["summary", "total", "spend"]):
        return f"Total spend is {total} over {count} expenses. Top category is {top[0]} at {top[1]}."

    # For other prompts, keep LLM phrasing but append grounded totals.
    return f"{model_text} Total spend is {total} across {count} expenses."


async def _fallback_response(user_message: str) -> str:
    text = user_message.lower()
    added_count = 0
    add_intent = any(
        k in text
        for k in [
            "i spent",
            "spent ",
            "paid ",
            "add expense",
            "add ",
            "log ",
            "record ",
            "bought ",
        ]
    )
    analysis_only_intent = any(k in text for k in ["suggestion", "advice", "analy", "insight"])

    # Only auto-log on clear spend/log intent to avoid false positives like
    # "give 3 suggestions".
    if add_intent:
        matches = re.findall(
            r"(?:spent|paid|add|log|record|bought)?\s*(\d+(?:\.\d+)?)\s*(?:for|on)\s*([a-zA-Z]+)",
            text,
        )
        for amount, category in matches:
            value = float(amount)
            if value <= 0:
                continue
            await add_expense(
                category=category,
                amount=value,
                date=date.today().isoformat(),
                description="Parsed by fallback",
            )
            added_count += 1

    summary = await get_summary()
    if added_count > 0:
        return (
            f"Logged {added_count} expense(s). Total: {summary.get('total', 0)} "
            f"across {summary.get('count', 0)} expenses."
        )

    if any(k in text for k in ["summary", "total", "analy", "spend", "advice", "suggestion", "insight"]):
        by_category = summary.get("by_category", {})
        top = max(by_category.items(), key=lambda x: x[1]) if by_category else ("n/a", 0)
        if analysis_only_intent:
            total = float(summary.get("total", 0))
            target_1 = round(total * 0.1, 2)
            target_2 = round(total * 0.07, 2)
            target_3 = round(total * 0.05, 2)
            return (
                f"1) Cut {top[0]} by {target_1} next month (about 10% of total). "
                f"2) Keep weekly discretionary spending under {target_2}. "
                f"3) Set an automatic savings transfer of {target_3} per week."
            )
        return (
            f"Total spend is {summary.get('total', 0)} over {summary.get('count', 0)} expenses. "
            f"Top category is {top[0]} at {top[1]}."
        )

    return (
        "I can add expenses and analyze spending. "
        "Try: 'I spent 500 on food and 200 on transport, show summary'."
    )


def _has_add_intent(text: str) -> bool:
    t = text.lower()
    return any(
        k in t
        for k in [
            "i spent",
            "spent ",
            "paid ",
            "add expense",
            "add ",
            "log ",
            "record ",
            "bought ",
        ]
    )


def _infer_category_from_text(text: str) -> str | None:
    t = text.lower()
    category_keywords = {
        "food": ["food", "lunch", "dinner", "breakfast", "snack", "restaurant"],
        "transport": ["transport", "bus", "train", "metro", "taxi", "uber", "fuel"],
        "shopping": ["shopping", "clothes", "mall", "amazon"],
        "bills": ["bill", "electricity", "rent", "internet", "utility"],
        "entertainment": ["movie", "netflix", "game", "concert"],
        "education": ["book", "course", "class", "tuition"],
        "health": ["doctor", "medicine", "hospital", "health"],
    }
    for category, words in category_keywords.items():
        if any(w in t for w in words):
            return category
    return None


def _extract_compare_categories(text: str) -> tuple[str | None, str | None]:
    categories = ["food", "transport", "shopping", "bills", "entertainment", "education", "health", "other"]
    found = [c for c in categories if re.search(rf"\b{c}\b", text)]
    if len(found) >= 2:
        return found[0], found[1]
    return None, None


async def execute_tool(
    name: str,
    args: Dict[str, Any],
    user_message: str,
    add_expense_calls: int,
) -> tuple[Any, bool]:
    if name == "add_expense":
        if not _has_add_intent(user_message):
            return {
                "error": (
                    "add_expense blocked: user did not request logging a new expense. "
                    "Use get_summary or list_expenses for analysis queries."
                )
            }, False
        if add_expense_calls >= 1:
            return {"error": "add_expense blocked: only one add_expense call is allowed per message."}, False
        inferred_category = _infer_category_from_text(user_message)
        raw_category = str(args.get("category", "")).strip().lower()
        if inferred_category:
            category = inferred_category
        elif raw_category and raw_category.isascii():
            category = raw_category
        else:
            category = "other"
        result = await add_expense(
            category,
            float(args["amount"]),
            args.get("date"),
            str(args.get("description", "Added by Hugging Face agent")),
        )
        return result, True
    if name == "list_expenses":
        return await list_expenses(), False
    if name == "get_summary":
        return await get_summary(), False
    return {"error": f"Unknown tool: {name}"}, False


if __name__ == "__main__":
    import uvicorn

    port = int(os.getenv("PORT", "8000"))
    uvicorn.run("app:app", host="0.0.0.0", port=port, reload=False)
