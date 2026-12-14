import asyncio
from google import genai
from google.genai import types

client = genai.Client(
        vertexai=True,
        project='event-driven-media-pipeline',
        location='europe-west1'
)

model= "gemini-2.5-flash-preview-native-audio-dialog"

turn_on_the_lights = {"name": "turn_on_the_lights"}
turn_off_the_lights = {"name": "turn_off_the_lights"}

tools = [{"function_declarations": [turn_on_the_lights, turn_off_the_lights]}]
config = {"response_modalities": ["AUDIO"], "tools": tools, "output_audio_transcription": {}}

async with client.aio.live.connect(model=model, config=config) as session:
    prompt = "Turn on the lights please"
    await session.send_client_content(turns={"parts": [{"text": prompt}]})

    async for chunk in session.receive():
        if server_content:=chunk.server_content:
            if text:=server_content.output_transcription:
                print(text)
        elif chunk.tool_call:
            function_responses = []
            for fc in chunk.tool_call.function_calls:
                function_response = types.FunctionResponse(
                    id=fc.id,
                    name=fc.name,
                    response={ "result": "ok" }
                )
                function_responses.append(function_response)
            print(function_responses)

            await session.send_tool_response(function_responses=function_responses)
