# Databricks notebook source
# Runtime tasks use the same deployed modules and job parameter as the pipeline.
import sys
for name, default in [('stage',''), ('catalog',''), ('prefix',''),
                      ('batch','1'), ('run_id',''), ('module_path',''),
                      ('dataset',''), ('reject_count','')]:
    dbutils.widgets.text(name, default)
module_path = dbutils.widgets.get('module_path')
if not module_path.startswith('/Workspace/'):
    module_path = '/Workspace' + module_path
sys.path.insert(0, module_path)

from ecomsphere.context import Context
from ecomsphere.runtime import parse_batch, select_datasets, validate_dataset, report_rejects

c = Context(spark, dbutils, dbutils.widgets.get('catalog'),
            dbutils.widgets.get('prefix'), dbutils.widgets.get('run_id'),
            parse_batch(dbutils.widgets.get('batch')))
stage = dbutils.widgets.get('stage')
if stage == 'select':
    select_datasets(c)
elif stage == 'validate':
    validate_dataset(c, dbutils.widgets.get('dataset'))
elif stage == 'report':
    report_rejects(c, int(dbutils.widgets.get('reject_count')))
else:
    raise ValueError(f'Unknown runtime stage: {stage}')
