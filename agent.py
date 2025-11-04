import os
import threading
from typing import Optional
from dotenv import load_dotenv

load_dotenv()

try:
    import dspy
except Exception:
    dspy = None

try:
    import openai
except Exception:
    openai = None

DSPY_MODEL = os.getenv("DSPY_MODEL", "openai/gpt-4o-mini")
DSPY_MAX_TOKENS = int(os.getenv("DSPY_MAX_TOKENS", "4000"))
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")

# module-level cached dspy LM and lock
_LLM = None
_LLM_LOCK = threading.Lock()


def _init_dspy_lm():
    global _LLM
    if dspy is None:
        return None
    if _LLM is not None:
        return _LLM
    with _LLM_LOCK:
        if _LLM is not None:
            return _LLM
        try:
            lm = dspy.LM(model=DSPY_MODEL, max_tokens=DSPY_MAX_TOKENS)
            try:
                # some dspy versions require global settings
                dspy.settings.configure(lm=lm)
            except Exception:
                pass
            _LLM = lm
            return _LLM
        except Exception:
            _LLM = None
            return None


def llm_generate(prompt: str, temperature: float = 0.8, max_tokens: Optional[int] = None) -> str:
    """Generate text using DSPy when available, otherwise fall back to OpenAI.

    Returns generated text. Raises RuntimeError on failure so callers receive a clear exception
    which upstream handlers can convert to HTTP 502.
    """
    max_tokens = max_tokens or DSPY_MAX_TOKENS

    # Try dspy LM first
    lm = _init_dspy_lm()
    last_err = None
    if lm is not None:
        try:
            resp = lm(prompt, temperature=temperature, max_tokens=min(max_tokens, DSPY_MAX_TOKENS))
            # many dspy responses expose .text
            if hasattr(resp, "text"):
                return resp.text
            # if resp is string-like
            return str(resp)
        except Exception as e:
            last_err = f"dspy LM failed: {e}"

    # Fall back to OpenAI python client if available
    if OPENAI_API_KEY and openai is not None:
        try:
            openai.api_key = OPENAI_API_KEY
            resp = openai.ChatCompletion.create(
                model=DSPY_MODEL,
                messages=[{"role": "user", "content": prompt}],
                max_tokens=min(max_tokens, 1500),
                temperature=temperature,
            )
            return resp["choices"][0]["message"]["content"].strip()
        except Exception as e:
            raise RuntimeError(f"OpenAI fallback failed: {e}")

    # If we reach here, no usable LLM available
    if last_err:
        raise RuntimeError(last_err)
    raise RuntimeError("No LLM available. Install/configure dspy or set OPENAI_API_KEY.")
