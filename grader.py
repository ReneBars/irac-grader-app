
import json, re, math
from dataclasses import dataclass
from typing import Dict, List, Tuple

SECTION_ALIASES = {
    "issue": ["issue", "issues"],
    "rule": ["rule", "rules", "law", "legal rule", "governing rule"],
    "analysis": ["analysis", "application", "apply", "reasoning"],
    "conclusion": ["conclusion", "conclude", "holding", "result"]
}

def normalize(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "")).strip()

def tokenize(text: str) -> List[str]:
    text = text.lower()
    text = re.sub(r"[^a-z0-9\s]", " ", text)
    return [t for t in text.split() if t]

def jaccard_overlap(a: str, b: str) -> float:
    A, B = set(tokenize(a)), set(tokenize(b))
    if not A or not B: return 0.0
    return len(A & B) / len(A | B)

def split_headings(text: str) -> Dict[str, str]:
    sections = { "issue":"", "rule":"", "analysis":"", "conclusion":"" }
    if not text: return sections
    pattern = r"(?im)^\s*(issue|issues|rule|rules|law|analysis|application|conclusion)\s*[:\-–—]?\s*$"
    matches = list(re.finditer(pattern, text))
    if not matches: return sections
    blocks: List[Tuple[str, int, int]] = []
    for i, m in enumerate(matches):
        start = m.end()
        end = matches[i+1].start() if i + 1 < len(matches) else len(text)
        heading = m.group(1).lower()
        blocks.append((heading, start, end))
    for heading, s, e in blocks:
        content = text[s:e].strip()
        for key, aliases in SECTION_ALIASES.items():
            if heading in aliases:
                if key == "analysis" and sections["analysis"]:
                    sections["analysis"] += "\\n" + content
                else:
                    sections[key] = content
                break
    return sections

def heuristics_split(text: str) -> Dict[str, str]:
    sections = { "issue":"", "rule":"", "analysis":"", "conclusion":"" }
    paras = [p.strip() for p in re.split(r"\\n{2,}", text or "") if p.strip()]
    if not paras: return sections
    def has_any(p, words): 
        T = p.lower()
        return any(w in T for w in words)
    sections["issue"] = paras[0]
    if len(paras) >= 2:
        sections["conclusion"] = paras[-1]
    rule_words = ["rule", "requires", "elements", "duty", "breach", "causation", "damages", "reasonable person"]
    analysis_words = ["because", "here", "given", "therefore", "likely", "unlikely", "as a result"]
    middle = paras[1:-1] if len(paras) > 2 else paras[1:]
    rule_bits, analysis_bits = [], []
    for p in middle:
        if has_any(p, rule_words): rule_bits.append(p)
        elif has_any(p, analysis_words): analysis_bits.append(p)
        else: analysis_bits.append(p)
    sections["rule"] = "\\n\\n".join(rule_bits)
    sections["analysis"] = "\\n\\n".join(analysis_bits)
    return sections

def words_count(text: str) -> int:
    return len(tokenize(text))

def sentence_len_stats(text: str) -> Tuple[float, float]:
    sents = re.split(r"[.!?]+", text or "")
    lengths = [len(tokenize(s)) for s in sents if tokenize(s)]
    if not lengths: return (0.0, 0.0)
    avg = sum(lengths)/len(lengths)
    var = sum((x-avg)**2 for x in lengths)/len(lengths)
    return avg, math.sqrt(var)

@dataclass
class CriterionResult:
    id: str
    description: str
    max_points: float
    earned: float
    rationale: str

def score_with_rubric(answer: str, prompt: str, rubric: dict, model: str = "", require_headings: bool = False, min_words_advice: int = 120):
    answer = normalize(answer)
    prompt = normalize(prompt)
    model = normalize(model)
    sections = split_headings(answer)
    has_headings = any(sections.values()) and all(k in sections for k in ["issue","rule","analysis","conclusion"])
    if not has_headings and not require_headings:
        sections = heuristics_split(answer)
    results: List[CriterionResult] = []
    total_words = words_count(answer)
    avg_sent, _ = sentence_len_stats(answer)
    for c in rubric["criteria"]:
        cid = c["id"]; desc = c["description"]; max_pts = float(c["max_points"]); section = c.get("section","Overall")
        keywords = [kw.lower() for kw in c.get("keywords", [])]
        text = answer
        if section == "I": text = sections.get("issue","")
        elif section == "R": text = sections.get("rule","")
        elif section == "A": text = sections.get("analysis","")
        elif section == "C": text = sections.get("conclusion","")
        pts = 0.0; rationale_bits = []
        if section in ["I","R","A","C"]:
            if words_count(text) == 0:
                rationale_bits.append("Section missing or empty.")
            else:
                pts += 0.3 * max_pts
                rationale_bits.append("Section present.")
        else:
            if has_headings:
                pts += 0.5 * max_pts; rationale_bits.append("IRAC headings present.")
            else:
                rationale_bits.append("No explicit IRAC headings.")
            if avg_sent and 12 <= avg_sent <= 30:
                pts += 0.3 * max_pts; rationale_bits.append(f"Readable sentence length (~{avg_sent:.1f} words).")
            else:
                rationale_bits.append(f"Sentence length outside ideal range (~{avg_sent:.1f}).")
        if text:
            toks_joined = " ".join(tokenize(text))
            found = sum(1 for kw in keywords if kw in toks_joined)
            kw_score = min(1.0, found / max(1, int(0.6*len(keywords))))
            pts += 0.4 * max_pts * kw_score
            rationale_bits.append(f"Keyword coverage: {found}/{len(keywords)} (scaled).")
        if cid == "analysis" and prompt and text:
            overlap = jaccard_overlap(text, prompt)
            if overlap >= 0.12:
                pts += 0.3 * max_pts; rationale_bits.append("Uses material facts from the prompt.")
            else:
                rationale_bits.append("Weak linkage to prompt facts.")
        if cid == "conclusion" and text:
            dec_words = ["likely", "unlikely", "therefore", "conclude"]
            if any(w in text.lower() for w in dec_words):
                pts += 0.3 * max_pts; rationale_bits.append("Clear, qualified conclusion language.")
            else:
                rationale_bits.append("Conclusion not explicit/qualified.")
        pts = max(0.0, min(max_pts, pts))
        results.append(CriterionResult(id=cid, description=desc, max_points=max_pts, earned=pts, rationale=" ".join(rationale_bits)))
    model_ov = jaccard_overlap(answer, model) if model else None
    if total_words < min_words_advice:
        results.append(CriterionResult(id="advice_length", description=f"Advisory: At least {min_words_advice} words recommended for depth.", max_points=0, earned=0, rationale=f"Answer length {total_words} words."))
    return results, sections, model_ov
