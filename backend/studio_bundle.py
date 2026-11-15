"""Portable media and complete revision history; host paths and credentials stay local."""
import copy
import hashlib
import json
import shutil
import tempfile
import threading
import uuid
import zipfile
from pathlib import Path, PurePosixPath
from sqlalchemy import text
from .core import DATA, DB, safe_path
from .studio_document import ProjectDocument, read, commit, uid
from .studio_media import import_media


def portable_provenance(value):
    if isinstance(value,dict):
        return {key:portable_provenance(item) for key,item in value.items()
                if key.lower() not in {'access_token','refresh_token','api_key','id_token','authorization','host_id'}}
    if isinstance(value,list):return [portable_provenance(item) for item in value]
    if isinstance(value,str) and (Path(value).is_absolute() or (len(value)>2 and value[1:3] in (':\\',':/'))):
        return Path(value).name
    return value


def export_bundle(id, cancel=None, report=lambda *args:None):
    cancel=cancel or threading.Event()
    current = read('documents', id)
    with DB.connect() as connection:
        revisions = [dict(revision=row[0], label=row[1], document=json.loads(row[2]))
                     for row in connection.execute(text(
                         'SELECT revision,label,body FROM studio_history WHERE project=:id ORDER BY revision'), {'id': id})]
    # A concurrent edit can commit between reads; use one coherent historical revision.
    current=revisions[-1]['document']
    asset_ids = sorted({a for revision in revisions for a in revision['document']['asset_ids']})
    assets = []
    for asset_id in asset_ids:
        asset = read('assets', asset_id)
        path = safe_path(asset['path'])
        if not path.is_file():
            raise ValueError('Relink missing original before bundling: ' + asset['name'])
        assets.append({**asset, 'path': 'media/' + asset['id'] + path.suffix,
                       'proxy': None, 'stills': [],'provenance':portable_provenance(asset.get('provenance',{}))})
    size = sum(a['size'] for a in assets)
    if shutil.disk_usage(DATA).free < size + 1024**3:
        raise ValueError('Not enough disk space to create the portable project')
    folder = DATA / 'studio' / id / 'bundles'
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f'project-r{current["revision"]}.zip'
    temporary = target.with_suffix('.'+uuid.uuid4().hex+'.partial')
    try:
        with zipfile.ZipFile(temporary, 'w', zipfile.ZIP_STORED) as archive:
            archive.writestr('bundle.json', json.dumps({'format': 'orvyn-project', 'version': 1}))
            archive.writestr('project.json', json.dumps(current, ensure_ascii=False))
            archive.writestr('assets.json', json.dumps(assets, ensure_ascii=False))
            archive.writestr('history.json', json.dumps(revisions, ensure_ascii=False))
            for index,asset in enumerate(assets):
                report('Bundling original '+asset['name'],10+80*index/max(1,len(assets)))
                with safe_path(read('assets',asset['id'])['path']).open('rb') as source, archive.open(asset['path'],'w',force_zip64=True) as destination:
                    while chunk:=source.read(8*1024**2):
                        if cancel.is_set():raise InterruptedError('Project export cancelled')
                        destination.write(chunk)
            archive.writestr('README.txt', 'ORVYN project with original media, full revision history and provenance. Import using Open project bundle. Account credentials are never bundled.')
        if cancel.is_set():raise InterruptedError('Project export cancelled')
        temporary.replace(target)
    finally:
        temporary.unlink(missing_ok=True)
    return {'output': str(target.relative_to(DATA)), 'revisions': len(revisions), 'assets': len(assets)}


