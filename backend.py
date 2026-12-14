
import os
import uuid
import operator
import threading

from typing import TypedDict, Annotated

import certifi
import psycopg

from dotenv import load_dotenv
from psycopg.rows import dict_row

from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.graph import StateGraph, START, END

from langchain_core.messages import (
    AnyMessage,
    HumanMessage,
    AIMessage,
    SystemMessage,
)

from langchain_google_genai import ChatGoogleGenerativeAI

from tools.tavily_tool import tavily_search
from tools.flight_tool import search_flights


# =====================================================
# ENVIRONMENT CONFIGURATION
# =====================================================

load_dotenv(override=True)

os.environ.setdefault("SSL_CERT_FILE", certifi.where())
os.environ.setdefault("REQUESTS_CA_BUNDLE", certifi.where())

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
DATABASE_URL = os.getenv("DATABASE_URL")

if not GEMINI_API_KEY:
    raise ValueError("GEMINI_API_KEY is missing from .env")

if not DATABASE_URL:
    raise ValueError("DATABASE_URL is missing from .env")


GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.8-flash")


def _extract_text(content) -> str:
    """Normalize string or structured content-block responses to plain text."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for block in content:
            if isinstance(block, dict) and "text" in block:
                parts.append(block["text"])
            elif isinstance(block, str):
                parts.append(block)
        return "\n".join(parts)
    return str(content)


# =====================================================
# GEMINI LLM
# =====================================================

_fallback_models = [
    m for m in ("gemini-3.5-flash-lite", "gemini-3.1-flash-lite", "gemini-3.6-flash", "gemini-3.8-flash")
    if m != GEMINI_MODEL
]

llm = ChatGoogleGenerativeAI(
    model=GEMINI_MODEL,
    google_api_key=GEMINI_API_KEY,
    temperature=0.7,
    max_retries=1,
).with_fallbacks([
    ChatGoogleGenerativeAI(
        model=model_name,
        google_api_key=GEMINI_API_KEY,
        temperature=0.7,
        max_retries=1,
    )
    for model_name in _fallback_models
])


# =====================================================
# LANGGRAPH STATE
# =====================================================

class TravelState(TypedDict):

    messages: Annotated[list[AnyMessage], operator.add]

    user_query: str

    flight_results: str

    hotel_results: str

    itinerary: str

    llm_calls: int


# =====================================================
# FLIGHT AGENT
# =====================================================

def flight_agent(state: TravelState):

    print("\n[FLIGHT AGENT] Searching for flights...")

    try:
        flight_data = search_flights(state["user_query"])

        if not flight_data:
            flight_data = "No flight information found."

    except Exception as e:
        flight_data = f"Flight search failed: {str(e)}"

    print("[FLIGHT AGENT] Flight search completed.")

    return {
        "flight_results": str(flight_data),
        "messages": [
            AIMessage(content="Flight search completed.")
        ],
    }


# =====================================================
# HOTEL AGENT
# =====================================================

def hotel_agent(state: TravelState):

    print("\n[HOTEL AGENT] Searching for hotels...")

    query = (
        "Find the best hotels, accommodation options, "
        "prices and locations for this travel request: "
        f"{state['user_query']}"
    )

    try:
        hotel_results = tavily_search(query)

        if not hotel_results:
            hotel_results = "No hotel information found."

    except Exception as e:
        hotel_results = f"Hotel search failed: {str(e)}"

    print("[HOTEL AGENT] Hotel search completed.")

    return {
        "hotel_results": str(hotel_results),
        "messages": [
            AIMessage(content="Hotel information fetched.")
        ],
    }


# =====================================================
# ITINERARY AGENT
# =====================================================

def itinerary_agent(state: TravelState):

    print("\n[ITINERARY AGENT] Generating itinerary using Gemini...")

    prompt = f"""
You are an expert travel planner.

Create a complete, practical and budget-friendly travel itinerary.

USER REQUEST:
{state['user_query']}

FLIGHT INFORMATION:
{state['flight_results']}

HOTEL INFORMATION:
{state['hotel_results']}

INSTRUCTIONS:

1. Create a day-by-day travel itinerary.
2. Include recommended tourist attractions.
3. Include suggested activities.
4. Include approximate travel time between destinations where possible.
5. Suggest restaurants and food options.
6. Consider the travel budget.
7. Recommend suitable accommodation.
8. Avoid inventing flight availability or confirmed hotel bookings.
9. Clearly distinguish estimated costs from verified prices.
10. Mention any missing information.

Make the itinerary easy to understand and follow.
"""

    response = llm.invoke([
        SystemMessage(
            content="You are an expert AI travel itinerary planner."
        ),
        HumanMessage(content=prompt),
    ])

    print("[ITINERARY AGENT] Itinerary generated.")

    return {
        "itinerary": _extract_text(response.content),
        "messages": [response],
        "llm_calls": state.get("llm_calls", 0) + 1,
    }


# =====================================================
# FINAL RESPONSE AGENT
# =====================================================

def final_agent(state: TravelState):

    print("\n[FINAL AGENT] Preparing final travel response...")

    final_prompt = f"""
You are a professional AI travel booking assistant.

Prepare a complete final travel response using the information below.

USER REQUEST:
{state['user_query']}

FLIGHT RESULTS:
{state['flight_results']}

HOTEL RESULTS:
{state['hotel_results']}

GENERATED ITINERARY:
{state['itinerary']}

