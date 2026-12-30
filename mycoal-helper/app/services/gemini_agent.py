"""Gemini agent with tool calling."""
import os

from .tools import TOOLS, execute_tool

MAX_STEPS = 8


def _gemini_schema(schema: dict) -> dict:
    converted = {}
    for key, value in schema.items():
        if key == "type":
            converted[key] = value.upper()
        elif key == "properties":
            converted[key] = {name: _gemini_schema(prop) for name, prop in value.items()}
        elif key == "items":
            converted[key] = _gemini_schema(value)
        else:
            converted[key] = value
    return converted


def run_gemini(message: str, tables: dict, system_text: str) -> tuple[str, list]:
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY is not configured. Add it to .env to use Gemini.")

    from google import genai
    from google.genai import types

    client = genai.Client(api_key=api_key)
    declarations = [
        {
            "name": tool["name"],
            "description": tool["description"],
            "parameters": _gemini_schema(tool["input_schema"]),
        }
        for tool in TOOLS
    ]
    config = types.GenerateContentConfig(
        system_instruction=system_text,
        tools=[types.Tool(function_declarations=declarations)],
        max_output_tokens=1500,
    )
    contents = [types.Content(role="user", parts=[types.Part.from_text(text=message)])]
    trace = []

    for _ in range(MAX_STEPS):
        response = client.models.generate_content(
            model=os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite"),
            contents=contents,
            config=config,
        )
        if not response.candidates or not response.candidates[0].content:
            raise RuntimeError("Gemini returned no response candidate.")

        model_content = response.candidates[0].content
        function_calls = [
            part.function_call
            for part in model_content.parts or []
            if part.function_call and part.function_call.name
        ]
        if not function_calls:
            answer = response.text
            if not answer:
                raise RuntimeError("Gemini returned neither text nor tool calls.")
            return answer, trace

        contents.append(model_content)
        function_responses = []
        for function_call in function_calls:
            args = dict(function_call.args or {})
            output = execute_tool(function_call.name, args, tables, message)
            trace.append({
                "tool": function_call.name,
                "input": args,
                "output": output[:1500],
            })
            function_responses.append(
                types.Part.from_function_response(
                    name=function_call.name,
                    response={"result": output},
                )
            )
        contents.append(types.Content(role="user", parts=function_responses))

    return "I could not finish this request. Please rephrase it.", trace
