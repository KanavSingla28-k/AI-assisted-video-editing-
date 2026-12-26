"""Word beginnings: used when they are there, never when they are doubtful, and nothing breaks without WhisperX."""
import copy, tempfile, unittest, wave
from pathlib import Path
from unittest import mock
import align, speech, talk

WORDS = [dict(text='I', start=.0, end=.9, exact=.6, sure=.9), dict(text='like', start=.9, end=1.2, exact=1.1, sure=.9), dict(text='tea.', start=1.2, end=2, exact=1.6, sure=.9)]


class Align(unittest.TestCase):
    def setUp(self): self.words = copy.deepcopy(WORDS)

    def test_onsets_are_put_on_the_words(self):
        align.apply(self.words, align.parts(self.words, 2), [[.545, 1.0, 1.4]])
        self.assertEqual([w['onset'] for w in self.words], [.5, .955, 1.355])

    def test_a_doubtful_result_is_left_out(self):
        for got in ([.5, 1.0], [.5, None, 1.4], [.5, 1.4, 1.0]):
            w = copy.deepcopy(WORDS)
            align.apply(w, align.parts(w, 2), [got])
            self.assertEqual(w, WORDS)
        align.apply(self.words, align.parts(self.words, 9), [[.5, 1.0, 8]])
        self.assertEqual(['onset' in w for w in self.words], [True, True, False])

    def test_a_long_clip_is_split_in_the_pauses_and_loses_no_word(self):
        w = [dict(text=f'w{i}', start=i, end=i+.5, exact=i+.4+(5 if i >= 30 else 0), sure=.9) for i in range(60)]
        p = align.parts(w, 66)
        self.assertEqual(sum((q['words'] for q in p), []), [x['text'] for x in w])
        self.assertTrue(all(q['end']-q['start'] <= align.LONGEST for q in p))
        self.assertTrue(any(29.4 < q['end'] < 35.4 for q in p))

    def test_captions_use_the_beginning_and_old_jobs_stay_the_same(self):
        line = dict(start=.5, end=2, text='I like tea.', sure=.9)
        at = lambda w: talk.onsets(line, talk.units('a', dict(words=w), [(.5, 2)]))
        self.assertEqual(at(self.words), [.5, .6, 1.1])
        for w, s in zip(self.words, (.52, .95, 1.4)): w['onset'] = s
        self.assertEqual(at(self.words), [.5, .95, 1.4])
        self.assertEqual(speech.lines(dict(words=self.words), 0, 2)[0]['start'], .52)

    def test_hindi_and_a_missing_install_change_nothing(self):
        self.assertFalse(align.fits(dict(language='hi', words=self.words)))
        self.assertFalse(align.fits(dict(language='en', words=[dict(WORDS[0], text='नमस्ते')])))
        with mock.patch.object(align, 'python', return_value=None): align.add([(Path('none.wav'), dict(language='en', words=self.words))])
        self.assertEqual(self.words, WORDS)

    def test_a_failure_is_said_and_the_words_are_kept(self):
        with tempfile.TemporaryDirectory() as t:
            f = Path(t)/'a.wav'
            with wave.open(str(f), 'wb') as w: w.setnchannels(1); w.setsampwidth(2); w.setframerate(16000); w.writeframes(bytes(32000))
            with mock.patch.object(align, 'python', return_value=Path('p')), mock.patch.object(align.subprocess, 'run', return_value=mock.Mock(returncode=1, stderr='no memory')), mock.patch('sys.stderr') as said:
                align.add([(f, dict(language='en', words=self.words))])
            self.assertIn('no memory', ''.join(str(c) for c in said.write.call_args_list))
        self.assertEqual(self.words, WORDS)


if __name__ == '__main__': unittest.main()
