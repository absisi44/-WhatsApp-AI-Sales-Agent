import os
import json
import requests
from datetime import datetime
from typing import Any, cast
import gspread
from google.oauth2.service_account import Credentials
from langchain_openai import ChatOpenAI
from langchain_core.prompts import PromptTemplate
from pydantic import BaseModel, Field

from app.state import AgentState

# --- 1. LLM Setup (Structured Output) ---
# Using gpt-4o-mini as it's more cost-effective and often has higher quota limits
llm = ChatOpenAI(model="gpt-4o-mini", temperature=0)
MOCK_MODE = os.getenv("MOCK_MODE", "false").lower() == "true"

class OrderItem(BaseModel):
    name: str = Field(description="The name of the product in Arabic")
    qty: int = Field(description="The quantity ordered")

class ParsedOrder(BaseModel):
    items: list[OrderItem]

# --- 2. Google Sheets Setup ---
def get_gspread_client():
    scopes = ['https://www.googleapis.com/auth/spreadsheets', 'https://www.googleapis.com/auth/drive']
    creds_file = 'service_account.json'
    
    if not os.path.exists(creds_file):
        raise FileNotFoundError(f"Service account file '{creds_file}' not found in the root directory.")
        
    try:
        credentials = Credentials.from_service_account_file(creds_file, scopes=scopes)
        return gspread.authorize(credentials)
    except PermissionError:
        raise PermissionError(f"Permission denied when trying to read '{creds_file}'. Please check file permissions.")
    except Exception as e:
        raise Exception(f"Failed to load credentials: {repr(e)}")

# --- 3. Node Functions ---

async def parse_order(state: AgentState) -> dict:
    """Extracts items and quantities, or handles greetings."""
    try:
        # Check for greeting
        greetings = ["السلام عليكم", "مرحبا", "هلا", "سلام", "هاي"]
        if any(greet in state["raw_message"].lower() for greet in greetings) and len(state["raw_message"]) < 20:
            welcome_msg = (
                "وعليكم السلام ورحمة الله، حبابك عشرة في حاجات مارت! 🇸🇩\n\n"
                "إليك قائمة منتجاتنا المتوفرة اليوم:\n"
                "• تيشيرت: 500 ج.س\n"
                "• كاب: 350 ج.س\n"
                "• بنطلون: 1000 ج.س\n"
                "• بنطلون جينز: 1200 ج.س\n"
                "• بنطلون قماش: 1000 ج.س\n"
                "• شنطة ظهر: 1500 ج.س\n"
                "• قميص: 800 ج.س\n"
                "• فستان: 2500 ج.س\n"
                "• حذاء رياضي: 2000 ج.س\n"
                "• ساعة يد: 1800 ج.س\n"
                "• نظارة شمسية: 1000 ج.س\n"
                "• حزام جلدي: 600 ج.س\n"
                "• محفظة: 500 ج.س\n"
                "• طرحة (حجاب): 700 ج.س\n"
                "• عطر: 1500 ج.س\n"
                "• جوارب: 200 ج.س\n"
                "• بلوفر: 1800 ج.س\n"
                "• شورت: 700 ج.س\n"
                "• قبعة شتوية: 400 ج.س\n"
                "• ربطة عنق: 500 ج.س\n"
                "• بدلة رسمية: 5000 ج.س\n\n"
                "ماذا تريد؟"
            )
            return {"error": welcome_msg} # Using error field to skip to reply node with this text

        if MOCK_MODE:
            # Simple mock parsing for testing
            return {"parsed_order": {"items": [{"name": "تيشيرت", "qty": 2}, {"name": "كاب", "qty": 1}]}}

        structured_llm = llm.with_structured_output(ParsedOrder)
        prompt = PromptTemplate.from_template(
            "You are the sales agent for HagatMart (حاجات مارت). "
            "Extract the order items and quantities from this text: {message}. "
            "Note: The customer might use Sudanese Arabic or slang (e.g., 'داير' means want, 'واحد' means 1). "
            "Map slang item names to their standard catalog names if obvious."
        )
        chain = prompt | structured_llm
        result = await chain.ainvoke({"message": state["raw_message"]})

        return {"parsed_order": {"items": [item.model_dump() for item in result.items]}} # type: ignore
    except Exception as e:
        return {"error": f"عذراً، لم أتمكن من فهم طلبك. يرجى كتابته بوضوح. (Error: {str(e)})"}

