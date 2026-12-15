"""Claude 연결 (secrets 의 anthropic_api_key 사용)"""
import json
import re

import streamlit as st

from . import store

DEFAULT_MODEL = "claude-sonnet-5-5"


def available():
    return bool(store.secret("anthropic_api_key"))


def model():
    return store.secret("claude_model") or DEFAULT_MODEL


def ask(system, prompt, max_tokens=4000):
    import anthropic
    client = anthropic.Anthropic(api_key=store.secret("anthropic_api_key"))
    msg = client.messages.create(model=model(), max_tokens=max_tokens, system=system,
                                 messages=[{"role": "user", "content": prompt}])
    return "".join(b.text for b in msg.content if getattr(b, "type", "") == "text")


def ask_json(system, prompt, max_tokens=4000):
    """JSON 만 돌려받기. 코드블록·앞뒤 설명이 섞여도 첫 JSON 객체를 꺼냄"""
    text = ask(system + "\n\n반드시 JSON 객체 하나만 출력하세요. 다른 설명은 쓰지 마세요.", prompt, max_tokens)
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        raise ValueError("Claude 응답에서 JSON 을 찾지 못했어요:\n" + text[:500])
    return json.loads(m.group(0))


def missing_notice(what):
    st.info(f"{what} 기능은 Claude API 키가 있어야 해요. Streamlit Cloud 앱 설정 → Secrets 에 "
            "`anthropic_api_key = \"sk-ant-...\"` 를 넣어 주세요. (README_대시보드.md 참고)")
