"""Credential-free contract test using the real ADK runner and an in-process model stub."""

import asyncio
import os

from google.adk import agents
from google.adk.models import BaseLlm, LlmResponse
from google.genai import types

from packages.agent_runtime.core import gemini


class StubModel(BaseLlm):
    async def generate_content_async(self, llm_request, stream=False):
        messages = llm_request.contents
        if any(
            part.function_response
            for message in messages
            for part in (message.parts or [])
        ):
            response = types.Part(
                text='{"service":"payments","summary":"Observed timeout","evidence_ids":[4]}'
            )
        else:
            response = types.Part(
                function_call=types.FunctionCall(name="read_observations", args={})
            )
        yield LlmResponse(content=types.Content(role="model", parts=[response]))


original = agents.LlmAgent


def with_stub(**kwargs):
    return original(**{**kwargs, "model": StubModel(model="sentinel-contract")})


agents.LlmAgent = with_stub
os.environ["SENTINEL_MODEL"] = "sentinel-contract"
finding = asyncio.run(
    gemini(
        [
            {
                "id": 4,
                "service": "payments",
                "status": 504,
                "duration_ms": 50,
                "message": "Timeout",
            }
        ]
    )
)
assert finding.service == "payments" and finding.evidence_ids == [4]
print("ADK runner/tool/output contract passed")
