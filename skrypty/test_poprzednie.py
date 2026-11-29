"""Test sekcji "pop" (RMW 7.236): `python3 -B skrypty/test_poprzednie.py` — bez bibliotek spoza Pythona, bez sieci.

Pilnuje: rano (48 h) dokleja godziny wczorajszego przebiegu (96 h) ZA końcem nowego; ponowny przebieg tego samego dnia
przenosi "pop" dalej; pełny przebieg (96 h) — bez "pop"; następny ranek — z przebiegu popołudniowego; przebieg starszy
niż 36 h, nowszy, inna siatka, uszkodzony plik, brak pliku — kafel bez "pop" (jak przed 7.236).
"""
import copy
import json
import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import prognoza as P  # noqa: E402

LAT, LON = [51.05, 51.15], [17.05, 17.05]


def kafel(start, ile, f=lambda k, p: 10 + k):
    return {"v": 1, "start": start, "godz": list(range(ile)), "lat": list(LAT), "lon": list(LON),
            "pm10": [[f(k, p) for k in range(ile)] for p in range(len(LAT))],
            "pm25": [[f(k, p) // 2 for k in range(ile)] for p in range(len(LAT))]}


class Pop(unittest.TestCase):
    def setUp(self):
        self.kat = tempfile.mkdtemp()
        os.makedirs(os.path.join(self.kat, "kafle"))

    def tearDown(self):
        shutil.rmtree(self.kat)

    def opublikuj(self, kf, nazwa="51_17", surowo=None):
        with open(os.path.join(self.kat, "kafle", nazwa + ".json"), "w", encoding="utf-8") as f:
            f.write(surowo if surowo is not None else json.dumps(kf))

    def scal(self, kf):
        wyn = {"51_17": kf}
        return P.dolacz_poprzednie(wyn, self.kat), wyn["51_17"]

    def test_rano_dokleja_wczorajsze_za_koncem(self):
        self.opublikuj(kafel("2026-11-28T00:00:00Z", 97))
        przed = kafel("2026-11-29T00:00:00Z", 49)
        ile, kf = self.scal(copy.deepcopy(przed))
        self.assertEqual(ile, 1)
        pop = kf.pop("pop")
        self.assertEqual(kf, przed)                                   # główna część kafla nietknięta
        self.assertEqual(pop["start"], "2026-11-28T00:00:00Z")
        self.assertEqual(pop["godz"], list(range(73, 97)))            # 28.11 + 73 h = 01.12 01 UTC > 29.11 + 48 h
        self.assertEqual(pop["pm10"], [[10 + k for k in range(73, 97)]] * 2)
        self.assertEqual(pop["pm25"], [[(10 + k) // 2 for k in range(73, 97)]] * 2)

    def test_ponowny_przebieg_tego_dnia_przenosi_pop(self):
        self.opublikuj(kafel("2026-11-28T00:00:00Z", 97))
        _, rano = self.scal(kafel("2026-11-29T00:00:00Z", 49))
        self.opublikuj(rano)
        ile, kf = self.scal(kafel("2026-11-29T00:00:00Z", 49))
        self.assertEqual(ile, 1)
        self.assertEqual(kf["pop"], rano["pop"])

    def test_pelny_przebieg_bez_pop_i_nastepny_ranek_z_popoludniowego(self):
        self.opublikuj(kafel("2026-11-28T00:00:00Z", 97))
        _, rano = self.scal(kafel("2026-11-29T00:00:00Z", 49))
        self.opublikuj(rano)
        ile, pelny = self.scal(kafel("2026-11-29T00:00:00Z", 97))
        self.assertEqual(ile, 0)
        self.assertNotIn("pop", pelny)
        self.opublikuj(pelny)
        ile, kf = self.scal(kafel("2026-11-30T00:00:00Z", 49))
        self.assertEqual(ile, 1)
        self.assertEqual(kf["pop"]["start"], "2026-11-29T00:00:00Z")
        self.assertEqual(kf["pop"]["godz"], list(range(73, 97)))

    def test_bez_pop(self):
        nowy = lambda: kafel("2026-11-29T00:00:00Z", 49)
        przypadki = {
            "starszy niż 36 h": (kafel("2026-11-27T11:00:00Z", 97), None),
            "nowszy": (kafel("2026-11-30T00:00:00Z", 97), None),
            "ten sam start bez pop": (kafel("2026-11-29T00:00:00Z", 97), None),
            "inna siatka": (dict(kafel("2026-11-28T00:00:00Z", 97), lat=[51.05, 51.25]), None),
            "zła wersja": (dict(kafel("2026-11-28T00:00:00Z", 97), v=2), None),
            "brak punktu w pm25": (dict(kafel("2026-11-28T00:00:00Z", 97), pm25=[[1] * 97]), None),
            "uszkodzony plik": (None, '{"v":1,"start":'),
            "zły start": (dict(kafel("2026-11-28T00:00:00Z", 97), start="wczoraj"), None),
        }
        for opis, (kf, surowo) in przypadki.items():
            with self.subTest(opis):
                self.opublikuj(kf, surowo=surowo)
                ile, wyn = self.scal(nowy())
                self.assertEqual((ile, "pop" in wyn), (0, False))
                self.assertEqual(wyn, nowy())
        # granica wieku: 36 h — tak
        self.opublikuj(kafel("2026-11-27T12:00:00Z", 97))
        self.assertEqual(self.scal(nowy())[0], 1)
        # brak pliku / brak katalogu
        os.remove(os.path.join(self.kat, "kafle", "51_17.json"))
        self.assertEqual(self.scal(nowy()), (0, nowy()))
        self.assertEqual(P.dolacz_poprzednie({"51_17": nowy()}, os.path.join(self.kat, "nie-ma")), 0)

    def test_indeks_z_informacja_o_pop(self):
        self.opublikuj(kafel("2026-11-28T00:00:00Z", 97))
        wyn = {"51_17": kafel("2026-11-29T00:00:00Z", 49), "50_17": kafel("2026-11-29T00:00:00Z", 49)}
        self.assertEqual(P.dolacz_poprzednie(wyn, self.kat), 1)
        stary = os.getcwd()
        os.chdir(self.kat)
        try:
            P.zapisz(wyn, "2026-11-29")
            with open(os.path.join(P.WYJ, "indeks.json"), encoding="utf-8") as f:
                ind = json.load(f)
        finally:
            os.chdir(stary)
        self.assertEqual((ind["start"], ind["godzin"]), ("2026-11-29T00:00:00Z", 49))   # strażnik RMWpogoda bez zmian
        self.assertEqual(ind["pop"], {"start": "2026-11-28T00:00:00Z", "kafli": 1, "godzin": 24})


if __name__ == "__main__":
    unittest.main(verbosity=2)
