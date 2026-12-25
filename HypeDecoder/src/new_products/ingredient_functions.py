"""Plain-language ingredient functions for display. Not a model input.

Three sources, always reported with the result:
  project  - dictionaries in src/features/category_rubrics.py
  added    - names listed here from general cosmetic-chemistry knowledge
  pattern  - inferred from the form of the INCI name (e.g. "... seed oil")
A name shows what an ingredient is normally used for. It cannot show its
concentration or how well the product works.
"""
import re

from src.features import category_rubrics as lexicon

FUNCTIONS = {
    "humectant": "Draws water into the skin",
    "emollient": "Softens and smooths the skin",
    "occlusive": "Forms a layer that slows water loss",
    "barrier_lipid": "Skin-type lipid that supports the barrier",
    "soothing": "Used to calm the skin",
    "antioxidant": "Helps protect the skin or the formula from oxidation",
    "exfoliant": "Loosens dead skin cells",
    "retinoid": "Vitamin A type or retinol-like ingredient for texture and lines",
    "blemish": "Used against blemishes",
    "brightening": "Used to even out skin tone",
    "uv_filter": "Filters UV light",
    "peptide": "Peptide, used as a skin conditioner",
    "protein": "Protein or amino acid, conditions and helps hold water",
    "nucleic_acid": "DNA-derived ingredient (PDRN type), used as a skin conditioner",
    "vitamin": "Vitamin or related skin conditioner",
    "ferment": "Fermented ingredient, used as a skin conditioner",
    "plant_extract": "Plant or algae extract, effect depends on the plant",
    "surfactant": "Cleans by lifting oil and dirt",
    "emulsifier": "Keeps oil and water mixed",
    "thickener": "Gives texture or forms a film",
    "absorbent": "Absorbs oil or adds a powder feel",
    "silicone": "Silicone, gives slip and a smooth feel",
    "preservative": "Keeps the product from spoiling",
    "ph_adjuster": "Sets or steadies the pH",
    "chelator": "Binds metal traces to keep the formula stable",
    "solvent": "Dissolves or carries other ingredients",
    "fragrance": "Adds scent, can irritate sensitive skin",
    "colorant": "Adds colour",
}

# Functions people usually look for, as opposed to formula support.
KEY_FUNCTIONS = (
    "uv_filter", "exfoliant", "retinoid", "blemish", "brightening", "barrier_lipid",
    "soothing", "antioxidant", "peptide", "nucleic_acid", "humectant", "occlusive",
)

PROJECT = {
    "humectant": lexicon.HUMECTANTS,
    "emollient": lexicon.EMOLLIENTS,
    "occlusive": lexicon.OCCLUSIVES,
    "soothing": lexicon.SOOTHING_BARRIER,
    "antioxidant": lexicon.ANTIOXIDANTS,
    "exfoliant": lexicon.EXFOLIANTS_CHEMICAL,
    "surfactant": lexicon.SURFACTANTS,
    "absorbent": lexicon.CLAYS_ABSORBENTS,
    "uv_filter": lexicon.UV_FILTERS,
}


def _names(text):
    return [name.strip() for name in text.split(";") if name.strip()]


