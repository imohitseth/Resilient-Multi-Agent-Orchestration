import argparse
import os
import sys
import json
import logging
from typing import Any, List, Optional

# Disable telemetry to prevent network hanging in restricted environments
os.environ["OTEL_SDK_DISABLED"] = "true"
os.environ["CREWAI_TELEMETRY_OPT_OUT"] = "true"

from dotenv import load_dotenv

def extract_participant_data(prompt_str: str) -> dict:
    results = {}
    idx = 0
    while True:
        idx = prompt_str.find('"participant":', idx)
        if idx == -1:
            break
        start_idx = prompt_str.rfind('{', 0, idx)
        if start_idx == -1:
            idx += 14
            continue
            
        brace_count = 0
        end_idx = -1
        for i in range(start_idx, len(prompt_str)):
            if prompt_str[i] == '{':
                brace_count += 1
            elif prompt_str[i] == '}':
                brace_count -= 1
                if brace_count == 0:
                    end_idx = i
                    break
        if end_idx != -1:
            json_str = prompt_str[start_idx:end_idx+1]
            try:
                obj = json.loads(json_str)
                name = obj.get("participant")
                data = obj.get("data")
                if name and data:
                    results[name] = data
            except Exception:
                pass
            idx = end_idx + 1
        else:
            idx += 14
    return results

def extract_compilation_json(prompt_str: str) -> Optional[dict]:
    idx = 0
    best_obj = None
    best_key_count = 0
    
    while True:
        idx = prompt_str.find('{', idx)
        if idx == -1:
            break
            
        brace_count = 0
        end_idx = -1
        for i in range(idx, len(prompt_str)):
            if prompt_str[i] == '{':
                brace_count += 1
            elif prompt_str[i] == '}':
                brace_count -= 1
                if brace_count == 0:
                    end_idx = i
                    break
        if end_idx != -1:
            json_str = prompt_str[idx:end_idx+1]
            try:
                obj = json.loads(json_str)
                if isinstance(obj, dict):
                    # Ensure this is the schedules compilation (nested dicts) and not the timezone mapping (strings)
                    has_dict_values = any(isinstance(v, dict) for v in obj.values())
                    if has_dict_values:
                        keys = {k.lower().strip() for k in obj.keys()}
                        matched_keys = keys.intersection({"alice", "bob", "charlie", "david", "eve"})
                        if len(matched_keys) > best_key_count:
                            best_key_count = len(matched_keys)
                            best_obj = obj
            except Exception:
                pass
            idx += 1
        else:
            idx += 1
            
    if best_key_count >= 3:
        return best_obj
    return None

# Define the custom Mock LLM for local baseline testing without API keys
# In CrewAI, subclassing crewai.llms.base_llm.BaseLLM is required to bypass Pydantic validations
from crewai.llms.base_llm import BaseLLM

