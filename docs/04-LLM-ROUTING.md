# 04 — LLM Routing Strategy (OpenRouter)

## 🎯 Filosofi

Budget < $5/hari → **maksimalkan free tier**, gunakan paid hanya untuk decision kritis.

Strategi:
1. **Tier-based routing** — assign model berdasarkan kompleksitas tugas
2. **Fallback chain** — jika model utama fail, switch otomatis
3. **Rate limit awareness** — track per-model usage di Redis
4. **Smart retry** — exponential backoff dengan model rotation

---

## 🤖 Model Tiers

### Tier 1: FREE (volume tinggi, simple tasks)

```python
FREE_MODELS = [
    "deepseek/deepseek-chat-v3.1:free",
    "meta-llama/llama-3.3-70b-instruct:free",
    "qwen/qwen-2.5-72b-instruct:free",
    "google/gemini-2.5-flash-lite-preview:free",
    "mistralai/mistral-small-3.1-24b-instruct:free",
]
```

**Pakai untuk:**
- Swarm persona reactions (30 calls × 6 cycle = 180/hari)
- News classification
- Simple parsing tasks

**Rate limits OpenRouter free tier (per akun, sekitar):**
- 20 requests/menit
- 200 requests/hari per model
- Solusinya: rotasi 5 model = 1000 requests/hari capacity

### Tier 2: BUDGET PAID (~$0.10-0.50/M tokens)

```python
BUDGET_MODELS = [
    "google/gemini-2.5-flash-lite",
    "google/gemini-2.5-flash",
    "deepseek/deepseek-chat-v3.1",
    "qwen/qwen-2.5-72b-instruct",
]
```

**Pakai untuk:**
- Analyst team (4 agents × 6 cycle = 24/hari)
- Bull/Bear debate jika free models exhausted

### Tier 3: PREMIUM (only for critical decisions)

```python
PREMIUM_MODELS = [
    "anthropic/claude-haiku-4.5",          # ~$1/M input
    "openai/gpt-5-mini",
    "anthropic/claude-sonnet-4.6",         # Backup if Haiku tidak cukup
]
```

**Pakai untuk:**
- Trader Decision Agent (final call)
- Risk Manager (kalau budget allow)

---

## 🔀 Routing Configuration

`config.yaml`:

```yaml
llm:
  # Tier mapping per agent role
  routing:
    swarm_persona:
      primary: "deepseek/deepseek-chat-v3.1:free"
      fallback:
        - "meta-llama/llama-3.3-70b-instruct:free"
        - "qwen/qwen-2.5-72b-instruct:free"
        - "google/gemini-2.5-flash-lite-preview:free"
      max_tokens: 500
      temperature: 0.8        # Tinggi karena kita ingin diversity
    
    technical_analyst:
      primary: "google/gemini-2.5-flash-lite-preview:free"
      fallback:
        - "deepseek/deepseek-chat-v3.1:free"
        - "google/gemini-2.5-flash-lite"   # Paid fallback
      max_tokens: 1500
      temperature: 0.3
    
    quant_analyst:
      primary: "deepseek/deepseek-chat-v3.1:free"
      fallback:
        - "qwen/qwen-2.5-72b-instruct:free"
      max_tokens: 1500
      temperature: 0.2        # Statistical, perlu stabil
    
    sentiment_analyst:
      primary: "meta-llama/llama-3.3-70b-instruct:free"
      fallback:
        - "google/gemini-2.5-flash-lite-preview:free"
      max_tokens: 1500
      temperature: 0.5
    
    macro_analyst:
      primary: "qwen/qwen-2.5-72b-instruct:free"
      fallback:
        - "deepseek/deepseek-chat-v3.1:free"
      max_tokens: 1500
      temperature: 0.4
    
    bull_researcher:
      primary: "deepseek/deepseek-chat-v3.1:free"
      fallback:
        - "anthropic/claude-haiku-4.5"      # Paid jika free fail
      max_tokens: 2000
      temperature: 0.6
    
    bear_researcher:
      primary: "deepseek/deepseek-chat-v3.1:free"
      fallback:
        - "anthropic/claude-haiku-4.5"
      max_tokens: 2000
      temperature: 0.6
    
    risk_manager:
      primary: "deepseek/deepseek-r1:free"  # Reasoning model
      fallback:
        - "anthropic/claude-haiku-4.5"
      max_tokens: 2000
      temperature: 0.2        # Konservatif untuk risk
    
    trader_decision:
      primary: "anthropic/claude-haiku-4.5"  # PAID, critical
      fallback:
        - "openai/gpt-5-mini"
        - "deepseek/deepseek-r1:free"
      max_tokens: 2500
      temperature: 0.3
```