# These replace the project entry. The project families were built as model
# features, and some memberships would mislead a reader (citric acid is mostly
# a pH adjuster, silica is mostly a powder, marula oil is not a humectant).
_OVERRIDE = {
    ("ph_adjuster",): "citric acid; malic acid; tartaric acid; sodium bicarbonate",
    ("chelator",): "phytic acid",
    ("emollient",): "sclerocarya birrea seed oil; caprylic/capric triglyceride; mineral oil; jojoba esters",
    ("emollient", "thickener"): "cetyl alcohol; stearyl alcohol; cetearyl alcohol; behenyl alcohol",
    ("emulsifier", "thickener"): "stearic acid",
    ("emulsifier",): "glyceryl stearate; cetearyl olivate; sorbitan olivate; polysorbate 20; polysorbate 60; "
    "polyglyceryl-10 laurate; polyglyceryl-4 caprate; poloxamer 184; lecithin; peg-6 caprylic/capric glycerides",
    ("humectant", "preservative"): "caprylyl glycol",
    ("humectant", "solvent"): "propylene glycol; butylene glycol; dipropylene glycol; propanediol",
    ("emollient", "preservative"): "glyceryl caprylate",
    ("humectant",): "sucrose",
    ("humectant", "exfoliant"): "gluconolactone",
    ("absorbent",): "silica; hydrated silica; microcrystalline cellulose; kaolin; bentonite; pumice; "
    "oryza sativa (rice) powder; oryza sativa (rice) bran powder; juglans regia (walnut) shell powder",
    ("thickener",): "cellulose; magnesium aluminum silicate",
    ("barrier_lipid",): "cholesterol; phytosphingosine; ceramide np; ceramide ap; ceramide eop; ceramide ng; ceramide ns",
    ("retinoid",): "retinol; retinal; retinyl palmitate; hydroxypinacolone retinoate; adapalene; bakuchiol",
    ("protein",): "histidine",
    ("soothing", "brightening"): "niacinamide",
    ("blemish", "exfoliant"): "salicylic acid; azelaic acid",
    ("antioxidant", "plant_extract"): "camellia sinensis leaf extract; punica granatum extract; "
    "vitis vinifera (grape) seed extract; rosmarinus officinalis (rosemary) leaf extract",
    ("soothing", "plant_extract"): "centella asiatica extract; calendula officinalis flower extract; "
    "chamomilla recutita (matricaria) flower extract; avena sativa (oat) kernel extract",
    ("antioxidant", "brightening"): "ascorbic acid; 3-o-ethyl ascorbic acid; ascorbyl glucoside; "
    "sodium ascorbyl phosphate; magnesium ascorbyl phosphate; tetrahexyldecyl ascorbate; glutathione",
}

