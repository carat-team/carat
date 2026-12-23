# Photo removal (Taiga #109)

DELETE removes the card or photo metadata and queues its object keys in `photo_deletions` in one transaction.
The API returns 204 after commit. Apply the migration before starting the updated backend. Before rolling
back, stop accepting uploads and deletes and drain the queue.

FastAPI starts one background task per backend process at startup and cancels it at shutdown.
`PhotoCleanupService` runs outside request handlers in the thread pool. It handles both card and photo
deletions, including jobs left by an earlier process. After scanning, each worker claims one due job at
a time, skipping locked rows. It stops when no jobs are ready or 10 seconds have elapsed, finishing any
in-flight deletion. A missing key counts as success. The queue persists the failure count across restarts.
By default, retries wait 5, 10, 20, 40, 80, 160 and then 320 minutes between attempts. Failures are logged
by S3 code or exception type, without exception messages, object keys or card data.

Use a dedicated bucket for each database. Each cycle also scans up to 1,000 objects under `products/`,
resuming after the last key and restarting at the beginning after a full pass or restart. The worker needs
ListBucket access to this prefix. It only queues unreferenced `products/<uuid>/<uuid>.<jpg|png|webp>`
objects older than 24 hours to allow uploads to finish. It checks references again before deleting.
Listing failures do not prevent queued deletions.

