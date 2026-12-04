# Finance Classifier v1.2

The bundled classifier analyzes financial references in visit comments. The CRM uses its existing balance extraction by default.

Set `FINANCE_SHADOW_ENABLED=true` to record classifier results without changing the displayed balance. Set `FINANCE_CLASSIFIER_ENABLED=true` to use v1.2 as the source for `financial_balance`. These settings are independent. If the classifier fails in authoritative mode, the affected entry is marked for review and its extracted balance is set to zero.

Both settings default to false. Leave `FINANCE_CLASSIFIER_PATH` empty to use the bundled classifier. A custom installation can set an absolute path visible to the ingestion worker. Restart that worker after changing the environment.

The shadow result stores the comment digest, technical IDs and structured events. The unique key `(source_visit_id, patient_id, input_sha256)` identifies a previously classified input. Shadow rows follow deletion of the patient profile.

## Checks

From `code/backend`:

```powershell
python -m unittest discover -s tests -v
Set-Location finance_classifier_v1_2
python -m unittest -q
```
