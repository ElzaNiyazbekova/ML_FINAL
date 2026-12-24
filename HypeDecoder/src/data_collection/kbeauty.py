"""Run from HypeDecoder with python -m src.data_collection.kbeauty [--refresh]."""
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
from src.preprocessing.ingredients_parser import parse_ingredients
from src.preprocessing.model_inputs import add_features, FEATURES
from src.features.category_rubrics import score_tokens_for_category

OUT = Path("data/external/kbeauty")
OUT.mkdir(parents=True, exist_ok=True)
BASE = pd.read_csv("data/labeled/products_labeled.csv")
V3 = pd.read_csv("data/labeled/products_labeled_v3.csv")
CATS = V3.dropna(subset=["target_expanded"]).drop_duplicates("functional_category").set_index("functional_category")
TYPES = dict(zip(["Moisturiser","Cleanser","Serum","Oil","Toner","Mist","Exfoliator","Mask","Eye Care"],
                 ["moisturizers","cleansers","face_serums","face_oils","toners","mists_essences","exfoliators","face_masks","eye_treatments"]))
BRANDS = """Burt's Bees|Manuka Doctor|Dr Hauschka|Frank Body|BARBER PRO|Balance Me|Dr Brandt|Dr. Brandt|Egyptian Magic|Fade Out|Instant Effects|Institut Esthederm|Laura Mercier|Oh K!|Perricone MD|Goldfaden MD|L'Oreal Paris|La Roche-Posay|L'Oréal Paris|Holika Holika|Estée Lauder|Elizabeth Arden|Sanctuary Spa|Molton Brown|The Ordinary|The INKEY List|REN Clean Skincare|First Aid Beauty|Aromatherapy Associates|Peter Thomas Roth|Bubble T|Liz Earle|Frank Body|Neal's Yard Remedies|Sea Magik|Bondi Sands|Pai Skincare|Alpha-H|Skin Doctors|Dr. Hauschka|Dr.Jart+|Bobbi Brown|Emma Hardie|Eve Lom|Sarah Chapman|Aurelia Probiotic Skincare|bareMinerals|Revolution Skincare|Skin Republic|Indeed Labs|BeautyPro|Mario Badescu|this works|Too Faced|Sally Hansen|Natura Bissé|A'kin|BY TERRY|The Chemistry Brand|The Jojoba Company|Erno Laszlo|Dr Dennis Gross|Dr. Dennis Gross|Ecooking""".split("|")


def categorize(name, default):
    n = name.lower()
    if re.search("lip balm|lip treatment|lip oil", n):
        return "lip_treatments"
    if re.search("bronzing|brow|tummy|sunscreen spf15 oil|ritual of namast|self-tan|pillow|makeup|hair|foot|bust|hand cream|legs|tan mist|tanning|fragrance mist",n):
        return
    if re.search(r'\b(body|hair|hand|feet|foot|lip|bath|kit|duo|bundle|trio|set|sheet|patches|wipes|baby|tan|tanning|scalp|beard|shower|lash|pillow|deodorant|nail|after sun|neck)\b|eye mask|make.?up remov|micellar|sleep spray|pillow|setting spray', n):
        return
    if re.search("blemish spot|anti-blemish oil|acne clearing|centella blemish", n):
        return "acne_treatments"
    if re.search("sunscreen|anthelios|sun protection|b-protect|aqua uv|sun mist|face spf|facial spf",n):
        return "sunscreens"
    if "cleansing oil" in n:
        return "cleansers"
    if default == "face_oils" and "oil" not in n:
        return
    if default == "mists_essences" and not re.search("mist|essence|thermal|facial spray",n):
        return
    return default


def collect():
    from bs4 import BeautifulSoup
    import requests
    for file in sorted(Path(".cache/soko").glob("*.html")):
        html = file.read_text(encoding="utf8")
        try:
            blocks = re.findall(r'<script[^>]*type="application/ld\+json"[^>]*>(.*?)</script>', html, re.S)
            items = [json.loads(b) for b in blocks if '"Product"' in b]
            p = next(x for x in items if "offers" in x)
            offer = p["offers"]
            if not isinstance(offer, dict) or offer["priceCurrency"] != "USD":
                continue
            section = html.split("Full List of Ingredients</h6>",1)[1].split("</div>",1)[0]
            inci = BeautifulSoup(section,"html.parser").get_text(" ",strip=True)
            name = p["name"]
            cat = next((v for k,v in [("cleanser|cleansing","cleansers"),("eye cream","eye_treatments"),
                       ("serum|ampoule","face_serums"),("toner","toners"),("essence|mist","mists_essences"),
                       ("cream|moisturizer","moisturizers")] if re.search(k,name,re.I)),None)
            if p.get("category") == "Acne Treatments & Kits":
                continue
            yield ("SG_"+re.search(r"variant=(\d+)",offer["url"])[1],p["url"],p["brand"]["name"],name,
                   categorize(name,cat),float(offer["price"]),"USD",p.get("description",""),inci,
                   datetime.fromtimestamp(file.stat().st_mtime,timezone.utc).isoformat())
        except (StopIteration, IndexError, KeyError, ValueError, AttributeError) as error:
            print("Skipped",file,error)
    archive = Path(".cache/look.zip")
    if not archive.exists():
        response = requests.get("https://www.kaggle.com/api/v1/datasets/download/eward96/skincare-products-and-their-ingredients",timeout=60)
        response.raise_for_status()
        archive.write_bytes(response.content)
    for row in pd.read_csv(archive).dropna().itertuples():
        if row.product_type not in TYPES and row.product_type!="Balm":
            continue
        name = row.product_name.strip()
        brand = next((b for b in BRANDS if name.lower().startswith(b.lower()+" ")),name.split()[0])
        yield ("LF_"+row.product_url.strip("/").split("/")[-1].split(".")[0],row.product_url,brand,
               name[len(brand):].strip(),categorize(name,TYPES.get(row.product_type)),float(row.price.lstrip("£")),
               "GBP",name,row.ingredients,None)


