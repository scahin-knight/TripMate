
from fastapi import FastAPI, Request, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

from pydantic import BaseModel

from backend import run_travel_agent


# =====================================================
# FASTAPI APPLICATION
# =====================================================

app = FastAPI(
    title="TripMate AI",
    description="AI-powered travel planning assistant",
    version="1.0.0",
)


# =====================================================
# STATIC FILES
# =====================================================

from pathlib import Path
from fastapi.templating import Jinja2Templates
from fastapi.staticfiles import StaticFiles

BASE_DIR = Path(__file__).resolve().parent

app.mount(
    "/static",
    StaticFiles(directory=str(BASE_DIR / "static")),
    name="static"
)

templates = Jinja2Templates(
    directory=str(BASE_DIR / "templates")
)

# =====================================================
# REQUEST MODEL
# =====================================================

class TravelRequest(BaseModel):

    message: str

    thread_id: str | None = None


# =====================================================
# HOMEPAGE
# =====================================================

@app.get("/", response_class=HTMLResponse)
async def home(request: Request):

    return templates.TemplateResponse(
        request=request,
        name="index.html",
        context={
            "request": request
        },
    )


# =====================================================
# TRAVEL AGENT API
# =====================================================

@app.post("/api/travel")
def travel(request: TravelRequest):

    try:

        if not request.message.strip():

            raise HTTPException(
                status_code=400,
                detail="Please enter your travel requirements.",
            )

        result = run_travel_agent(
            user_input=request.message,
            thread_id=request.thread_id,
        )

        return {
            "success": True,
            "thread_id": result["thread_id"],
            "answer": result["answer"],
            "flight_results": result["flight_results"],
            "hotel_results": result["hotel_results"],
            "itinerary": result["itinerary"],
            "llm_calls": result["llm_calls"],
        }

    except HTTPException:

        raise

    except Exception as e:

        print("[API ERROR]", str(e))

        raise HTTPException(
            status_code=500,
            detail=str(e),
        )


# =====================================================
# HEALTH CHECK
# =====================================================

@app.get("/health")
async def health():
    return {"status": "ok"}