from pathlib import Path
import sys
import unittest
from unittest.mock import Mock
from types import SimpleNamespace
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from stt import SpeechRecognizer
from valorant_stt_corrector import ValorantSTTCorrector
from gaming_translator import GamingTranslator
from valorant_profile import VALORANT_AGENTS


def decoded(text="Nice try.", accepted=True):
    return dict(text=text, language="en", language_probability=1.0, accepted=accepted,
                drop_reason=None, avg_logprob=-.3, no_speech_prob=.05,
                time=.1, segments=[], audio_duration=1.0)


class LanguageRoutingTests(unittest.TestCase):
    def recognizer(self, lang="en", p=.5, en=.5, text="Nice try."):
        s = SpeechRecognizer.__new__(SpeechRecognizer)
        s.model = Mock()
        s.model.detect_language.return_value = (lang, p, [(lang,p),("en",en)])
        s._decode = Mock(return_value=decoded(text))
        return s

    def test_uncertain_languages_do_not_drop_english(self):
        for lang, p, en, duration in [
            ("pl",.51,.05,1.44),("ko",.23,.05,1.44),("en",.63,.63,1.73),
            ("th",.38,.15,1.89),("en",.39,.39,1.98),("ru",.55,.05,.8),
        ]:
            with self.subTest(lang=lang,p=p):
                self.assertEqual(SpeechRecognizer.language_route(lang,p,en,duration),"english")

    def test_exactly_one_gpu_decode_for_uncertain_english(self):
        s=self.recognizer("pl",.51,.05)
        r=s.transcribe_samples(np.zeros(23040,np.float32))
        self.assertTrue(r["accepted"])
        s.model.detect_language.assert_called_once()
        s._decode.assert_called_once()
        self.assertEqual(s._decode.call_args.args[2],"en")
        self.assertEqual(r["language"],"pl")
        self.assertEqual(r["language_probability"],.51)

    def test_confident_russian_long_has_no_decode(self):
        s=self.recognizer("ru",.88,.07)
        r=s.transcribe_samples(np.zeros(32000,np.float32))
        self.assertFalse(r["accepted"])
        s._decode.assert_not_called()

    def test_short_russian_requires_text_confirmation(self):
        s=self.recognizer("ru",.93,.04,text="Матч найден.")
        r=s.transcribe_samples(np.zeros(16000,np.float32))
        self.assertFalse(r["accepted"])
        self.assertEqual(s._decode.call_args.args[2],"ru")
        self.assertIn("confirmed",r["drop_reason"])

    def test_short_gg_survives_wrong_confident_russian_lid(self):
        s=self.recognizer("ru",.93,.04,text="GG")
        r=s.transcribe_samples(np.zeros(12800,np.float32))
        self.assertTrue(r["accepted"])

    def test_short_callout_allowance_does_not_admit_arbitrary_weak_text(self):
        s=SpeechRecognizer.__new__(SpeechRecognizer)
        for text,expected in [("1 HP",True),("unintelligible nonsense",False)]:
            model=Mock()
            segment=SimpleNamespace(text=text, start=0, end=1, avg_logprob=-1.5,
                                    no_speech_prob=.70)
            model.transcribe.return_value=([segment],
                SimpleNamespace(language="en",language_probability=1.0))
            result=s._decode(np.zeros(16000,np.float32),model,"en")
            self.assertEqual(result["accepted"],expected)
            self.assertIsNone(model.transcribe.call_args.kwargs["no_speech_threshold"])

    def test_empty_audio_is_rejected_before_model(self):
        s=self.recognizer()
        with self.assertRaises(ValueError):
            s.transcribe_samples(np.zeros(0,np.float32))
        s.model.detect_language.assert_not_called()


class ValorantTests(unittest.TestCase):
    def setUp(self):
        self.corrector=ValorantSTTCorrector()
        self.fallback=Mock()
        self.fallback.translate.side_effect=AssertionError("Callout unexpectedly sent to Marian")
        self.translator=GamingTranslator(self.fallback)

    def test_logged_callouts_use_profile_directly(self):
        cases = {"Sage is mid.":"Сейдж на миду.", "Omen behind you.":"Омен сзади.",
                 "Jet 70":"Джетт 70.", "Neon behind.":"Неон сзади.",
                 "1 H B":"1 HP.", "I need a Vandal.":"Мне нужен Вандал.",
                 "Spike is on B.":"Спайк на B.", "GG":"ГГ."}
        for raw,expected in cases.items():
            with self.subTest(raw=raw):
                corrected=self.corrector.correct(raw,duration=1.7)
                self.assertEqual(self.translator.translate(corrected),expected)

    def test_hp_confusion_is_context_limited(self):
        for text,duration in [("I heard 1 H B yesterday",1.7),("1 H B",4.0)]:
            self.assertEqual(self.corrector.correct(text,duration=duration),text)

    def test_all_profile_agents_use_same_dictionary(self):
        for name,ru in VALORANT_AGENTS.items():
            with self.subTest(name=name):
                self.assertEqual(self.translator.translate(name+" 70"),ru+" 70.")

    def test_do_not_invent_damage_from_corrupt_transcription(self):
        self.assertEqual(self.corrector.correct("Jet-Night 710",duration=1.98),"Jet-Night 710")


if __name__=="__main__":
    unittest.main()

