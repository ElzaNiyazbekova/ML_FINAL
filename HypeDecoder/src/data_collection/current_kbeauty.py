"""Select published 2024-2026 products and reuse the project's training transforms."""
import json
import re
import sys
import time

import requests
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
from bs4 import BeautifulSoup

from src.data_collection import kbeauty as kb

OUT = Path("data/external/kbeauty_2024_2026")
OUT.mkdir(exist_ok=True, parents=True)
SITES = {"sentisenti.com": ("SS", "USD"), "koreanskincare.com": ("KS", "EUR")}


def download():
    cache=Path(".cache")
    cache.mkdir(exist_ok=True)
    paths={f"sentisenti.com{i}.json":f"sentisenti.com/products.json?limit=250&page={i}" for i in range(1,6)}
    for host in ("koreanskincare.com","www.peachandlily.com","www.skincarebyalana.com"):
        paths[host+".json"]=host+"/products.json?limit=250"
    paths["ks-toner.json"]="koreanskincare.com/collections/toner/products.json?limit=250"
    paths["peach.html"]="www.peachandlily.com/products/super-root-ginseng-facial-oil"
    for filename,url in paths.items():
        time.sleep(3)
        response=requests.get("https://"+url,timeout=30)
        response.raise_for_status()
        if filename.endswith(".json") and not response.json()["products"]:
            raise ValueError(url)
        (cache/filename).write_bytes(response.content)


def category(product):
    title = product["title"].lower()
    tags = {s.lower() for s in product["tags"]}
    if tags & {"sheet mask", "sheet masks", "eye mask", "eye patch", "eye patches", "hair", "body", "hair care", "makeup", "body care", "tools", "skincare sets", "sets & boxes"}:
        return
    if re.search(r"\b(sheet|undereye|under-eye|fixer|heel|neck|leg|eyelash|tinting|shoes|hair|body|hand|legs|feet|foot|lash|brow|scalp|shampoo|set|kit|duo|bundle|patches|patch|eye masks?|wipes|nails?|deodorant|cushion|mascara|foundation|pimple patches|sanitizer|tint|gummies|fragrance|primers?)\b",title):
        return
    for pattern, cat in [
        ("lip .*balm|lip .*mask|lip .*oil|lip .*treatment|lip care|lip butter|lip essence|lip serum","lip_treatments"),
        ("eye cream|eye serum|eye gel|eye concentrate|eye treatment|eye balm|eye ampoule","eye_treatments"),
        ("cleanser|cleansing|face wash|foam wash|facial wash","cleansers"),
        ("sun ?screen|sun ?cream|sun ?stick|sun ?fluid|sun ?gel|sun ?serum|sun ?milk|spf ?[1-9]|sun ?cushion","sunscreens"),
        ("tea-trica spot cream|salicylic acid serum|acne treatment|acne gel|blemish cream|trouble spot|acne cream","acne_treatments"),
        ("mask|masque","face_masks"),
        ("mandelic acid serum|glycolic acid serum|lactic acid serum|peeling|peel pad|exfoliat|facial scrub|peel gel","exfoliators"),
        ("mist|facial spray","mists_essences"),
        ("toner","toners"),
        ("face oil|facial oil|serum oil|rosehip oil|squalane oil","face_oils"),
        ("ampoule|serum|booster","face_serums"),
        ("essence","mists_essences"),
        ("cream|emulsion|moisturi|lotion|soothing gel|skin milk","moisturizers")]:
        if re.search(pattern,title):
            return cat


