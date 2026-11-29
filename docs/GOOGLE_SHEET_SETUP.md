# Google Sheet CRM (free) - 5 minutes

The system writes rows to a Google Sheet through a tiny Google Apps Script. No Google Cloud project, no OAuth.

1. Create a Google Sheet, name it **New Dimensional CRM**.
2. Menu **Extensions -> Apps Script**. Delete the sample code and paste:

```javascript
const TOKEN = 'change-me';   // choose a secret; put the SAME value in .env as SHEETS_TOKEN

function doPost(e) {
  try {
    const data = JSON.parse(e.postData.contents);
    if (data.token !== TOKEN) return out({ok: false, error: 'bad token'});
    const ss = SpreadsheetApp.getActiveSpreadsheet();
    const sh = ss.getSheetByName(data.tab) || ss.insertSheet(data.tab);   // one tab per service
    const keys = Object.keys(data.row);
    if (sh.getLastRow() === 0) sh.appendRow(keys);                        // header row on first use
    const header = sh.getRange(1, 1, 1, sh.getLastColumn()).getValues()[0];
    keys.forEach(k => { if (header.indexOf(k) < 0) { header.push(k); sh.getRange(1, header.length).setValue(k); } });
    sh.appendRow(header.map(h => data.row[h] !== undefined ? data.row[h] : ''));
    return out({ok: true});
  } catch (err) {
    return out({ok: false, error: String(err)});
  }
}
function out(o) { return ContentService.createTextOutput(JSON.stringify(o)).setMimeType(ContentService.MimeType.JSON); }
```

3. **Deploy -> New deployment -> type: Web app** -> Execute as: **Me** -> Who has access: **Anyone** -> Deploy -> allow permissions.
   Copy the **Web app URL** (ends with `/exec`).
4. In `.env`:
   ```
   SHEETS_WEBHOOK_URL=https://script.google.com/macros/s/XXXX/exec
   SHEETS_TOKEN=the-same-secret
   ```
5. Dashboard -> **Email -> Sheet** -> *Run with 6 SAMPLE emails*. Tabs appear in your Sheet: AC cleaning, Cleaning, Sofa and carpet cleaning (emails) and Price Enquiries, Bookings, Cancellations (WhatsApp).

Notes
- The URL + token is the only protection: keep both private. Text from emails is forced to plain text so a malicious email cannot run a spreadsheet formula.
- If the Sheet is unreachable the row is still saved locally (dashboard shows `delivery: failed`) and the automation continues.
- After editing the script you must create a **new deployment version** for changes to apply.

## Reading the 4 company mailboxes (daily)
Gmail: turn on 2-step verification, create an **App password**, and make sure IMAP is enabled. Microsoft 365: use `outlook.office365.com` (IMAP may be disabled by the admin).
`.env` (one JSON line, 4 mailboxes):
```
MAILBOXES_JSON=[{"name":"info","host":"imap.gmail.com","user":"info@company.com","password":"app-password"},{"name":"sales","host":"imap.gmail.com","user":"sales@company.com","password":"app-password"}, ...]
```
Run once a day: `python run_daily.py`. Windows Task Scheduler: Create Basic Task -> Daily 08:00 -> Start a program -> `C:\\path\\.venv\\Scripts\\python.exe` with argument `run_daily.py` and "Start in" = the project folder.
The mailboxes are read-only (mail stays unread for staff) and every email is processed once (Message-ID).
