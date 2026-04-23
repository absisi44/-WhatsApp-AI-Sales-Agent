import os
import json
from dotenv import load_dotenv
from fastapi import FastAPI, Request, BackgroundTasks, Query
from fastapi.responses import Response, PlainTextResponse

# Load environment variables before importing the graph
load_dotenv()

from app.graph import agent_app
from app.state import AgentState

app = FastAPI(title="WhatsApp AI Sales Agent")

async def process_whatsapp_message(customer_number: str, raw_message: str):
    """Background task to run the LangGraph agent."""
    print(f"DEBUG: Starting agent for {customer_number} with message: {raw_message}")
    initial_state: AgentState = {
        "customer_number": customer_number,
        "raw_message": raw_message,
        "parsed_order": None,
        "priced_order": None,
        "invoice_text": None,
        "order_logged": False,
        "error": None
    }

    try:
        # Run the graph asynchronously
        result = await agent_app.ainvoke(initial_state)
        if result.get("error"):
            print(f"DEBUG: Agent finished with error: {result['error']}")
        else:
            print(f"DEBUG: Agent finished successfully. Invoice sent to {customer_number}")
    except Exception as e:
        print(f"DEBUG: Agent crashed with exception: {repr(e)}")
        import traceback
        traceback.print_exc()

@app.get("/webhook")
async def verify_webhook(
    hub_mode: str = Query(None, alias="hub.mode"),
    hub_challenge: str = Query(None, alias="hub.challenge"),
    hub_verify_token: str = Query(None, alias="hub.verify_token")
):
    """
    Webhook verification endpoint for Meta WhatsApp.
    Meta calls this GET endpoint to verify the webhook URL.
    """
    verify_token = os.getenv("META_WEBHOOK_VERIFY_TOKEN")

    if hub_mode == "subscribe" and hub_verify_token == verify_token:
        print("DEBUG: Webhook verified successfully!")
        return PlainTextResponse(hub_challenge)
    
    print(f"DEBUG: Webhook verification failed. Received: mode={hub_mode}, token={hub_verify_token}")
    return Response(content="Forbidden", status_code=403)

@app.post("/webhook")
async def handle_webhook(
    request: Request,
    background_tasks: BackgroundTasks
):
    """
    Receives incoming WhatsApp messages from Meta.
    Returns 200 OK immediately and processes the message in the background.
    """
    try:
        # Get raw body for debugging
        body = await request.body()
        print(f"DEBUG: Raw webhook body: {body}")
        
        if not body:
            print("DEBUG: Empty webhook body received")
            return {"status": "ok"}
        
        data = await request.json()
        print(f"DEBUG: Parsed webhook data: {json.dumps(data, indent=2)}")

        # Meta sends data in a specific format
        # entry[0].changes[0].value.messages[0]
        if "entry" not in data:
            print("DEBUG: No 'entry' in data")
            return {"status": "ok"}

        for entry in data["entry"]:
            if "changes" not in entry:
                continue

            for change in entry["changes"]:
                if "value" not in change:
                    continue

                value = change["value"]

                # Check if there are messages
                if "messages" in value:
                    for message in value["messages"]:
                        # Only process text messages
                        if message.get("type") == "text":
                            customer_number = message["from"]
                            raw_message = message["text"]["body"]
                            print(f"DEBUG: Processing message from {customer_number}: {raw_message}")

                            # Trigger background task
                            background_tasks.add_task(
                                process_whatsapp_message,
                                customer_number,
                                raw_message
                            )

        return {"status": "ok"}

    except Exception as e:
        print(f"Webhook Error: {str(e)}")
        import traceback
        traceback.print_exc()
        return {"status": "ok"}

@app.get("/health")
async def health_check():
    """Health check endpoint."""
    return {"status": "ok"}

if __name__ == "__main__":
    import uvicorn
    # Start the server locally
    uvicorn.run(app, host="0.0.0.0", port=8000)

