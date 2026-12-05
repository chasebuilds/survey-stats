import tomllib

import pytest

from survey_stats.codebook import codebook_from_toml_text
from survey_stats.generate import codebook_toml, generate, themes_toml
from survey_stats.pipeline import analyze


@pytest.fixture(scope="session")
def synthetic():
    header, rows, truth = generate(800, seed=11)
    cb = codebook_from_toml_text(codebook_toml())
    themes = tomllib.loads(themes_toml())["themes"]
    return {"header": header, "rows": rows, "truth": truth, "cb": cb, "themes": themes,
            "results": analyze(rows, cb, themes, sources={"data": "responses.csv"})}


SMALL_TOML = """
[survey]
id = "id"
duration = "secs"

[cleaning]
speeder_ratio = 0.5
straightline_min_items = 3

[[attention_checks]]
variable = "attn"
pass = [2]

[banner]
columns = ["grp"]
low_base = 1

[[variables]]
name = "secs"
type = "numeric"

[[variables]]
name = "grp"
type = "single"
values = { "1" = "Group one", "2" = "Group two" }

[[variables]]
name = "g1"
type = "likert"
grid = "g"
min = 1
max = 5

[[variables]]
name = "g2"
type = "likert"
grid = "g"
min = 1
max = 5

[[variables]]
name = "g3"
type = "likert"
grid = "g"
min = 1
max = 5

[[variables]]
name = "attn"
type = "single"
values = { "1" = "No", "2" = "Yes" }
"""


@pytest.fixture
def small_cb():
    return codebook_from_toml_text(SMALL_TOML)