class MockLLM(BaseLLM):
    def call(self, messages: Any, **kwargs: Any) -> str:
        # Standardize messages to a single prompt string for regex/substring matching
        prompt_parts = []
        if isinstance(messages, list):
            for msg in messages:
                if isinstance(msg, dict):
                    prompt_parts.append(msg.get("content", ""))
                else:
                    prompt_parts.append(getattr(msg, "content", ""))
        else:
            prompt_parts.append(str(messages))
            
        prompt = "\n".join(prompt_parts)
        prompt_lower = prompt.lower()
        
        # 1. Profile Manager Agent
        if "profile manager" in prompt_lower or "map the locations" in prompt_lower:
            has_alice = "America/New_York" in prompt or "observation: america/new_york" in prompt_lower
            has_bob = "Europe/London" in prompt or "observation: europe/london" in prompt_lower
            has_charlie = "Asia/Tokyo" in prompt or "observation: asia/tokyo" in prompt_lower
            has_david = "Australia/Sydney" in prompt or "observation: australia/sydney" in prompt_lower
            has_eve = "Asia/Kolkata" in prompt or "observation: asia/kolkata" in prompt_lower

            if not has_alice:
                return (
                    "Thought: I need to map Alice's location to her timezone.\n"
                    "Action: Get Participant Timezone Tool\n"
                    'Action Input: {"name": "Alice", "location": "New York, USA"}\n'
                )
            elif not has_bob:
                return (
                    "Thought: Alice is America/New_York. Now I need to map Bob's location to his timezone.\n"
                    "Action: Get Participant Timezone Tool\n"
                    'Action Input: {"name": "Bob", "location": "London, UK"}\n'
                )
            elif not has_charlie:
                return (
                    "Thought: Bob is Europe/London. Now I need to map Charlie's location to his timezone.\n"
                    "Action: Get Participant Timezone Tool\n"
                    'Action Input: {"name": "Charlie", "location": "Tokyo, Japan"}\n'
                )
            elif not has_david:
                return (
                    "Thought: Charlie is Asia/Tokyo. Now I need to map David's location to his timezone.\n"
                    "Action: Get Participant Timezone Tool\n"
                    'Action Input: {"name": "David", "location": "Sydney, Australia"}\n'
                )
            elif not has_eve:
                return (
                    "Thought: David is Australia/Sydney. Now I need to map Eve's location to her timezone.\n"
                    "Action: Get Participant Timezone Tool\n"
                    'Action Input: {"name": "Eve", "location": "Bangalore, India"}\n'
                )
            else:
                return (
                    "Thought: I have mapped all 5 participants' locations to standard timezones.\n"
                    'Final Answer: {"Alice": "America/New_York", "Bob": "Europe/London", "Charlie": "Asia/Tokyo", "David": "Australia/Sydney", "Eve": "Asia/Kolkata"}\n'
                )

        # 2. Availability Checker Agent
        elif "availability checker" in prompt_lower or "retrieve the schedules" in prompt_lower:
            has_alice_cal = '"participant": "Alice"' in prompt
            has_bob_cal = '"participant": "Bob"' in prompt
            has_charlie_cal = '"participant": "Charlie"' in prompt
            has_david_cal = '"participant": "David"' in prompt
            has_eve_cal = '"participant": "Eve"' in prompt

            if not has_alice_cal:
                return (
                    "Thought: I need to fetch Alice's calendar details.\n"
                    "Action: Get Mock Calendar Events Tool\n"
                    'Action Input: {"participant_name": "Alice", "timezone_str": "America/New_York", "target_date": "2026-06-24"}\n'
                )
            elif not has_bob_cal:
                return (
                    "Thought: Fetched Alice's details. Now fetching Bob's calendar details.\n"
                    "Action: Get Mock Calendar Events Tool\n"
                    'Action Input: {"participant_name": "Bob", "timezone_str": "Europe/London", "target_date": "2026-06-24"}\n'
                )
            elif not has_charlie_cal:
                return (
                    "Thought: Fetched Bob's details. Now fetching Charlie's calendar details.\n"
                    "Action: Get Mock Calendar Events Tool\n"
                    'Action Input: {"participant_name": "Charlie", "timezone_str": "Asia/Tokyo", "target_date": "2026-06-24"}\n'
                )
            elif not has_david_cal:
                return (
                    "Thought: Fetched Charlie's details. Now fetching David's calendar details.\n"
                    "Action: Get Mock Calendar Events Tool\n"
                    'Action Input: {"participant_name": "David", "timezone_str": "Australia/Sydney", "target_date": "2026-06-24"}\n'
                )
            elif not has_eve_cal:
                return (
                    "Thought: Fetched David's details. Now fetching Eve's calendar details.\n"
                    "Action: Get Mock Calendar Events Tool\n"
                    'Action Input: {"participant_name": "Eve", "timezone_str": "Asia/Kolkata", "target_date": "2026-06-24"}\n'
                )
            else:
                # Try to extract the real fetched participant calendar data from the prompt
                try:
                    parsed_participants = extract_participant_data(prompt)
                    if parsed_participants:
                        final_ans = json.dumps(parsed_participants, indent=2)
                    else:
                        raise ValueError("No participant data parsed from prompt")
                except Exception:
                    try:
                        mock_path = os.path.join(os.path.dirname(__file__), "calendars_mock.json")
                        if not os.path.exists(mock_path):
                            mock_path = "calendars_mock.json"
                        with open(mock_path, "r") as f:
                            mock_data = json.load(f)
                        participants_data = mock_data.get("participants", {})
                        final_ans = json.dumps(participants_data, indent=2)
                    except Exception as e:
                        final_ans = f"Error reading mock calendar file: {str(e)}"
                    
                return (
                    f"Thought: I have gathered calendar schedules for Alice, Bob, Charlie, David, and Eve.\n"
                    f"Final Answer: {final_ans}\n"
                )

        # 3. Optimization Coordinator Agent
        elif "optimization coordinator" in prompt_lower or "calculate the optimal" in prompt_lower or "evaluate the compiled" in prompt_lower:
            has_calc = '"best_slot_utc"' in prompt or "disruption_score" in prompt

            if not has_calc:
                # Try to extract the compiled schedules from the context in the prompt
                p_data = extract_compilation_json(prompt)
                if p_data:
                    p_json = json.dumps(p_data)
                else:
                    try:
                        mock_path = os.path.join(os.path.dirname(__file__), "calendars_mock.json")
                        if not os.path.exists(mock_path):
                            mock_path = "calendars_mock.json"
                        with open(mock_path, "r") as f:
                            mock_data = json.load(f)
                        participants_data = mock_data.get("participants", {})
                        p_json = json.dumps(participants_data)
                    except Exception:
                        p_json = "{}"
                
                p_json_escaped = p_json.replace('"', '\\"')
                return (
                    "Thought: I need to calculate the optimal meeting window for the target date 2026-06-24.\n"
                    "Action: Calculate Meeting Window Tool\n"
                    f'Action Input: {{"participants_json": "{p_json_escaped}", "meeting_duration_minutes": 45, "target_date": "2026-06-24"}}\n'
                )
            else:
                tool_output_start = prompt.find('{"target_date"')
                if tool_output_start != -1:
                    try:
                        last_brace = prompt.rfind('}')
                        json_str = prompt[tool_output_start:last_brace+1]
                        result_dict = json.loads(json_str)
                    except:
                        result_dict = None
                else:
                    result_dict = None
                
                if not result_dict:
                    from tools import CalculateMeetingWindowTool
                    calc_tool = CalculateMeetingWindowTool()
                    
                    # Try to extract the compiled schedules from the prompt
                    p_data = extract_compilation_json(prompt)
                    if not p_data:
                        try:
                            mock_path = os.path.join(os.path.dirname(__file__), "calendars_mock.json")
                            if not os.path.exists(mock_path):
                                mock_path = "calendars_mock.json"
                            with open(mock_path, "r") as f:
                                mock_data = json.load(f)
                            p_data = mock_data.get("participants", {})
                        except Exception:
                            p_data = {}
                            
                    try:
                        res_str = calc_tool._run(json.dumps(p_data), 45, "2026-06-24")
                        result_dict = json.loads(res_str)
                    except Exception as e:
                        result_dict = {"error": str(e)}
                
                best_slot = result_dict.get("best_slot_utc", {})
                start_utc = best_slot.get("start", "N/A")
                end_utc = best_slot.get("end", "N/A")
                score = result_dict.get("disruption_score", 0)
                is_compromise = result_dict.get("is_compromise_solution", False)
                schedules = result_dict.get("participant_schedules", {})
                failed = result_dict.get("failed_participants", [])
                
                report = []
                report.append("==================================================")
                report.append("          GLOBAL MEETING SCHEDULER REPORT          ")
                report.append("==================================================")
                report.append(f"Target Date: 2026-06-24")
                report.append(f"Meeting Duration: 45 minutes")
                report.append(f"Optimal UTC Window: {start_utc} - {end_utc}")
                report.append(f"Disruption Score: {score}")
                report.append(f"Is Compromise Solution: {'YES' if is_compromise else 'NO'}")
                report.append("--------------------------------------------------")
                report.append("Localized Participant Schedules:")
                for name, sched in schedules.items():
                    report.append(f"  * {name} ({sched['timezone']}):")
                    report.append(f"    Local Time: {sched['local_time_start']} - {sched['local_time_end']}")
                    report.append(f"    Status: {sched['status']}")
                    if sched.get("overlapping_events"):
                        report.append(f"    Conflicts: {', '.join(sched['overlapping_events'])}")
                report.append("--------------------------------------------------")
                if failed:
                    report.append("⚠️ Failed Calendar Queries (Scheduled with Fallback):")
                    for name in failed:
                        report.append(f"  * {name} (Network request failed/timed out)")
                    report.append("--------------------------------------------------")
                if is_compromise:
                    report.append("Compromise Rationale:")
                    report.append("There was no standard 9 AM - 5 PM working hour window that overlapped across all 5 global timezones.")
                    report.append("The system selected the 'least disruption' window where participants are either in working hours or shoulder hours, and no sleep periods (10 PM - 7 AM local) or high-priority calendar blocks are violated.")
                else:
                    report.append("Perfect overlap window found without any schedule disruptions.")
                report.append("==================================================")
                
                final_report_str = "\n".join(report)
                return (
                    f"Thought: I have analyzed the CalculateMeetingWindowTool output and compiled the final localized meeting report.\n"
                    f"Final Answer: {final_report_str}\n"
                )
                
        return "Thought: I need to check the next steps.\nFinal Answer: Task Completed successfully.\n"

    async def acall(self, messages: Any, **kwargs: Any) -> str:
        return self.call(messages, **kwargs)

