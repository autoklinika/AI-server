# WVC standalone retirement
WVC runs on CM5 with local history and standalone web UI. The bridge and gateway
must set AI_BRIDGE_WVC_ENABLED=false before the database retirement.
Stop WVC writers and verify the independent encrypted GlobalNAS archive by hash
and actual isolated restore, including all three table counts and final sample.
Run the Alembic upgrade to 0006_wvc_retired only with explicit verified counts
(-x retire_wvc=verified -x wvc_counts=analysis,telemetry,batches). The migration
locks and checks counts, drops only the named WVC tables without CASCADE.
Downgrade recreates empty schema; rows require the independent verified archive.
Stage K must use the updated backup, CRT recovery and retention scripts before
the migration. New sets have no WVC-specific manifest. Older sets retain their
original paired WVC and knowledge manifests and standard retention rules.
Verify shared service health, a new full backup and isolated restore. Never
delete prior shared Stage K sets manually to remove historical WVC data.
