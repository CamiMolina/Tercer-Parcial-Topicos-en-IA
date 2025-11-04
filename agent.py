import os
from typing import Optional
from dotenv import load_dotenv

load_dotenv()

import dspy
import openai

DSPY_MODEL = os.getenv("DSPY_MODEL", "openai/gpt-4o-mini")
DSPY_MAX_TOKENS = int(os.getenv("DSPY_MAX_TOKENS", "4000"))
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")


def configure_llm() -> Optional[dspy.LM]:
    """Configure and return a dspy LM instance. Returns None if configuration fails."""
    try:
        llm = dspy.LM(model=DSPY_MODEL, max_tokens=DSPY_MAX_TOKENS)
        dspy.settings.configure(lm=llm)
        return llm
    except Exception:
        return None


def llm_generate(prompt: str, temperature: float = 0.8, max_tokens: Optional[int] = None) -> str:
    """Generate text using dspy LM when available, otherwise fall back to OpenAI python client.

    Returns the text content or an error string starting with [LLM_ERROR].
    """
    max_tokens = max_tokens or DSPY_MAX_TOKENS
    llm = configure_llm()
    import dspy
    import openai
    import threading

    DSPY_MODEL = os.getenv("DSPY_MODEL", "openai/gpt-4o-mini")
    DSPY_MAX_TOKENS = int(os.getenv("DSPY_MAX_TOKENS", "4000"))
    OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")

    # Cache the configured dspy LM to avoid re-creating it on every call.
    _LLM = None
    _LLM_LOCK = threading.Lock()


    def _get_llm():
        """Return a configured dspy LM instance, or None if configuration fails.

        This caches the created LM in a module-global so multiple calls are cheap.
        """
        global _LLM
        if _LLM is not None:
            return _LLM

        with _LLM_LOCK:
            if _LLM is not None:
                return _LLM
            try:
                lm = dspy.LM(model=DSPY_MODEL, max_tokens=DSPY_MAX_TOKENS)
                # dspy may require configuring a global settings object in some versions;
                try:
                    dspy.settings.configure(lm=lm)
                except Exception:
                    # non-fatal; continue
                    pass
                _LLM = lm
                return _LLM
            except Exception:
                _LLM = None
                return None


    def llm_generate(prompt: str, temperature: float = 0.8, max_tokens: Optional[int] = None) -> str:
        """Generate text using the configured DSPy LM when available.

        Behavior:
        - Try to use a cached dspy LM instance.
        - If that fails, fall back to the OpenAI python client when OPENAI_API_KEY is set.
        - Returns the generated text string; on errors returns a string starting with "[LLM_ERROR]".
        """
        max_tokens = max_tokens or DSPY_MAX_TOKENS

        llm = _get_llm()
        if llm is not None:
            try:
                # dspy LM objects are typically callable; pass the prompt and options
                resp = llm(prompt, temperature=temperature, max_tokens=min(max_tokens, DSPY_MAX_TOKENS))
                # Many dspy wrappers provide .text on the result.
                if hasattr(resp, "text"):
                    return resp.text
                # fall back to str()
                return str(resp)
            except Exception as e:
                # continue to OpenAI fallback
                fallback_err = f"[LLM_ERROR] dspy LM failed: {e}"
        else:
            fallback_err = None

        # Fallback to OpenAI python client
        if OPENAI_API_KEY:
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
                return f"[LLM_ERROR] openai fallback failed: {e}"

        return fallback_err or "[ERROR] No LLM available. Set OPENAI_API_KEY or ensure dspy is configured."
