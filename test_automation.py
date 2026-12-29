import threading
import unittest
from unittest.mock import patch

from automation import UpdateCoordinator


class UpdateCoordinatorTests(unittest.TestCase):
    def test_requests_during_an_update_coalesce_into_one_serial_follow_up(self) -> None:
        first_started = threading.Event()
        release_first = threading.Event()
        second_finished = threading.Event()
        state_lock = threading.Lock()
        calls = 0
        active = 0
        maximum_active = 0

        def fake_update() -> list[str]:
            nonlocal calls, active, maximum_active
            with state_lock:
                calls += 1
                call_number = calls
                active += 1
                maximum_active = max(maximum_active, active)
            if call_number == 1:
                first_started.set()
                if not release_first.wait(timeout=3):
                    raise TimeoutError("Test did not release first update")
            else:
                second_finished.set()
            with state_lock:
                active -= 1
            return []

        with patch("automation.update_all_reports", side_effect=fake_update):
            coordinator = UpdateCoordinator()
            coordinator.request_update("initial")
            self.assertTrue(first_started.wait(timeout=3))
            coordinator.request_update("change one")
            coordinator.request_update("change two")
            release_first.set()
            self.assertTrue(second_finished.wait(timeout=3))

        self.assertEqual(calls, 2)
        self.assertEqual(maximum_active, 1)


if __name__ == "__main__":
    unittest.main()

