"""Copy personal projects into an installed engine, preserving the source as a backup."""
import argparse,json,shutil,sqlite3,time
from pathlib import Path


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--source',required=True);parser.add_argument('--target',required=True);args=parser.parse_args()
    source=Path(args.source).resolve();target=Path(args.target).resolve()
    if not (source/'data/orvyn.db').is_file() or not (target/'backend/main.py').is_file():raise ValueError('Source workspace or installed engine is missing')
    if source==target or source in target.parents or target in source.parents:raise ValueError('Use separate workspace and installation directories')
    destination=target/'data';destination.mkdir(exist_ok=True)
    if (destination/'orvyn.db').exists():
        with sqlite3.connect(destination/'orvyn.db') as db:
            count=0
            for table in ('projects','studio_documents'):
                if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",(table,)).fetchone():count+=db.execute(f'SELECT count(*) FROM {table}').fetchone()[0]
            if count:raise ValueError('Installed engine already has personal projects. Use portable bundles to merge safely.')
    excluded={'orvyn.db','orvyn.db-wal','orvyn.db-shm','host-id.json','backend.log','comfy.log','editor-assistant.log'}
    shutil.copytree(source/'data',destination,dirs_exist_ok=True,
                    ignore=lambda directory,names:[n for n in names if n in excluded or n.endswith(('.dpapi','.lock','.tmp'))])
    with sqlite3.connect(source/'data/orvyn.db') as old,sqlite3.connect(destination/'orvyn.db') as new:old.backup(new)
    def relocate(value):
        if isinstance(value,dict):return {k:relocate(v) for k,v in value.items()}
        if isinstance(value,list):return [relocate(v) for v in value]
        if isinstance(value,str):
            for root,replacement in ((str(source),str(target)),(source.as_posix(),target.as_posix()),(source.as_uri(),target.as_uri())):
                if value==root or value.startswith(root+'\\') or value.startswith(root+'/'):return replacement+value[len(root):]
        return value
    tables=['projects','jobs','studio_documents','studio_assets','studio_proposals','studio_library','studio_history']
    with sqlite3.connect(destination/'orvyn.db') as db:
        for table in tables:
            exists=db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",(table,)).fetchone()
            if not exists:continue
            for rowid,body in list(db.execute(f'SELECT rowid,body FROM {table}')):
                db.execute(f'UPDATE {table} SET body=? WHERE rowid=?',(json.dumps(relocate(json.loads(body))),rowid))
    for path in destination.rglob('*'):
        if path.suffix.lower() not in ('.json','.otio'):continue
        try:
            original=json.loads(path.read_text(encoding='utf-8'));updated=relocate(original)
            if updated!=original:path.write_text(json.dumps(updated,indent=2),encoding='utf-8')
        except (UnicodeError,json.JSONDecodeError):continue
    report={'source_preserved':True,'credentials_copied':False,'source':str(source),'installed_engine':str(target),'time':time.time()}
    (destination/'workspace-migration.json').write_text(json.dumps(report,indent=2))
    print(json.dumps(report),flush=True)


if __name__=='__main__':main()
