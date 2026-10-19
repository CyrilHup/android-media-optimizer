import unittest
from unittest.mock import patch
from media_execution_mode import plan_video_work,permitted_video_encoders,configure_resources,resource_settings,video_enabled,cpu_retry_candidate
from parallel_compression_coordinator import assign_lanes
from compression_work_claims import with_cpu_backlog


class MediaExecutionModeTests(unittest.TestCase):
    def test_cpu_retry_is_targeted_and_only_once(self):
        receipt={'status':'skipped_full_encode_quality_mismatch','attempts':[{'encoder':'nvenc-bps123'}]}
        self.assertTrue(cpu_retry_candidate(receipt))
        self.assertFalse(cpu_retry_candidate({**receipt,'cpu_retry_after_gpu_refusal':True}))
        self.assertTrue(cpu_retry_candidate({**receipt,'status':'paused_backup_retained','cpu_retry_after_gpu_refusal':True,'attempts':[{'encoder':'x265-bps123'}]}))
        self.assertFalse(cpu_retry_candidate({**receipt,'attempts':[{'encoder':'x265-bps123'}]}))
        for status in ('completed','skipped_unknown_colour_metadata','skipped_media_validation_command_failed'):
            self.assertFalse(cpu_retry_candidate({**receipt,'status':status}))
        row={'path':'retry','bytes':1000,'mtime':1,'cpu_retry_only':True}
        lanes=assign_lanes([row],{},['nvenc','amf'])
        self.assertEqual(lanes,{'cpu':[row]})
        lanes,deferred=plan_video_work([row],{},['nvenc'],{'cpu_video_enabled':False},assign_lanes,with_cpu_backlog)
        self.assertEqual(deferred,[row])
        self.assertEqual(lanes,{})
    def test_dynamic_assignments_and_unsupported_gpu_photos(self):
        original={'other_setting':42}
        updated=configure_resources(original,{'nvenc':'off','amf':'videos','cpu':'videos'})
        self.assertEqual(updated['preferred_encoders'],['amf'])
        self.assertTrue(updated['cpu_video_enabled'])
        self.assertFalse(updated['photos_enabled'])
        self.assertEqual(updated['other_setting'],42)
        self.assertEqual(original,{'other_setting':42})
        self.assertTrue(video_enabled(updated))
        paused=configure_resources({},dict(nvenc='off',amf='off',cpu='photos'))
        self.assertFalse(video_enabled(paused))
        self.assertEqual(resource_settings(paused)['cpu'],'photos')
        for resources in ({'nvenc':'photos','amf':'off','cpu':'photos'},{}):
            with self.assertRaises(ValueError):configure_resources({},resources)
    def test_gpu_only_has_no_cpu_lane_even_for_small_files(self):
        rows=[{'path':str(i),'bytes':1000,'mtime':1} for i in range(20)]
        lanes,deferred=plan_video_work(rows,{},['nvenc','amf'],{'cpu_video_enabled':False},assign_lanes,with_cpu_backlog)
        self.assertEqual(set(lanes),{'nvenc','amf'})
        self.assertEqual(sum(map(len,lanes.values())),20)
        self.assertEqual(deferred,[])

    def test_known_dolby_is_deferred_not_sent_to_gpu(self):
        rows=[{'path':'dolby','bytes':1000,'mtime':1}]
        with patch('media_execution_mode.cpu_only_row',return_value=True):
            lanes,deferred=plan_video_work(rows,{},['nvenc'],{'cpu_video_enabled':False},assign_lanes,with_cpu_backlog)
        self.assertEqual(deferred,rows)
        self.assertTrue(all(not items for items in lanes.values()))

    def test_default_retains_current_running_policy(self):
        rows=[{'path':str(i),'bytes':1000,'mtime':1} for i in range(20)]
        lanes,_=plan_video_work(rows,{},['nvenc','amf'],{},assign_lanes,with_cpu_backlog)
        self.assertEqual(len(lanes['cpu']),20)

    def test_gpu_mode_cannot_silently_use_cpu(self):
        self.assertEqual(permitted_video_encoders(['nvenc','amf'],'amf',False,False),['amf','nvenc'])
        self.assertEqual(permitted_video_encoders(['nvenc'],'nvenc',True,False),[])
        with self.assertRaisesRegex(RuntimeError,'no GPU'):
            plan_video_work([],{},[],{'cpu_video_enabled':False},assign_lanes,with_cpu_backlog)