_ADDED = {
    ("solvent",): "water; tripropylene glycol; ethoxydiglycol; dimethyl isosorbide; diethoxyethyl succinate; "
    "isododecane; sea water; propylene carbonate; c11-13 isoalkane; triethyl citrate",
    ("solvent", "absorbent"): "alcohol; ethanol; alcohol denat; alcohol denat.",
    ("humectant", "preservative"): "1,2-hexanediol; pentylene glycol; octanediol; ethyl hexanediol; hexylene glycol; decylene glycol",
    ("humectant", "solvent"): "methylpropanediol; isopentyldiol; 2,3-butanediol",
    ("preservative",): "ethylhexylglycerin; hydroxyacetophenone; phenoxyethanol; sodium benzoate; potassium sorbate; "
    "benzyl glycol; dehydroacetic acid; chlorphenesin; methylparaben; potassium benzoate; phenylpropanol; "
    "caprylhydroxamic acid; o-cymen-5-ol; levulinic acid; sodium levulinate; chlorhexidine digluconate; "
    "raspberry ketone; benzyl alcohol; benzoic acid; cetylpyridinium chloride; propylparaben",
    ("chelator",): "disodium edta; tetrasodium edta; trisodium edta; sodium phytate; trisodium ethylenediamine disuccinate; "
    "sodium gluconate; sodium metaphosphate; edta-2na",
    ("ph_adjuster",): "tromethamine; sodium citrate; potassium hydroxide; sodium hydroxide; triethanolamine; "
    "aminomethyl propanediol; disodium phosphate; dipotassium phosphate; sodium phosphate; succinic acid",
    ("humectant",): "sodium acetylated hyaluronate; hydroxypropyltrimonium hyaluronate; hydrolyzed sodium hyaluronate; "
    "potassium hyaluronate; dimethylsilanol hyaluronate; sodium hyaluronate dimethylsilanol; glycereth-26; xylitol; "
    "erythritol; mannitol; glucose; fructose; xylose; maltodextrin; anhydroxylitol; xylitylglucoside; glyceryl glucoside; "
    "fructooligosaccharides; polyglycerin-3; diglycerin; polyglycerin-10; biosaccharide gum-1; hydroxyethyl urea; "
    "saccharide isomerate; saccharide hydrolysate; raffinose; fructan; methyl gluceth-20; glycosyl trehalose; "
    "hydrogenated starch hydrolysate; polyquaternium-51; inositol; hydrolyzed glycosaminoglycans; "
    "sodium chondroitin sulfate; mannose; acetyl glucosamine; tremella fuciformis polysaccharide",
    ("thickener",): "xanthan gum; carbomer; sodium carbomer; dextrin; sodium polyacrylate; hydroxyethylcellulose; cellulose gum; "
    "gellan gum; agar; algin; pectin; pullulan; chitosan; polyvinyl alcohol; pvp; pvm/ma copolymer; polyether-1; "
    "polyacrylate-13; hydroxypropyl methylcellulose; acacia senegal gum; dehydroxanthan gum; dextran; "
    "disteardimonium hectorite; dextrin palmitate; sodium chloride; tapioca starch; corn starch; peg-14m; "
    "hydroxypropyl starch phosphate; cyamopsis tetragonoloba (guar) gum; biosaccharide gum-4; caesalpinia spinosa gum; "
    "aluminum/magnesium hydroxide stearate; trihydroxystearin; tribehenin; sodium polyacryloyldimethyl taurate; "
    "ammonium polyacryloyldimethyl taurate; magnesium sulfate",
    ("absorbent",): "polymethylsilsesquioxane; talc; zea mays (corn) starch; polyethylene; aluminum hydroxide; alumina; "
    "silica dimethyl silylate; silica silylate; canadian colloidal clay; hydroxypropyl cyclodextrin; cyclodextrin; amber powder; sea silt",
    ("colorant",): "ultramarines; caramel; mica; tin oxide; synthetic fluorphlogopite; malachite extract; guaiazulene; iron oxides",
    ("emulsifier",): "hydrogenated lecithin; sorbitan isostearate; sorbitan stearate; sorbitan oleate; sorbitan sesquioleate; "
    "sodium stearoyl glutamate; potassium cetyl phosphate; peg-100 stearate; glyceryl stearate citrate; "
    "glyceryl stearate se; arachidyl glucoside; cetearyl glucoside; c12-20 alkyl glucoside; sucrose stearate; "
    "sucrose distearate; polysorbate 80; phosphatidylcholine; hydrogenated phosphatidylcholine; lysolecithin; "
    "inulin lauryl carbamate; poloxamer 407; sorbitan laurate; palmitic acid; myristic acid; lauric acid; "
    "polyhydroxystearic acid; glyceryl oleate; arachidic acid; behenic acid; glyceryl stearates",
    ("emollient",): "pentaerythrityl tetraethylhexanoate; triethylhexanoin; diisostearyl malate; hydrogenated polydecene; "
    "hydrogenated poly(c6-14 olefin); isononyl isononanoate; dibutyl adipate; diisopropyl sebacate; diisopropyl adipate; "
    "butyloctyl salicylate; c12-15 alkyl benzoate; alkyl benzoate (c12-15); arachidyl alcohol; c14-22 alcohols; "
    "c12-16 alcohols; batyl alcohol; ethylhexyl stearate; propylheptyl caprylate; cetyl palmitate; butylene glycol dicaprylate/dicaprate; "
    "bis-diglyceryl polyacyladipate-2; hydrogenated vegetable oil; pentaerythrityl tetraisostearate; coco-caprylate; "
    "c13-15 alkane; oleic acid; isostearic acid; shea butter; canola oil; vegetable oil; hydrogenated coco-glycerides; "
    "propylene glycol dicaprylate/dicaprate; glycol distearate; jojoba seed oil; c10-18 triglycerides; cetearyl ethylhexanoate",
    ("occlusive",): "polyisobutene; ceresin; polyglyceryl-3 beeswax",
    ("barrier_lipid",): "ceramide as; ceramide; ceramide 3; phytosterols; brassica campestris (rapeseed) sterols; beta-sitosterol; "
    "glycosphingolipids; sphingolipids; glycolipids; phytosteryl/isostearyl/cetyl/stearyl/behenyl dimer dilinoleate; "
    "phytosteryl/behenyl/octyldodecyl lauroyl glutamate",
    ("soothing",): "asiatic acid; madecassic acid; guaiazulene; sodium guaiazulene sulfonate; dipotassium glycyrrhizinate; "
    "methyl diisopropyl propionamide; (-)-alpha-bisabolol; glycyrrhetinic acid; yeast beta-glucan",
    ("soothing", "plant_extract"): "centella asiatica leaf extract; centella asiatica root extract; houttuynia cordata extract; "
    "portulaca oleracea extract; aloe barbadensis leaf extract; aloe barbadensis leaf water; artemisia princeps leaf extract; "
    "chamomile flower extract; anthemis nobilis flower extract; hamamelis virginiana (witch hazel) extract; "
    "hamamelis virginiana (witch hazel) water",
    ("antioxidant",): "pentaerythrityl tetra-di-t-butyl hydroxyhydrocinnamate; bht; beta-carotene; astaxanthin; quercetin; rutin; "
    "bioflavonoids; ascorbyl palmitate; thioctic acid; hydroxydecyl ubiquinone; ergothioneine; dimethylmethoxy chromanol; "
    "dilauryl thiodipropionate; glucosyl hesperidin; carnosine; diethylhexyl syringylidenemalonate; tris(tetramethylhydroxypiperidinol) citrate",
    ("brightening",): "tranexamic acid; arbutin; alpha-arbutin; kojic acid; hexylresorcinol; undecylenoyl phenylalanine",
    ("antioxidant", "brightening"): "ascorbic acid polypeptide; 2-o-ethyl ascorbic acid; ethyl ascorbyl ether; ascorbyl tetraisopalmitate; ascorbyl propyl hyaluronate",
    ("exfoliant",): "capryloyl salicylic acid; betaine salicylate; protease",
    ("blemish",): "benzoyl peroxide; sulfur; zinc pca; potassium azeloyl diglycinate; 4-terpineol",
    ("uv_filter",): "terephthalylidene dicamphor sulfonic acid; polysilicone-15; drometrizole trisiloxane; "
    "diethylhexyl butamido triazone; bisethylhexyloxyphenol methoxyphenyl triazine; t-butyl methoxydibenzoylmethane; "
    "methylene bis-benzotriazolyl tetramethylbutylphenol; methylene bisbenzotriazolyl tetramethylbutylphenol; "
    "diethylaminohydroxybenzoylhexyl benzoate; isoamyl p-methoxycinnamate; tris-biphenyl triazine",
    ("nucleic_acid",): "sodium dna; hydrolyzed dna; hydrolyzed sodium dna; polydeoxyribonucleotide",
    ("protein",): "arginine; glycine; lysine; glutamic acid; threonine; proline; serine; phenylalanine; alanine; leucine; "
    "methionine; isoleucine; valine; aspartic acid; tyrosine; cysteine; tryptophan; glutamine; asparagine; ornithine; "
    "citrulline; taurine; acetyl glutamine; collagen; soluble collagen; hydrolyzed collagen; collagen extract; atelocollagen; "
    "procollagen; desamido collagen; water-soluble collagen; hydrolyzed elastin; elastin; collagen water; collagen amino acids; "
    "hydrolyzed collagen extract; glycoproteins; hydrolyzed vegetable protein; hydrolyzed extensin; milk protein extract; rice amino acids",
    ("vitamin",): "cyanocobalamin; biotin; folic acid; pyridoxine; pyridoxine hcl; pantothenic acid; calcium pantothenate; "
    "thiamine hcl; riboflavin; pantolactone; nicotinamide adenine dinucleotide; adenosine; caffeine; menadione; adenosine triphosphate",
    ("humectant", "vitamin"): "dexpanthenol",
    ("surfactant",): "disodium cocoamphodiacetate; lauryl hydroxysultaine; lauryl betaine; potassium cocoate; sodium laurate; "
    "sodium palmitoyl sarcosinate; sodium isethionate; sodium surfactin; candida bombicola/glucose/methyl rapeseedate ferment",
    ("fragrance",): "fragrance; limonene; linalool; citronellol; citral; geraniol; hexyl cinnamal; hydroxycitronellal; eugenol; "
    "linalyl acetate; coumarin; benzyl salicylate; benzyl benzoate; menthol; menthyl lactate",
    ("plant_extract",): "snail secretion filtrate; propolis extract; honey extract; royal jelly extract",
}

