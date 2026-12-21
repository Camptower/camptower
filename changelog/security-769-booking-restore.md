# Security: serialize booking restoration

Lock the deletion audit and charge rows during booking restoration. Concurrent requests now restore a deleted charge once and create one restoration audit entry.
