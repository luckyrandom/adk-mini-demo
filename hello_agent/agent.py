from google.adk.agents import LlmAgent


def get_weather(city: str) -> dict:
    """Return a fake weather report for the given city.

    Args:
        city: Name of the city to look up.

    Returns:
        A dict with 'city', 'temperature_c', and 'conditions'.
    """
    fake_db = {
        "tokyo": {"temperature_c": 18, "conditions": "cloudy"},
        "san francisco": {"temperature_c": 15, "conditions": "foggy"},
        "singapore": {"temperature_c": 30, "conditions": "humid"},
    }
    entry = fake_db.get(city.lower())
    if entry is None:
        return {"city": city, "error": "no data"}
    return {"city": city, **entry}


root_agent = LlmAgent(
    name="hello_agent",
    model="gemini-2.5-flash",
    description="A friendly assistant that can look up (fake) weather.",
    instruction=(
        "You are a helpful assistant. When the user asks about weather, "
        "call the get_weather tool. Otherwise, just chat normally."
    ),
    tools=[get_weather],
)
