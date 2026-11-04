"""FastAPI application routes."""

from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse
from app.api.schemas import AskRequest, AskResponse
from app.core.question_processor import QuestionProcessor

router = APIRouter()
_processor: QuestionProcessor | None = None


def get_processor() -> QuestionProcessor:
    global _processor
    if _processor is None:
        _processor = QuestionProcessor()
    return _processor


@router.post("/ask", response_model=AskResponse)
async def ask(request: AskRequest) -> AskResponse:
    """Main endpoint: accepts a question and returns a verified data-backed answer."""
    processor = get_processor()
    try:
        response = processor.process(request.question)
        return response
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.get("/health")
async def health():
    """Health check endpoint."""
    from app.data.database import DatabaseManager
    try:
        db = DatabaseManager(read_only=True)
        counts = db.get_table_counts()
        return {"status": "ok", "deals": counts.get("deals", 0)}
    except Exception as exc:
        return JSONResponse(status_code=503, content={"status": "error", "detail": str(exc)})


@router.get("/stats")
async def stats():
    """Returns basic dataset statistics."""
    from app.data.database import DatabaseManager
    db = DatabaseManager(read_only=True)
    counts = db.get_table_counts()

    cols, rows = db.execute_query("""
        SELECT deal_year, COUNT(*) as cnt
        FROM deals GROUP BY deal_year ORDER BY deal_year
    """)
    by_year = {str(r[0]): r[1] for r in rows}
    return {"table_counts": counts, "deals_by_year": by_year}