EXACT = {}
for _roles, _text in _ADDED.items():
    for _name in _names(_text):
        EXACT[_name] = _roles
OVERRIDES = {name: roles for roles, text in _OVERRIDE.items() for name in _names(text)}

# First match wins, so specific forms precede general ones.
PATTERNS = [(re.compile(p), roles) for p, roles in (
    (r"^(?:ci \d{5}|iron oxides?|red \d+|yellow \d+|blue \d+)\b", ("colorant",)),
    (r"hyaluron", ("humectant",)),
    (r"^ceramide\b", ("barrier_lipid",)),
    (r"^(?:sh|sr)-|peptide", ("peptide",)),
    (r"ferment|\blysate\b", ("ferment",)),
    (r"^hydrolyzed .*protein$|collagen", ("protein",)),
    (r"^(?:sodium|potassium|disodium|tea) (?:\w+ )?(?:cocoyl|lauroyl|myristoyl) ", ("surfactant",)),
    (r"^c\d+-\d+ (?:alketh|pareth)|^(?:ceteth|steareth|oleth|laureth|trideceth|ceteareth|octyldodeceth)-\d+", ("emulsifier",)),
    (r"dimethicone|methicone|siloxane|siloxysilicate|dimethiconol|silsesquioxane|caprylylsilane", ("silicone",)),
    (r"^polyglyceryl-|^peg-|^ppg-|^sorbeth-|^glycereth-|^sorbitan ", ("emulsifier",)),
    (r"crosspolymer|copolymer|acrylate|^polyquaternium|^polyacryl", ("thickener",)),
    (r"\b(?:peel|flower|leaf|fruit|bark|wood) oil$|^(?:lavandula|eucalyptus|mentha|citrus|pelargonium|juniperus|"
     r"pogostemon|salvia|cedrus|abies|amyris|chamaecyparis|litsea|artemisia|rose)\b.*\boil$", ("fragrance",)),
    (r"\b(?:oil|butter)$", ("emollient",)),
    (r"\bwax$", ("occlusive",)),
    (r"\b(?:extract|water|juice|sprout|sap)$", ("plant_extract",)),
    (r"\b(?:starch|powder|flour)$", ("absorbent",)),
)]
# Pressed fruit oils condition the skin. Do not call them scent.
FIXED_OILS = re.compile(r"^(?:olea|persea|hippophae|elaeis|rosa canina|olive)\b")

