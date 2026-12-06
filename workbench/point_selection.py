"""当前账号、任务的本地点位计划。编号用于显示，坐标摘要用于稳定识别。"""
import hashlib
import json
import math
import secrets
from .storage import read_json, write_json


def fingerprint(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, allow_nan=False).encode()).hexdigest()


def distance(a, b):
    lon1, lat1, lon2, lat2 = map(math.radians, [*a, *b])
    h = math.sin((lat2-lat1)/2)**2 + math.cos(lat1)*math.cos(lat2)*math.sin((lon2-lon1)/2)**2
    return 6371000 * 2 * math.asin(min(1, math.sqrt(h)))


def plan(store, task, points, *, identity=None):
    if identity is None:
        cache = read_json(store.data/'rules.json', {})
        config = store.config()
        identity = [config.get('Yun', 'school_host', fallback=''), cache.get('account', ''),
                    str(task.get('schoolId', '')), str(task.get('campusId', '')), str(task.get('id', ''))]
    scope = fingerprint(identity)
    geometry = fingerprint([scope, points])
    items = []
    duplicates = {}
    for index, point in enumerate(points):
        # 顺序调整时仍使用原坐标辨认点位，重复坐标保留编号以免悄悄合并学校数据。
        coordinate = tuple(point)
        occurrence = duplicates.get(coordinate, 0)
        duplicates[coordinate] = occurrence+1
        key = fingerprint([point, occurrence])[:24]
        nearest = min((distance(point, p) for i, p in enumerate(points) if i != index), default=None) if len(points) <= 300 else None
        items.append({'id': key, 'number': index+1, 'point': point,
                      'nearest_m': round(nearest) if nearest is not None else None})
    saved = read_json(store.data/'point-plans'/f'{scope}.json', {})
    current = saved.get('geometry', saved.get('revision')) == geometry
    revision = fingerprint([geometry, saved.get('version', '') if current else ''])
    ids = saved.get('ids', []) if current else [item['id'] for item in items]
    selected = set(ids)
    return {'revision': revision, 'items': items, 'ids': [p['id'] for p in items if p['id'] in selected],
            'reset': bool(saved) and not current, 'scope': scope, 'geometry': geometry}


def save(store, task, points, revision, ids, *, identity=None):
    current = plan(store, task, points, identity=identity)
    if not isinstance(revision, str) or revision != current['revision']:
        raise ValueError('账号、任务或学校点位已变化，请刷新后重新选择。')
    if (not isinstance(ids, list) or any(not isinstance(key, str) for key in ids)
            or len(set(ids)) != len(ids) or set(ids)-{item['id'] for item in current['items']}):
        raise ValueError('请选择当前任务列表中的打卡点。')
    write_json(store.data/'point-plans'/f'{current["scope"]}.json',
               {'geometry': current['geometry'], 'version': secrets.token_hex(16), 'ids': ids})
    return plan(store, task, points, identity=identity)
