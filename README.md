# jimi-campus-cafe
Serverless Campus Café Order Tracking System using Microsoft Azure

## Disaster Recovery Validation

A disaster recovery restore test was performed using the backup stored in the separate Canada East disaster recovery storage account.

Validation results:
- Backup records: 12
- Restored records: 12
- All order IDs matched: Yes
- All restored records verified: Yes

The restore was tested using the separate `CafeOrdersDRTest` table. The production orders table was not modified.

## Customer Data Retention

A 30-day customer data retention process is implemented.

The scheduled purge function removes customer names and email addresses from orders older than 30 days while preserving order information.

Automated test coverage verifies that:
- Customer information is removed from old orders.
- Recent orders are not modified.
- Other order details are preserved.

