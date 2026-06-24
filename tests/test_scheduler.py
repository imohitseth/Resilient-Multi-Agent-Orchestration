import unittest
import json
import asyncio
import os
from datetime import datetime
import pytz

# Add src folder or root to path if needed (we are running tests from workspace root)
from tools import GetParticipantTimezoneTool, CalculateMeetingWindowTool, retry_with_backoff
from interval_tree import IntervalTree

class TestSchedulerTimezones(unittest.TestCase):
    def setUp(self):
        self.tz_tool = GetParticipantTimezoneTool()

    def test_timezone_mapping(self):
        # Test standard teammates mapping
        self.assertEqual(self.tz_tool._run("Alice", "New York, USA"), "America/New_York")
        self.assertEqual(self.tz_tool._run("Bob", "London, UK"), "Europe/London")
        self.assertEqual(self.tz_tool._run("Charlie", "Tokyo, Japan"), "Asia/Tokyo")
        self.assertEqual(self.tz_tool._run("David", "Sydney, Australia"), "Australia/Sydney")
        self.assertEqual(self.tz_tool._run("Eve", "Bangalore, India"), "Asia/Kolkata")
        
        # Test direct mapping fallback
        self.assertEqual(self.tz_tool._run("Custom", "UTC"), "UTC")
        self.assertEqual(self.tz_tool._run("Custom", "Asia/Kolkata"), "Asia/Kolkata")

class TestRetryBackoff(unittest.TestCase):
    def test_exponential_backoff_success(self):
        call_count = 0
        
        async def mock_network_call():
            nonlocal call_count
            call_count += 1
            if call_count < 3:
                raise ConnectionError("Temporary server timeout.")
            return "SUCCESS"
            
        try:
            loop = asyncio.get_event_loop()
        except RuntimeError:
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            
        # Execute with initial delay 0.1s to make tests fast
        res = loop.run_until_complete(
            retry_with_backoff(
                mock_network_call, 
                max_retries=3, 
                initial_delay=0.01, 
                factor=1.5, 
                jitter=False
            )
        )
        
        self.assertEqual(res, "SUCCESS")
        self.assertEqual(call_count, 3)

    def test_exponential_backoff_exhaustion(self):
        async def mock_failing_call():
            raise ConnectionError("Server permanently down.")
            
        try:
            loop = asyncio.get_event_loop()
        except RuntimeError:
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            
        with self.assertRaises(ConnectionError):
            loop.run_until_complete(
                retry_with_backoff(
                    mock_failing_call, 
                    max_retries=2, 
                    initial_delay=0.01, 
                    factor=1.5, 
                    jitter=False
                )
            )

