
from flask import Flask, render_template, request
import json, os, datetime
from grader import score_with_rubric

app = Flask(__name__)

def load_rubrics():
    rubrics = {}
    root = os.path.join(os.path.dirname(__file__), "rubrics")
    for name in os.listdir(root):
        if name.endswith(".json"):
            with open(os.path.join(root, name), "r", encoding="utf-8") as f:
                data = json.load(f)
                rubrics[data["id"]] = data
    return rubrics

RUBRICS = load_rubrics()

@app.route("/", methods=["GET"])
def index():
    samples_dir = os.path.join(os.path.dirname(__file__), "samples")
    sample_prompt = open(os.path.join(samples_dir, "negligence_hypo.txt"), encoding="utf-8").read()
    sample_model = open(os.path.join(samples_dir, "negligence_model.txt"), encoding="utf-8").read()
    rubrics_list = [(rid, RUBRICS[rid]["title"]) for rid in RUBRICS]
    rubrics_list.sort(key=lambda x: x[1])
    return render_template("index.html",
                           rubrics=rubrics_list,
                           sample_prompt=sample_prompt,
                           sample_model=sample_model,
                           year=datetime.datetime.now().year)

@app.route("/grade", methods=["POST"])
def grade():
    rid = request.form.get("rubric_id")
    prompt = request.form.get("prompt","")
    model = request.form.get("model","")
    answer = request.form.get("answer","")
    rubric = RUBRICS.get(rid) or list(RUBRICS.values())[0]
    results, sections, model_overlap = score_with_rubric(answer, prompt, rubric, model=model, require_headings=False, min_words_advice=120)
    total_max = sum(r.max_points for r in results if r.max_points > 0)
    total_pts = sum(r.earned for r in results)
    rows = [dict(id=r.id, description=r.description, max_points=r.max_points, earned=round(r.earned,2), rationale=r.rationale) for r in results if r.max_points > 0]
    total = {"earned": round(total_pts, 2), "max": round(total_max, 2) if total_max else 0, "percent": round(100*total_pts/total_max, 1) if total_max else 0.0}
    return render_template("result.html", total=total, rows=rows, rubric=rubric, sections=sections, model_overlap=model_overlap, year=datetime.datetime.now().year)

if __name__ == "__main__":
    app.run(debug=True)
