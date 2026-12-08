"""Tests des parties sans Home Assistant : texte, ISBN, modèle, lecture BnF.

Lancer : python3 -m unittest discover tests
"""

from __future__ import annotations

import importlib
from pathlib import Path
import sys
import types
import unittest

ROOT = Path(__file__).resolve().parents[1] / "custom_components" / "bibliotheque"

# Paquet factice : évite d'exécuter __init__.py (qui importe Home Assistant).
pkg = types.ModuleType("bib")
pkg.__path__ = [str(ROOT)]
sys.modules["bib"] = pkg
if "aiohttp" not in sys.modules:
    try:
        import aiohttp  # noqa: F401
    except ImportError:  # bouchon minimal pour importer lookup.py
        stub = types.ModuleType("aiohttp")
        stub.ClientSession = object
        stub.ClientError = Exception
        stub.ClientTimeout = lambda **kw: None
        sys.modules["aiohttp"] = stub

textutil = importlib.import_module("bib.textutil")
model = importlib.import_module("bib.model")
lookup = importlib.import_module("bib.lookup")


class TextTests(unittest.TestCase):
    def test_isbn(self):
        self.assertEqual(textutil.normalize_isbn("978-2-7234-8852-5"), "9782723488525")
        self.assertEqual(textutil.normalize_isbn("2-7234-8852-7"), "9782723488525")
        self.assertIsNone(textutil.normalize_isbn("9782723488526"))
        self.assertEqual(textutil.isbn13_to_10("9782723488525"), "2723488527")

    def test_series_title(self):
        self.assertEqual(textutil.parse_series_title("One Piece, Vol. 12")[:2], ("One Piece", "12"))
        self.assertEqual(textutil.parse_series_title("Naruto - Tome 3 : Le pont")[:2], ("Naruto", "3"))
        self.assertEqual(textutil.parse_series_title("Astérix T01"), ("Astérix", "1", ""))
        self.assertEqual(textutil.parse_series_title("Le Petit Prince"), ("Le Petit Prince", None, ""))

    def test_fuzzy(self):
        hay = "Les aventures de Tintin Le secret de la Licorne Hergé Casterman"
        self.assertEqual(textutil.match_score("tintin licorne", hay), 1.0)
        self.assertGreater(textutil.match_score("tintn licrne", hay), 0.7)  # fautes
        self.assertGreater(textutil.match_score("tintin licorne lune", hay), 0.6)  # mot en trop
        self.assertLess(textutil.match_score("naruto", hay), 0.3)
        self.assertEqual(textutil.normalize("Œuvre Été"), "oeuvre ete")


