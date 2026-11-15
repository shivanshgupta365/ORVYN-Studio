import json
import sqlite3
from sqlalchemy import text
from backend.core import DATA,DB,save,get
from backend.migrations import migrate


def test_legacy_upgrade_backs_up_and_never_changes_source_media(tmp_path):
    migrate()
    with DB.begin() as connection:connection.execute(text('DELETE FROM schema_migrations WHERE version=2'))
    source=tmp_path/'original.mp4';source.write_bytes(b'preserved original fixture')
    value={'id':'legacy-migration','created':123,'title':'Legacy film','script':'A dragon wakes.',
           'scenes':[{'id':'a','prompt':'A small dragon','reference':str(source)}]}
    save('projects',value['id'],value)
    migrate();updated=get('projects',value['id'])
    assert updated['created']==123 and updated['scenes'][0]['reference']==str(source)
    assert updated['scenes'][0]['dialogue']==[] and updated['scenes'][0]['selected_take'] is None
    receipt=json.loads((DATA/'backups/studio-v2-migration.json').read_text())
    with sqlite3.connect(DATA/'backups'/receipt['backup']) as connection:
        prior=json.loads(connection.execute('SELECT body FROM projects WHERE id=?',(value['id'],)).fetchone()[0])
    assert prior==value and source.read_bytes()==b'preserved original fixture'
    before=(DATA/'backups/studio-v2-migration.json').read_bytes();migrate()
    assert before==(DATA/'backups/studio-v2-migration.json').read_bytes()