KNOWN = set(EXACT) | set(OVERRIDES) | set().union(*PROJECT.values())

ALIASES = {
    "purified water": "water", "water(aqua)": "water", "deionized water": "water", "bg": "butylene glycol",
    "dpg": "dipropylene glycol", "pg": "propylene glycol", "fragrance(parfum)": "fragrance", "parfum(fragrance)": "fragrance", "glycerine": "glycerin",
    "tocopherol (vitamin e)": "tocopherol", "ceramide 3": "ceramide np",
}


def canonical(name):
    """Remove stated percentages and spelling noise. Unknown names stay as they are."""
    name = " ".join(str(name).lower().split()).strip(" .*")
    name = re.sub(r"\s*\(\s*[\d.,]+\s*(?:%|ppm|ppb)\s*\)|\s+[\d.,]+\s*(?:%|ppm|ppb)$", "", name)
    name = re.sub(r"(\d,\d)-\s+", r"\1-", name)
    name = re.sub(r"\s*\((?:ci )?\d{5}\)$|\s*\(ci \d{5}(?:, ?ci \d{5})*\)$", "", name)
    name = re.sub(r"poly \(", "poly(", name)
    name = re.sub(r"\s*[(\[]nano[)\]]$", "", name)
    # Shop text can keep a line-break hyphen: "tro-methamine". Join it only
    # when the result is a name we know.
    joined = re.sub(r"(?<=[a-z])-(?=[a-z])", "", name)
    if joined != name and name not in KNOWN and joined in KNOWN:
        name = joined
    return ALIASES.get(name, name)


def describe(name):
    """Return (functions, source) for one ingredient, or ((), "unknown")."""
    name = canonical(name)
    if name in OVERRIDES:
        return OVERRIDES[name], "project+added"
    roles = tuple(role for role, names in PROJECT.items() if name in names)
    if roles:
        return roles, "project"
    if name in EXACT:
        return EXACT[name], "added"
    for pattern, roles in PATTERNS:
        if pattern.search(name):
            if roles == ("fragrance",) and FIXED_OILS.search(name):
                roles = ("emollient",)
            return roles, "pattern"
    return (), "unknown"