async def lookup_prices(state: AgentState) -> dict:
    """Fetches unit prices from the product catalog in Google Sheets."""
    if state.get("error") or not state.get("parsed_order"):
        return {}

    try:
        parsed_order = cast(dict[str, Any], state["parsed_order"])

        sheet_id = os.getenv("GOOGLE_SHEET_ID")
        if not sheet_id:
            return {"error": "عذراً، لم يتم تكوين معرف الجدول. يرجى التحقق من متغيرات البيئة."}

        try:
            client = get_gspread_client()
            sheet = client.open_by_key(sheet_id).sheet1
            records = list(sheet.get_all_records())  # type: ignore[misc]
            
            if not records:
                # Fallback catalog for demo purposes if sheet is empty
                catalog = {
                    "تيشيرت": 500, "كاب": 350, "بنطلون": 1000,
                    "بنطلون جينز": 1200, "بنطلون قماش": 1000,
                    "شنطة ظهر": 1500, "قميص": 800, "فستان": 2500, "حذاء رياضي": 2000,
                    "ساعة يد": 1800, "نظارة شمسية": 1000, "حزام جلدي": 600, "محفظة": 500,
                    "طرحة (حجاب)": 700, "عطر": 1500, "جوارب": 200, "بلوفر": 1800,
                    "شورت": 700, "قبعة شتوية": 400, "ربطة عنق": 500, "بدلة رسمية": 5000
                }
            else:
                # Check for required headers
                first_row = records[0]
                if 'Product' not in first_row or 'Price' not in first_row:
                    return {"error": "تنسيق الجدول غير صحيح. يجب أن يحتوي الجدول على أعمدة باسم 'Product' و 'Price'."}
                
                catalog = {str(row['Product']).strip(): float(row['Price']) for row in records}
        except gspread.exceptions.WorksheetNotFound:
            return {"error": "لم يتم العثور على ورقة العمل الأولى في الجدول."}
        except Exception as e:
            import traceback
            traceback.print_exc()
            return {"error": f"خطأ في الوصول إلى جدول البيانات: {repr(e)}"}

        items = parsed_order["items"]
        priced_items = []

        for item in items:
            name = item["name"].strip()
            # 1. Try exact match
            if name in catalog:
                priced_items.append({
                    "name": name,
                    "qty": item["qty"],
                    "unit_price": catalog[name]
                })
            # 2. Try partial match (if user says 'Pants' and we have 'Jeans Pants')
            else:
                found = False
                for cat_name in catalog:
                    if name in cat_name or cat_name in name:
                        priced_items.append({
                            "name": cat_name,
                            "qty": item["qty"],
                            "unit_price": catalog[cat_name]
                        })
                        found = True
                        break
                
                if not found:
                    return {"error": f"عذراً، المنتج '{name}' غير متوفر في الكتالوج."}

        return {"priced_order": {"items": priced_items}}
    except Exception as e:
        return {"error": f"حدث خطأ أثناء البحث عن الأسعار: {str(e)}"}

async def calculate_total(state: AgentState) -> dict:
    """Computes line totals and grand total."""
    if state.get("error") or not state.get("priced_order"):
        return {}

    try:
        priced_order = cast(dict[str, Any], state["priced_order"])

        items = priced_order["items"]
        line_items = []
        grand_total = 0.0

        for item in items:
            line_total = item["qty"] * item["unit_price"]
            grand_total += line_total
            line_items.append({
                **item,
                "line_total": line_total
            })

        return {"priced_order": {"items": line_items, "total": grand_total}}
    except Exception as e:
        return {"error": f"حدث خطأ أثناء الحساب: {str(e)}"}

