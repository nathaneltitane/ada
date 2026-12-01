import threading
import unittest
from concurrent.futures import ThreadPoolExecutor

from helpers import Environment
from ada_agent.preload import preload_share

class PreloadTests(unittest.TestCase):
	def test_overlapping_requests_and_failure_recovery(self):

		for fails in (True, False):
			with self.subTest(fails=fails), Environment(), ThreadPoolExecutor(2) as pool:
				started, joined = threading.Event(), threading.Event()
				count = []
				def request():

					count.append(1)
					if len(count) == 1:
						started.set()
						self.assertTrue(joined.wait(5))
						if fails:
							raise RuntimeError("preload failed")
					return {"prompt_eval_count": 25, "load_duration": 123}

				leader = pool.submit(preload_share, ["model"], "one", request, lambda busy: None)
				self.assertTrue(started.wait(5))
				follower = pool.submit(preload_share, ["model"], "two", request, lambda busy: joined.set() if busy else None)
				if fails:
					with self.assertRaises(RuntimeError):
						leader.result(5)
					self.assertEqual(follower.result(5)["prompt_eval_count"], 25)
				else:
					self.assertEqual(leader.result(5)["prompt_eval_count"], 25)
					self.assertEqual(follower.result(5), {"load_duration": 123, "shared": True})
				self.assertEqual(len(count), 2 if fails else 1)
				preload_share(["model"], "one", request, lambda busy: None)
				self.assertEqual(len(count), 3 if fails else 2)