def import_bundle(source, cancel, report):
    source = Path(source).resolve()
    if not source.is_file() or source.suffix.lower() != '.zip':
        raise ValueError('Choose an ORVYN project ZIP bundle')
    with zipfile.ZipFile(source) as archive:
        entries = archive.infolist()
        names = [entry.filename for entry in entries]
        if len(entries) > 10000 or len(set(names)) != len(names):
            raise ValueError('Invalid bundle entry count or duplicate paths')
        for entry in entries:
            path = PurePosixPath(entry.filename)
            if path.is_absolute() or '..' in path.parts or '\\' in entry.filename or ':' in entry.filename:
                raise ValueError('Unsafe bundle path')
            if entry.flag_bits & 1 or (entry.external_attr >> 16) & 0o170000 == 0o120000:
                raise ValueError('Encrypted entries and symbolic links are unsupported')
        if sum(e.file_size for e in entries) * 2 + 5 * 1024**3 > shutil.disk_usage(DATA).free:
            raise ValueError('Not enough disk space to restore this bundle')

        def read_json(name):
            if archive.getinfo(name).file_size > 64 * 1024**2:
                raise ValueError('Bundle metadata exceeds the supported size')
            return json.loads(archive.read(name))

        if read_json('bundle.json') != {'format': 'orvyn-project', 'version': 1}:
            raise ValueError('Unsupported ORVYN bundle version')
        current = ProjectDocument.model_validate(read_json('project.json')).model_dump()
        assets = read_json('assets.json')
        revisions = read_json('history.json')
        if not revisions or len(revisions) > 10000:
            raise ValueError('Invalid project history')
        for revision in revisions:
            parsed = ProjectDocument.model_validate(revision['document'])
            if parsed.id != current['id'] or parsed.revision != revision['revision']:
                raise ValueError('Inconsistent project history')
            revision['document']=parsed.model_dump()
        if revisions[-1]['document'] != current:
            raise ValueError('Current document does not match bundled history')
        asset_map = {}
        with tempfile.TemporaryDirectory(prefix='bundle-', dir=DATA) as temporary:
            for asset in assets:
                name = asset['path']
                if not name.startswith('media/') or name not in names or asset['id'] in asset_map:
                    raise ValueError('Invalid bundled media reference')
                extracted = Path(temporary) / (uid() + PurePosixPath(name).suffix)
                checksum = hashlib.sha256()
                with archive.open(name) as src, extracted.open('wb') as dst:
                    while chunk := src.read(8 * 1024**2):
                        if cancel.is_set():
                            raise InterruptedError('Project import cancelled')
                        checksum.update(chunk)
                        dst.write(chunk)
                if checksum.hexdigest() != asset['sha256'] or extracted.stat().st_size != asset['size']:
                    raise ValueError('Bundled media checksum mismatch: ' + asset['name'])
                imported = import_media(extracted, cancel, report, {'kind': 'portable_project', 'source_provenance': asset.get('provenance', {})})
                # Retain analysis while paths and probes come from the new managed original.
                from .studio_document import put
                # Shared bytes may be deduplicated, but bundle metadata must never
                # overwrite another project's library record.
                imported=copy.deepcopy(imported)
                imported.update(id=uid(), name=asset['name'], original_name=asset['original_name'], transcript=asset.get('transcript', []), scenes=asset.get('scenes', []), provenance={'kind':'portable_project','source_provenance':portable_provenance(asset.get('provenance',{}))})
                put('assets', imported)
                asset_map[asset['id']] = imported['id']
        project_id = uid()
        rewritten = []
        for revision in revisions:
            document = copy.deepcopy(revision['document'])
            document.update(id=project_id, provider='local')
            document['asset_ids'] = [asset_map[a] for a in document['asset_ids']]
            for track in document['timeline']['tracks']:
                for clip in track['clips']:
                    if clip.get('asset_id'):
                        clip['asset_id'] = asset_map[clip['asset_id']]
            from .studio_document import validate_assets
            validate_assets(ProjectDocument.model_validate(document))
            rewritten.append((document, revision['label']))
        # No project appears until every revision and every original has verified successfully.
        with DB.begin() as connection:
            connection.execute(text('BEGIN IMMEDIATE'))
            for index, (document, label) in enumerate(rewritten):
                document['revision'] = index
                body = json.dumps(document)
                connection.execute(text('INSERT OR REPLACE INTO studio_history VALUES (:id,:revision,:body,:label)'),
                                   {'id': project_id, 'revision': index, 'body': body, 'label': label})
            connection.execute(text('INSERT INTO studio_documents VALUES (:id,:body)'), {'id': project_id, 'body': body})
        from .core import write_json
        (DATA / 'studio' / project_id).mkdir(parents=True,exist_ok=True)
        write_json(DATA / 'studio' / project_id / 'project.json', document)
        return document