FORMAT YOUR RESPONSE USING THESE SECTIONS:

1. TRIP SUMMARY
   - Destination
   - Duration (if provided)
   - Number of travelers (if provided)

2. FLIGHT INFORMATION
   - Available flight information
   - Airlines
   - Departure and arrival information
   - Prices, only if provided by the flight source

3. HOTEL SUGGESTIONS
   - Hotel names
   - Locations
   - Prices, only if available
   - Advantages

4. DAY-BY-DAY ITINERARY
   - Daily activities
   - Tourist attractions
   - Food recommendations

5. ESTIMATED BUDGET
   - Flights
   - Accommodation
   - Food
   - Transportation
   - Activities
   - Overall estimated budget

6. FINAL RECOMMENDATIONS
   - Travel tips
   - Important considerations
   - Booking suggestions

IMPORTANT RULES:

- Be clear, professional and practical.
- Never invent flight prices.
- If live flight pricing is unavailable, explicitly mention it.
- Do not claim that flights or hotels have been booked.
- Clearly identify estimated costs.
- Do not invent hotel prices or availability.
- If information is unavailable, mention that.
- Make the response useful for actual travel planning.
"""

    response = llm.invoke([
        SystemMessage(
            content="You are a professional AI travel booking assistant."
        ),
        HumanMessage(content=final_prompt),
    ])

    print("[FINAL AGENT] Final response generated.")

    return {
        "messages": [response],
        "llm_calls": state.get("llm_calls", 0) + 1,
    }


# =====================================================
# BUILD LANGGRAPH WORKFLOW
# =====================================================

graph = StateGraph(TravelState)

graph.add_node("flight_agent", flight_agent)
graph.add_node("hotel_agent", hotel_agent)
graph.add_node("itinerary_agent", itinerary_agent)
graph.add_node("final_agent", final_agent)

graph.add_edge(START, "flight_agent")
graph.add_edge("flight_agent", "hotel_agent")
graph.add_edge("hotel_agent", "itinerary_agent")
graph.add_edge("itinerary_agent", "final_agent")
graph.add_edge("final_agent", END)


# =====================================================
# LAZY POSTGRESQL INITIALIZATION
# =====================================================

_conn = None
_checkpointer = None
_travel_graph = None

_db_lock = threading.Lock()


def get_travel_graph():

    global _conn
    global _checkpointer
    global _travel_graph

    if _travel_graph is not None:
        return _travel_graph

    with _db_lock:

        # Another request may have initialized it
        # while this request was waiting for the lock.

        if _travel_graph is not None:
            return _travel_graph

        print("\n[DATABASE] Connecting to Render PostgreSQL...")

        try:

            _conn = psycopg.connect(
                DATABASE_URL,
                sslmode="require",
                connect_timeout=20,
                autocommit=True,
                row_factory=dict_row,
            )

            print("[DATABASE] PostgreSQL connected successfully!")

            _checkpointer = PostgresSaver(_conn)

            print("[DATABASE] Initializing checkpoint tables...")

            _checkpointer.setup()

            print("[DATABASE] Checkpoint tables ready.")

            _travel_graph = graph.compile(
                checkpointer=_checkpointer
            )

            print("[LANGGRAPH] Workflow compiled successfully.")

            return _travel_graph

        except Exception as e:

            if _conn is not None:

                try:
                    _conn.close()
                except Exception:
                    pass

            _conn = None
            _checkpointer = None
            _travel_graph = None

            print("[DATABASE ERROR]", str(e))

            raise RuntimeError(
                f"PostgreSQL initialization failed: {str(e)}"
            ) from e


# =====================================================
# MAIN FUNCTION FOR FASTAPI
# =====================================================

def run_travel_agent(
    user_input: str,
    thread_id: str | None = None,
):

    if not user_input or not user_input.strip():
        raise ValueError("User input cannot be empty.")

    if not thread_id:
        thread_id = f"user_{uuid.uuid4().hex}"

    config = {
        "configurable": {
            "thread_id": thread_id
        }
    }

    print("\n====================================")
    print("TRAVEL AGENT STARTED")
    print("====================================")

    print("Thread ID:", thread_id)

    # Initialize PostgreSQL and LangGraph
    # only when a travel request is submitted.

    travel_graph = get_travel_graph()

    result = travel_graph.invoke(
        {
            "messages": [
                HumanMessage(content=user_input)
            ],
            "user_query": user_input,
            "flight_results": "",
            "hotel_results": "",
            "itinerary": "",
            "llm_calls": 0,
        },
        config=config,
    )

    final_answer = _extract_text(result["messages"][-1].content)

    print("\nTRAVEL AGENT COMPLETED")
    print("Gemini LLM Calls:", result.get("llm_calls", 0))
    print("====================================")

    return {
        "thread_id": thread_id,
        "answer": final_answer,
        "flight_results": result.get("flight_results", ""),
        "hotel_results": result.get("hotel_results", ""),
        "itinerary": result.get("itinerary", ""),
        "llm_calls": result.get("llm_calls", 0),
    }


# =====================================================
# LOCAL TESTING
# =====================================================

if __name__ == "__main__":

    response = run_travel_agent(
        "Plan a 3-day trip from Chennai to Goa for 2 people."
    )

    print("\nFINAL RESPONSE:\n")
    print(response["answer"])

    print("\nTHREAD ID:")
    print(response["thread_id"])
