# Databricks notebook source
# Read parameters injected by Lakeflow Jobs. The bundle supplies the deployed module directory.
import sys
for name, default in [('stage',''),('catalog',''),('prefix',''),('batch','1'),('run_id',''),('module_path',''),('confirmation',''),('demo_fail','NO')]:
    dbutils.widgets.text(name,default)
module_path = dbutils.widgets.get('module_path')
# Use an absolute workspace path; do not rely on the notebook's serverless working directory.
if not module_path.startswith('/Workspace/'):
    module_path = '/Workspace' + module_path
sys.path.insert(0,module_path)

# Import normal Python modules from the synced workspace files (driver-side code only).
from ecomsphere.context import Context
from ecomsphere.runtime import parse_batch, publish_reject_count
from ecomsphere.setup import setup
from ecomsphere.simulate import generate_sources
from ecomsphere.ingestion import ingest
from ecomsphere.silver import process_silver
from ecomsphere.gold import model_gold
from ecomsphere.operations import reconcile, finalize, record_failure, reset

# Each task starts an independent notebook session. Persistent Delta tables and volumes carry state.
stage = dbutils.widgets.get('stage')
# Reject bad input before Context or any table write. The failure handler
# cannot create a meaningful batch audit row for a non-existent batch.
try:
    batch = parse_batch(dbutils.widgets.get('batch'))
except ValueError:
    if stage == 'failure':
        dbutils.notebook.exit('Invalid batch: no pipeline audit row created')
    raise
c = Context(spark,dbutils,dbutils.widgets.get('catalog'),dbutils.widgets.get('prefix'),dbutils.widgets.get('run_id'),batch)
# Dispatch the requested stage; let exceptions propagate so Jobs can mark failed tasks correctly.
actions = {
    'setup': setup,
    'simulate': generate_sources,
    'ingest': ingest,
    # Route the two branches to disjoint ingestion adapters.
    'ingest_relational': lambda c: ingest(c, 'DELTA'),
    'ingest_files': lambda c: ingest(c, 'JSON'),
    'silver': process_silver,
    'gold': model_gold,
    # The optional failure switch affects reconciliation only.
    'reconcile': lambda c: reconcile(c, dbutils.widgets.get('demo_fail')),
    'finalize': finalize,
    'failure': record_failure,
}
if stage == 'reset':
    reset(c,dbutils.widgets.get('confirmation'))
elif stage in actions:
    actions[stage](c)
    if stage == 'silver':
        # Publish only after Silver and its quarantine snapshot succeed.
        publish_reject_count(c)
else:
    raise ValueError(f'Unknown task stage: {stage}')
