"""Product names → NIC-2008 manufacturing division (helper, no build()).

India fork, manufacturing depth. ODOP products ("Brass Utensils", "Auto Components") and MSE-CDP cluster names
("Foundry Industry Cluster") name what is made, not its industry code. `classify()` maps such a name to its NIC
division (two digits) by keyword rules, first match wins, specific before generic. On a hand check of 40 ODOP products
about nine in ten were right; a product no rule covers gets the division implied by its ODOP sector, or None.
"""

from __future__ import annotations

import re

RULES = [
    ("26", r"\besdm\b|electronic(?!.*toy)|semiconductor|\bled\b|mobile phone|computer|solar (cell|panel|module)"),
    ("27", r"electric(al)?\b(?! vehicle)|cable|wires?\b|transformer|switchgear|batter(y|ies)|lamps?\b|\bfans?\b"),
    ("29", r"motorcycle|two.wheeler|\bev\b|electric vehicle|auto(mobile|motive)?\s*(component|part|spare|ancillar)|automobile|tractor|vehicle"),
    ("30", r"aerospace|defen[cs]e|bicycle|cycle\b|boat|ship|railway|aircraft|maritime"),
    ("28", r"scientific|engineering|enginering|pump|machine|implement|tools?\b|compressor|valve|diesel engine|lathe|heat treatment|tool room"),
    ("24", r"steel|\biron\b|alumin|ferro|foundry|casting|forg(ing|ed)|re-?rolling|rolling mill|metallurg"),
    ("25", r"brass|bell metal|bronze|copper|utensil|cutlery|\blocks?\b|hardware|fabricat|bolts?|nuts and bolts|fastener|sheet metal|dhokra|bidri|metal (art|craft|ware)|surgical instrument"),
    ("23", r"granite|marble|stone|cement|ceramic|pottery|terracotta|\btiles?\b|glass|brick|\blime\b|slate|sandstone|clay|porcelain|refractor|quartz|feldspar|mica"),
    ("22", r"plastic|rubber|tyre|polymer|\bpvc\b"),
    ("21", r"pharma|ayush|ayurved|herbal medicine|drug|medicine"),
    ("20", r"chemical|fertili[sz]er|paint|\bdyes?\b(?! (&|and))|soap|detergent|agarbatti|incense|perfume|attar|essential oil|natural oil|cosmetic|matches|firework|cracker|pesticide|\blac\b"),
    ("18", r"printing|printers"),
    ("17", r"paper|board\b|cardboard|packaging|corrugated"),
    ("16", r"wood|timber|bamboo|cane|plywood|carving|lacquer|sandalwood|carpentry|cricket bat"),
    ("15", r"leather|footwear|shoe|chappal|jutti|mojari|kolhapuri"),
    ("14", r"apparel|garment|readymade|hosiery|knitwear|shirt|jeans|denim|uniform|chikan|embroider|zari|zardozi|phulkari|kantha"),
    ("13", r"tie (&|and) dye|block print|kalamkari|textile|handloom|saree|sari\b|silk|cotton|yarn|spinning|weav|fabric|carpet|"
           r"durrie|dhurrie|shawl|jute|coir|wool|khadi|ikat|bandhani|towel|bed ?sheet|tassar|tussar|muga|\beri\b|loom|power ?loom"),
    ("12", r"\bbidi\b|beedi|tobacco|cigar"),
    ("11", r"liquor|brewer|distiller|\bfeni\b|beverage|soft drink|mineral water"),
    ("10", r"food|process|rice mill|flour|\bdal\b|pulses|spice|masala|pickle|papad|bakery|biscuit|confection|sweet|jaggery|"
           r"\bgur\b|sugar|\boil\b|edible oil|dairy|milk|ghee|honey|\btea\b|coffee|cashew|makhana|fish|marine|seafood|meat|"
           r"poultry|fruit|vegetable|mango|banana|potato|millet|ragi|maize|turmeric|chilli|ginger|garlic|coconut|groundnut|"
           r"soya|wheat|paddy|raisin|grape|puffed rice|pulp"),
    ("31", r"furniture"),
    ("32", r"jewel|\bgems?\b|diamond|\bgold\b|silver|toys?\b|sports|musical|instrument|handicraft|craft|\bart\b|painting|doll|"
           r"bangle|imitation|stationery|\bpens?\b|brush|broom|\bmats?\b|basket|buttons?"),
]
_RULES = [(d, re.compile(rx, re.I)) for d, rx in RULES]
SECTOR_DEFAULT = {"Handloom": "13", "Textile": "13", "Food Processing": "10", "Dairy": "10", "Marine": "10",
                  "Handicraft": "32"}
MFG_SECTORS = {"Manufacturing", "Handicraft", "Handloom", "Textile", "Food Processing", "Dairy", "Marine"}


def classify(name: str, sector: str | None = None) -> str | None:
    """The NIC division of a product or cluster name, or None (not manufacturing, or no rule matched)."""
    if sector is not None and sector not in MFG_SECTORS:
        return None
    n = (name or "").lower()
    for div, rx in _RULES:
        if rx.search(n):
            return div
    return SECTOR_DEFAULT.get(sector or "")
