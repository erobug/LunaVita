"""Offline player library matching, including ambiguity and identity guards."""
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock,patch

from PIL import Image

import hook_panel
import live_translation as live
from luna_hook import HookLine
from pretranslation import Library,normalize
from translation_panel import arguments
import universal_match as match


class Pretranslation(unittest.TestCase):
    def setUp(self):
        self.root=Path(self.enterContext(TemporaryDirectory())).resolve()
        self.db=self.root/'对照.sqlite'
        live.prepare_cache(self.db,None)

    def library(self,rows,ocr=False):
        exact=match.Index(rows).exact
        return Library(exact,{s:i for i,s in enumerate(rows)},ocr=ocr)

    def test_flamecho_readonly_and_strict_option(self):
        source='花子「今日はいい天気ですね。」'
        live.save(self.db,source,'Flamecho','花子「天气真好。」')
        live.save(self.db,'別の言葉','other','其他')
        before=self.db.read_bytes()
        args=SimpleNamespace(db=self.db,hook=True,hook_overlay=True,inspect=False,auto_layout=True,
                             translation_root=self.root,screen=False)
        line=HookLine((),'test','「今日はいい天気ですね。」')
        for strict,want in [(False,'「天气真好。」'),(True,'')]:
            args.exact_db=strict
            reader,inspect=match.setup_reader('PCSG99999',self.root,{},args)
            self.assertFalse(inspect)
            self.assertEqual(reader.recognize(line),(line.text,want))
            self.assertNotIn('別の言葉',reader.index.exact)
        self.assertEqual(Library.open(self.db).lookup(line.text).text,'「天气真好。」')
        self.assertIsNone(Library.open(self.db,'other').lookup(line.text))
        self.assertEqual(before,self.db.read_bytes())
        self.assertIn('--exact-db',arguments('offline',str(self.db),'','','',exact='1'))
        self.assertNotIn('--exact-db',arguments('live','', 'http://127.0.0.1:12345/api/translate','','5',exact='1'))

    def test_cache_only_engine_cannot_supply_alias_or_order(self):
        key='花子「今日はいい天気ですね。」'
        live.save(self.db,key,'other','缓存以外的引擎')
        positions={}
        self.assertEqual(live.seed_rows(self.db,'',positions),({},{}))
        self.assertNotIn(key,positions)
        lib=Library({key:'缓存'},positions)
        self.assertIsNone(lib.lookup('今日はいい天気ですね。'))
        self.assertEqual(lib.lookup(key).text,'缓存')

    def test_equivalents_both_directions(self):
        lib=self.library({'美咲「見つけました。」':'美咲「找到了。」','明日も遊ぼう。':'明天再玩。'})
        for text in ['見つけました。','「見つけました。」','[color=#fafafa]見つけ[br]ました。[/color]']:
            self.assertEqual(lib.lookup(text).text,'「找到了。」')
        self.assertIsNone(lib.lookup('雪「見つけました。」'))
        self.assertEqual(lib.lookup('「<明日,あした>も遊ぼう。」').text,'明天再玩。')
        self.assertIsNone(lib.lookup('明日も[妹]遊ぼう。'))
        self.assertIsNone(lib.lookup('明日も遊ぼう！'))

    def test_guard_short_lines_collisions_and_speakers(self):
        lib=self.library({'花「はい」':'是','桜「今から行くよ」':'甲','梅「今から行くよ」':'乙',
                          '次です！':'甲','次です!':'乙','「今から行くよ」':'丙'})
        for line in ['はい','「はい」','今から行くよ','「今から行くよ」','次です！']:
            self.assertIsNone(lib.lookup(line))
        self.assertEqual(lib.lookup('梅「今から行くよ」').text,'乙')

    def test_whole_segments_only(self):
        lib=self.library({'青い海。':'海。','高い山。':'山。','春の空':'天空','白い雪':'雪'})
        self.assertEqual(lib.lookup('青い海。高い山。').text,'海。 山。')
        self.assertEqual(lib.lookup('春の空\n白い雪').text,'天空 雪')
        self.assertIsNone(lib.lookup('青い海。知らない。'))
        lib=self.library({'青い海。':'海'*50,'高い山。':'山'*50})
        self.assertIsNone(lib.lookup('青い海。高い山。'))

    def test_join_only_a_complete_same_stream_pair(self):
        data={'星が綺麗ですね。':'星星真美。'}
        reader=match.Recognizer(match.Index(data),None,library=self.library(data))
        a=HookLine((),'a','星が綺麗')
        b=HookLine((),'a','ですね。')
        with patch.object(match.time,'monotonic',side_effect=[0,.1,1,2,3,3.1]):
            self.assertEqual(reader.recognize(a)[1],'')
            self.assertEqual(reader.recognize(b),(b.text,'星星真美。'))
            self.assertEqual(reader.recognize(a)[1],'')
            self.assertEqual(reader.recognize(b)[1],'')
            self.assertEqual(reader.recognize(a)[1],'')
            self.assertEqual(reader.recognize(HookLine((),'b',b.text))[1],'')
        self.assertEqual(reader.direct(a.text+b.text),'星星真美。')

    def test_ocr_needs_unique_evidence_and_never_guesses_hook(self):
        text='この小さな入口の向こうに何があるのかな。'
        wrong=text.replace('口','ロ')
        rows={'最初の一行です。':'第一行',text:'入口的另一边有什么？'}
        lib=self.library(rows,True)
        self.assertIsNone(lib.correct(wrong))
        self.assertIsNone(lib.lookup(wrong))
        self.assertIsNone(lib.correct(text.replace('何','海'),0))
        self.assertEqual(lib.correct(wrong,0).text,rows[text])
        ambiguous=self.library({**rows,wrong.replace('何','海'):'其他'},True)
        self.assertIsNone(ambiguous.correct(wrong,0))
        reader=match.Recognizer(match.Index(rows),Mock(),library=lib)
        reader.ocr.recognize.side_effect=['最初の一行です。',wrong,wrong]
        image=Image.new('L',(80,48),250)
        image.paste(0,(10,10,30,35))
        self.assertEqual(reader.screen_text(image)[1],'第一行')
        self.assertEqual(reader.screen_text(image),(wrong,rows[text]))
        self.assertIsNone(reader.previous_row)
        self.assertNotIn(normalize(wrong),reader.index.exact)

    def test_ocr_missing_dash_and_appended_line(self):
        first='やっと。いつもと同じ場所に戻った。'
        second='この小さな入口の向こうに何があるのかな。'
        wrong=second.replace('口','ロ')
        stem='ここから旅が始まる'
        rows={first:'回来了。',second:'入口的另一边有什么？',stem+'――':'出发。'}
        lib=self.library(rows,True)
        self.assertEqual(lib.correct_block(first+wrong).text,'回来了。 入口的另一边有什么？')
        self.assertIsNone(lib.correct_block('足りない。'+wrong))
        self.assertEqual(lib.correct_block(stem).text,'出发。')
        self.assertEqual(lib.correct_block(second[:-1]).text,rows[second])
        competing=self.library({**rows,second[:-1]+'?':'疑问'},True)
        self.assertIsNone(competing.correct_block(second[:-1]))
        self.assertIsNone(lib.lookup(stem))
        self.assertIsNone(self.library({**rows,stem+'——':'未知'},True).correct_block(stem))

    def test_hit_rate_breaks_equal_streaks(self):
        a,b='这是第一句。','这是第二句。'
        lib=self.library({a:'第一行',b:'第二行'})
        rows=[hook_panel.Source('run#'+str(i),str(i),('--candidate',str(i)),
                  (dict(samples=dict(enumerate(texts))),)) for i,texts in enumerate(
                      [[a,b,'メニュー'],[a,b]],1)]
        ranked,_=hook_panel.rank_sources(rows,lib)
        self.assertEqual([s.label for s in ranked],['2','1'])

    def test_rank_without_renumbering_or_preloading(self):
        a,b='これは最初の台詞。','次に話す言葉です。'
        lib=self.library({a:'第一行',b:'第二行'})
        rows=[hook_panel.Source('run#'+str(i),str(i),('--candidate',str(i)),
                      (dict(samples=dict(enumerate(texts))),)) for i,texts in enumerate(
                          [[a,a,a],[b,a],[a,b],['メニュー']],1)]
        ranked,scores=hook_panel.rank_sources(rows,lib)
        self.assertEqual([s.label for s in ranked],['3','2','1','4'])
        self.assertEqual(ranked[0].flags,('--candidate','3'))
        self.assertEqual(scores['run#3'][0],(2,1,2,2))
        self.assertEqual(hook_panel.rank_sources(rows,None)[0],rows)
        self.assertIsNone(lib.lookup('次に話す'))
