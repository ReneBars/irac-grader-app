
import json, os
from grader import score_with_rubric
rubric = json.load(open(os.path.join("rubrics","negligence.json"), encoding="utf-8"))
prompt = open(os.path.join("samples","negligence_hypo.txt"), encoding="utf-8").read()
model = open(os.path.join("samples","negligence_model.txt"), encoding="utf-8").read()
answer = """Issue: Whether Dan is liable to Paula for negligence.

Rule: Negligence requires duty, breach, causation (actual and proximate), and damages. The standard is a reasonable person. Proximate cause depends on foreseeability.

Analysis: Here, Paula is a foreseeable cyclist on the sidewalk near a driveway. Because Dan failed to check his blind spot despite a posted warning, a factfinder could find breach. The collision likely would not have occurred but for failing to look; and injury from backing into a cyclist is a foreseeable result. Paula suffered a broken wrist and missed work (damages).

Conclusion: Therefore, it is likely that Dan is liable for negligence.
"""
results, sections, model_ov = score_with_rubric(answer, prompt, rubric, model=model, require_headings=False, min_words_advice=120)
print("Total points:", sum(r.earned for r in results), "/", sum(r.max_points for r in results if r.max_points>0))
for r in results:
    print(f"- {r.id}: {r.earned}/{r.max_points} :: {r.rationale}")
