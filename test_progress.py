import multiprocessing
import subprocess
from urllib.parse import unquote
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import progress


def add_task(root, repo, n, head):
    progress.WORKSPACES = Path(root)
    with patch.object(progress, 'current_head', return_value=head):
        progress.update_task(repo, 'T-1', 'T%03d' % n, True, 'tests.log', head=head)


class ProgressTests(unittest.TestCase):
    def setUp(self):
        self.tmp = self.enterContext(tempfile.TemporaryDirectory())
        self.root = Path(self.tmp)
        self.repo = self.root / 'repo'
        self.repo.mkdir()
        self.enterContext(patch.object(progress, 'WORKSPACES', self.root / 'workspaces'))
        self.state = {'repo': str(self.repo), 'ticket': 'T-1'}
        self.workspace = progress.init(self.repo, 'T-1')
        self.head = 'a' * 40
        self.tasks = self.workspace / 'specs/001-fleet-upgrade/tasks.md'
        self.tasks.parent.mkdir(parents=True)
        self.tasks.write_text('# Tasks\n\n' + ''.join('- [ ] T%03d [P] Task %d [reference](ref.md)\n' % (n, n) for n in range(12)))
        for name in ('tests.log', 'review.md', 'red.log', 'green.log', 'exception', 'before', 'after', 'comparison', 'video', 'steps'):
            (self.workspace / name).write_text('evidence')

    def evidence(self):
        progress.configure(self.repo, 'T-1', ui=False, tdd=False)
        progress.record(self.repo, 'T-1', self.head, 'tests', ['tests.log'], verdict='pass')
        progress.record(self.repo, 'T-1', self.head, 'review', ['review.md'], independent=True, verdict='ready')

    def test_concurrent_checklist_updates_and_head_binding(self):
        self.evidence()
        children = [multiprocessing.Process(target=add_task, args=(str(progress.WORKSPACES), self.repo, n, self.head)) for n in range(12)]
        for child in children: child.start()
        for child in children:
            child.join()
            self.assertEqual(child.exitcode, 0)
        text = self.tasks.read_text()
        for n in range(12): self.assertIn('- [x] T%03d [P] Task %d [reference](ref.md)' % (n, n), text)
        self.assertFalse((self.workspace / 'tasks.md').exists())
        with patch.object(progress, 'current_head', return_value='b' * 40):
            with self.assertRaises(ValueError): progress.update_task(self.repo, 'T-1', 'T001', True, 'tests.log', head=self.head)
        with patch.object(progress, 'current_head', return_value=self.head):
            with self.assertRaises(ValueError): progress.update_task(self.repo, 'T-1', 'T001', True, 'missing', head=self.head)
            with self.assertRaises(ValueError): progress.update_task(self.repo, 'T-1', 'missing', True, 'tests.log', head=self.head)

    def test_verdicts_and_exact_head_evidence(self):
        progress.configure(self.repo, 'T-1', ui=False, tdd=True)
        with self.assertRaises(ValueError): progress.record(self.repo, 'T-1', self.head, 'tests', ['tests.log'])
        with self.assertRaises(ValueError): progress.record(self.repo, 'T-1', self.head, 'review', ['review.md'], independent=True, verdict='revise')
        (self.workspace / 'review.md').write_text('**Revise**: needs work')
        with self.assertRaises(ValueError): progress.record(self.repo, 'T-1', self.head, 'review', ['review.md'], independent=True, verdict='ready')
        (self.workspace / 'review.md').write_text('Ready')
        (self.workspace / 'tests.log').write_text('FAILED (failures=1)')
        with self.assertRaises(ValueError): progress.record(self.repo, 'T-1', self.head, 'tests', ['tests.log'], verdict='pass')
        (self.workspace / 'tests.log').write_text('')
        with self.assertRaises(ValueError): progress.record(self.repo, 'T-1', self.head, 'tests', ['tests.log'], verdict='pass')
        (self.workspace / 'tests.log').write_text('OK')
        progress.record(self.repo, 'T-1', self.head, 'tests', ['tests.log'], verdict='pass')
        with self.assertRaises(ValueError): progress.record(self.repo, 'T-1', self.head, 'tdd', ['red.log', 'green.log'], command='python -m unittest test_progress', starting='b'*40)
        progress.record(self.repo, 'T-1', self.head, 'tdd', ['red.log', 'green.log'], command='python -m unittest test_progress', starting='b'*40, independent=True)
        progress.record(self.repo, 'T-1', self.head, 'review', ['review.md'], independent=True, verdict='ready')
        progress.require_complete(self.state, self.head)
        with self.assertRaises(ValueError): progress.require_complete(self.state, 'c'*40)
        (self.workspace / 'tests.log').write_text('changed')
        with self.assertRaises(ValueError): progress.require_complete(self.state, self.head)

    def test_negative_review_blocks_verification_publication_and_cleanup(self):
        import json
        import lane
        import ticket
        from types import SimpleNamespace
        self.evidence()
        (self.workspace / 'review.md').write_text('Revise')
        state = progress.load(self.workspace)
        state['evidence'][self.head]['review']['files'][0] = progress.file_record(self.workspace, 'review.md')
        progress.write(self.workspace, state)
        approval = dict(self.state, base='b'*40, profile={}, spec='spec', review='review', approved=True)
        approval['digest'] = ticket.digest(approval)
        approval_path = self.root / 'T-1.json'
        approval_path.write_text(json.dumps(approval))
        row = dict(id='lane', ticket='T-1', repo=str(self.repo), read_only=True, status='cleaning', verified=True,
                   head=self.head, verified_head=self.head, ticket_branch='fleet/T-1', approval_path=str(approval_path), branch=None, path=str(self.root / 'absent'))
        with patch.object(lane, 'git', side_effect=lambda repo, *args: '' if args[0] == 'status' else self.head), patch.object(lane, 'validate_approval'), \
             patch.object(lane, 'checked_tree', return_value=str(self.repo)), patch.object(lane, 'stop') as stop, \
             patch.object(lane, 'owned', return_value=None) as owned, patch.object(lane, 'save'), patch.object(lane, 'records', return_value=[]):
            with self.assertRaises(ValueError): lane.cleanup(row)
            with self.assertRaises(ValueError): lane.finish(row, True)
            stop.assert_not_called()
            owned.assert_not_called()
        published_row = dict(row, status='cleaned')
        with patch.object(ticket, 'HOME', self.root), patch.object(ticket, 'git', return_value=self.head), \
             patch.object(ticket, 'lanes', return_value=[published_row]):
            with self.assertRaises(ValueError): ticket.execute(SimpleNamespace(action='publication', ticket='T-1', confirmed=True, sha=self.head))

    def test_real_ticket_branch_task_and_stage_completion(self):
        def git(*args):
            return subprocess.check_output(['git', '-C', str(self.repo), *args], text=True, stderr=subprocess.DEVNULL).strip()
        git('init', '-q')
        git('config', 'user.name', 'Fleet Test')
        git('config', 'user.email', 'fleet@example.invalid')
        git('commit', '--allow-empty', '-qm', 'initial')
        git('branch', 'fleet/T-1')
        self.head = git('rev-parse', 'refs/heads/fleet/T-1')
        self.evidence()
        progress.update_task(self.repo, 'T-1', 'T001', True, 'tests.log', head=self.head)
        with patch.object(progress.publish, 'publish'):
            progress.stage(self.repo, 'T-1', 'complete', head=self.head)
            self.assertEqual(progress.load(self.workspace)['completed_head'], self.head)
            git('commit', '--allow-empty', '-qm', 'next')
            git('branch', '-f', 'fleet/T-1', 'HEAD')
            with self.assertRaises(ValueError): progress.update_task(self.repo, 'T-1', 'T002', True, 'tests.log', head=self.head)
            with self.assertRaises(ValueError): progress.stage(self.repo, 'T-1', 'complete', head=self.head)

    def test_task_evidence_link_resolves_from_checklist(self):
        self.evidence()
        (self.workspace / 'test output.log').write_text('passed')
        with patch.object(progress, 'current_head', return_value=self.head):
            progress.update_task(self.repo, 'T-1', 'T001', True, 'test output.log', head=self.head)
        line = next(line for line in self.tasks.read_text().splitlines() if 'T001' in line)
        self.assertIn('[reference](ref.md)', line)
        link = line.split('[evidence](', 1)[1].split(')', 1)[0]
        self.assertEqual((self.tasks.parent / unquote(link)).resolve(), (self.workspace / 'test output.log').resolve())

    def test_completion_and_live_stage(self):
        with patch.object(progress.publish, 'publish') as published:
            progress.stage(self.repo, 'T-1', 'queued', 'Waiting for memory')
            self.assertEqual(published.call_args.args[1]['lanes'][0]['stage'], 'queued')
            with self.assertRaises(ValueError): progress.stage(self.repo, 'T-1', 'blocked')
            with patch.object(progress, 'current_head', return_value=self.head):
                with self.assertRaises(ValueError): progress.stage(self.repo, 'T-1', 'complete', head=self.head)

    def test_approval_is_immutable(self):
        state = dict(self.state, base='b'*40, profile={}, spec='approved', review='ready', digest='one', approved=True)
        progress.approval_artifacts(state)
        state.update(spec='changed', digest='two')
        with self.assertRaises(ValueError): progress.approval_artifacts(state)

    def test_explicit_decisions_and_ui_evidence(self):
        self.evidence()
        progress.configure(self.repo, 'T-1', ui=True, tdd=True)
        progress.record(self.repo, 'T-1', self.head, 'tdd-exception', ['exception'], approved=True)
        with self.assertRaises(ValueError): progress.require_complete(self.state, self.head)
        progress.record(self.repo, 'T-1', self.head, 'ui', ['before', 'after', 'comparison', 'video', 'steps'])
        progress.require_complete(self.state, self.head)
