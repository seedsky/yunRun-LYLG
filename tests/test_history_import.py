"""复现中途坏记录导致整批失败，并核对重试不重复保存。"""
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import yun_http
from workbench.history_import import pull
from workbench.routes import Routes
from workbench.storage import Store


class HistoryImportTests(unittest.TestCase):
    def setUp(self):
        directory=tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.store=Store(Path(directory.name))
        self.routes=Routes(self.store)
        self.calls=[]
        self.fail=False
        self.auth=SimpleNamespace(client=lambda:self,authenticated=True)
        guard=patch('requests.sessions.Session.request',side_effect=AssertionError('No network'))
        guard.start()
        self.addCleanup(guard.stop)

    def post_json(self,path,body='',**kwargs):
        self.calls.append(path)
        if path.endswith('listXnYearXqByStudentId'):
            return {'data':[{'value':'fixture-term','key':'测试学期'}]}
        if path.endswith('crsReocordInfoList'):
            return {'data':{'rank':[{'rankList':[{'id':key} for key in ('a','bad','empty','b')]}]}}
        record=json.loads(body)['id']
        if self.fail and record=='b':
            raise yun_http.HttpStatusException(503,'https://fixture.invalid/run/crsReocordInfo')
        points=[{'point':f'112.{index+1},34.0','runTime':str(index*60),
                 'runMileage':str(index*50),'runStep':str(index*70)} for index in range(3)]
        if record=='bad':points[-1]['runMileage']='20'
        if record=='empty':points=[]
        if record=='b':points[-1]['runTime']='130'
        return {'data':{'pointsList':points,'studentName':'private name','token':'private token'}}

    def test_bad_records_do_not_stop_successful_import_or_duplicate_on_retry(self):
        result=pull(self.store,self.auth,self.routes)
        self.assertEqual((result['count'],result['skipped']),(2,2))
        self.assertTrue(any('回退' in msg for msg in result['warnings']))
        second=pull(self.store,self.auth,self.routes)
        self.assertEqual((second['count'],second['existing'],second['skipped']),(0,2,2))
        files=list((self.store.data/'history').glob('*.json'))
        self.assertEqual(len(files),2)
        for file in files:
            self.assertNotIn('private',file.read_text(encoding='utf-8'))
        self.assertTrue(set(self.calls)<={'/run/listXnYearXqByStudentId','/run/crsReocordInfoList','/run/crsReocordInfo'})

    def test_partial_network_failure_and_legacy_import(self):
        self.fail=True
        self.assertEqual(pull(self.store,self.auth,self.routes)['count'],1)
        self.fail=False
        result=pull(self.store,self.auth,self.routes,limit=1)
        self.assertEqual((result['count'],result['existing'],result['skipped']),(1,1,2))
        files=list((self.store.data/'history').glob('*.json'))
        for index,file in enumerate(files):
            file.rename(file.with_name(f'legacy{index}.json'))
        again=pull(self.store,self.auth,self.routes)
        self.assertEqual((again['count'],again['existing']),(0,2))

    def test_v2_history_keeps_source_account_when_switching(self):
        self.store.save_credentials({'username':'FIXTURE-A','token':'fictional-a'})
        first=pull(self.store,self.auth,self.routes)
        self.assertEqual(first['count'],2)
        files=list((self.store.data/'history').glob('*.json'))
        for index,file in enumerate(files):
            file.rename(file.with_name(f'legacy-a-{index}.json'))
        self.assertEqual(pull(self.store,self.auth,self.routes)['existing'],2)
        self.store.save_credentials({'username':'FIXTURE-B','token':'fictional-b'})
        self.assertEqual(pull(self.store,self.auth,self.routes)['count'],2)
        rows=self.routes.public_sources()
        self.assertEqual({r['account'] for r in rows},{'FIXTURE-A','FIXTURE-B'})
        self.assertEqual(len(self.store.accounts()),2)
        self.assertTrue(all(r['account'] in r['name'] for r in rows))