def key(text):
    return re.sub("[^a-z0-9]","",str(text).lower())


def prepare():
    seen = {key(" ".join(json.loads(t))) for t in BASE.ingredient_tokens.dropna()}
    names = {key(r.brand_name+r.product_name) for r in BASE.dropna(subset=["brand_name","product_name"]).itertuples()}
    ids = set(BASE.product_id)
    for pid,url,brand,name,cat,price,currency,desc,inci,stamp in collect():
        if "tummy" in name.lower() or cat not in CATS.index or pid in ids or price <= 0 or not name:
            continue
        sizes = re.findall(r'\b\d+(?:\.\d+)?\s*(?:ml|g)\b',desc,re.I)
        size = sizes[0] if len(set(sizes))==1 else None
        parsed = parse_ingredients(repr([inci]))
        tokens = parsed["ingredient_tokens"]
        if parsed["parse_status"]!="ok" or len(tokens)<3:
            continue
        formula = key(" ".join(tokens))
        identity = key(brand+re.sub(r'\b\d+(?:\.\d+)?\s*(?:ml|g)\b','',name,flags=re.I))
        if formula in seen or identity in names:
            continue
        seen.add(formula)
        names.add(identity)
        ids.add(pid)
        yield dict(product_id=pid,brand_name=brand,product_name=name,functional_category=cat,
                   price_usd=round(price*(1.3764 if currency=="GBP" else 1),2),size=size,
                   url=url,source_currency=currency,source_price=price,observed_utc=stamp,inci=inci)


def build():
    path = OUT/"snapshot.json"
    if "--refresh" in sys.argv:
        candidates = pd.DataFrame(prepare())
        candidates["priority"] = candidates.product_id.str.startswith("SG_") | candidates.brand_name.str.upper().isin(
            ["COSRX","BENTON","HOLIKA HOLIKA","MIZON","LANEIGE","MISSHA","TONYMOLY","KLAIRS","IUNIK","NEOGEN"])
        candidates = candidates.sample(frac=1,random_state=42).sort_values("priority",ascending=False,kind="stable")
        candidates["position"] = candidates.groupby("functional_category").cumcount()
        selected = candidates.sort_values(["priority","position"],ascending=[False,True]).head(500)
        selected.drop(columns=["priority","position"]).to_json(path,orient="records",force_ascii=False,indent=2)
    export_snapshot(OUT)


def export_snapshot(directory):
    path = directory/"snapshot.json"
    rows = []
    for item in json.loads(path.read_text(encoding="utf8")):
        cat = item["functional_category"]
        raw = repr([item.pop("inci")])
        parsed = parse_ingredients(raw)
        tokens = parsed["ingredient_tokens"]
        for k in ("ingredient_tokens","optional_colorants"):
            parsed[k] = json.dumps(parsed[k],ensure_ascii=False)
        rows.append(dict(**item,**parsed,**score_tokens_for_category(tokens,cat),tokens_list=tokens,
                         ingredients=raw,primary_category="Skincare",secondary_category=CATS.loc[cat,"secondary_category"],
                         tertiary_category=CATS.loc[cat,"tertiary_category"],label_status="insufficient_data",
                         rank_status="missing_component",exclusion_reason="missing_loves_and_individual_reviews",
                         flag_missing_ingredients=False,flag_invalid_price=False))
    df = add_features(pd.DataFrame(rows))
    assert df.product_id.is_unique and df.ingredient_tokens.is_unique and df.price_usd.gt(0).all()
    assert not df.ingredient_tokens.isin(BASE.ingredient_tokens).any()
    assert set(df.functional_category)==set(CATS.index)
    for filename,cols in [("products_external",BASE.columns),("products_external_v3",V3.columns),
                          ("features",["product_id"]+FEATURES)]:
        df.reindex(columns=cols).to_csv(directory/(filename+".csv"),index=False)
    print(df.functional_category.value_counts(),df.source_currency.value_counts(),df.size_ml.count())


if __name__=="__main__":
    build()