class ModelTests(unittest.TestCase):
    def setUp(self):
        self.lib = model.Library()
        res = self.lib.add_book(
            {"serie_nom": "One Piece", "type": "manga", "editeur": "Glénat", "numero": "1",
             "isbn": "9782723488525", "titre": "À l'aube d'une grande aventure"}
        )
        self.serie, self.edition = res["serie"], res["edition"]

    def test_add_reuses_series_and_edition(self):
        res = self.lib.add_book({"serie_nom": "one piece", "numero": "3"})
        self.assertEqual(res["serie"]["id"], self.serie["id"])
        self.assertEqual(res["edition"]["id"], self.edition["id"])
        self.assertEqual(len(self.lib.data["series"]), 1)

    def test_duplicate_isbn(self):
        with self.assertRaises(model.BibliothequeError):
            self.lib.add_book({"serie_nom": "One Piece", "numero": "1", "isbn": "9782723488525"})

    def test_missing_with_and_without_count(self):
        self.lib.add_book({"serie_nom": "One Piece", "numero": "4"})
        self.assertEqual(self.lib.missing()[self.edition["id"]], [2, 3])
        self.edition["tomes_parus"] = 6
        self.assertEqual(self.lib.missing()[self.edition["id"]], [2, 3, 5, 6])

    def test_no_missing_for_collection_numbers(self):
        res = self.lib.add_book({"serie_nom": "Folio junior", "numero": "1960"})
        self.assertEqual(self.lib.missing()[res["edition"]["id"]], [])

    def test_integrale_covers_tomes(self):
        self.edition["tomes_parus"] = 6
        res = self.lib.add_book(
            {"serie_nom": "One Piece", "edition_nom": "Intégrale", "numero": "1",
             "contient": {"edition_id": self.edition["id"], "de": 2, "a": 4}}
        )
        self.assertNotEqual(res["edition"]["id"], self.edition["id"])
        self.assertEqual(self.lib.missing()[self.edition["id"]], [5, 6])
        # Supprimer l'édition originale nettoie la référence de l'intégrale.
        self.lib.delete_edition(self.edition["id"])
        self.assertIsNone(self.lib.volume(res["volume"]["id"])["contient"])

    def test_wish_then_owned(self):
        res = self.lib.add_book({"serie_nom": "One Piece", "numero": "2", "statut": "envie"})
        self.assertEqual(self.lib.stats()["envies"], 1)
        self.assertEqual(self.lib.missing()[self.edition["id"]], [])  # 1 seul possédé
        self.lib.set_statut(res["volume"]["id"], "possede")
        self.assertEqual(self.lib.stats()["livres"], 2)
        self.assertEqual(self.lib.stats()["envies"], 0)

    def test_search_local_typos(self):
        self.lib.add_book({"serie_nom": "Les Aventures de Tintin", "type": "bd", "numero": "11",
                           "titre": "Le Secret de la Licorne"})
        found = self.lib.search("tintn licorn")
        self.assertTrue(found)
        tintin = self.lib.find_series_by_name("les aventures de tintin")
        self.assertEqual(found[0]["serie_id"], tintin["id"])
        self.assertEqual(self.lib.search("9782723488525")[0]["serie_id"], self.serie["id"])

    def test_cover_flag_reset_on_change(self):
        vol = self.lib.data["volumes"][0]
        vol["couverture_cherchee"] = True
        vol["couverture"] = "/local/bibliotheque/couvertures/x.jpg"
        self.lib.save_volume({**vol}, allow_duplicate=True)
        self.assertTrue(self.lib.volume(vol["id"])["couverture_cherchee"])
        self.lib.save_volume({**vol, "couverture": ""}, allow_duplicate=True)
        self.assertFalse(self.lib.volume(vol["id"])["couverture_cherchee"])

    def test_delete_location_clears_volumes(self):
        loc = self.lib.save_location({"piece": "Salon", "etagere": "Kallax haut"})
        vol = self.lib.data["volumes"][0]
        self.lib.save_volume({**vol, "emplacement_id": loc["id"]}, allow_duplicate=True)
        self.lib.delete_location(loc["id"])
        self.assertIsNone(self.lib.data["volumes"][0]["emplacement_id"])


