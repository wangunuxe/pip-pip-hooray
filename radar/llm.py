"""Mistral calls and SQL tool calls, each traced in Langfuse with usage and cost."""
import json
import os
import time

from dotenv import load_dotenv
from langfuse import get_client as langfuse_client

from radar.db import get_client as ch_client

load_dotenv()
LARGE = os.getenv("MISTRAL_LARGE_MODEL", "mistral-large-4")
SMALL = os.getenv("MISTRAL_SMALL_MODEL", "mistral-small-latest")
# USD per 1M tokens (input, output); override via env if official pricing differs.
large_price = (float(os.getenv("PRICE_LARGE_IN", "0.5")), float(os.getenv("PRICE_LARGE_OUT", "1.5")))
PRICES = {
    "mistral-large-latest": large_price,
    "mistral-large-4": large_price,
    LARGE: large_price,
    SMALL: (float(os.getenv("PRICE_SMALL_IN", "0.1")), float(os.getenv("PRICE_SMALL_OUT", "0.3"))),
}
_mistral = None
COST = {"usd": 0.0}


def _message_text(content):
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for chunk in content:
            if isinstance(chunk, dict):
                chunk_type, text = chunk.get("type"), chunk.get("text")
            else:
                chunk_type, text = getattr(chunk, "type", None), getattr(chunk, "text", None)
            if chunk_type == "text" and isinstance(text, str):
                parts.append(text)
        return "".join(parts)
    raise TypeError(f"Unsupported Mistral message content type: {type(content).__name__}")


def lf():
    return langfuse_client()


def _client():
    global _mistral
    if _mistral is None:
        from mistralai.client import Mistral
        _mistral = Mistral(api_key=os.environ["MISTRAL_API_KEY"])
    return _mistral


def chat_json(name: str, system: str, user: str, model: str = LARGE, temperature: float = 0.1) -> dict:
    messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
    with lf().start_as_current_observation(name=name, as_type="generation", model=model, input=messages,
                                           model_parameters={"temperature": temperature}) as gen:
        for attempt in range(3):
            try:
                resp = _client().chat.complete(model=model, messages=messages, temperature=temperature,
                                               response_format={"type": "json_object"})
                break
            except Exception:
                if attempt == 2:
                    raise
                time.sleep(2 * (attempt + 1))
        text = _message_text(resp.choices[0].message.content)
        pin, pout = resp.usage.prompt_tokens, resp.usage.completion_tokens
        price_in, price_out = PRICES.get(model, PRICES[LARGE])
        cost = {"input": pin * price_in / 1e6, "output": pout * price_out / 1e6}
        COST["usd"] += sum(cost.values())
        out = json.loads(text)
        gen.update(output=out, usage_details={"input": pin, "output": pout}, cost_details=cost)
        return out


def sql(name: str, query: str, df: bool = True):
    """Run SQL on our ClickHouse as a traced tool call (query text is the tool input)."""
    with lf().start_as_current_observation(name=f"sql:{name}", as_type="tool", input={"sql": query}) as span:
        t0 = time.time()
        res = ch_client().query_df(query) if df else ch_client().command(query)
        span.update(output={"rows": len(res) if df else None, "seconds": round(time.time() - t0, 2),
                            "preview": res.head(20).to_dict("records") if df else str(res)[:500]})
        return res
