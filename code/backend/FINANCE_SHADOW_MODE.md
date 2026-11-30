# Finance Classifier v1.2 — Shadow mode

The XLS importer obtains visit comments in `app/services/xls_parser.py`. The v1.2 adapter now replaces the legacy extraction of `financial_balance` during `etl.py` analysis.

`financial_balance` is calculated only from v1.2 events: DEBT/INVOICE/REFUND add to the amount owed, PAYMENT/ADVANCE/WRITE_OFF/DISCOUNT subtract. The legacy extractor is never used as a fallback. Payments, profiles, ClickHouse financial data, API schemas, and frontend are otherwise unchanged.

## Enable

Unpack `finance_classifier_v1_2.zip` on the backend host, then set:

```env
FINANCE_SHADOW_ENABLED=true
FINANCE_CLASSIFIER_PATH=/opt/finance_classifier_v1_2
FINANCE_CLASSIFIER_VERSION=v1.2
FINANCE_CLASSIFIER_ENABLED=true
```

Restart the backend. To stop v1.2, set `FINANCE_CLASSIFIER_ENABLED=false`; then the existing AI result is used again.

The unique key `(source_visit_id, patient_id, SHA-256(comment))` prevents reprocessing an unchanged input. Only the digest, technical IDs, structured events and generic outcome are stored. Raw comments, medical text, names and phones are excluded from adapter logs and `events_json`.

## Checks

```powershell
Set-Location .\code\backend
python -m unittest discover -s tests -v
Set-Location ..\..\finance_classifier_v1_2
python -m unittest -v
```
