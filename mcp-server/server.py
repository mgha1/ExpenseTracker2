from __future__ import annotations

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from fastmcp import FastMCP

from storage import STORE

mcp = FastMCP("expense-mcp")
mcp_app = mcp.http_app(path="/", transport="streamable-http")


class ExpenseCreate(BaseModel):
    amount: float = Field(..., gt=0)
    category: str = Field(..., min_length=1)
    description: str = Field(..., min_length=1)
    date: str | None = None


@mcp.tool()
def add_expense(amount: float, category: str, description: str, date: str | None = None) -> dict:
    return STORE.add_expense(amount=amount, category=category, description=description, expense_date=date)


@mcp.tool()
def list_expenses() -> list[dict]:
    return STORE.list_expenses()


@mcp.tool()
def delete_expense(id: int) -> dict:
    deleted = STORE.delete_expense(id)
    if not deleted:
        return {"deleted": False, "message": f"Expense {id} not found"}
    return {"deleted": True, "expense": deleted}


@mcp.tool()
def get_summary() -> dict:
    return STORE.get_summary()


app = FastAPI(title="Expense MCP + REST Server", version="1.0.0", lifespan=mcp_app.lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "seeded_count": STORE.get_summary()["count"]}


@app.get("/expenses")
def rest_list_expenses() -> dict:
    return {"expenses": STORE.list_expenses()}


@app.post("/expenses")
def rest_add_expense(payload: ExpenseCreate) -> dict:
    expense = STORE.add_expense(
        amount=payload.amount,
        category=payload.category,
        description=payload.description,
        expense_date=payload.date,
    )
    return {"expense": expense}


@app.delete("/expenses/{expense_id}")
def rest_delete_expense(expense_id: int) -> dict:
    deleted = STORE.delete_expense(expense_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Expense not found")
    return {"deleted": True, "expense": deleted}


@app.get("/summary")
def rest_get_summary() -> dict:
    return STORE.get_summary()


app.mount("/mcp", mcp_app)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8001)