BNF_XML = """<?xml version="1.0" encoding="UTF-8"?>
<srw:searchRetrieveResponse xmlns:srw="http://www.loc.gov/zing/srw/" xmlns:mxc="info:lc/xmlns/marcxchange-v2">
 <srw:numberOfRecords>2</srw:numberOfRecords>
 <srw:records>
  <srw:record>
   <srw:recordSchema>marcxchange</srw:recordSchema>
   <srw:recordPacking>xml</srw:recordPacking>
   <srw:recordData>
    <mxc:record format="Unimarc" type="Bibliographic" id="ark:/12148/cb37184427p">
     <mxc:controlfield tag="003">http://catalogue.bnf.fr/ark:/12148/cb37184427p</mxc:controlfield>
     <mxc:datafield tag="010" ind1=" " ind2=" "><mxc:subfield code="a">2-7234-8852-7</mxc:subfield></mxc:datafield>
     <mxc:datafield tag="200" ind1="1" ind2=" ">
      <mxc:subfield code="a">\u0088One \u0089piece</mxc:subfield>
      <mxc:subfield code="h">1</mxc:subfield>
      <mxc:subfield code="i">À l'aube d'une grande aventure</mxc:subfield>
      <mxc:subfield code="f">Eiichiro Oda</mxc:subfield>
     </mxc:datafield>
     <mxc:datafield tag="214" ind1=" " ind2="0"><mxc:subfield code="a">Grenoble</mxc:subfield><mxc:subfield code="c">Glénat</mxc:subfield><mxc:subfield code="d">2000</mxc:subfield></mxc:datafield>
     <mxc:datafield tag="225" ind1="1" ind2=" "><mxc:subfield code="a">Shonen</mxc:subfield></mxc:datafield>
     <mxc:datafield tag="461" ind1=" " ind2="0"><mxc:subfield code="t">One piece</mxc:subfield><mxc:subfield code="v">1</mxc:subfield></mxc:datafield>
     <mxc:datafield tag="700" ind1=" " ind2="|"><mxc:subfield code="a">Oda</mxc:subfield><mxc:subfield code="b">Eiichirō</mxc:subfield><mxc:subfield code="4">070</mxc:subfield></mxc:datafield>
     <mxc:datafield tag="702" ind1=" " ind2="|"><mxc:subfield code="a">Rabaud</mxc:subfield><mxc:subfield code="b">Sylvain</mxc:subfield><mxc:subfield code="4">730</mxc:subfield></mxc:datafield>
    </mxc:record>
   </srw:recordData>
   <srw:recordIdentifier>ark:/12148/cb37184427p</srw:recordIdentifier>
   <srw:recordPosition>1</srw:recordPosition>
  </srw:record>
  <srw:record>
   <srw:recordData>
    <mxc:record format="Unimarc" type="Bibliographic">
     <mxc:datafield tag="010" ind1=" " ind2=" "><mxc:subfield code="a">978-2-01-210133-3</mxc:subfield></mxc:datafield>
     <mxc:datafield tag="200" ind1="1" ind2=" "><mxc:subfield code="a">Astérix le Gaulois</mxc:subfield></mxc:datafield>
     <mxc:datafield tag="210" ind1=" " ind2=" "><mxc:subfield code="c">Hachette</mxc:subfield><mxc:subfield code="d">DL 2004</mxc:subfield></mxc:datafield>
     <mxc:datafield tag="225" ind1="2" ind2=" "><mxc:subfield code="a">Une aventure d'Astérix</mxc:subfield><mxc:subfield code="v">1</mxc:subfield></mxc:datafield>
     <mxc:datafield tag="700" ind1=" " ind2="|"><mxc:subfield code="a">Goscinny</mxc:subfield><mxc:subfield code="b">René</mxc:subfield></mxc:datafield>
    </mxc:record>
   </srw:recordData>
  </srw:record>
 </srw:records>
</srw:searchRetrieveResponse>"""


class HierarchyTests(unittest.TestCase):
    def test_univers_personne(self):
        lib = model.Library()
        nathan = lib.save_personne({"nom": "Nathan"})
        res = lib.add_book({"serie_nom": "Dragon Ball Z", "type": "manga", "univers_nom": "Dragon Ball",
                            "personne_id": nathan["id"], "numero": "1"})
        lib.add_book({"serie_nom": "Dragon Ball Super", "type": "manga", "univers_nom": "dragon ball", "numero": "1"})
        self.assertEqual(len(lib.data["univers"]), 1)  # même univers
        self.assertEqual(res["serie"]["personne_id"], nathan["id"])
        self.assertEqual(lib.books_per_person(), {"Nathan": 1, "Sans propriétaire": 1})
        # Univers par défaut = nom de la série
        solo = lib.add_book({"serie_nom": "Blacksad", "numero": "1"})["serie"]
        self.assertEqual(lib.univers(solo["univers_id"])["nom"], "Blacksad")
        # Modifier une série sans préciser l'univers le conserve
        lib.save_series({"id": res["serie"]["id"], "nom": "Dragon Ball Z", "type": "manga"})
        self.assertEqual(res["serie"]["univers_id"], lib.data["univers"][0]["id"])
        self.assertEqual(res["serie"]["personne_id"], nathan["id"])
        with self.assertRaises(model.BibliothequeError):
            lib.delete_univers(res["serie"]["univers_id"])
        lib.delete_personne(nathan["id"])
        self.assertIsNone(res["serie"]["personne_id"])
        # Supprimer la seule série d'un univers supprime l'univers
        lib.delete_series(solo["id"])
        self.assertFalse(any(u["nom"] == "Blacksad" for u in lib.data["univers"]))
        self.assertTrue(lib.search("dragon bal"))

    def test_migration(self):
        old = {"series": [{"id": "a", "nom": "Naruto", "type": "manga"}], "editions": [], "volumes": [], "locations": []}
        lib = model.Library(old)
        self.assertEqual(lib.univers(lib.data["series"][0]["univers_id"])["nom"], "Naruto")


