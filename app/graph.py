from langgraph.graph import StateGraph, END
from app.state import AgentState
from app.nodes import (
    parse_order,
    lookup_prices,
    calculate_total,
    log_order_to_sheet,
    generate_invoice,
    send_whatsapp_reply
)

# 1. Initialize Graph
workflow = StateGraph(AgentState)

# 2. Add Nodes
workflow.add_node("parse_order", parse_order)
workflow.add_node("lookup_prices", lookup_prices)
workflow.add_node("calculate_total", calculate_total)
workflow.add_node("log_order_to_sheet", log_order_to_sheet)
workflow.add_node("generate_invoice", generate_invoice)
workflow.add_node("send_whatsapp_reply", send_whatsapp_reply)

# 3. Define Conditional Logic for Error Handling
def check_for_errors(state: AgentState) -> str:
    """If an error exists in the state, skip directly to sending the reply."""
    if state.get("error"):
        return "error"
    return "continue"

# 4. Define Edges
workflow.set_entry_point("parse_order")

workflow.add_conditional_edges(
    "parse_order",
    check_for_errors,
    {"error": "send_whatsapp_reply", "continue": "lookup_prices"}
)

workflow.add_conditional_edges(
    "lookup_prices",
    check_for_errors,
    {"error": "send_whatsapp_reply", "continue": "calculate_total"}
)

workflow.add_conditional_edges(
    "calculate_total",
    check_for_errors,
    {"error": "send_whatsapp_reply", "continue": "log_order_to_sheet"}
)

workflow.add_edge("log_order_to_sheet", "generate_invoice")
workflow.add_edge("generate_invoice", "send_whatsapp_reply")
workflow.add_edge("send_whatsapp_reply", END)

# 5. Compile the Graph
agent_app = workflow.compile()
