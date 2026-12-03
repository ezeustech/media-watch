import unittest, tempfile, pathlib
from unittest.mock import patch
import server as m

class GuardTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.old_data=m.DATA;m.DATA=pathlib.Path(self.tmp.name);m.guard.clear()
 def tearDown(self):m.DATA=self.old_data;self.tmp.cleanup();m.guard.clear()
 def torrent(self,**kw):
  return dict(hash='example',name='Example',download_path='E:\\downloads',amount_left=5*m.GIB,state='downloading',force_start=False,**kw)
 def test_projection_counts_queue_and_headroom(self):
  p=m.storage_projection(40*m.GIB,30*m.GIB,20*m.GIB)
  self.assertEqual(p['overBudget'],10*m.GIB)
 def test_only_active_low_space_job_is_stopped(self):
  t=self.torrent()
  with patch.object(m,'qb') as call:
   m.protect_storage([t],{'E:':{'free':9*m.GIB}})
   call.assert_called_once_with('torrents/stop',{'hashes':'example'})
  self.assertIn('example',m.guard)
 def test_manual_pause_is_not_resumed(self):
  t=self.torrent();t['state']='stoppedDL'
  with patch.object(m,'qb') as call:m.protect_storage([t],{'E:':{'free':100*m.GIB}});call.assert_not_called()
 def test_owned_pause_needs_entire_job_and_reserve(self):
  t=self.torrent();t['state']='stoppedDL';m.guard['example']={'reason':'test'}
  with patch.object(m,'qb') as call:
   m.protect_storage([t],{'E:':{'free':24*m.GIB}});call.assert_not_called()
   m.protect_storage([t],{'E:':{'free':30*m.GIB}});call.assert_called_once_with('torrents/start',{'hashes':'example'})
 def test_forced_job_is_not_overridden(self):
  t=self.torrent();t['force_start']=True
  with patch.object(m,'qb') as call:m.protect_storage([t],{'E:':{'free':9*m.GIB}});call.assert_not_called()

if __name__=='__main__':unittest.main()
