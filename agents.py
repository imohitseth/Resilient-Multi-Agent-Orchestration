from crewai import Agent
from tools import GetParticipantTimezoneTool, GetMockCalendarEventsTool, CalculateMeetingWindowTool

def create_agents(llm=None):
    profile_manager = Agent(
        role="Profile Manager",
        goal="Retrieve and map participant locations to standard IANA timezone identifiers.",
        backstory="You are an expert at user profile management and geographical zone lookups. You map names and general locations to standard IANA timezone values.",
        tools=[GetParticipantTimezoneTool()],
        llm=llm,
        verbose=True
    )
    
    availability_checker = Agent(
        role="Availability Checker",
        goal="Retrieve and parse individual participant calendar events and working hours.",
        backstory="You are a specialized scheduler. You fetch calendar data for participants and compile their busy times and working hours.",
        tools=[GetMockCalendarEventsTool()],
        llm=llm,
        verbose=True
    )
    
    optimization_coordinator = Agent(
        role="Optimization Coordinator",
        goal="Calculate the optimal 45-minute meeting slot, localize times for each participant, and finalize the schedule.",
        backstory="You are a mathematical coordinator who uses advanced calculation tools to scan user calendars, resolve time zone differences in UTC, compute fallback compromise slots, and translate the finalized window back to each participant's local perspective.",
        tools=[CalculateMeetingWindowTool()],
        llm=llm,
        verbose=True
    )
    
    return profile_manager, availability_checker, optimization_coordinator