def collect():
    for site, key, prefix, size in [
        ("www.peachandlily.com","Super Root Ginseng Facial Oil","PL","30ml"),
        ("www.skincarebyalana.com","Hydrating Oil Capsules","SA","10ml")]:
        file=Path(".cache")/(site+".json")
        p=next(p for p in json.loads(file.read_bytes())["products"] if key in p["title"])
        if prefix=="PL":
            file=Path(".cache/peach.html")
            inci=str(BeautifulSoup(file.read_bytes(),"html.parser").find(string=re.compile("Panax Ginseng Root Oil",re.I)))
        else:
            inci=BeautifulSoup(p["body_html"],"html.parser").get_text("|",strip=True).split("Ingredients:|")[-1].split("|")[0]
        v=p["variants"][0]
        price=float(v["price"])
        yield dict(product_id=f"{prefix}_{p['id']}",brand_name=p["vendor"],product_name=p["title"],
                   functional_category="face_oils",price_usd=price,size=size,
                   url=f"https://{site}/products/{p['handle']}?variant={v['id']}",
                   source_currency="USD",source_price=price,observed_utc=datetime.fromtimestamp(file.stat().st_mtime,timezone.utc).isoformat(),
                   published_at=p["published_at"],variant=v["title"],inci=inci)
    for site,(prefix,currency) in SITES.items():
        files=sorted(Path(".cache").glob(site+"*.json"))
        if prefix=="KS":
            files.append(Path(".cache/ks-toner.json"))
        for file in files:
            stamp = datetime.fromtimestamp(file.stat().st_mtime,timezone.utc).isoformat()
            for p in json.loads(file.read_bytes())["products"]:
                cat = category(p)
                if not cat or not "2024-01-01" <= p["published_at"][:10] <= min("2026-12-31",stamp[:10]):
                    continue
                text = BeautifulSoup(p["body_html"] or "", "html.parser").get_text("|",strip=True)
                text = " ".join(text.split())
                parts = re.split(r"(?i)(?:^|\|)(?:full (?:list of )?|all )?ingredients?\s*:?\s*\|",text)
                if len(parts)!=2:
                    continue
                inci = parts[-1].replace("|"," ").strip()
                if inci.count(",")<4 or re.search(r'[:!?]|how to use|please (?:note|refer)|shipping|may change|www\.|ingredient list',inci,re.I):
                    continue
                v=p["variants"][0]
                if len(p["variants"])>1 and not re.search(r"\d+\s*(?:ml|g|sheet|pc)",v["title"],re.I):
                    continue
                price=float(v["price"])
                if price<=0:
                    continue
                size=re.search(r"\b\d+(?:\.\d+)?\s*(?:ml|g)\b",v["title"]+" "+text[:24],re.I)
                name=p["title"].strip()
                brand=p["vendor"].strip()
                if name.lower().startswith(brand.lower()+" "):
                    name=name[len(brand):].strip()
                yield dict(product_id=f"{prefix}_{p['id']}",brand_name=brand,product_name=name,
                    functional_category=cat,price_usd=round(price*(1.1306 if currency=="EUR" else 1),2),
                    size=size[0] if size else None,url=f"https://{site}/products/{p['handle']}?variant={v['id']}",
                    source_currency=currency,source_price=price,observed_utc=stamp,published_at=p["published_at"],
                    variant=v["title"],inci=inci)


def select():
    seen = {kb.key(" ".join(json.loads(t))) for t in kb.BASE.ingredient_tokens.dropna()}
    names = {kb.key(r.brand_name+r.product_name) for r in kb.BASE.dropna(subset=["brand_name","product_name"]).itertuples()}
    ids=set()
    for item in collect():
        parsed=kb.parse_ingredients(repr([item["inci"]]))
        if parsed["parse_status"]!="ok":
            continue
        formula=kb.key(" ".join(parsed["ingredient_tokens"]))
        name=kb.key(item["brand_name"]+item["product_name"])
        if formula in seen or name in names or item["product_id"] in ids:
            continue
        ids.add(item["product_id"])
        seen.add(formula)
        names.add(name)
        yield item


if __name__=="__main__":
    if "--download" in sys.argv:
        download()
    if "--collect" in sys.argv:
        d=pd.DataFrame(select())
        print(d.groupby(["functional_category","source_currency"]).size().unstack(),len(d))
        d["has_ml"]=d["size"].str.contains("ml",case=False,na=False)
        d=d.sort_values(["has_ml","published_at"],ascending=False)
        d["rank"]=d.groupby("functional_category").cumcount()
        d=d.sort_values(["rank","has_ml","published_at"],ascending=[True,False,False]).head(500)
        assert len(d)==500 and d.product_id.is_unique and d.published_at.str[:4].isin(["2024","2025","2026"]).all()
        d=d.drop(columns=["rank","has_ml"])
        d.to_json(OUT/"snapshot.json",orient="records",indent=2,force_ascii=False)

    sources=pd.read_json(OUT/"snapshot.json").drop(columns="inci")
    dates=pd.to_datetime(sources.published_at.str[:10])
    assert dates.between("2024-01-01","2026-12-31").all()
    assert (dates<=pd.to_datetime(sources.observed_utc.str[:10])).all()
    assert len(sources)==500 and sources.url.is_unique and sources.product_id.is_unique
    kb.export_snapshot(OUT)
    sources.to_csv(OUT/"sources.csv",index=False)
    for name, columns in [("products_external",kb.BASE.columns),("products_external_v3",kb.V3.columns),
                          ("features",["product_id"]+kb.FEATURES)]:
        df=pd.read_csv(OUT/(name+".csv"))
        assert list(df)==list(columns) and df.product_id.equals(sources.product_id)
    assert df.tokens_text.notna().all() and df.price_usd.gt(0).all()
    assert not df.product_id.isin(pd.read_csv("data/interim/cv_folds.csv").product_id).any()
    print(dates.dt.year.value_counts())
