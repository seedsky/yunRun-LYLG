"""读取本人历史路线。逐条处理，保留部分成功，重复拉取使用稳定文件名。"""
import hashlib
import json
from .storage import read_json, write_json
from .records import term_list, record_rows
from .routes import label
import yun_http


def pull(store, auth, routes, limit=20):
    try:
        limit = max(1, min(200, int(limit)))
    except (ValueError, TypeError):
        raise ValueError('历史读取条数应为整数。') from None
    client = auth.client()
    terms = term_list(client)
    credentials = store.credentials()
    account=str(credentials.get('username') or store.settings().get('account_name') or '')
    origin = store.config().get('Yun', 'school_host', fallback='')
    result = {'count': 0, 'existing': 0, 'skipped': 0, 'checked': 0, 'warnings': []}
    seen = set()
    legacy_tracks = set()
    for path in (store.data/'history').glob('*.json'):
        if len(path.stem) == 64:
            continue
        try:
            document=read_json(path)
            if document.get('account','')!=account:
                continue
            task = document.get('task', {})
            rows = task.get('data', {}).get('pointsList')
            if isinstance(rows, list):
                legacy_tracks.add(json.dumps(rows, sort_keys=True))
        except (ValueError, TypeError, AttributeError):
            continue
    for term in terms:
        table = term['value']
        try:
            rows = record_rows(client, table)
        except (yun_http.YunError, ValueError):
            result['warnings'].append('部分学期列表读取失败，可稍后继续拉取。')
            return result
        for run in rows:
            record = run.get('id')
            if not isinstance(record, (str, int)) or isinstance(record, bool) or not str(record):
                result['skipped'] += 1
                continue
            identity = json.dumps([origin, account, str(table), str(record)])
            key = hashlib.sha256(identity.encode()).hexdigest()
            if key in seen:
                continue
            seen.add(key)
            target = store.data/'history'/f'{key}.json'
            if target.is_file():
                result['existing'] += 1
                continue
            result['checked'] += 1
            try:
                response = client.post_json('/run/crsReocordInfo', json.dumps({'id':record, 'tableName':table}),
                                            raise_on_business_code=True)
            except yun_http.YunError:
                result['warnings'].append('部分详情读取失败，已保留成功内容，可稍后继续拉取。')
                return result
            detail = response.get('data')
            try:
                if not isinstance(detail, dict):
                    raise ValueError('详情格式异常。')
                # 导入校验保持原样，时间、累计里程或步数回退时跳过该记录。
                with routes.geometry():
                    task, _ = routes.normalize(response)
                start=str(detail.get('recordStartTime') or run.get('endTime') or '未标时间')
                name=label(' · '.join(part for part in ('历史',account,start) if part))
                if json.dumps(task['data']['pointsList'], sort_keys=True) in legacy_tracks:
                    result['existing'] += 1
                else:
                    write_json(target, {'version':1, 'name':name, 'account':label(account)[:60] if account else '', 'task':task})
                    result['count'] += 1
            except (ValueError, TypeError, KeyError, IndexError, OverflowError) as error:
                result['skipped'] += 1
                message = ('部分记录的累计时间、里程或步数回退，已跳过。' if '非法或回退' in str(error)
                           else '部分记录缺少有效轨迹或格式异常，已跳过。')
                if message not in result['warnings']:
                    result['warnings'].append(message)
            except OSError:
                result['warnings'].append('本地文件写入失败，请检查磁盘空间和目录权限。')
                return result
            if result['count'] >= limit or result['checked'] >= 200:
                return result
    return result
