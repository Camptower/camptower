# Security: serialize audited deletions

Lock active booking and payment rows before auditing and soft-deleting them. Batch booking deletion also locks its selected rows in a stable order. Parallel delete requests now produce one deletion audit entry per row.
