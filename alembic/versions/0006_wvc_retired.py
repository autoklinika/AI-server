"""Retire standalone WVC storage (export and verify existing rows first)."""
from pathlib import Path
import runpy

from alembic import context, op
import sqlalchemy as sa

revision = "0006_wvc_retired"
down_revision = "0005_crt_projection"
branch_labels = None
depends_on = None

TABLES = ("ventilation_analysis_runs", "ventilation_telemetry_raw", "ventilation_ingest_batches")


def upgrade():
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        bind.execute(sa.text("SET LOCAL lock_timeout = '5s'"))
        bind.execute(sa.text("LOCK TABLE " + ", ".join(TABLES) + " IN ACCESS EXCLUSIVE MODE"))
    counts = [bind.scalar(sa.text(f"SELECT count(*) FROM {table}")) for table in TABLES]
    if any(counts):
        args = context.get_x_argument(as_dictionary=True)
        if args.get("retire_wvc") != "verified":
            raise RuntimeError("WVC contains data; verify the independent archive before retirement")
        expected = args.get("wvc_counts")
        if expected != ",".join(str(count) for count in counts):
            raise RuntimeError("WVC row counts differ from the verified export")
    for table in TABLES:
        op.drop_table(table)


def downgrade():
    # Recreate the historical schema; recover rows separately from the verified archive.
    for filename in ("0001_ventilation_ingest.py", "0002_ventilation_analysis.py"):
        runpy.run_path(str(Path(__file__).with_name(filename)))["upgrade"]()
