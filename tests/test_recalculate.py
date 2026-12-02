import json
import tempfile
import unittest
from pathlib import Path
from qsignals.recalculate import Task, rebuild, MANIFEST


class RecalculateTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        (self.root / 'source').write_text('first')
        self.tasks = (Task('first', 'unused', ('source',), ('middle',)),
                      Task('second', 'unused', ('middle',), ('result',)))
        self.ran = []

    def run_task(self, task, root):
        self.ran.append(task.name)
        (root / task.outputs[0]).write_text((root / task.inputs[0]).read_text() + ' calculated')

    def test_changed_input_rebuilds_dependents_and_unchanged_inputs_skip(self):
        self.assertEqual(rebuild(self.root, self.tasks, self.run_task), ['first', 'second'])
        manifest = (self.root / MANIFEST).read_bytes()
        self.ran.clear()
        self.assertEqual(rebuild(self.root, self.tasks, self.run_task), [])
        self.assertEqual(self.ran, [])
        self.assertEqual((self.root / MANIFEST).read_bytes(), manifest)
        (self.root / 'source').write_text('new observation')
        self.assertEqual(rebuild(self.root, self.tasks, self.run_task), ['first', 'second'])
        self.assertIn('new observation', (self.root / 'result').read_text())

    def test_missing_or_corrupt_output_is_repaired(self):
        rebuild(self.root, self.tasks, self.run_task)
        (self.root / 'result').write_text('corrupt')
        self.assertEqual(rebuild(self.root, self.tasks, self.run_task), ['second'])
        (self.root / 'middle').unlink()
        self.assertEqual(rebuild(self.root, self.tasks, self.run_task), ['first'])

    def test_failed_recalculation_restores_all_outputs_and_manifest(self):
        rebuild(self.root, self.tasks, self.run_task)
        before = {p: (self.root / p).read_bytes() for p in ['middle', 'result', MANIFEST]}
        (self.root / 'source').write_text('new')
        def fail(task, root):
            self.run_task(task, root)
            if task.name == 'second':
                raise ValueError('verification failed')
        with self.assertRaises(ValueError):
            rebuild(self.root, self.tasks, fail)
        self.assertEqual({p: (self.root / p).read_bytes() for p in before}, before)
        self.assertEqual((self.root / 'source').read_text(), 'new')

    def test_builder_changes_invalidate_outputs(self):
        (self.root / 'qsignals').mkdir()
        code = self.root / 'qsignals/builder.py'
        code.write_text('v1')
        rebuild(self.root, self.tasks, self.run_task)
        code.write_text('v2')
        self.assertEqual(rebuild(self.root, self.tasks, self.run_task), ['first', 'second'])

    def test_independent_failure_rolls_back_even_if_builders_are_skipped(self):
        rebuild(self.root, self.tasks, self.run_task)
        report = self.root / 'reports/calculation_validation.json'
        report.parent.mkdir(parents=True)
        report.write_text('previous successful validation')
        manifest = (self.root / MANIFEST).read_bytes()
        def reject(root):
            report.write_text('incomplete validation')
            raise ValueError('independent arithmetic mismatch')
        with self.assertRaisesRegex(ValueError, 'arithmetic mismatch'):
            rebuild(self.root, self.tasks, self.run_task, verify=reject)
        self.assertEqual(report.read_text(), 'previous successful validation')
        self.assertEqual((self.root / MANIFEST).read_bytes(), manifest)
