"""Contrato único de clases, criterios visuales y consultas de recolección."""

CLASS_RULES = {
    "medusa": ("Figura humanoide con serpientes visibles en lugar de cabello.", "Medusa marina, serpiente aislada o cabello sin serpientes."),
    "minotauro": ("Figura humanoide con cabeza inequívoca de toro.", "Toro normal, demonio con cuernos o sátiro."),
    "centauro": ("Torso humano unido directamente al cuerpo de un caballo.", "Jinete, caballo aislado o persona junto a caballo."),
    "sirena": ("Torso humano unido a una cola de pez, sin restricción de género.", "Mujer ave, persona nadando sin cola o pez aislado."),
    "dragon": ("Criatura reptiliana fantástica inequívoca, con o sin alas.", "Reptil real, dinosaurio o criatura ambigua."),
    "grifo": ("Cabeza de águila y cuerpo de león reconocibles.", "Hipogrifo con cuerpo de caballo, águila o león aislados."),
}
DEFAULT_CLASSES = tuple(CLASS_RULES)
SEARCH_TERMS = {
    "minotauro": ("Minotaur", "Minotaure", "Minotauro", "Minotaurus"),
    "medusa": ("Medusa", "Gorgon"),
    "centauro": ("Centaur", "Chiron"),
    "sirena": ("Mermaid", "Merman"),
    "dragon": ("Dragon",),
    "grifo": ("Griffin", "Gryphon"),
}
POSITIVE_TERMS = {key: tuple(term.lower() for term in terms) for key, terms in SEARCH_TERMS.items()}
NEGATIVE_TERMS = {
    "medusa": ("jellyfish", "scyphozoa", "cnidaria", "aquarium"),
    "minotauro": ("taurus constellation", "water buffalo", "hms ", "ship", "locomotive", "tank"),
    "centauro": ("centaurus", "constellation", "asteroid", "rocket", "tank", "cruiser", "hms ", "locomotive", "cromwell"),
    "sirena": ("siren bird", "bird woman", "harpy", "alarm siren", "sirenidae"),
    "dragon": ("komodo", "dragonfly", "bearded dragon", "dragon fruit"),
    "grifo": ("griffin surname", "griffon dog", "griffon vulture", "hippogriff", "walter burley", "architect", "births", "deaths", "football", "rugby"),
}
