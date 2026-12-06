"""虚构任务验证点位选择的身份隔离与最终快照。全程禁止网络。"""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import taskgen
from workbench.storage import Store, write_json
from workbench.routes import Routes
from workbench import point_selection, rules


class PointSelectionTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.store = Store(Path(directory.name))
        self.points = [list(p) for p in taskgen.CARDS]
        self.task = {'id':620, 'schoolId':197, 'campusId':20, 'points':self.points,
                     'fence':[list(p) for p in taskgen.FENCE], 'raMinDislikes':3}
        self.cache = {'account':'fixture-A', 'tasks':[self.task]}
        self.persist()
        guard=patch('requests.sessions.Session.request',side_effect=AssertionError('No network'))
        guard.start()
        self.addCleanup(guard.stop)

    def persist(self):
        write_json(self.store.data/'rules.json', self.cache)

    def test_account_task_and_changed_coordinates_invalidate_old_request(self):
        plan=rules.view(self.store)['point_plan']
        ids=plan['ids'][1:]
        point_selection.save(self.store,self.task,self.points,plan['revision'],ids)
        self.assertEqual(rules.view(self.store)['point_plan']['ids'],ids)
        with self.assertRaises(ValueError):
            point_selection.save(self.store,self.task,self.points,plan['revision'],plan['ids'])
        self.cache['account']='fixture-B'
        self.persist()
        other=rules.view(self.store)['point_plan']
        self.assertEqual(len(other['ids']),len(self.points))
        with self.assertRaises(ValueError):
            point_selection.save(self.store,self.task,self.points,plan['revision'],ids)
        self.cache['account']='fixture-A'
        self.points[0][0] += .00001
        self.persist()
        self.assertTrue(rules.view(self.store)['point_plan']['reset'])

    def test_invalid_and_empty_selection(self):
        plan=rules.view(self.store)['point_plan']
        for ids in [['unknown'],[plan['ids'][0]]*2,[True],None]:
            with self.assertRaises(ValueError):
                point_selection.save(self.store,self.task,self.points,plan['revision'],ids)
        point_selection.save(self.store,self.task,self.points,plan['revision'],[])
        with self.assertRaisesRegex(ValueError,'至少选择'):
            Routes(self.store).generate({'km':2,'seed':7})

    def test_generation_uses_plan_and_snapshot_keeps_full_school_reference(self):
        plan=rules.view(self.store)['point_plan']
        point_selection.save(self.store,self.task,self.points,plan['revision'],plan['ids'][1:])
        original=taskgen.synth
        def synth(*args,**kwargs):
            self.assertEqual(list(taskgen.CARDS),[tuple(p) for p in self.points[1:]])
            return original(*args,**kwargs)
        routes=Routes(self.store)
        with patch('taskgen.synth',side_effect=synth):
            preview=routes.generate({'km':2,'seed':7})
        saved=routes.get(preview['id'])
        self.assertEqual(saved['reference_cards'],self.points)
        self.assertEqual(preview['cards'],self.points)
        self.assertEqual(saved['point_plan']['ids'],plan['ids'][1:])
        self.assertEqual([list(p) for p in taskgen.CARDS],self.points)

    def test_v2_saved_account_switch_restores_own_plan_and_limits(self):
        self.store.save_credentials({'username':'fixture-A','token':'fictional-a'})
        self.store.save_settings({'checks':{'620':{'enabled':False,'values':{'km_min':1.5}}}})
        limits=rules.view(self.store)['limits']
        plan=rules.view(self.store)['point_plan']
        point_selection.save(self.store,self.task,self.points,plan['revision'],plan['ids'][1:])
        self.store.save_credentials({'username':'fixture-B','token':'fictional-b'})
        self.cache['account']='fixture-B'
        self.persist()
        self.assertEqual(len(rules.view(self.store)['point_plan']['ids']),len(self.points))
        self.store.save_credentials(self.store.credentials_for('fixture-A'))
        self.cache['account']='fixture-A'
        self.persist()
        restored=rules.view(self.store)
        self.assertEqual(restored['point_plan']['ids'],plan['ids'][1:])
        self.assertEqual(restored['limits'],limits)
        self.assertEqual(len(self.store.accounts()),2)
