"""Offline QR tests. No game files or pretranslation databases are needed."""
import unittest

import qr_subtitles as qr


class QrSubtitlesTest(unittest.TestCase):
    def test_pair_capacity(self):
        for tag in (1,255,256,512,513,65535,65536,85752,262144):
            low,high=qr.marker_pair(tag)
            self.assertTrue(1<=low<=512<high<=1024)
            self.assertEqual((high-513)*512+low,tag)
        for tag in (0,262145):
            with self.assertRaises(ValueError):
                qr.marker_pair(tag)

    def test_marker_nibbles_and_repeat(self):
        for n in (1,25,45,128,255,512,1024):
            renderer = qr.Markers({'試':n})
            _,bits,meta = renderer.render_bytes_for_gof('試','a',27,26,27)
            self.assertEqual(meta[:2],(24,4))
            rows = [bits[i:i+12] for i in range(0,len(bits),12)]
            self.assertEqual(rows,[rows[0]]*4)
            values = [x for b in rows[0] for x in (b>>4,b&15)]
            self.assertEqual(values[:12],[v*15 for v in qr.SIGNATURE[:12]])
            self.assertEqual(sum((v==15)<<i for i,v in enumerate(values[12:])),n)

    def test_preserve_breaks(self):
        text = '\r\n\tあ[br]\r\n\tあい[BR]う\r\n'
        self.assertEqual(qr.marked_body(text,'試験').decode('cp932'),
                         '\r\n\t試[br]\r\n\t験試[BR]験\r\n')

    def test_unsafe_messages_stay_japanese(self):
        def match(body, window='kyara', cn='测试'):
            msg = qr.pt.MSG_RE.search(f'[message window="{window}"]{body}[/message]')
            return qr.translated(msg,{'match':{'cn':cn} if cn is not None else None})
        self.assertEqual(match('あ[br]い',cn=' A B '),'A B')
        for body in ('[print value="firstname"]','[f size="42"]あ[/f]','[unknown]',';あ','[br]'):
            self.assertIsNone(match(body))
        for cn in ('','  ',None,'[br]','\0'):
            self.assertIsNone(match('あ',cn=cn))
        self.assertIsNone(match('あ',window='menu'))

    def test_single_character_gets_two_markers(self):
        self.assertEqual(qr.marked_body('あ[br]\r\n','試験').decode('cp932'),'試験[br]\r\n')

    def test_line_index(self):
        import struct
        table=qr.line_table([(80,['测','试']),(73,['一二三'])])
        self.assertEqual(struct.unpack_from('<4sII',table),(b'LVS2',2,3))
        self.assertEqual(struct.unpack_from('<8I',table,12),(80,1,2,16,73,3,1,16))
        self.assertEqual(table[44:].decode('utf-32-le'),'测\0试\0一二三\0')
        for bad in ('','a'*97,'a\0b'):
            with self.assertRaises(ValueError):
                qr.line_table([(5,[bad])])

    def test_scene_crosses_tag_boundary(self):
        body='[message window="kyara" voice="a.wav"]{}[/message]'
        raw=('前'+body.format('あ')+body.format('い')+body.format('うえ')).encode('cp932')
        sc=dict(text=raw.decode('cp932'),messages=[{'match':{'cn':'甲'}},{'match':None},{'match':{'cn':'乙'}}])
        codes=qr.carriers([],[])
        output,ops,lines=qr.compile_scene(raw,sc,codes,512,qr.Counter())
        self.assertEqual(lines,['甲','乙'])
        self.assertEqual(len(ops),2)
        self.assertEqual(output.decode('cp932'),'前'+body.format(codes[511]+codes[512])+
                         body.format('い')+body.format(codes[0]+codes[513]))

    def test_database_inference_requires_actual_matches(self):
        def scenes(suffix):
            return [{'text':''.join(f'[message window="heroine"]「{i}{suffix}」[/message]'
                                    for i in range(10))}]
        keys={f'乙「{i}！」' for i in range(10)}
        opts=qr.match_options(scenes('！'),keys)
        self.assertEqual(opts['player_src'],'乙')
        self.assertFalse(opts['normalize_punct'])
        self.assertEqual(qr.match_options(scenes('。'),keys)['player_src'],'')
        keys={f'「{i}!」' for i in range(10)}
        self.assertTrue(qr.match_options(scenes('！'),keys)['normalize_punct'])
        self.assertFalse(qr.match_options(scenes('!'),keys)['normalize_punct'])

    def test_reserved_cp932(self):
        a,b = qr.carriers([],[])[:2]
        def entry(ch):
            return {'raw':ch.encode('cp932')}
        codes = qr.carriers([entry(a)],[entry(b)])
        self.assertNotIn(a,codes)
        self.assertNotIn(b,codes)
        self.assertEqual(len(set(codes)),len(codes))


if __name__=='__main__':
    unittest.main()
