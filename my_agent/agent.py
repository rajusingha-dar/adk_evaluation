# my_agent/agent.py
# This is the core agent definition.
# ADK's evaluation framework specifically looks for `root_agent` when it imports your module.

from google.adk.agents import LlmAgent
from .tools import get_weather, calculate, get_product_info

root_agent = LlmAgent(
    name="MyAgent",
    # OpenAI via LiteLLM — this is your existing pattern
    model="openai/gpt-4o-mini",
    instruction=(
        "You are a helpful assistant that can answer questions about weather, "
        "perform calculations, and look up product information. "
        "\n\n"
        "When the user asks about weather in a city, always use the get_weather tool. "
        "When the user asks for a calculation, always use the calculate tool. "
        "When the user asks about a product using a product ID, always use the get_product_info tool. "
        "\n\n"
        "Always respond clearly and concisely based on the tool results. "
        "Do not make up information — only use what the tools return."
    ),
    tools=[get_weather, calculate, get_product_info],
)