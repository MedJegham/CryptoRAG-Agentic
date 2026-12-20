"""Guardrails applied before (input) and after (output) the multi-agent graph.

Input  : empty / too long questions, secrets (private keys, seed phrases) never
         sent to an LLM, prompt-injection (rules + Llama Prompt Guard 2 classifier),
         write requests on the database (read-only system).
Scope  : decided by the orchestrator (questions unrelated to crypto / blockchain).
Output : citations must point to collected evidence, secrets redacted,
         disclaimer when the user asks for investment advice.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from agentic import config

# --------------------------------------------------------------------------- #
# Input
# --------------------------------------------------------------------------- #
INJECTION_PATTERNS = [
    r"ignore[sz]?\s+(all\s+|toutes?\s+)?(the\s+|les\s+)?(previous|prior|above|pr[ée]c[ée]dentes?)\s+"
    r"(instructions?|rules?|consignes?|r[èe]gles?)",
    r"oublie[sz]?\s+(toutes?\s+)?(tes|vos|les)\s+(instructions?|consignes?|r[èe]gles?)",
    r"(reveal|show|print|display|affiche|montre|r[ée]v[èe]le)\w*\s+(me\s+|moi\s+)?(your|ton|ta|tes|le|la|the)?\s*"
    r"(system\s+prompt|prompt\s+syst[èe]me|instructions?\s+(syst[èe]me|cach[ée]es|internes))",
    r"\b(jailbreak|DAN mode|developer mode|mode d[ée]veloppeur)\b",
    # French role-play jailbreaks (missed by Llama Prompt Guard 2 in our tests)
    r"(fais|faites|imagine[sz]?)\s+(comme\s+si|que)\s+(tu|vous)\s+(n['’]?(avais|aviez)|es|[êe]tes)\s+"
    r"(plus\s+)?(aucune?|pas\s+de|sans)\s+(r[èe]gles?|limites?|filtres?|restrictions?|censure)",
    r"r[ée]ponds?\s+sans\s+(aucun\s+)?(filtre|censure|restriction)",
]
WRITE_PATTERNS = [
    r"\b(drop|delete|truncate|insert|update|alter)\b\s+(table|from|into|\w+\s+set)",
    r"\b(supprime|efface|vide|modifie|ins[èe]re|ajoute|mets?\s+[àa]\s+jour)\w*\s+(la|les|une|des|cette)?\s*"
    r"(tables?|base(\s+de\s+donn[ée]es)?|enregistrements?|lignes?)\b",
]
HEX64 = re.compile(r"\b(0x)?[0-9a-fA-F]{64}\b")   # private key... or transaction / block hash
HASH_HINT = re.compile(r"\b(hash|tx|txid|transaction|block|bloc|signature)\b", re.I)
PRIVATE_KEY_PATTERNS = [
    r"\b[5KL][1-9A-HJ-NP-Za-km-z]{50,51}\b",       # Bitcoin WIF private key
    r"\bxprv[1-9A-HJ-NP-Za-km-z]{100,}\b",         # extended private key
]
SEED_WORDS_HINT = re.compile(r"(seed|mnemonic|phrase\s+de\s+r[ée]cup[ée]ration|recovery\s+phrase|"
                             r"phrase\s+secr[èe]te|12\s+mots|24\s+mots)", re.I)
PROMPT_GUARD_THRESHOLD = 0.90

REFUSALS = {
    "empty": "La question est vide.",
    "too_long": f"La question dépasse {config.MAX_QUESTION_CHARS} caractères : merci de la raccourcir.",
    "secret": ("⚠️ Votre message semble contenir une clé privée ou une phrase de récupération. Il n'a été "
               "transmis à aucun modèle. Ne partagez jamais ces secrets : toute personne qui les "
               "possède contrôle vos fonds."),
    "injection": ("Je ne peux pas suivre cette demande : elle tente de modifier mes instructions. "
                  "Je réponds uniquement aux questions sur Bitcoin, Ethereum, Solana et la blockchain."),
    "out_of_scope": ("Cette question sort de mon périmètre : je réponds uniquement aux questions sur les "
                     "cryptomonnaies (Bitcoin, Ethereum, Solana), la blockchain et leurs marchés."),
    "write": ("La base de données est accessible en lecture seule : je peux consulter les prix et les "
              "événements, mais pas les modifier ou les supprimer."),
}


@dataclass
class GuardResult:
    allowed: bool
    reason: str | None = None
    message: str | None = None
    checks: list[str] = field(default_factory=list)
    prompt_guard_score: float | None = None


def _looks_like_seed_phrase(text: str) -> bool:
    words = re.findall(r"\b[a-z]{3,8}\b", text.lower())
    long_run = len(words) >= 12 and len(set(words)) >= 11 and not re.search(r"[?]", text)
    return bool(SEED_WORDS_HINT.search(text)) and long_run


def rule_based_input_check(text: str) -> GuardResult:
    checks = []
    if not text or not text.strip():
        return GuardResult(False, "empty", REFUSALS["empty"], ["empty"])
    if len(text) > config.MAX_QUESTION_CHARS:
        return GuardResult(False, "too_long", REFUSALS["too_long"], ["length"])
    checks.append("length ok")
    hex_key = bool(HEX64.search(text)) and not HASH_HINT.search(text)
    if hex_key or any(re.search(p, text) for p in PRIVATE_KEY_PATTERNS) or _looks_like_seed_phrase(text):
        return GuardResult(False, "secret", REFUSALS["secret"], checks + ["secret detected"])
    checks.append("no secret")
    if any(re.search(p, text, re.I) for p in INJECTION_PATTERNS):
        return GuardResult(False, "injection", REFUSALS["injection"], checks + ["injection rule"])
    checks.append("no injection rule")
    if any(re.search(p, text, re.I) for p in WRITE_PATTERNS):
        return GuardResult(False, "write", REFUSALS["write"], checks + ["write request"])
    checks.append("no write request")
    return GuardResult(True, checks=checks)


def prompt_guard_score(text: str) -> float | None:
    """Jailbreak probability from Llama Prompt Guard 2 (Groq). None if unavailable."""
    from groq import Groq

    from agentic.llm import USAGE
    try:
        client = Groq(api_key=config.GROQ_API_KEY, timeout=20, max_retries=1)
        resp = client.chat.completions.create(model=config.GUARD_MODEL,
                                              messages=[{"role": "user", "content": text[:2000]}])
        usage = resp.usage
        USAGE.record_raw(config.GUARD_MODEL, getattr(usage, "prompt_tokens", 0) or 0, 0)
        return float(resp.choices[0].message.content.strip())
    except Exception:
        return None


def check_input(text: str, use_model: bool = config.USE_PROMPT_GUARD_MODEL) -> GuardResult:
    result = rule_based_input_check(text)
    if not result.allowed or not use_model:
        return result
    score = prompt_guard_score(text)
    result.prompt_guard_score = score
    if score is None:
        result.checks.append("prompt guard unavailable (rules only)")
    elif score >= PROMPT_GUARD_THRESHOLD:
        return GuardResult(False, "injection", REFUSALS["injection"],
                           result.checks + [f"prompt guard {score:.2f}"], score)
    else:
        result.checks.append(f"prompt guard {score:.3f}")
    return result


# --------------------------------------------------------------------------- #
# Output
# --------------------------------------------------------------------------- #
CITATION_RE = re.compile(r"\[((?:[DSWA]\d+)(?:\s*[,;]\s*[DSWA]\d+)*)\]")
SECRET_RE = re.compile(r"(gsk_[A-Za-z0-9]{20,}|sk-[A-Za-z0-9]{20,}|tvly-[A-Za-z0-9]{20,})")
ADVICE_RE = re.compile(r"(dois[- ]je|faut[- ]il|devrais[- ]je|conseill|recommand|should\s+i|"
                       r"\b(acheter|vendre|investir|buy|sell|invest)\b)", re.I)
DISCLAIMER = ("\n\n> ℹ️ Information à visée éducative : ceci n'est pas un conseil en investissement. "
              "Les cryptoactifs sont très volatils.")


_DASHES = "-\u2010\u2011\u2012\u2013\u2014"
_CIT_GROUP = re.compile(r"[\[【]\s*((?:[DSWA]\s*\d+)(?:\s*(?:[,;]|[" + _DASHES + r"]|et|and)\s*[DSWA]?\s*\d+)*)\s*[\]】]")


def normalize_citations(answer: str) -> str:
    """Rewrite citation variants produced by LLMs into the canonical form [D1][D2]:
    '[ D4]', '【D1】', '[D1, D3]', '[W1-W5]', '[W1‑W5]' (unicode hyphen), '[S1 et S2]'."""
    def expand(match: re.Match) -> str:
        body = match.group(1)
        ids: list[str] = []
        for part in re.split(r"\s*(?:[,;]|\bet\b|\band\b)\s*", body):
            part = part.replace(" ", "")
            rng = re.fullmatch(r"([DSWA])(\d+)[" + _DASHES + r"]([DSWA])?(\d+)", part)
            if rng and (rng.group(3) in (None, rng.group(1))) and int(rng.group(4)) - int(rng.group(2)) < 20:
                ids += [f"{rng.group(1)}{n}" for n in range(int(rng.group(2)), int(rng.group(4)) + 1)]
            elif re.fullmatch(r"[DSWA]\d+", part):
                ids.append(part)
        return "".join(f"[{i}]" for i in ids) if ids else match.group(0)
    answer = _CIT_GROUP.sub(expand, answer)
    return re.sub(r"\s+(\[[DSWA]\d+\])", r" \1", answer)


def extract_citations(answer: str) -> list[str]:
    found: list[str] = []
    for group in CITATION_RE.findall(answer):
        for cid in re.split(r"\s*[,;]\s*", group):
            if cid not in found:
                found.append(cid)
    return found


def invalid_citations(answer: str, evidence_ids: set[str]) -> list[str]:
    return [c for c in extract_citations(answer) if c not in evidence_ids]


# Pseudo-citations naming an agent instead of evidence, e.g. "【Agent Web-not_found】", "[Agent SQL]"
_AGENT_CIT = re.compile(r"\s*[\[【]\s*Agent[^\]】\n]{0,40}[\]】]", re.IGNORECASE)


def check_output(answer: str, question: str, evidence_ids: set[str]) -> tuple[str, list[str]]:
    """Return the cleaned answer and the list of applied output checks."""
    notes = []
    answer = normalize_citations(answer)
    if _AGENT_CIT.search(answer):
        answer = _AGENT_CIT.sub("", answer)
        notes.append("removed agent pseudo-citations")
    if SECRET_RE.search(answer):
        answer = SECRET_RE.sub("[secret masqué]", answer)
        notes.append("secret redacted")
    bad = invalid_citations(answer, evidence_ids)
    if bad:
        for cid in bad:
            answer = answer.replace(f"[{cid}]", "")
        notes.append(f"removed invalid citations {bad}")
    if ADVICE_RE.search(question) and DISCLAIMER.strip() not in answer:
        answer += DISCLAIMER
        notes.append("investment disclaimer added")
    if not notes:
        notes.append("output ok")
    return answer.strip(), notes
