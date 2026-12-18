"""Fictional, readable examples for the opt-in local demo seed only."""

# Keys are stable regression-fixture identities. Only the interactive display names change.
PERSONAS = {
    "AdultComplete": ("Nora", "Nordwind"),
    "ChildPartial": ("Elias", "Eichholz"),
    "InfantNoDob": ("Emil", "Eber"),
    "MissingDob": ("Jona", "Jansen"),
    "ArchivedSettled": ("Adrian", "Altmann"),
    "FamilyChild": ("Lina", "Nordwind"),
    "FamilyCompanion": ("Ben", "Nordwind"),
    "InactiveFamily": ("Mia", "Nordwind"),
}

# First name, last name, age at the demo date, profile (blank = adult participant).
ROSTER = (
    ("Amira", "Abendrot", 16, "youth"),
    ("Bela", "Birkenhain", 15, "youth"),
    ("Clara", "Ceder", 17, "youth"),
    ("David", "Dornbach", 16, "youth"),
    ("Elif", "Eulenberg", 14, "youth"),
    ("Finn", "Felsen", 12, "child"),
    ("Greta", "Grünwald", 11, "child"),
    ("Hana", "Himmelsbach", 15, "youth"),
    ("Ida", "Inselmann", 13, "child"),
    ("Jasper", "Jungfeld", 16, "youth"),
    ("Kira", "Kornblume", 17, "youth"),
    ("Levin", "Lindenau", 15, "youth"),
    ("Mara", "Morgenstern", 19, ""),
    ("Nils", "Nebelung", 22, ""),
    ("Oona", "Ostwind", 21, ""),
    ("Pavel", "Pappel", 23, ""),
    ("Romy", "Regenbogen", 12, "registered"),
    ("Samir", "Sonnenfeld", 20, "registered"),
    ("Tessa", "Tannenwald", 16, "pending"),
    ("Umut", "Ufermann", 24, "pending"),
    ("Viola", "Vogelsang", 18, "cancelled"),
    ("Willi", "Wiesenweg", 26, ""),
    ("Yara", "Ysop", 10, "child"),
    ("Zoe", "Zeder", 17, "youth"),
    ("Alma", "Aufwind", 34, "lead"),
    ("Birk", "Bergwald", 28, "staff"),
    ("Cem", "Campmann", 24, "observer"),
    ("Daria", "Dünengras", 38, "companion"),
    ("Elsa", "Erdbeer", 9, "child"),
    ("Farid", "Federwald", 27, ""),
    ("Gesa", "Gipfel", 25, "staff"),
    ("Hanno", "Hagebutte", 31, ""),
)

EXPENSE_DESCRIPTIONS = {
    "food_breakfast": "Obst und Haferflocken fürs Frühstück",
    "food_dinner": "Gemüse für den Grillabend",
    "food_other": "Mineralwasser für den Ausflug",
    "travel": "Fahrt zur Materialausgabe",
    "materials": "Klebeband und Namensschilder",
    "rent_other": "Miete für den Gemeinschaftsraum",
    "leader_compensation": "Pauschale für die Lagerleitung",
}

PRICE_LABELS = {
    "Seed 1 week": "Lagerpauschale (7 Nächte)",
    "Seed night": "Zusätzliche Übernachtung",
    "Seed vegan breakfast": "Veganes Frühstück",
    "Seed drink price": "Apfelschorle (0,5 l)",
    "Seed other": "Material für den Workshop",
    "Seed donation": "Freiwilliger Beitrag",
    "Seed archived price": "Alte Materialpauschale",
}