class LocationTests(unittest.TestCase):
    def test_location_follows_series(self):
        lib = model.Library()
        loc = lib.save_location({"piece": "Chambre Marvel", "etagere": "Mes petits"})
        loc2 = lib.save_location({"piece": "Salon"})
        res = lib.add_book({"serie_nom": "Mes p'tits", "titre": "Le camping", "emplacement_id": loc["id"]})
        serie = res["serie"]
        self.assertEqual(serie["emplacement_id"], loc["id"])
        # Un tome ajouté ensuite suit la série, même avec un autre emplacement demandé
        v2 = lib.add_book({"serie_id": serie["id"], "titre": "La patience", "emplacement_id": loc2["id"]})["volume"]
        self.assertEqual(v2["emplacement_id"], loc["id"])
        # Changer l'emplacement de la série déplace tous ses tomes
        lib.save_series({**serie, "emplacement_id": loc2["id"]})
        self.assertTrue(all(v["emplacement_id"] == loc2["id"] for v in lib.data["volumes"]))
        lib.delete_location(loc2["id"])
        self.assertIsNone(serie["emplacement_id"])

    def test_migration_location(self):
        old = {"series": [{"id": "a", "nom": "X", "type": "bd", "univers_id": None}],
               "editions": [{"id": "e", "serie_id": "a", "nom": "Originale"}],
               "volumes": [{"id": "v1", "edition_id": "e", "emplacement_id": "L"},
                           {"id": "v2", "edition_id": "e", "emplacement_id": None}],
               "locations": [{"id": "L", "piece": "Salon", "etagere": ""}]}
        lib = model.Library(old)
        self.assertEqual(lib.series("a")["emplacement_id"], "L")
        self.assertEqual(lib.volume("v2")["emplacement_id"], "L")


class BnfTests(unittest.TestCase):
    def test_parse(self):
        res = lookup.parse_bnf_response(BNF_XML)
        self.assertEqual(len(res), 2)
        op = res[0]
        self.assertEqual(op["serie"], "One piece")
        self.assertEqual(op["numero"], "1")
        self.assertEqual(op["titre"], "À l'aube d'une grande aventure")
        self.assertEqual(op["isbn"], "9782723488525")
        self.assertEqual(op["editeur"], "Glénat")
        self.assertEqual(op["annee"], "2000")
        self.assertEqual(op["auteurs"], "Eiichirō Oda")  # traducteur exclu
        self.assertIn("cb37184427p", op["couverture"])
        ast = res[1]
        self.assertEqual(ast["serie"], "Une aventure d'Astérix")
        self.assertEqual(ast["numero"], "1")
        self.assertEqual(ast["titre"], "Astérix le Gaulois")
        self.assertEqual(ast["annee"], "2004")


if __name__ == "__main__":
    unittest.main()


