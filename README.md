# WhatsApp AI Sales Agent

A production-ready FastAPI + LangGraph application that processes customer orders via WhatsApp, looks up prices from Google Sheets, calculates totals, logs orders, and sends formatted invoices back via Meta WhatsApp Business API.

## Architecture

- **FastAPI** — HTTP webhook server to receive messages from Meta WhatsApp API
- **LangGraph** — Orchestrates a 6-step order processing pipeline:
  1. Parse order (extract items & quantities using LLM)
  2. Lookup prices (fetch from Google Sheets)
  3. Calculate totals (compute line items and grand total)
  4. Log to Google Sheets (append order row)
  5. Generate invoice (format Arabic invoice text)
  6. Send WhatsApp reply (via Meta WhatsApp Business API)
- **Error handling** — If any step fails, the agent skips to sending an error message back to the customer
- **Async processing** — Returns 200 OK to Meta immediately; processes in the background

## Setup Instructions

### 1. Install Dependencies

```bash
pip install -r requirements.txt
```

### 2. Configure Google Sheets

1. **Create a Google Service Account:**
   - Go to [Google Cloud Console](https://console.cloud.google.com)
   - Create a new project
   - Enable the Google Sheets API and Google Drive API
   - Create a service account
   - Generate a JSON key file

2. **Download credentials:**
   - Download the JSON key and save it as `credentials.json` in the root folder
   - **Important:** Add `credentials.json` to `.gitignore` to avoid committing secrets

3. **Create a Google Sheet:**
   - Create a new Google Sheet
   - Name the first sheet `Sheet1` with two columns:
     - Column A: `Product` (e.g., "تيشيرت", "كاب", "بنطلون")
     - Column B: `Price` (e.g., 500, 350, 800)
   - Create a second sheet named `Orders` with columns:
     - A: Timestamp
     - B: Order ID
     - C: Customer Number
     - D: Items
     - E: Total

4. **Share the spreadsheet:**
   - Find the `client_email` in your `credentials.json`
   - Share the Google Sheet with that email address (as Editor)
   - Copy your Sheet ID (from the URL) and add it to `.env`

### 3. Configure Meta WhatsApp Business API

1. **Set up Meta Business Account:**
   - Go to [Meta for Developers](https://developers.facebook.com)
   - Create or use an existing Meta Business Account
   - Create a new app and select "Business" app type
   - Add the WhatsApp product to your app

2. **Get your WhatsApp Business Account:**
   - Go to [WhatsApp Business Dashboard](https://business.facebook.com/wa)
   - Create a WhatsApp Business Account (or use existing)
   - Verify your business phone number

3. **Get Your Credentials:**
   - **Phone Number ID:** Find in WhatsApp Settings → Phone numbers (format: 120XXXXXXXXX)
   - **Business Account ID:** Found in WhatsApp Settings → API Setup
   - **Access Token:** Generate in App Roles → Test Users or create a permanent token in your app settings
     - Requires `whatsapp_business_messaging` permission
   - **Webhook Verify Token:** Create any secure random string (e.g., use `openssl rand -hex 32`)

4. **Update `.env`:**
   ```ini
   META_PHONE_NUMBER_ID="120XXXXXXXXX"
   META_ACCESS_TOKEN="EAAxxxxx..."
   META_BUSINESS_ACCOUNT_ID="11111111111111"
   META_WEBHOOK_VERIFY_TOKEN="your_random_verify_token_here"
   ```

### 4. Configure OpenAI API

- Add your OpenAI API key to `.env`:
  ```ini
  OPENAI_API_KEY="sk-..."
  ```

### 5. Run the Server

```bash
uvicorn app.main:app --reload
```

The server will start on `http://localhost:8000`

### 6. Expose to the Web (Local Testing)

Use ngrok to expose your local port 8000 to the internet:

```bash
ngrok http 8000
```

Copy the HTTPS URL (e.g., `https://abc123def456.ngrok.io`) and configure it in Meta:

1. Go to [Meta App Dashboard](https://developers.facebook.com/apps)
2. Go to your app → WhatsApp → Configuration
3. Under "Webhook URL", set it to:
   ```
   https://<your-ngrok-url>/webhook
   ```
4. Set "Verify Token" to the value of `META_WEBHOOK_VERIFY_TOKEN` from your `.env`
5. Subscribe to webhook fields: `messages`, `message_template_status_update`, `message_deliveries`, `message_reads`
6. Save and verify

### 7. Test the Agent

1. Send a message to your Twilio WhatsApp number from your phone:
   ```
   أريد 2 تيشيرت و 1 كاب
   ```

2. The agent will:
   - Parse your order
   - Look up prices from Google Sheets
   - Calculate the total
   - Log the order
   - Send back a formatted invoice

## Project Structure

```
whatsapp-ai-agent/
├── .env                  # Environment variables (not committed)
├── credentials.json      # Google Service Account key (not committed)
├── requirements.txt
├── README.md
└── app/
    ├── __init__.py
    ├── main.py           # FastAPI app & Twilio webhook
    ├── state.py          # LangGraph state definition
    ├── nodes.py          # 6 core processing nodes
    └── graph.py          # LangGraph orchestration
```

## Environment Variables (`.env`)

```ini
OPENAI_API_KEY="sk-..."
META_PHONE_NUMBER_ID="120XXXXXXXXX"
META_ACCESS_TOKEN="EAAxxxxx..."
META_BUSINESS_ACCOUNT_ID="11111111111111"
META_WEBHOOK_VERIFY_TOKEN="your_random_verify_token_here"
GOOGLE_SHEET_ID="your-google-sheet-id-here"
```

## How It Works

### 1. **parse_order** → Extracts items and quantities
   - Input: Raw Arabic text (e.g., "أريد 2 تيشيرت و 1 كاب")
   - Output: Structured list of items with quantities
   - Uses: LLM with structured output (Pydantic)

### 2. **lookup_prices** → Fetches prices from Google Sheets
   - Input: Parsed items
   - Output: Items with unit prices
   - Uses: gspread to read from Google Sheets

### 3. **calculate_total** → Computes line totals and grand total
   - Input: Items with unit prices
   - Output: Items with line totals and grand total
   - Uses: Simple arithmetic

### 4. **log_order_to_sheet** → Appends order to Google Sheets
   - Input: Priced order
   - Output: Order ID (generated as `ORD-YYYYMMDDHHMMS`)
   - Uses: gspread to append rows

### 5. **generate_invoice** → Formats Arabic invoice
   - Input: Priced order with order ID
   - Output: Formatted invoice text
   - Uses: String formatting with Arabic text

### 6. **send_whatsapp_reply** → Sends invoice or error via Meta WhatsApp API
   - Input: Invoice text or error message
   - Output: None (sends WhatsApp message)
   - Uses: Meta Graph API to send messages

### Error Handling

If any step fails, the state contains an `error` field. The LangGraph conditional edges route directly to `send_whatsapp_reply`, which sends the error message back to the customer in Arabic.

## Deployment

For production, use one of these options:

- **Cloud Run** (Google Cloud): `gcloud run deploy whatsapp-agent --source=. --allow-unauthenticated`
- **Heroku**: Push the repo and set environment variables
- **AWS Lambda + API Gateway**: Use FastAPI with Mangum adapter
- **DigitalOcean App Platform**: Deploy directly from GitHub

## Troubleshooting

### "Google Sheets API not enabled"
- Go to Google Cloud Console → APIs & Services → Enable Google Sheets API

### "Invalid credentials"
- Ensure `credentials.json` is in the root folder
- Check that the service account email is shared on the Google Sheet

### "Meta webhook not responding"
- Make sure ngrok is running: `ngrok http 8000`
- Update the webhook URL in Meta App Dashboard to your new ngrok URL
- Check that the verify token matches `META_WEBHOOK_VERIFY_TOKEN` in `.env`
- Check FastAPI logs for errors

### "Meta messages not sending"
- Verify `META_PHONE_NUMBER_ID` and `META_ACCESS_TOKEN` are correct
- Check that the access token has `whatsapp_business_messaging` permission
- Ensure your business phone number is verified in Meta Business Manager
- Check that your message recipient has initiated contact first (Meta policy)

### Order not logging to sheet
- Verify the sheet name is exactly "Orders"
- Check that columns A–E exist with headers

## License

MIT