class TestSweepLineScheduler(unittest.TestCase):
    def setUp(self):
        self.calc_tool = CalculateMeetingWindowTool()

    def test_perfect_overlap_calculation(self):
        # Define 2 participants with overlapping working hours (New York and London)
        # New York working hours: 09:00 - 17:00 (EDT, UTC-4) -> 13:00 - 21:00 UTC
        # London working hours: 09:00 - 17:00 (BST, UTC+1) -> 08:00 - 16:00 UTC
        # Overlapping working hours: 13:00 - 16:00 UTC
        participants = {
            "Alice": {
                "timezone": "America/New_York",
                "working_hours": {"start": "09:00", "end": "17:00"},
                "busy_slots": []
            },
            "Bob": {
                "timezone": "Europe/London",
                "working_hours": {"start": "09:00", "end": "17:00"},
                "busy_slots": []
            }
        }
        
        res_str = self.calc_tool._run(json.dumps(participants), 45, "2026-06-24")
        result = json.loads(res_str)
        
        self.assertFalse(result.get("is_compromise_solution"))
        self.assertEqual(result.get("disruption_score"), 0)
        
        # Verify slot falls in 13:00 - 16:00 UTC
        best_slot = result.get("best_slot_utc", {})
        start_dt = datetime.strptime(best_slot["start"], "%Y-%m-%dT%H:%M:%SZ")
        end_dt = datetime.strptime(best_slot["end"], "%Y-%m-%dT%H:%M:%SZ")
        
        self.assertTrue(start_dt.hour >= 13)
        self.assertTrue(end_dt.hour <= 16)

    def test_compromise_fallback_calculation(self):
        # Define 3 participants with NO standard overlapping working hours
        # NY: 09:00 - 17:00 (EDT, UTC-4) -> 13:00 - 21:00 UTC
        # Tokyo: 09:00 - 17:00 (JST, UTC+9) -> 00:00 - 08:00 UTC
        # Sydney: 09:00 - 17:00 (AEST, UTC+10) -> 23:00 - 07:00 UTC
        # A 45-minute slot should trigger compromise mode (shoulder/sleep penalty)
        participants = {
            "Alice": {
                "timezone": "America/New_York",
                "working_hours": {"start": "09:00", "end": "17:00"},
                "busy_slots": []
            },
            "Charlie": {
                "timezone": "Asia/Tokyo",
                "working_hours": {"start": "09:00", "end": "17:00"},
                "busy_slots": []
            },
            "David": {
                "timezone": "Australia/Sydney",
                "working_hours": {"start": "09:00", "end": "17:00"},
                "busy_slots": []
            }
        }
        
        res_str = self.calc_tool._run(json.dumps(participants), 45, "2026-06-24")
        result = json.loads(res_str)
        
        self.assertTrue(result.get("is_compromise_solution"))
        self.assertGreater(result.get("disruption_score"), 0)

    def test_graceful_degradation(self):
        # If Eve fails availability queries, she should be filtered and flagged as a failed participant,
        # but the scheduling for the remaining users (Alice and Bob) should continue.
        participants = {
            "Alice": {
                "timezone": "America/New_York",
                "working_hours": {"start": "09:00", "end": "17:00"},
                "busy_slots": []
            },
            "Bob": {
                "timezone": "Europe/London",
                "working_hours": {"start": "09:00", "end": "17:00"},
                "busy_slots": []
            },
            "Eve": {
                "error": "Calendar retrieval failed after retries: ConnectionError",
                "data": None
            }
        }
        
        res_str = self.calc_tool._run(json.dumps(participants), 45, "2026-06-24")
        result = json.loads(res_str)
        
        self.assertIn("Eve", result.get("failed_participants", []))
        self.assertNotIn("Eve", result.get("participant_schedules", {}))
        self.assertIn("Alice", result.get("participant_schedules", {}))
        self.assertIn("Bob", result.get("participant_schedules", {}))
        self.assertEqual(result.get("disruption_score"), 0) # Alice and Bob overlap perfectly

class TestIntervalTree(unittest.TestCase):
    def setUp(self):
        self.tree = IntervalTree()

    def test_interval_tree_insertion_and_search(self):
        # Insert some overlapping and non-overlapping intervals
        self.tree.insert(10, 20, "Slot A")
        self.tree.insert(15, 25, "Slot B")
        self.tree.insert(30, 40, "Slot C")
        
        # Test search overlapping with [12, 18) -> should return A and B
        res1 = self.tree.overlap_search(12, 18)
        self.assertEqual(len(res1), 2)
        descriptions = [r["data"] for r in res1]
        self.assertIn("Slot A", descriptions)
        self.assertIn("Slot B", descriptions)
        
        # Test search overlapping with [25, 30) -> should return nothing (endpoints are exclusive [a, b))
        res2 = self.tree.overlap_search(25, 30)
        self.assertEqual(len(res2), 0)

        # Test search overlapping with [35, 45) -> should return C
        res3 = self.tree.overlap_search(35, 45)
        self.assertEqual(len(res3), 1)
        self.assertEqual(res3[0]["data"], "Slot C")

    def test_adjacent_intervals_no_overlap(self):
        # Intervals that touch but do not overlap: [10, 20) and [20, 30)
        self.tree.insert(10, 20, "Left")
        self.tree.insert(20, 30, "Right")
        
        # Query at point 20 (i.e. [20, 21)) -> should return Right, not Left
        res = self.tree.overlap_search(20, 21)
        self.assertEqual(len(res), 1)
        self.assertEqual(res[0]["data"], "Right")

        # Query over the border [19, 21) -> should return both
        res_border = self.tree.overlap_search(19, 21)
        self.assertEqual(len(res_border), 2)

if __name__ == "__main__":
    unittest.main()
