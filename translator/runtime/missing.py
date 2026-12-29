"""Read-only collection of QR dialogue keys for optional Luna prefetch."""
from pathlib import Path
import re

try:
    from engine import ce_akb, ce_pretrans as pt, qpk_codec
except ModuleNotFoundError:
    import ce_akb
    import ce_pretrans as pt
    import qpk_codec


def _scene_key(value):
    key = str(value).strip().casefold()
    return key[:-3] if key.endswith('.ks') else key


def _scripts(data_dir, scenes):
    entries = qpk_codec.parse((data_dir / 'KS.QPI').read_bytes(), (data_dir / 'KS.QPK').read_bytes())
    live = [e for e in entries if e['live']]
    if not live:
        raise ValueError('No live AKB entry in KS.QPI')
    files = ce_akb.read_akb(live[0]['raw'])['files']
    if len(files) != len(live) - 1:
        raise ValueError('AKB and KS.QPI script counts differ')

    wanted = {_scene_key(value) for value in scenes}
    unknown = wanted.copy()
    scripts = []
    for info, entry in zip(files, live[1:]):
        # The first line of the KS may be a comment or a duplicate title.
        # AKB order excludes placeholder QPI records, QPI indices include them.
        name = _scene_key(info['name'])
        keys = {name, str(entry['index'])}
        if wanted and wanted.isdisjoint(keys):
            continue
        unknown.difference_update(keys)
        if re.fullmatch(r'test(?:[_-]?\d+)?', name):
            continue
        text = entry['raw'].decode('cp932')
        if '開発用テスト' in text.partition('\n')[0]:
            continue
        scripts.append({'name': name + '.ks', 'text': text})
    if unknown:
        raise ValueError('Unknown AKB name or QPI index: ' + ', '.join(sorted(unknown)))
    return scripts


def collect(data_dir: Path, db_path: Path, profile: dict, scenes=()) -> list[str]:
    """Return unmatched message keys in script order, without sending anything.

    Scene filters accept AKB names with or without .ks or decimal QPI indices.
    Only ordinary dialogue is eligible. Leave choices, player substitutions,
    commands and named speaker-prefix translations to the existing database.
    A free-form translator cannot guarantee a recoverable speaker prefix.
    """
    scripts = _scripts(Path(data_dir), scenes)
    if not scripts:
        return []
    player = profile.get('player_src') or ''
    family = profile.get('family_src') or ''
    normalize = bool(profile.get('normalize_punct', False))
    mapping, report = pt.build_mapping(
        scripts, db_path, player_src=player, family_src=family,
        player_cn=profile.get('player_cn'), family_cn=profile.get('family_cn'),
        prefix_mode=profile.get('prefix_mode') or 'auto', normalize_punct=normalize,
    )
    mode = report['prefix_mode']
    unique = {}
    for script in mapping['scripts']:
        text = script['text']
        for msg, row in zip(pt.MSG_RE.finditer(text), script['messages']):
            if row['match'] is not None:
                continue
            if ';' in text[text.rfind('\n', 0, msg.start()) + 1:msg.end()]:
                continue
            attrs, body = msg.groups()
            # Only allow formatting that the QR layout stage reconstructs.
            plain = re.sub(r'\[(?:br|/?f)\b[^\]]*\]', '', body, flags=re.I)
            if '[' in plain or ']' in plain or '\0' in plain:
                continue
            source, prefix, _ = pt._candidates(
                attrs, body, player=player, family=family,
                prefix_mode=mode, normalize_punct=normalize,
            )[0]
            if not prefix and source:
                unique.setdefault(source, None)
    return list(unique)
