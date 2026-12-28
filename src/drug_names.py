"""Turn a prescription description into its generic ingredients.

"24 HR Metformin hydrochloride 500 MG Extended Release Oral Tablet"
becomes ["metformin"]. Combination products give one name per ingredient.
"""

import re

# Products whose description gives only a brand name.
BRANDS = {
    "camila": ["norethindrone"],
    "errin": ["norethindrone"],
    "estrostep fe": ["ethinyl estradiol", "ferrous fumarate", "norethindrone"],
    "jolivette": ["norethindrone"],
    "kyleena": ["levonorgestrel"],
    "levora": ["ethinyl estradiol", "levonorgestrel"],
    "liletta": ["levonorgestrel"],
    "mirena": ["levonorgestrel"],
    "natazia": ["dienogest", "estradiol"],
    "norinyl": ["mestranol", "norethindrone"],
    "nuvaring": ["ethinyl estradiol", "etonogestrel"],
    "ortho tri-cyclen": ["ethinyl estradiol", "norgestimate"],
    "pulmozyme": ["dornase alfa"],
    "seasonique": ["ethinyl estradiol", "levonorgestrel"],
    "trinessa": ["ethinyl estradiol", "norgestimate"],
    "verzenio": ["abemaciclib"],
    "yaz": ["drospirenone", "ethinyl estradiol"],
}

# Names where the last word is part of the drug, not a removable salt.
WHOLE_NAMES = {"ferrous sulfate", "ferrous fumarate", "magnesium sulfate"}

SALTS = {
    "acetate", "bitartrate", "bromide", "hydrobromide", "hydrochloride",
    "hydrocholoride", "macrocrystals", "maleate", "modified", "monohydrate",
    "porcine", "potassium", "propionate", "sodium", "succinate", "sulfate",
}

_PACKAGE_PREFIX = re.compile(
    r"^(nda\d+\s+)?(abuse-deterrent\s+)?([\d.]+\s*(ml|hr|actuat|day)\s+)?"
)
_DOSE_ONWARD = re.compile(r"\s[\d.]+\s*(mg|mcg|ug|g|unt|meq|ml)\b.*$")
_FORM_ONWARD = re.compile(r"\s(transdermal|topical|oral|injection|injectable)\b.*$")
_BRAND_IN_BRACKETS = re.compile(r"\[[^\]]*\]")
_NOT_GENERIC = re.compile(r"\b(pack|system|ring|patch|tablet|capsule)\b")


def generic_ingredients(description: str) -> list[str]:
    """Sorted generic names, or the cleaned text itself if no rule applies."""
    text = " ".join(_BRAND_IN_BRACKETS.sub(" ", description.lower()).split())
    for brand, ingredients in BRANDS.items():
        if re.match(rf"{re.escape(brand)}\b", text):
            return ingredients

    text = _PACKAGE_PREFIX.sub("", text)
    names = set()
    for part in text.split(" / "):
        part = _FORM_ONWARD.sub("", _DOSE_ONWARD.sub("", part))
        names.update(_without_salt(name.strip()) for name in part.split("/"))
    return sorted(names - {""}) or [text]


def is_recognised(ingredients: list[str]) -> bool:
    """False when packaging words are left, which suggests an unlisted brand."""
    return not any(_NOT_GENERIC.search(name) for name in ingredients)


def _without_salt(name: str) -> str:
    words = name.split()
    while len(words) > 1 and words[-1] in SALTS and " ".join(words) not in WHOLE_NAMES:
        words.pop()
    return " ".join(words)