---

## 🛡️ OpenRouter Client Implementation

`hydra/llm/openrouter.py`:

```python
"""
OpenRouter HTTP client with retry, rate limiting, and cost tracking.
"""
import os
import time
import asyncio
from typing import Optional
from dataclasses import dataclass, field

import httpx
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type
from loguru import logger


@dataclass
class LLMResponse:
    content: str
    model_used: str
    input_tokens: int
    output_tokens: int
    cost_usd: float
    latency_ms: int
    raw: dict = field(default_factory=dict)


class OpenRouterError(Exception):
    pass


class RateLimitError(OpenRouterError):
    pass


class ModelUnavailableError(OpenRouterError):
    pass


class OpenRouterClient:
    BASE_URL = "https://openrouter.ai/api/v1"
    
    def __init__(self, api_key: Optional[str] = None, referer: str = "https://hydra.local", title: str = "HYDRA"):
        self.api_key = api_key or os.getenv("OPENROUTER_API_KEY")
        if not self.api_key:
            raise ValueError("OPENROUTER_API_KEY required")
        self.referer = referer
        self.title = title
        self.client = httpx.AsyncClient(timeout=httpx.Timeout(60.0))
    
    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=10),
        retry=retry_if_exception_type((httpx.TimeoutException, httpx.NetworkError))
    )
    async def chat(
        self,
        model: str,
        messages: list[dict],
        max_tokens: int = 1500,
        temperature: float = 0.5,
        response_format: Optional[dict] = None,
        **kwargs
    ) -> LLMResponse:
        """Call OpenRouter chat completion."""
        start = time.perf_counter()
        
        payload = {
            "model": model,
            "messages": messages,
            "max_tokens": max_tokens,
            "temperature": temperature,
            **kwargs,
        }
        if response_format:
            payload["response_format"] = response_format
        
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "HTTP-Referer": self.referer,
            "X-Title": self.title,
            "Content-Type": "application/json",
        }
        
        response = await self.client.post(
            f"{self.BASE_URL}/chat/completions",
            json=payload,
            headers=headers,
        )
        
        latency_ms = int((time.perf_counter() - start) * 1000)
        
        if response.status_code == 429:
            raise RateLimitError(f"Rate limited on {model}: {response.text}")
        if response.status_code == 503:
            raise ModelUnavailableError(f"Model {model} unavailable")
        if response.status_code >= 400:
            raise OpenRouterError(f"HTTP {response.status_code}: {response.text}")
        
        data = response.json()
        usage = data.get("usage", {})
        
        # Cost dari OpenRouter response (mereka kasih cost real)
        cost = data.get("usage", {}).get("total_cost", 0.0)
        
        return LLMResponse(
            content=data["choices"][0]["message"]["content"],
            model_used=data.get("model", model),
            input_tokens=usage.get("prompt_tokens", 0),
            output_tokens=usage.get("completion_tokens", 0),
            cost_usd=cost,
            latency_ms=latency_ms,
            raw=data,
        )
    
    async def close(self):
        await self.client.aclose()
```

---

## 🔁 Fallback Chain

`hydra/llm/router.py`:

```python
"""
Smart router with fallback chain dan rate limit tracking.
"""
import asyncio
from typing import Optional
from dataclasses import dataclass

import redis.asyncio as redis
from loguru import logger

from hydra.llm.openrouter import (
    OpenRouterClient,
    LLMResponse,
    RateLimitError,
    ModelUnavailableError,
    OpenRouterError,
)


@dataclass
class AgentRouteConfig:
    primary: str
    fallback: list[str]
    max_tokens: int
    temperature: float


class LLMRouter:
    """
    Routes LLM requests with automatic fallback when primary model fails
    or hits rate limits.
    """
    
    def __init__(self, client: OpenRouterClient, redis_client: redis.Redis):
        self.client = client
        self.redis = redis_client
    
    async def is_rate_limited(self, model: str) -> bool:
        """Check Redis untuk rate limit cache (set saat dapat 429)."""
        key = f"rate_limit:{model}"
        return await self.redis.exists(key) > 0
    
    async def mark_rate_limited(self, model: str, ttl_seconds: int = 60):
        """Mark model rate limited untuk N detik."""
        key = f"rate_limit:{model}"
        await self.redis.set(key, "1", ex=ttl_seconds)
        logger.warning(f"Marked {model} as rate limited for {ttl_seconds}s")
    
    async def call_with_fallback(
        self,
        config: AgentRouteConfig,
        messages: list[dict],
        response_format: Optional[dict] = None,
    ) -> LLMResponse:
        """Try primary, fallback through chain on failure."""
        
        chain = [config.primary] + config.fallback
        last_error: Optional[Exception] = None
        
        for model in chain:
            # Skip jika kena rate limit recently
            if await self.is_rate_limited(model):
                logger.debug(f"Skipping {model} (rate limited)")
                continue
            
            try:
                logger.info(f"Calling {model}")
                response = await self.client.chat(
                    model=model,
                    messages=messages,
                    max_tokens=config.max_tokens,
                    temperature=config.temperature,
                    response_format=response_format,
                )
                
                # Track usage
                await self._track_usage(model, response)
                return response
                
            except RateLimitError as e:
                logger.warning(f"Rate limit on {model}, trying next")
                await self.mark_rate_limited(model, ttl_seconds=60)
                last_error = e
                continue
                
            except ModelUnavailableError as e:
                logger.warning(f"{model} unavailable, trying next")
                await self.mark_rate_limited(model, ttl_seconds=300)
                last_error = e
                continue
                
            except OpenRouterError as e:
                logger.error(f"Error on {model}: {e}")
                last_error = e
                continue
        
        # Semua model gagal
        raise OpenRouterError(
            f"All models in chain failed. Last error: {last_error}"
        )
    
    async def _track_usage(self, model: str, response: LLMResponse):
        """Track daily usage per model untuk monitoring."""
        from datetime import datetime
        today = datetime.utcnow().strftime("%Y-%m-%d")
        
        pipe = self.redis.pipeline()
        pipe.hincrby(f"llm_usage:{today}", f"{model}:calls", 1)
        pipe.hincrby(f"llm_usage:{today}", f"{model}:input_tokens", response.input_tokens)
        pipe.hincrby(f"llm_usage:{today}", f"{model}:output_tokens", response.output_tokens)
        pipe.hincrbyfloat(f"llm_usage:{today}", f"{model}:cost_usd", response.cost_usd)
        pipe.expire(f"llm_usage:{today}", 86400 * 30)  # 30 hari
        await pipe.execute()
```

---

## 📊 Cost Estimation per Cycle

Asumsi 1 cycle (4 jam):

| Stage | Calls | Avg Tokens In | Avg Tokens Out | Tier | Est. Cost |
|---|---|---|---|---|---|
| Swarm (30 personas) | 30 | 800 | 200 | FREE | $0 |
| Technical Analyst | 1 | 2500 | 800 | FREE | $0 |
| Quant Analyst | 1 | 2500 | 800 | FREE | $0 |
| Sentiment Analyst | 1 | 3000 | 800 | FREE | $0 |
| Macro Analyst | 1 | 2000 | 800 | FREE | $0 |
| Bull Researcher (R1) | 1 | 4000 | 1500 | FREE | $0 |
| Bear Researcher (R1) | 1 | 4000 | 1500 | FREE | $0 |
| Bull Rebuttal (R2) | 1 | 5500 | 1500 | FREE | $0 |
| Bear Rebuttal (R2) | 1 | 5500 | 1500 | FREE | $0 |
| Risk Manager | 1 | 6000 | 1500 | FREE | $0 |
| Trader Decision | 1 | 7000 | 2000 | PREMIUM | ~$0.025 |

**Per cycle: ~$0.025**  
**Per hari (6 cycle): ~$0.15**  
**Per bulan: ~$4.50**

🎯 **Sangat aman dalam budget < $5/hari**

---

## 🚨 Cost Alert System

Set hard limit di Redis:

```python
async def check_daily_budget(redis_client, max_usd: float = 5.0):
    today = datetime.utcnow().strftime("%Y-%m-%d")
    keys = await redis_client.keys(f"llm_usage:{today}:*:cost_usd")
    total = 0.0
    for k in keys:
        v = await redis_client.get(k)
        total += float(v or 0)
    
    if total > max_usd:
        # Disable trading, alert
        await redis_client.set("system:trading_enabled", "0")
        logger.critical(f"Daily budget exceeded: ${total:.2f}")
        return False
    return True
```

Dipanggil sebelum tiap cycle.

---

## 📝 Prompt Loading Strategy

Pakai Jinja2 untuk template, simpan di `prompts/`:

```python
# hydra/llm/prompt_loader.py
from jinja2 import Environment, FileSystemLoader, select_autoescape

env = Environment(
    loader=FileSystemLoader("prompts"),
    autoescape=select_autoescape(),
    trim_blocks=True,
    lstrip_blocks=True,
)

def render(template_name: str, **kwargs) -> str:
    template = env.get_template(template_name)
    return template.render(**kwargs)

# Usage:
# prompt = render("analysts/technical.j2", ohlcv=data, indicators=ind)
```