class CompleteTests(unittest.TestCase):
    RESULTS = [
        {"source": "google", "serie": "Les Forêts d'Opale", "numero": "3", "titre": "La cicatrice verte",
         "editeur": "Soleil", "annee": "2003", "isbn": "9782302029002", "auteurs": "Christophe Arleston"},
        {"source": "bnf", "serie": "Les forêts d'Opale", "numero": "3", "titre": "La cicatrice verte",
         "editeur": "Soleil", "annee": "2005", "isbn": "9782845659926", "auteurs": "Christophe Arleston, Philippe Pellet"},
        {"source": "bnf", "serie": "Les forêts d'Opale", "numero": "3", "titre": "intégrale",
         "editeur": "Soleil", "annee": "2015", "isbn": "9782302048836"},
        {"source": "google", "serie": "Coffret Les Forêts d'Opale", "numero": "3", "titre": "Tome 1 ; Tome 2"},
        {"source": "bnf", "serie": "Les chroniques d'Atlantide", "numero": "3", "titre": "La rage"},
        {"source": "google", "serie": "Les Forêts d'Opale", "numero": "8", "titre": "Les Hordes"},
    ]

    def test_title_clean(self):
        self.assertEqual(lookup._candidate(titre="- La cicatrice verte")["titre"], "La cicatrice verte")

    def test_pick(self):
        picked = lookup.pick_tome_candidates(self.RESULTS, "Les forêts d'Opale", 3, "Soleil")
        self.assertEqual([c["isbn"] for c in picked], ["9782302029002", "9782845659926"])

    def _lib(self):
        lib = model.Library(None)
        out = lib.add_book({"serie_nom": "Les forêts d'Opale", "type": "bd", "editeur": "Soleil", "numero": "9",
                            "isbn": "9782302048577", "titre": "Un flot de lumière"})
        empty = lib.save_volume({"edition_id": out["edition"]["id"], "numero": "3"})
        return lib, out, empty

    def test_fill_without_isbn_then_scan(self):
        lib, out, empty = self._lib()
        self.assertEqual([v["id"] for v in lib.empty_volumes_of_series(out["serie"]["id"])], [empty["id"]])
        lib.fill_volume(empty["id"], self.RESULTS[1], with_isbn=False)
        self.assertEqual(empty["titre"], "La cicatrice verte")
        self.assertIsNone(empty["isbn"])
        self.assertEqual(empty["isbn_ref"], "9782845659926")
        # Scan du vrai livre : le tome existant est complété, pas de doublon
        res = lib.add_book({"serie_id": out["serie"]["id"], "numero": "3", "isbn": "9782302029002",
                            "titre": "autre titre"})
        self.assertTrue(res.get("complete"))
        self.assertEqual(res["volume"]["id"], empty["id"])
        self.assertEqual(empty["isbn"], "9782302029002")
        self.assertEqual(empty["titre"], "La cicatrice verte")
        self.assertNotIn("isbn_ref", empty)
        self.assertEqual(len(lib.data["volumes"]), 2)

    def test_fill_with_isbn_duplicate(self):
        lib, out, empty = self._lib()
        with self.assertRaises(model.BibliothequeError):
            lib.fill_volume(empty["id"], {"isbn": "9782302048577"}, with_isbn=True)
        lib.fill_volume(empty["id"], self.RESULTS[0], with_isbn=True)
        self.assertEqual(empty["isbn"], "9782302029002")


class EnvieTests(unittest.TestCase):
    def test_collection_envie_and_wish_missing(self):
        lib = model.Library(None)
        out = lib.add_book({"serie_nom": "Kirby", "type": "manga", "numero": "1", "statut": "envie"})
        self.assertTrue(out["serie"]["envie"])
        out2 = lib.add_book({"serie_nom": "Opale", "type": "bd", "numero": "2"})
        self.assertFalse(out2["serie"]["envie"])
        lib.save_series({**out2["serie"], "envie": True})
        self.assertTrue(out2["serie"]["envie"])
        lib.save_series({k: v for k, v in out2["serie"].items() if k != "envie"})
        self.assertTrue(out2["serie"]["envie"])  # clé absente : conservé
        ed = out2["edition"]
        ed["tomes_parus"] = 4
        lib.save_volume({"edition_id": ed["id"], "numero": "3", "statut": "envie"})
        added = lib.wish_missing(ed["id"])
        self.assertEqual(sorted(v["numero"] for v in added), ["1", "4"])
        with self.assertRaises(model.BibliothequeError):
            lib.wish_missing(ed["id"])
        self.assertEqual(lib.stats()["collections_envie"], 2)
