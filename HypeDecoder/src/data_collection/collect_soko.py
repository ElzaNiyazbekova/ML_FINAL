import requests,time,json,re
from pathlib import Path
from datetime import datetime,timezone

BASE = "https://sokoglam.com"
CACHE = Path(".cache/soko")
CACHE.mkdir(exist_ok=True, parents=True)

def fetch(path, name):
    file = CACHE / name
    if file.exists():
        return file.read_bytes()
    time.sleep(1.6)
    try:
        response = requests.get(BASE + path, timeout=14)
        if response.status_code == 429:
            time.sleep(int(response.headers.get("Retry-After","4")))
        response.raise_for_status()
        file.write_bytes(response.content)
        return response.content
    except (requests.RequestException,ValueError) as e:
        print(name,e,flush=True)
        return b""

if __name__ == "__main__":
    handles = []
    for page in range(1,10):
        raw = fetch("/products.json?limit=250" + (f"&page={page}" if page>1 else ""),f"{page}.json")
        if raw:
            products = json.loads(raw)["products"]
            handles.extend(p["handle"] for p in products if re.search("cream|cleanser|mask|toner|serum|sunscreen|essence|mist|oil|ampoule|moisturizer|exfoliator|acne", p["handle"]) and not re.search("bundle|set-|mini-|lip-|body-|hand-|hair-", p["handle"]))
            if len(products)<250:
                break
    print(len(handles),flush=True)
    for handle in dict.fromkeys(handles):
        fetch("/products/"+handle, handle+".html")
