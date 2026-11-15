"""Idempotent upgrades with a coherent SQLite backup before changing user documents."""
import json
import sqlite3
import time
from filelock import FileLock
from sqlalchemy import text
from .core import DATA,DB,Project,write_json


def migrate():
    with FileLock(str(DATA/'migration.lock')):
        with DB.begin() as connection:
            connection.execute(text('CREATE TABLE IF NOT EXISTS schema_migrations (version INTEGER PRIMARY KEY, applied REAL NOT NULL)'))
            if connection.execute(text('SELECT version FROM schema_migrations WHERE version=2')).first():return
            rows=list(connection.execute(text('SELECT id,body FROM projects')))
        folder=DATA/'backups';folder.mkdir(exist_ok=True)
        backup=folder/f'pre-studio-v2-{time.time_ns()}.sqlite'
        with sqlite3.connect(DATA/'orvyn.db') as source,sqlite3.connect(backup) as destination:source.backup(destination)
        migrated=[];rejected=[]
        for id,body in rows:
            original=json.loads(body)
            try:
                normalized=Project.model_validate({'motion_timing':'legacy_fit',**{k:v for k,v in original.items() if k not in ('id','created')}}).model_dump()
                migrated.append((id,{**original,**normalized}))
            except ValueError as error:rejected.append({'project':id,'reason':str(error)})
        with DB.begin() as connection:
            for id,value in migrated:
                connection.execute(text('UPDATE projects SET body=:body WHERE id=:id'),{'id':id,'body':json.dumps(value)})
            connection.execute(text('INSERT INTO schema_migrations VALUES (2,:time)'),{'time':time.time()})
        write_json(folder/'studio-v2-migration.json',{'version':2,'backup':backup.name,'migrated':[id for id,_ in migrated],'unchanged_requires_review':rejected,'source_media_modified':False})
