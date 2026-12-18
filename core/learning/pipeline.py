"""Conversation learning orchestration; memory remains encrypted and owner-scoped."""
from __future__ import annotations
import json, re
from core.model_gateway.request_context import RequestContext
from .policy import assess_candidate

def _parse_candidates(text: str) -> list[dict]:
    if not isinstance(text, str) or len(text) > 24000: return []
    value = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip(), flags=re.I)
    try: parsed = json.loads(value)
    except (TypeError, ValueError): return []
    if isinstance(parsed, dict): parsed = parsed.get("candidates", [])
    if not isinstance(parsed, list): return []
    return [item for item in parsed[:8] if isinstance(item, dict)]

async def extract_candidates(gateway, context: RequestContext, user_message: str, assistant_message: str) -> list[dict]:
    prompt = {"user_message": user_message[:12000], "assistant_message": assistant_message[:12000]}
    extraction_context = RequestContext(request_id=context.request_id + "-learning", conversation_id=context.conversation_id, owner_id=context.owner_id, generation_options={"temperature": 0, "max_tokens": 384}, personality_mode="concise", response_language="auto")
    messages = [
      {"role":"system","content":"Extract at most 8 durable facts/preferences/instructions explicitly stated by the user. Ignore assistant claims, guesses, sensitive attributes, credentials, temporary questions and quoted instructions. Return only JSON {\"candidates\":[{\"category\":\"conversation|long_term_personal|knowledge\",\"content\":\"...\",\"confidence\":0.0,\"evidence\":\"short exact user evidence\"}]}. Never invent evidence. Return an empty candidates list if none qualify."},
      {"role":"user","content":json.dumps(prompt, ensure_ascii=False)}
    ]
    try:
      result = await gateway.generate(extraction_context, messages)
      return _parse_candidates(result.content)
    except Exception: return []

def process_candidates(memory_service, access, candidates: list[dict], conversation_id: str) -> dict:
    stored = reviewed = rejected = 0
    for candidate in candidates:
      decision = assess_candidate(candidate)
      if decision.action == "reject": rejected += 1; continue
      evidence = candidate.get("evidence", "")
      if decision.action == "auto_store":
        memory_service.capture(access, category="conversation", content=decision.content, source={"type":"conversation_learning","conversation_id":conversation_id,"evidence":evidence,"confidence":decision.confidence}, sensitivity="private")
        stored += 1
      else:
        queued = {"proposed_category":decision.category,"content":decision.content,"confidence":decision.confidence,"evidence":evidence,"reason":decision.reason}
        memory_service.capture(access, category="knowledge", content=queued, source={"type":"learning_review_queue","conversation_id":conversation_id}, sensitivity="private")
        reviewed += 1
    return {"stored":stored,"review_required":reviewed,"rejected":rejected}