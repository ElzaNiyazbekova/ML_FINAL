"""Dictionaries of normalized INCI names, one set per ingredient function.

A name in a set does not show the concentration or how well the product works.
"""

HUMECTANTS = {
    "bacillus/ folic acid ferment filtrate extract", "butylene glycol",
    "camellia sinensis leaf extract", "glycerin", "histidine", "hyaluronic acid", "isomalt",
    "lactic acid", "panthenol", "pca", "propanediol", "sclerocarya birrea seed oil",
    "sodium hyaluronate", "sodium lactate", "sodium pca", "sorbitol", "trehalose", "urea",
    "sodium hyaluronate crosspolymer", "hydrolyzed hyaluronic acid", "betaine", "allantoin",
    "honey", "dipropylene glycol", "ectoin", "polyglutamic acid", "beta-glucan",
    "aloe barbadensis leaf juice",
}

EMOLLIENTS = {
    "behenyl alcohol", "caprylyl glycol", "castor oil", "cetearyl alcohol", "cetearyl olivate",
    "coco-caprylate/caprate", "coconut alkanes", "dicaprylyl carbonate", "dimethicone",
    "glyceryl caprylate", "glyceryl stearate", "helianthus annuus (sunflower) seed oil",
    "isohexadecane", "isopropyl myristate", "isopropyl palmitate", "jojoba oil", "linoleic acid",
    "linolenic acid", "propylene glycol", "squalane", "butyrospermum parkii (shea) butter",
    "simmondsia chinensis (jojoba) seed oil", "ricinus communis (castor) seed oil",
    "persea gratissima (avocado) oil", "prunus amygdalus dulcis (sweet almond) oil",
    "vitis vinifera (grape) seed oil", "rosa canina seed oil", "rosa canina fruit oil",
    "argania spinosa kernel oil", "macadamia ternifolia seed oil", "camellia japonica seed oil",
    "olea europaea (olive) fruit oil", "theobroma cacao (cocoa) seed butter",
    "mangifera indica (mango) seed butter", "ethylhexyl palmitate", "cetyl ethylhexanoate",
    "octyldodecanol", "isopropyl isostearate", "dicaprylyl ether", "neopentyl glycol diheptanoate",
}

OCCLUSIVES = {
    "beeswax", "caprylic/capric triglyceride", "cetyl alcohol", "cholesterol", "lecithin",
    "mineral oil", "paraffin", "petrolatum", "stearic acid", "stearyl alcohol", "lanolin",
    "cera alba", "microcrystalline wax", "synthetic wax", "ozokerite", "hydrogenated polyisobutene",
    "polybutene", "copernicia cerifera (carnauba) wax", "euphorbia cerifera (candelilla) wax",
    "dimethicone/vinyl dimethicone crosspolymer",
}

SOOTHING_BARRIER = {
    "niacinamide", "centella asiatica extract", "madecassoside", "asiaticoside", "allantoin",
    "bisabolol", "ceramide np", "ceramide ap", "ceramide eop", "ceramide ng", "ceramide ns",
    "phytosphingosine", "colloidal oatmeal", "avena sativa (oat) kernel flour",
    "avena sativa (oat) kernel extract", "chamomilla recutita (matricaria) flower extract",
    "calendula officinalis flower extract", "dipotassium glycyrrhizate", "beta-glucan", "ectoin",
}

ANTIOXIDANTS = {
    "tocopherol", "tocopheryl acetate", "ascorbic acid", "sodium ascorbyl phosphate",
    "magnesium ascorbyl phosphate", "ascorbyl glucoside", "tetrahexyldecyl ascorbate",
    "3-o-ethyl ascorbic acid", "ferulic acid", "resveratrol", "ubiquinone",
    "camellia sinensis leaf extract", "punica granatum extract",
    "vitis vinifera (grape) seed extract", "rosemary leaf extract",
    "rosmarinus officinalis (rosemary) leaf extract", "bakuchiol", "glutathione",
    "green tea extract", "epigallocatechin gallate",
}

EXFOLIANTS_CHEMICAL = {
    "glycolic acid", "lactic acid", "salicylic acid", "mandelic acid", "malic acid",
    "tartaric acid", "citric acid", "gluconolactone", "lactobionic acid", "azelaic acid",
    "phytic acid", "papain", "bromelain", "retinol", "retinal", "retinyl palmitate",
    "hydroxypinacolone retinoate", "adapalene", "bakuchiol", "willow bark extract",
    "salix alba (willow) bark extract",
}

PHYSICAL_EXFOLIANTS = {
    "hydrated silica", "silica", "cellulose", "microcrystalline cellulose",
    "oryza sativa (rice) bran powder", "oryza sativa (rice) powder",
    "juglans regia (walnut) shell powder", "bambusa arundinacea stem powder", "sucrose",
    "sodium bicarbonate", "peridot", "pumice", "jojoba esters", "kaolin", "bentonite",
}

SURFACTANTS = {
    "sodium cocoyl isethionate", "sodium lauroyl sarcosinate", "sodium methyl cocoyl taurate",
    "sodium cocoyl glutamate", "disodium cocoyl glutamate", "cocamidopropyl betaine",
    "coco-betaine", "lauryl glucoside", "coco-glucoside", "decyl glucoside",
    "caprylyl/capryl glucoside", "sodium lauryl sulfate", "sodium laureth sulfate",
    "ammonium lauryl sulfate", "sodium c14-16 olefin sulfonate", "peg-6 caprylic/capric glycerides",
    "poloxamer 184", "polyglyceryl-4 caprate", "polyglyceryl-10 laurate", "polysorbate 20",
    "polysorbate 60", "sorbitan olivate", "sodium cocoyl glycinate", "potassium cocoyl glycinate",
}

CLAYS_ABSORBENTS = {
    "kaolin", "bentonite", "montmorillonite", "illite", "charcoal powder", "silica", "zinc oxide",
    "titanium dioxide", "calamine", "magnesium aluminum silicate",
}

UV_FILTERS = {
    "zinc oxide", "titanium dioxide", "avobenzone", "butyl methoxydibenzoylmethane", "homosalate",
    "octisalate", "ethylhexyl salicylate", "octocrylene", "octinoxate",
    "ethylhexyl methoxycinnamate", "oxybenzone", "benzophenone-3", "ensulizole",
    "phenylbenzimidazole sulfonic acid", "bis-ethylhexyloxyphenol methoxyphenyl triazine",
    "ethylhexyl triazone", "diethylamino hydroxybenzoyl hexyl benzoate",
}

ACNE_ACTIVES = {
    "salicylic acid", "benzoyl peroxide", "sulfur", "azelaic acid", "niacinamide", "adapalene",
    "zinc pca", "melaleuca alternifolia (tea tree) leaf oil", "glycolic acid", "lactic acid",
    "gluconolactone", "retinol", "willow bark extract", "salix alba (willow) bark extract",
}

EYE_TARGETED_ACTIVES = ANTIOXIDANTS | SOOTHING_BARRIER | {
    "caffeine", "adenosine", "palmitoyl tripeptide-1", "palmitoyl tetrapeptide-7",
    "acetyl hexapeptide-8", "palmitoyl tripeptide-38",
    "aesculus hippocastanum (horse chestnut) seed extract", "arnica montana flower extract",
    "hesperidin methyl chalcone",
}
