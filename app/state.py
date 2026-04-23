from typing import TypedDict, List, Dict, Any, Optional

class AgentState(TypedDict):
    customer_number: str
    raw_message: str
    parsed_order: Optional[Dict[str, Any]]
    priced_order: Optional[Dict[str, Any]]
    invoice_text: Optional[str]
    order_logged: bool
    error: Optional[str]
