# SPDX-License-Identifier: GPL-3.0-only
"""Decoded-text adaptations of LunaTranslator's Vita3K filters.

The renderer maintains the current page. Never run stateful duplicate/event
counters here: an AUTO snapshot decodes earlier lines again, out of order.
"""
import re

# Simple substitutions, on Unicode boundaries instead of Shift-JIS byte pairs.
REMOVE={
    'NewLineCharFilterA':'\n','NewLineCharFilterW':'\n','PCSG00708':'\\$',
    'PCSG00654':'\\$','FPCSG00852':'^','PCSG00787':'\\','PCSG01151':'^ ',
    'PCSG00833':' ','PCSG00615':'＿','PCSG00367':'\\#','PCSG01034':'\n',
}
PATTERNS={
    'PCSG00664':r'　*\[n\]　*','FPCSG01066':r'\n *','FPCSG00477':r'#n　*|#\w.+?\]',
    'PCSG00826':'#n|　','PCSG00020':r'<\w+?>','PCSG01063':'\n ?','PCSG01001':'@@',
    'FPCSG01023':r'<br>|%CF11F|%CFFFF|%[PK]|%N　*|\n','FPCSG00751':r'\s|@[a-z]|＄',
    'FPCSG00706':'<br>','FPCSG00405':r'\s','FPCSG00912':'%N','FPCSG00401':r'\s|\\[cn]',
    'PCSG00530':'#n','PCSG00431':'#n　?','PCSG00855':'#n ?','PCSG00592':r'#Color\[\d+\]',
    'PCSG01036':'#n','PCSG00370':'\n　?|▼|＞','PCSG00482':'▼ ?|\n',
    'PCSG01114':r'@|\{[^}]*\}','PCSG01325':r'@[\w*]*','PCSG01247':r'\\n',
    'PCSG01204':r'\n|@-?1r','PCSG01002':r'\n|<.*?>','PCSG01249':r'\[n\]',
    'PCSG01260_T':'@n','PCSG01144':r'\\[nc]','PCSG01203':r'#Ruby\[[-\d]+,.*?\]',
    'FPCSG01124':'　|\n','PCSG01150':r'#n ?|#Color\[\d+\]',
    'PCSG00172':r'Mﾚ ｰ_Mﾚ ���|u_|:?(?:ata|data)/data4\.dat|@|�|∥pp0:d|app0:d:d',
}
PASS={'all_ascii_FilterW','fGlyphLog','fPCSG00366','0','PCSG00543','PCSG00689','PCSG00451','PCSG00535_2','PCSG01284'}