async def log_order_to_sheet(state: AgentState) -> dict:
    """Appends a new row to Google Sheets (Sheet2) with order details."""
    if state.get("error") or not state.get("priced_order"):
        return {}

    try:
        priced_order = cast(dict[str, Any], state["priced_order"])

        sheet_id = os.getenv("GOOGLE_SHEET_ID")
        if not sheet_id:
            print("GOOGLE_SHEET_ID not configured")
            return {"order_logged": False}

        order_id = f"ORD-{datetime.now().strftime('%Y%m%d%H%M%S')}"

        try:
            client = get_gspread_client()
            order_sheet = client.open_by_key(sheet_id).worksheet("Orders")
        except gspread.exceptions.WorksheetNotFound:
            print("Error: Worksheet 'Orders' not found. Please create it.")
            new_priced_order = priced_order.copy()
            new_priced_order["order_id"] = order_id
            return {"order_logged": False, "priced_order": new_priced_order}
        
        order_data = priced_order
        items_str = ", ".join([f"{item['qty']}x {item['name']}" for item in order_data["items"]])
        
        # Get all values to find the real end of the data
        all_values = order_sheet.get_all_values()
        
        # Find the first row that is actually empty (no text in any column)
        # We start looking from row 6 to avoid the header/title area
        next_row = 6
        for i, row_data in enumerate(all_values[5:], start=5):
            if any(cell.strip() for cell in row_data):
                next_row = i + 2
            else:
                next_row = i + 1
                break
        
        # Insert row at the end of the current data
        order_sheet.insert_row([
            datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
            order_id,
            state["customer_number"],
            items_str,
            order_data["total"]
        ], index=next_row)

        # Return updates
        new_priced_order = priced_order.copy()
        new_priced_order["order_id"] = order_id
        return {"order_logged": True, "priced_order": new_priced_order}
    except Exception as e:
        # Generate a fallback order_id if logging fails
        fallback_id = f"ORD-{datetime.now().strftime('%Y%m%d%H%M%S')}"
        print(f"Sheet Logging Error: {repr(e)}")
        
        new_priced_order = priced_order.copy() if priced_order else {}
        new_priced_order["order_id"] = fallback_id
        return {"order_logged": False, "priced_order": new_priced_order}

async def generate_invoice(state: AgentState) -> dict:
    """Formats a clean Arabic invoice as a string."""
    if state.get("error") or not state.get("priced_order"):
        return {}

    try:
        priced_order = cast(dict[str, Any], state["priced_order"])

        order = priced_order
        lines = ["🧾 فاتورة طلبك من حاجات مارت", "---"]

        for item in order["items"]:
            formatted_price = f"{item['line_total']:,.0f}"
            lines.append(f"{item['qty']}x {item['name']} = {formatted_price} ج.س")

        lines.append("─────────────────")
        lines.append(f"الإجمالي: {order['total']:,.0f} ج.س")
        lines.append("")
        lines.append("شكراً لتسوقك معنا! 🙏")
        
        order_id = order.get("order_id", f"{sum(int(c) for c in order.get('order_id', '0') if c.isdigit())}"[:6])
        if len(order_id) < 6:
            import random
            order_id = str(random.randint(100000, 999999))
            
        lines.append(f"رقم الطلب: ORD-{order_id}")
        lines.append("---")

        invoice_text = "\n".join(lines)
        return {"invoice_text": invoice_text}
    except Exception as e:
        return {"error": f"حدث خطأ أثناء إصدار الفاتورة: {str(e)}"}

async def send_whatsapp_reply(state: AgentState) -> dict:
    """Sends the invoice or error back to the customer via Meta WhatsApp API."""
    phone_number_id = os.getenv("META_PHONE_NUMBER_ID")
    access_token = os.getenv("META_ACCESS_TOKEN")

    # Determine what message to send
    message_body = state.get("error") or state.get("invoice_text")

    # Meta API endpoint
    url = f"https://graph.facebook.com/v18.0/{phone_number_id}/messages"

    headers = {
        "Authorization": f"Bearer {access_token}",
        "Content-Type": "application/json",
    }

    # Extract phone number (remove 'whatsapp:' prefix if present)
    recipient_phone = state["customer_number"]
    if recipient_phone.startswith("whatsapp:"):
        recipient_phone = recipient_phone.replace("whatsapp:", "")

    payload = {
        "messaging_product": "whatsapp",
        "to": recipient_phone,
        "type": "text",
        "text": {
            "body": message_body
        }
    }

    if MOCK_MODE:
        print(f"MOCK: Sending WhatsApp message to {recipient_phone}:")
        print(f"MOCK: Message Content:\n{message_body}")
        return {}

    try:
        response = requests.post(url, json=payload, headers=headers)
        if response.status_code not in [200, 201]:
            print(f"Meta WhatsApp API Error: {response.status_code} - {response.text}")
        return {}
    except Exception as e:
        print(f"Meta WhatsApp API Error: {str(e)}")
        return {}
