import json
import subprocess
import sys

from agent_ops import resources

LH = {"name": "AgentOps_LH", "id": "lh-id", "workspace_id": "ws-id"}


def source(nb, sep="\n"):
    return sep.join("".join(c["source"]) for c in nb["cells"] if c["cell_type"] == "code")


def test_rendered_transform_notebook_runs_the_tested_code(tmp_path):
    nb = json.loads(resources.render_notebook("Transform_AgentOps_NB", LH))
    cell = next("".join(c["source"]) for c in nb["cells"] if "MODULES" in "".join(c["source"]))
    check = cell + "\nfrom agent_ops.core import transform\nfrom agent_ops import candidates\n" \
                   "import agent_ops\nprint(agent_ops.__file__)\nprint(MAPS['surface_map.csv'][:12])\n"
    (tmp_path / "check.py").write_text(check, "utf-8")
    out = subprocess.run([sys.executable, "-I", "check.py"], cwd=tmp_path, capture_output=True, text=True)
    assert out.returncode == 0, out.stderr
    assert "src" not in out.stdout.splitlines()[0]
    assert out.stdout.splitlines()[1] == "source_value"


def test_every_notebook_cell_compiles():
    for name in ("Load_AgentOps_NB", "Transform_AgentOps_NB"):
        nb = json.loads(resources.render_notebook(name, LH))
        compile(source(nb), name, "exec")
        assert nb["metadata"]["dependencies"]["lakehouse"]["default_lakehouse"] == "lh-id"


def test_load_notebook_has_a_parameters_cell():
    nb = json.loads(resources.render_notebook("Load_AgentOps_NB", LH))
    tagged = [c for c in nb["cells"] if "parameters" in c["metadata"].get("tags", [])]
    assert len(tagged) == 1 and "days" in "".join(tagged[0]["source"])


def test_pipeline_placeholders_are_all_filled():
    text = resources.render_text("pipeline/AgentOps_Daily_PL.json",
                                 {"WORKSPACE_ID": "w", "LOAD_NOTEBOOK_ID": "l", "TRANSFORM_NOTEBOOK_ID": "t"})
    assert "{{" not in text
    json.loads(text)