def main():
    # Configure logging
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%H:%M:%S"
    )
    logger = logging.getLogger("scheduler")

    print("==================================================")
    print("   CrewAI Multi-Agent Global Scheduling Assistant  ")
    print("==================================================")
    
    parser = argparse.ArgumentParser(description="Multi-Agent Global Scheduling Assistant")
    parser.add_argument("--mode", choices=["mock", "real"], default="mock",
                        help="Execution mode: 'mock' uses local MockLLM, 'real' uses active API keys.")
    parser.add_argument("--date", default="2026-06-24", help="Meeting target date (YYYY-MM-DD)")
    parser.add_argument("--duration", type=int, default=45, help="Meeting duration in minutes")
    args = parser.parse_args()

    # Import CrewAI modules inside main to prevent import errors prior to install completion
    try:
        from crewai import Crew, Process
        from agents import create_agents
        from tasks import create_tasks
    except ImportError:
        print("Error: CrewAI is not installed. Please run '.venv\\Scripts\\pip install -r requirements.txt' first.")
        sys.exit(1)

    # 1. Setup LLM based on execution mode
    llm = None
    if args.mode == "mock":
        logger.info("Running in MOCK mode (local simulation). No API keys required.")
        llm = MockLLM(model="mock-model")
    else:
        # Real Mode: Check if API key is present
        openai_key = os.environ.get("OPENAI_API_KEY")
        gemini_key = os.environ.get("GEMINI_API_KEY")
        anthropic_key = os.environ.get("ANTHROPIC_API_KEY")
        
        if not (openai_key or gemini_key or anthropic_key):
            logger.warning("No API keys found in environment variables.")
            logger.info("Please configure OPENAI_API_KEY, GEMINI_API_KEY, or ANTHROPIC_API_KEY in your env or .env file.")
            logger.info("Falling back to MOCK mode for execution.")
            llm = MockLLM(model="mock-model")
        else:
            logger.info("Running in REAL mode using configured LLM API keys.")
            from crewai import LLM as CrewLLM
            if gemini_key and not openai_key:
                logger.info("Setting Gemini as primary LLM...")
                llm = CrewLLM(model="gemini/gemini-1.5-flash")
            elif anthropic_key and not openai_key:
                logger.info("Setting Claude as primary LLM...")
                llm = CrewLLM(model="anthropic/claude-3-5-sonnet")
            else:
                logger.info("Setting OpenAI (default) as primary LLM...")
                llm = CrewLLM(model="gpt-4o-mini")

    # 2. Define participants and locations
    participants = [
        {"name": "Alice", "location": "New York, USA"},
        {"name": "Bob", "location": "London, UK"},
        {"name": "Charlie", "location": "Tokyo, Japan"},
        {"name": "David", "location": "Sydney, Australia"},
        {"name": "Eve", "location": "Bangalore, India"}
    ]

    logger.info("Scheduling meeting for:")
    for p in participants:
        logger.info(f"  - {p['name']} in {p['location']}")
    logger.info(f"Target Date: {args.date}")
    logger.info(f"Duration: {args.duration} minutes")
    logger.info("Initializing Agents & Tasks...")
    
    # 3. Create agents and tasks
    profile_manager, availability_checker, optimization_coordinator = create_agents(llm=llm)
    task_timezone, task_availability, task_optimization = create_tasks(
        profile_manager, 
        availability_checker, 
        optimization_coordinator, 
        participants, 
        args.date
    )

    # 4. Instantiate Crew
    scheduler_crew = Crew(
        agents=[profile_manager, availability_checker, optimization_coordinator],
        tasks=[task_timezone, task_availability, task_optimization],
        process=Process.sequential,
        verbose=True
    )

    logger.info("Starting multi-agent workflow...")
    print("--------------------------------------------------")
    
    try:
        result = scheduler_crew.kickoff()
        print("\n\nExecution Complete!")
        print("--------------------------------------------------")
        if hasattr(result, "raw"):
            print(result.raw)
        else:
            print(result)
        print("--------------------------------------------------")
    except Exception as e:
        logger.error(f"Execution failed with error: {str(e)}")
        import traceback
        traceback.print_exc()
        sys.exit(1)

if __name__ == "__main__":
    main()
