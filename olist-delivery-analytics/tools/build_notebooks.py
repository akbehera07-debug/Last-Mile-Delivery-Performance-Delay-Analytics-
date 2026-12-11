"""Execute the `# %%` cell scripts in src/ and write Jupyter notebooks (with outputs and figures) to notebooks/.

No Jupyter install needed: cells are run with exec(), stdout / last-expression values / matplotlib figures are captured and
written in nbformat-4 JSON. Open the resulting .ipynb files in Jupyter, VS Code or GitHub - outputs are already there.
Usage:  python tools/build_notebooks.py
"""
import ast, base64, contextlib, io, json, os, re, sys, traceback
from pathlib import Path

os.environ["MPLBACKEND"] = "Agg"
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parent.parent
SRC, OUT = ROOT / "src", ROOT / "notebooks"
OUT.mkdir(exist_ok=True)
sys.path.insert(0, str(SRC))
os.chdir(ROOT)

SCRIPTS = {
    "01_data_cleaning.py": "01_data_cleaning_validation.ipynb",
    "02_sql_analysis.py": "02_sql_analysis.ipynb",
    "03_kpi_eda.py": "03_kpi_tracking_eda.ipynb",
    "04_statistical_analysis.py": "04_hypothesis_testing_anomalies.ipynb",
}


def split_cells(text):
    cells, cur, kind = [], [], "code"
    for line in text.splitlines():
        m = re.match(r"# %%(\s*\[markdown\])?\s*$", line)
        if m:
            if "".join(cur).strip():
                cells.append((kind, "\n".join(cur).strip("\n")))
            cur, kind = [], ("markdown" if m.group(1) else "code")
        else:
            cur.append(line)
    if "".join(cur).strip():
        cells.append((kind, "\n".join(cur).strip("\n")))
    return cells


def md_source(src):
    return "\n".join(l[2:] if l.startswith("# ") else l.lstrip("#") for l in src.splitlines())


def lines(s):
    parts = s.splitlines(keepends=True)
    return parts


def run_cell(src, ns):
    outputs, stream = [], io.StringIO()
    shown = []
    plt.show = lambda *a, **k: shown.append(True)
    tree = ast.parse(src)
    last = None
    if tree.body and isinstance(tree.body[-1], ast.Expr):
        last = ast.Expression(tree.body.pop().value)
    with contextlib.redirect_stdout(stream):
        exec(compile(tree, "<cell>", "exec"), ns)
        value = eval(compile(last, "<cell>", "eval"), ns) if last is not None else None
    if stream.getvalue():
        outputs.append({"output_type": "stream", "name": "stdout", "text": lines(stream.getvalue())})
    for num in plt.get_fignums():
        fig = plt.figure(num)
        buf = io.BytesIO()
        fig.savefig(buf, format="png", dpi=110, bbox_inches="tight")
        outputs.append({"output_type": "display_data", "metadata": {},
                        "data": {"image/png": base64.b64encode(buf.getvalue()).decode(), "text/plain": ["<Figure>"]}})
    plt.close("all")
    if value is not None:
        import pandas as pd
        txt = value.to_string() if isinstance(value, (pd.DataFrame, pd.Series)) else repr(value)
        data = {"text/plain": lines(txt)}
        if isinstance(value, pd.DataFrame):
            data["text/html"] = lines(value.head(60).to_html(max_rows=60))
        outputs.append({"output_type": "execute_result", "execution_count": None, "metadata": {}, "data": data})
    return outputs


for script, nb_name in SCRIPTS.items():
    ns = {"__name__": "__main__", "__file__": str(SRC / script)}
    nb_cells, count = [], 0
    for kind, src in split_cells((SRC / script).read_text()):
        if kind == "markdown":
            nb_cells.append({"cell_type": "markdown", "metadata": {}, "source": lines(md_source(src))})
            continue
        count += 1
        try:
            outs = run_cell(src, ns)
        except Exception:
            print(f"!! {script}: cell {count} failed\n{traceback.format_exc()}")
            raise
        nb_cells.append({"cell_type": "code", "execution_count": count, "metadata": {}, "source": lines(src), "outputs": outs})
    nb = {"cells": nb_cells, "nbformat": 4, "nbformat_minor": 5,
          "metadata": {"kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
                       "language_info": {"name": "python"}}}
    (OUT / nb_name).write_text(json.dumps(nb, indent=1))
    print(f"wrote notebooks/{nb_name}  ({count} code cells)")