def clean(site,s):
    from luna_hook import flowers_text,filter_text
    if site.reader=='PCSG01046':
        s=s.replace('<br>','')
    elif site.reader=='PCSG00992':
        s=s.replace('\n','')
    elif site.reader=='PCSG01011':
        s=s.replace('\n','').split('×',1)[-1]
    elif site.reader=='PCSG00769':
        s=s.replace('　','').replace('\n','')
    elif site.reader=='PCSB00985':
        s=re.sub(r'\$\w\[.*?\]','',s).replace('\n',' ')
    f=site.cleaner.split('<')[0]
    if f in PASS:
        return s
    if f in REMOVE:
        return s.translate(dict.fromkeys(map(ord,REMOVE[f])))
    if f in PATTERNS:
        return re.sub(PATTERNS[f],'',s,flags=re.ASCII)
    if f=='FPCSG00903':
        return s.replace(r'\n',' ')
    if f=='PCSG00780':
        return re.sub(r'<(.*?),.*?>',r'\1',s.replace('^',''))
    if f=='PCSG00401':
        return re.sub(r'【　*(.*?)　*】',r'【\1】',s)
    if f in ('PCSG00766','PCSG00935','PCSG00935_2'):
        if f=='PCSG00935' and (name:=re.search(r'#n#Pos\[[\d.,-]*\](.*)',s)):
            s='【'+name[1]+'】'+s[:name.start()]
        s=re.sub(r'#Ruby\[(.*?),(.*?)\]',r'\1',s)
        return re.sub(r'[ 　]*#n[ 　]*|#[A-Za-z]+\[[\d,.-]*\]','',s).strip()
    if f=='PCSG01049':
        return re.sub(' *<br> *','',re.sub('<br> *<br>','\n',s))
    if f=='PCSG00062':
        s=re.sub(r'\[(.*?)/.*?\]',r'\1',s)
        return re.sub(r'<[#A-Za-z0-9."_/]*>','',s).replace(r'\n','\n')
    if f in ('PCSG00402','FPCSG00815','FPCSG00808','FPCSG01075','F010088B01A8FC000'):
        s=re.sub(r'#\w+(?:\[.+?\])?','',s,flags=re.ASCII)
        return re.sub('　' if f=='PCSG00402' else r'\s','',s,flags=re.ASCII)
    if f=='FPCSG01282':
        return re.sub(r'\d$|^@[a-z]+|#.*?#|\$','',re.sub('\n+',' ',s))
    if f in ('FPCSG00448','FPCSG00410'):
        s=re.sub(r'#[A-Za-z]+\[(?:\d*[.])?\d+\]|#Pos\[[\s\S]*?\]','',s)
        if f=='FPCSG00448':
            return re.sub(r'\s|#n','',s,flags=re.ASCII)
        return s.replace('#n',' ').translate(str.maketrans(dict(zip('④②⑥⑪⑫⑤①',('!?','!!','。','【','】','、','・・・')))))
    if f in ('FPCSG00839','PCSG00829','FPCSG00696'):
        return filter_text(s,{'FPCSG00839':6,'PCSG00829':7,'FPCSG00696':1}[f])
    if f=='PCSG00776':
        return s.replace('\x02','').strip()
    if f=='FPCSG01180':
        return re.sub(',.*$',' ',s.replace(r'\n',' '))
    if f=='FPCSG00468':
        return re.sub(r'\\n *|\\k|\[|\*[^\]]+\]|×','',s)
    if f in ('FPCSG00855','FPCSG00855_2','PCSG01178'):
        if f=='FPCSG00855_2':
            s=s.translate(str.maketrans('ΧΔΛ《》∫∨∴∵ПЦ','、。っ（）「」『』【】'))
        s=re.sub(r'#n *|#\w.+?\]','',s,flags=re.ASCII)
        return s.replace(' ','') if f=='PCSG01178' else s
    if f in ('PCSG00472','PCSG00272'):
        if f=='PCSG00272' and '#n#' in s and not s.startswith('#n#'):
            s='【'+s.replace('#n#','】#')
        return re.sub(r'　|#n|#[A-Za-z]+\[(?:\d*[.,])?\d+\]','',s.replace('ゞ','!?').replace('ゝ','!!'))
    if f in ('F010052300F612000','PCSG01197'):
        s=re.sub(r'#r(.*?)\|.*?#',r'\1',s)
        if f=='PCSG01197':
            return s.replace('@w','')
        return re.sub(r'@r(.*?)@\d',r'\1',s).replace(r'\c','').replace(r'\n','')
    if f in ('PCSG00917','PCSG00938'):
        s=re.sub(r'(?<=[^。…？！]) |^ |#n','',s)
        return re.sub(r'#\w+\[\d+\]|!','',s,flags=re.ASCII) if f=='PCSG00938' else s
    if f=='PCSG01167':
        return re.sub(r'<.*?>(.*?)\|',r'\1',s)
    if f=='PCSG01068':
        s=s.replace('\\\\','\n').replace('\\','')
        return s[:-1] if s.endswith('。!') else s
    if f=='PCSG01196':
        return re.sub(r'<.*?>','',s.replace('^','\n'))
    if f=='PCSG00535_1':
        return s.replace(r'\f','').replace(r'\n','\n')
    if f in ('PCSG00585','PCSG01254','PCSG01198','PCSG01289'):
        s=flowers_text(s)
        if f=='PCSG01254':
            return re.sub(r'@[a-zA-Z0-9_.]+','',s)
        if f=='PCSG01198':
            s=re.sub(r'`(.*?)@',r'\1',s)
        if f=='PCSG01289':
            s=re.sub(r'\$t(.*?)@',r'\1',s)
        s=re.sub(r'\$\[(.*?)\$/.*?\$\]',r'\1',s)
        return re.sub(r'\$C\[ffffff\](.*?)@\$C\[\]',r'\1',s.replace('\n','')) if f=='PCSG00585' else s
    if f in ('PCSG01250_T','PCSG01202'):
        if f=='PCSG01250_T':
            s=s[6:-1].replace('#n','') if s.startswith('<text') else ''
        return re.sub(r'/ruby:(.*?)&.*?/',r'\1',s)
    if f=='PCSG01250_N':
        if not s.startswith('<name'):
            return ''
        return s[6:-1] if site.cleaner.endswith('<0>') else s[7:-2]
    if f=='PCSG01314':
        return re.sub(r'@\w+','',re.sub(r'@r(.*?)@.*?@',r'\1',s),flags=re.ASCII)
    if f=='PCSG01260':
        return s[:s.index('】')+1] if s.startswith('【') and '】' in s else ''
    if f=='PCSG00433':
        return re.sub(r'<CLT \d+>(.*?)<CLT>',r'\1',s.replace('\n',''))
    if f=='PCSG01152':
        if s.startswith('<') or s=='＠':
            return ''
        return '【'+s[1:]+'】' if s.startswith('＠') else s
    if f in ('PCSG01144_1','PCSG00449'):
        s=re.sub(r'@w|　','',s)
        s=s.replace('@y','') if f=='PCSG01144_1' else s.removesuffix('@')
        return s if s.startswith('【') else ''
    raise ValueError(f'未适配的 Luna 过滤器 {f}')
