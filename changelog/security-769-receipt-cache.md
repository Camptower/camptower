# Security: private expense receipts

Expense receipt responses now use `Cache-Control: private, no-store` for editors and kiosk users. This prevents browser and intermediary caches from retaining these private downloads after the authorized session ends.
