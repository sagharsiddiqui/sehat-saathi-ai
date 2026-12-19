import pathlib
import sys
import types

from services import speech_service as sp


def test_medicine_transliteration():
    assert sp.medicine_name_urdu("Paracetamol") == "پیراسیٹامول"
    assert sp.medicine_name_urdu("Cetirizine") == "سیٹریزین"
    assert sp.medicine_name_urdu("Panadol") == "پیناڈول"
    assert sp.medicine_name_urdu("Augmentin") == "آگمنٹن"
    assert sp.medicine_name_urdu("Flagyl") == "فلیجل"
    assert sp.medicine_name_urdu("Brufen") == "بروفن"
    assert sp.medicine_name_urdu("Disprin") == "ڈسپرین"
    assert sp.medicine_name_urdu("Omeprazole") == "اومیپرازول"
    assert sp.medicine_name_urdu("Metformin") == "میٹفارمن"
    assert sp.medicine_name_urdu("Amlodipine") == "ایملوڈیپین"
    assert sp.medicine_name_urdu("Losartan") == "لوسارٹن"
    assert sp.medicine_name_urdu("Atorvastatin") == "ایٹورواسٹیٹن"
    assert sp.medicine_name_urdu("Salbutamol") == "سالبیوٹامول"
    assert sp.medicine_name_urdu("Montelukast") == "مونٹیلوکاسٹ"
    assert sp.medicine_name_urdu("Levocetirizine") == "لیووسیٹریزین"
    assert sp.medicine_name_urdu("Domperidone") == "ڈومپیریڈون"
    assert sp.medicine_name_urdu("ORS") == "او آر ایس"
    # Unknown names kept as-is.
    assert sp.medicine_name_urdu("Xyzabc") == "Xyzabc"


def test_urdu_number_words():
    assert sp.urdu_number_words(1) == "ایک"
    assert sp.urdu_number_words(8) == "آٹھ"
    assert sp.urdu_number_words(10) == "دس"
    assert sp.urdu_number_words(25) == "پچیس"
    assert sp.urdu_number_words(100) == "سو"
    assert sp.urdu_number_words(250) == "دو سو پچاس"
    assert sp.urdu_number_words(500) == "پانچ سو"
    assert sp.urdu_number_words(1000) == "ایک ہزار"


def test_strength_and_dosage_words():
    assert sp.strength_urdu("500 mg") == "پانچ سو ملی گرام"
    assert sp.strength_urdu("10 mg") == "دس ملی گرام"
    assert sp.strength_urdu("2.5 mg") == "دو اعشاریہ پانچ ملی گرام"
    assert sp.dosage_urdu("1 tablet") == "ایک گولی"
    assert sp.dosage_urdu("2 tablets") == "دو گولیاں"
    assert sp.dosage_urdu("half tablet") == "آدھی گولی"
    assert sp.dosage_urdu("1 capsule") == "ایک کیپسول"


def test_reminder_text_clear_paused_urdu():
    txt = sp.reminder_text("Demo Patient", "Paracetamol", "500 mg", "1 tablet",
                           "08:00", "Subah aur raat khane ke baad")
    assert "پیراسیٹامول" in txt
    assert "پانچ سو ملی گرام" in txt
    assert "ایک گولی" in txt
    assert "صبح آٹھ بجے" in txt
    assert "کھانے کے بعد" in txt
    assert "میں نے دوا لے لی" in txt
    # No Latin medicine name or digits left for the Urdu voice to guess at.
    assert "Paracetamol" not in txt and "500" not in txt and "mg" not in txt
    # Short paused sentences: several Urdu full stops.
    assert txt.count("۔") >= 6


def test_reminder_text_unknown_medicine_separated():
    txt = sp.reminder_text("Demo Patient", "Xyzabc", "", "1 tablet", "22:00",
                           "Raat ko sone se pehle")
    assert "دوا کا نام ہے۔ Xyzabc۔" in txt
    assert "رات دس بجے" in txt
    assert "سونے سے پہلے" in txt


def test_slow_rate_and_volume_passed_to_edge_tts(monkeypatch):
    captured = {}

    class FakeCommunicate:
        def __init__(self, text, voice, rate=None, volume=None):
            captured.update(text=text, voice=voice, rate=rate, volume=volume)

    fake = types.ModuleType("edge_tts")
    fake.Communicate = FakeCommunicate
    monkeypatch.setitem(sys.modules, "edge_tts", fake)
    sp._edge_communicate("ٹیسٹ")
    assert captured["voice"] == "ur-PK-UzmaNeural"
    assert captured["rate"] == "-18%"
    assert captured["volume"] == "+10%"
    assert sp.SPEECH_RATE == "-18%"


def test_urdu_fonts_css_in_app():
    app = pathlib.Path(__file__).resolve().parent.parent / "app.py"
    css = app.read_text(encoding="utf-8")
    assert "Noto+Nastaliq+Urdu" in css
    assert "Noto+Naskh+Arabic" in css
    assert "'Noto Nastaliq Urdu'" in css
    assert "'Noto Naskh Arabic'" in css
    assert "line-height:2.4" in css  # Nastaliq big text, not clipped
    assert "direction:rtl" in css


def test_bold_text_weights_css():
    app = pathlib.Path(__file__).resolve().parent.parent / "app.py"
    css = app.read_text(encoding="utf-8")
    assert css.count("font-weight:700") >= 5
    assert "font-weight:800" in css
    assert "font-weight:600" in css
