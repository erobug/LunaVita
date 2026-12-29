#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""QuinRose PSV pretranslation -> Chinese patch generator (prototype).

Usage:
  python qr_psv_patcher.py --psv "<ux0/app/PCSGxxxxx>" --pretrans "<...>.sqlite" --out "<output>"
  python qr_psv_patcher.py --psv ... --pretrans ... --out ... --profile alice
  python qr_psv_patcher.py --psv ... --pretrans ... --out ... --profile custom.json

Profiles supply per-title conventions that are not encoded in the PSV game or
the pretranslation database itself (default names, speaker-prefix convention,
nameplate map, occasional placeholder fixes).
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(getattr(sys, '_MEIPASS', Path(__file__).resolve().parent))
ENGINE = HERE / 'engine'
if str(ENGINE) not in sys.path:
    sys.path.insert(0, str(ENGINE))

TITLE_RE = re.compile(r'PCS[GH]\d{5}')


def detect_title_id(psv):
    p = Path(psv)
    for c in (p, p.parent):
        m = TITLE_RE.search(c.name)
        if m:
            return m.group(0)
    sfo = p / 'sce_sys' / 'param.sfo'
    if not sfo.exists() and (p / 'DATA').is_dir():
        sfo = p / 'sce_sys' / 'param.sfo'
    if sfo.exists():
        b = sfo.read_bytes()
        m = TITLE_RE.search(b.decode('utf-8', 'ignore'))
        if m:
            return m.group(0)
    return None


def load_builtin_profiles():
    idx = json.loads((HERE / 'profiles' / 'index.json').read_text(encoding='utf-8'))
    out = {}
    for tid, name in idx.items():
        p = HERE / 'profiles' / (name + '.json')
        d = json.loads(p.read_text(encoding='utf-8'))
        d['_name'] = name
        d['_dir'] = str(HERE / 'profiles')
        out[tid] = d
    return out


def _norm(s):
    return s.replace(' ', '').replace('\u3000', '').replace('\r', '').replace('\n', '').replace('\t', '')


def infer_body_defaults(psv, sqlite_path):
    """Infer default first/family names for body-only pretranslation DBs.

    Builds a regex from PSV messages that contain [print firstname/familyname]
    and matches it against DB source bodies, then derives the Chinese names
    from DB translations of the family-pair / short-name rows.
    """
    import ce_pretrans as pt
    from ce_matching import load_psv_scripts
    from ce_native import StandardCp932
    from collections import Counter
    rows, src2, stats = pt.load_rows(sqlite_path)
    nc = StandardCp932()
    psv_data = Path(psv) / 'DATA' if (Path(psv) / 'DATA').is_dir() else Path(psv)
    try:
        scripts = load_psv_scripts(psv_data, nc)
    except Exception:
        return {}
    keys = list(src2.keys())
    first_vals = Counter(); fam_vals = Counter(); hit_keys = []
    for sc in scripts:
        for m in pt.MSG_RE.finditer(sc['text']):
            body = m.group(2)
            if not (pt.FIRST_RE.search(body) or pt.FAMILY_RE.search(body)):
                continue
            s = pt.FIRST_RE.sub('\x01F\x02', body)
            s = pt.FAMILY_RE.sub('\x01L\x02', s)
            s = pt.TAG_RE.sub('', s)
            s = _norm(s)
            parts = re.split(r'(\x01[FL]\x02)', s)
            regex = '^'
            group_names = []
            for part in parts:
                if part == '\x01F\x02':
                    regex += '(?P<f>.+?)'; group_names.append('f')
                elif part == '\x01L\x02':
                    regex += '(?P<l>.+?)'; group_names.append('l')
                else:
                    regex += re.escape(part)
            regex += '$'
            try:
                rx = re.compile(regex)
            except Exception:
                continue
            # prefilter with a literal anchor from the pattern if possible
            for k in keys:
                mm = rx.match(k)
                if not mm:
                    continue
                gd = mm.groupdict()
                if gd.get('f'):
                    first_vals[gd['f']] += 1
                if gd.get('l'):
                    fam_vals[gd['l']] += 1
                hit_keys.append(k)
                break
    player_src = first_vals.most_common(1)[0][0] if first_vals else ''
    family_src = fam_vals.most_common(1)[0][0] if fam_vals else ''
    player_cn = None; family_cn = None
    # 1) prefer short rows whose whole source is exactly the default player name
    if player_src:
        short_re = re.compile(r'^[「（(]([\u4e00-\u9fff]{2,6})[」）)]$')
        pv = Counter()
        for k, (rid, tr) in src2.items():
            if k in ('「%s」' % player_src, '（%s）' % player_src, '(%s)' % player_src):
                m = short_re.match(tr)
                if m: pv[m.group(1)] += 1
        if pv:
            player_cn = pv.most_common(1)[0][0]
    # 2) fall back to DB rows containing player=family; strip common copula prefixes
    pair_re = re.compile(r'([\u4e00-\u9fff]{2,8})[·＝=・]([\u4e00-\u9fff]{1,6})')
    pairs = Counter()
    lead_re = re.compile(r'^(我是|我叫|我的名字是|我叫作|我名叫|名字是|名为|本|我)')
    if player_src and family_src:
        for k, (rid, tr) in src2.items():
            if player_src in k and family_src in k:
                for m in pair_re.finditer(tr):
                    pn = lead_re.sub('', m.group(1))
                    if len(pn) >= 2:
                        pairs[(pn, m.group(2))] += 1
    if player_cn is None and pairs:
        player_cn = pairs.most_common(1)[0][0][0]
    # 3) family name from translations where the known player_cn is followed by a separator
    if player_cn:
        fv = Counter()
        for k, (rid, tr) in src2.items():
            if player_src in k and family_src in k:
                for m in re.finditer(re.escape(player_cn) + r'[·＝=・]([\u4e00-\u9fff]{1,6})', tr):
                    fv[m.group(1)] += 1
        if fv:
            family_cn = fv.most_common(1)[0][0]
        elif pairs:
            # if player_cn was not the first component, still take the paired family part
            family_cn = pairs.most_common(1)[0][0][1]
    return {'player_src': player_src, 'family_src': family_src, 'player_cn': player_cn, 'family_cn': family_cn,
            'first_votes': first_vals.most_common(3), 'family_votes': fam_vals.most_common(3), 'matched_placeholder_msgs': len(hit_keys)}


def auto_profile(psv, sqlite_path, cli):
    """Minimal heuristics for an unknown QuinRose title."""
    import ce_pretrans as pt
    rows, src2, stats = pt.load_rows(sqlite_path)
    pref_re = re.compile(r'^([^「（(]{1,12}?)([「（(])')
    pref = [m.group(1) for k in src2 for m in [pref_re.match(k)] if m]
    prefix_mode = 'speaker' if src2 and len(pref) / len(src2) > 0.2 else 'none'
    player_src = cli.player_src
    family_src = cli.family_src
    player_cn = cli.player_cn; family_cn = cli.family_cn
    inferred = {}
    if not player_src and prefix_mode == 'speaker':
        from collections import Counter
        player_src = Counter(pref).most_common(1)[0][0] if pref else ''
    if prefix_mode == 'none' and (not player_src or not family_src):
        inferred = infer_body_defaults(psv, sqlite_path)
        player_src = player_src or inferred.get('player_src', '')
        family_src = family_src or inferred.get('family_src', '')
        if player_cn is None: player_cn = inferred.get('player_cn')
        if family_cn is None: family_cn = inferred.get('family_cn')
    return {
        'name': 'auto', 'title': 'QuinRose PSV ' + (detect_title_id(psv) or ''), 'title_id': detect_title_id(psv) or '',
        'player_src': player_src or '', 'family_src': family_src or '',
        'player_cn': player_cn, 'family_cn': family_cn, 'prefix_mode': cli.prefix_mode or prefix_mode,
        'name_map': cli.name_map,
        'nameplate_mode': getattr(cli, 'nameplate', None) or ('low' if getattr(cli, 'allow_low_confidence', False) else 'auto'),
        'placeholder_fixes': [], '_auto': True, '_db_stats': stats, '_inferred': inferred,
    }


def resolve_profile(args):
    psv = args.psv
    tid = args.title_id or detect_title_id(psv)
    cli = args
    if args.profile and args.profile != 'auto':
        p = Path(args.profile)
        if not p.exists():
            cand = HERE / 'profiles' / (p.name if p.suffix == '.json' else p.name + '.json')
            if cand.exists():
                p = cand
            else:
                raise SystemExit('profile not found: %s' % args.profile)
        prof = json.loads(p.read_text(encoding='utf-8'))
        prof['_dir'] = str(p.parent)
        prof['_profile_file'] = str(p)
    else:
        builtins = load_builtin_profiles()
        prof = builtins.get(tid)
        if prof is None:
            prof = auto_profile(psv, args.pretrans, args)
        else:
            prof = dict(prof)
    # CLI overrides
    for key in ('player_src', 'family_src', 'player_cn', 'family_cn', 'prefix_mode', 'name_map', 'title', 'title_id', 'nameplate_mode'):
        v = getattr(args, key.replace('-', '_'), None)
        if v is not None:
            prof[key] = v
    prof['title_id'] = prof.get('title_id') or tid
    return prof


def sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for b in iter(lambda: f.read(1024 * 1024), b''):
            h.update(b)
    return h.hexdigest()


def install(out, psv, log=print):
    out = Path(out)
    p = Path(psv)
    data = p / 'DATA' if (p / 'DATA').is_dir() else p
    data.mkdir(parents=True, exist_ok=True)
    backup = out / 'backup_original'
    backup.mkdir(parents=True, exist_ok=True)
    names = ['KS.QPI', 'KS.QPK', 'GOF.QPI', 'GOF.QPK']
    for name in names:
        src = out / 'DATA' / name
        dst = data / name
        if dst.exists() and not (backup / name).exists():
            shutil.copy2(dst, backup / name)
        shutil.copy2(src, dst)
        log('[install] %s -> %s (%s)' % (name, dst, sha256(dst)[:16]))


def restore_originals(backup, psv, log=print):
    """Restore original KS/GOF files from a backup_original directory into the PSV dir."""
    b = Path(backup)
    p = Path(psv)
    data = p / 'DATA' if (p / 'DATA').is_dir() else p
    names = ['KS.QPI', 'KS.QPK', 'GOF.QPI', 'GOF.QPK']
    if b.resolve() == data.resolve():
        raise ValueError('backup directory and target PSV DATA directory are the same')
    missing = [n for n in names if not (b / n).is_file()]
    if missing:
        raise FileNotFoundError('backup is missing: ' + ', '.join(missing))
    data.mkdir(parents=True, exist_ok=True)
    for name in names:
        src = b / name
        dst = data / name
        shutil.copy2(src, dst)
        log('[restore] %s -> %s (%s)' % (name, dst, sha256(dst)[:16]))


def main(argv=None, *, scene_writer=None):
    ap = argparse.ArgumentParser(description='QuinRose PSV pretranslation -> Chinese patch generator (prototype)')
    ap.add_argument('--psv', required=False, default='', help='PSV game dir (ux0/app/PCSGxxxxx) or its DATA dir')
    ap.add_argument('--pretrans', required=False, default='', help='pretranslation sqlite (artificialtrans/rengong)')
    ap.add_argument('--profile', default='auto', help='auto | built-in profile name | profile JSON path')
    ap.add_argument('--player-src', default=None)
    ap.add_argument('--family-src', default=None)
    ap.add_argument('--player-cn', default=None)
    ap.add_argument('--family-cn', default=None)
    ap.add_argument('--prefix-mode', choices=['auto', 'speaker', 'none'], default=None)
    ap.add_argument('--name-map', default=None, help='JSON {japanese_name: chinese_name} for name attributes')
    ap.add_argument('--title', default=None)
    ap.add_argument('--title-id', default=None)
    ap.add_argument('--no-unify-fonts', action='store_true',
                    help='legacy mode: only add glyphs missing from the original Japanese font; do not re-render existing glyphs with the Chinese font')
    ap.add_argument('--font', default=None, help='font file for all text families a/b/c/d (ttf/otf/ttc)')
    ap.add_argument('--font-debug', default=None, help='font file for debug font family dbg')
    ap.add_argument('--font-system', default=None, help='font file for system font family sys')
    ap.add_argument('--font-config', default=None, help='JSON font config {a,b,c,d,dbg,sys: path}')
    ap.add_argument('--list-fonts', action='store_true', help='list discovered CJK font files and exit')
    ap.add_argument('--allow-patched-source', action='store_true',
                    help='allow using a PSV dir whose KS scripts already contain Chinese (normally refused)')
    ap.add_argument('--nameplate', choices=['auto', 'off', 'low'], default=None,
                    help='nameplate mining mode: auto=high confidence only; low=also apply medium/low candidates; off=do not mine (profile default: off for built-ins, auto for unknown titles)')
    ap.add_argument('--allow-low-confidence', action='store_true',
                    help='shorthand for --nameplate low: allow medium/low-confidence nameplate candidates to be applied')
    ap.add_argument('--dump-nameplates', default=None,
                    help='run nameplate miner only; .csv writes editable nameplate CSV, .json writes full report (no patch build)')
    ap.add_argument('--export-db-csv', default=None,
                    help='export the pretranslation sqlite (artificialtrans) to editable CSV (id, source, translation, origin) and exit')
    ap.add_argument('--import-db-csv', default=None,
                    help='write an edited translation CSV back into the pretranslation sqlite (requires --pretrans)')
    ap.add_argument('--export-scene-csv', default=None,
                    help='export PSV scene scripts (messages/selects, speaker/chapter columns) + pretranslation matches to CSV')
    ap.add_argument('--import-scene-csv', default=None,
                    help='write an edited scene CSV back into the pretranslation sqlite (matched rows by db_id; filled unmatched rows inserted)')
    ap.add_argument('--db-out', default=None,
                    help='with --import-db-csv: write modified DB to this path (original stays untouched)')
    ap.add_argument('--manage-names', action='store_true',
                    help='open the nameplate manager window (needs --psv and --pretrans)')
    ap.add_argument('--install', action='store_true', help='copy generated DATA files into the PSV dir (backup original first)')
    ap.add_argument('--restore-originals', action='store_true',
                    help='restore original KS/GOF files into --psv from --out/backup_original (or --backup-dir)')
    ap.add_argument('--backup-dir', default=None, help='backup_original directory for --restore-originals (default: --out/backup_original)')
    ap.add_argument('--out', default=None, help='output directory')
    args = ap.parse_args(argv)

    if args.list_fonts:
        import font_picker
        for _f in font_picker.discover_fonts():
            print(_f)
        return 0
    if args.restore_originals:
        if not args.psv or not Path(args.psv).exists():
            raise SystemExit('--psv <PSV game dir> is required for --restore-originals')
        backup = Path(args.backup_dir) if args.backup_dir else ((Path(args.out) / 'backup_original') if args.out else None)
        if backup is None:
            raise SystemExit('--out or --backup-dir is required for --restore-originals')
        try:
            restore_originals(backup, args.psv)
        except Exception as e:
            raise SystemExit('restore failed: %s' % e)
        return 0
    if args.export_db_csv or args.import_db_csv or args.import_scene_csv:
        import db_csv
        if sum(bool(x) for x in (args.export_db_csv, args.import_db_csv, args.import_scene_csv)) > 1:
            raise SystemExit('use only one of --export-db-csv / --import-db-csv / --import-scene-csv')
        if not args.pretrans or not Path(args.pretrans).exists():
            raise SystemExit('--pretrans <sqlite> is required (and must exist) for CSV/DB operations')
        if args.export_db_csv:
            n = db_csv.export_db_csv(args.pretrans, args.export_db_csv)
            print('translation CSV ->', args.export_db_csv, '(%d rows)' % n)
            return 0
        if args.import_scene_csv:
            import scene_csv
            rep = scene_csv.import_scene_csv(args.import_scene_csv, args.pretrans, db_out=args.db_out, backup=True)
            print('scene CSV -> DB: updated=%d unchanged=%d inserted=%d updated_by_source=%d missing_in_db=%d db_not_in_csv=%d duplicate_ids=%d conflicting_ids=%d invalid_rows=%d skipped_blank=%d skipped_no_source=%d' % (
                rep['updated'], rep['unchanged'], rep['inserted'], rep['updated_by_source'],
                rep['missing_in_db'], rep['db_not_in_csv'], rep['duplicate_ids'],
                rep['conflicting_ids'], rep['invalid_rows'], rep['skipped_blank'], rep['skipped_no_source']))
            print('target:', rep['target'])
            if rep.get('backup'):
                print('backup:', rep['backup'])
            return 0
        rep = db_csv.import_db_csv(args.import_db_csv, args.pretrans, db_out=args.db_out, backup=True)
        print('translation CSV -> DB: updated=%d unchanged=%d missing_in_db=%d db_not_in_csv=%d source_mismatch=%d duplicate_ids=%d invalid_rows=%d' % (
            rep['updated'], rep['unchanged'], rep['missing_in_db'], rep['db_not_in_csv'],
            rep['source_mismatch'], rep['duplicate_ids'], rep['invalid_rows']))
        print('target:', rep['target'])
        if rep.get('backup'):
            print('backup:', rep['backup'])
        if rep.get('missing_examples'):
            print('missing id examples:', rep['missing_examples'])
        return 0
    if not args.psv or not args.pretrans:
        raise SystemExit('--psv and --pretrans are required')
    if not Path(args.psv).exists():
        raise SystemExit('PSV dir not found: %s' % args.psv)
    if not Path(args.pretrans).exists():
        raise SystemExit('pretranslation sqlite not found: %s' % args.pretrans)
    if not args.out and not (args.dump_nameplates or args.manage_names or args.export_scene_csv):
        raise SystemExit('--out is required for building')
    out = Path(args.out) if args.out else Path('.')

    import build_patch as bp
    import ce_pretrans as pt
    import verify_patch as vp

    bp.WORK = HERE
    prof = resolve_profile(args)
    profile_dir = Path(prof.get('_dir', HERE / 'profiles'))
    name_map_path = None
    if prof.get('name_map'):
        nm = Path(prof['name_map'])
        if args.name_map:
            nm = Path(args.name_map)
        elif not nm.is_absolute():
            nm = profile_dir / nm
        name_map_path = nm
    elif args.name_map:
        name_map_path = Path(args.name_map)
    # nameplate mining mode: CLI > profile > auto for unknown titles / off for built-ins
    nm_mode = args.nameplate
    if nm_mode is None:
        if args.allow_low_confidence:
            nm_mode = 'low'
        else:
            nm_mode = prof.get('nameplate_mode') or ('auto' if prof.get('_auto') else 'off')
    if nm_mode not in ('auto', 'off', 'low'):
        nm_mode = 'off'
    glossary = None
    if prof.get('nameplate_glossary'):
        gp = Path(prof['nameplate_glossary'])
        if not gp.is_absolute():
            gp = profile_dir / gp
        if gp.exists():
            glossary = json.loads(gp.read_text(encoding='utf-8'))
    # font overrides (profile font_config -> CLI --font-config -> --font/--font-debug/--font-system)
    import font_picker
    font_cfg = {}
    if prof.get('font_config'):
        fcp = Path(prof['font_config'])
        if not fcp.is_absolute():
            fcp = profile_dir / fcp
        if fcp.exists():
            font_cfg.update(font_picker.load_config(fcp))
    if args.font_config:
        if not Path(args.font_config).exists():
            raise SystemExit('font config not found: %s' % args.font_config)
        font_cfg.update(font_picker.load_config(args.font_config))
    try:
        if args.font:
            fp = font_picker.resolve_font(args.font)
            font_picker.validate_font(fp)
            for _fam in ('a', 'b', 'c', 'd'):
                font_cfg[_fam] = fp
        if args.font_debug:
            fp = font_picker.resolve_font(args.font_debug)
            font_picker.validate_font(fp)
            font_cfg['dbg'] = fp
        if args.font_system:
            fp = font_picker.resolve_font(args.font_system)
            font_picker.validate_font(fp)
            font_cfg['sys'] = fp
    except Exception as _e:
        raise SystemExit('font error: %s' % _e)
    if args.export_scene_csv:
        import scene_csv
        rep = scene_csv.export_scene_csv(args.psv, args.pretrans, prof, args.export_scene_csv)
        print('scene CSV ->', args.export_scene_csv, 'rows=%d (message=%d select=%d matched=%d unmatched=%d scripts=%d)' % (
            rep['rows'], rep['message'], rep['select'], rep['matched'], rep['unmatched'], rep.get('scripts', 0)))
        return 0

    if args.dump_nameplates or args.manage_names:
        import ce_native
        import ce_matching
        import nameplate_miner as nminer
        occ = nminer.psv_names(str(Path(args.psv) / 'DATA' if (Path(args.psv) / 'DATA').is_dir() else args.psv))
        if args.dump_nameplates:
            rows = nminer.load_db_rows(args.pretrans, normalize_punct=bool(prof.get('normalize_punct', False)))
            pmode = prof.get('prefix_mode') or 'auto'
            if pmode == 'auto':
                import collections as _col
                pn = sum(1 for r in rows if r[3].startswith('「') or '「' in r[3][:12])
                pmode = 'speaker' if (rows and pn / len(rows) > 0.2) else 'none'
            res = nminer.collect_names(list(occ), rows, glossary=glossary, prefix_mode=pmode,
                                       allow_low_confidence=(nm_mode == 'low'), occurrence=occ)
            Path(args.dump_nameplates).parent.mkdir(parents=True, exist_ok=True)
            if str(args.dump_nameplates).lower().endswith('.csv'):
                import nameplate_csv
                manual = nameplate_csv.load_name_map_file(name_map_path) if name_map_path else {}
                nameplate_csv.write_rows_csv(args.dump_nameplates, occ, res, manual)
                print('nameplate CSV ->', args.dump_nameplates, nminer.summarize(res)['counts'])
            else:
                Path(args.dump_nameplates).write_text(json.dumps({'summary': nminer.summarize(res), 'names': res}, ensure_ascii=False, indent=2), encoding='utf-8')
                print('nameplate report ->', args.dump_nameplates, nminer.summarize(res)['counts'])
            return 0
        if args.manage_names:
            import nameplate_manager
            return nameplate_manager.run_manager(args.psv, args.pretrans, prof, name_map_path, nm_mode,
                                                 glossary=glossary, on_save=None)
    bp.GAME_TITLE = prof.get('title') or ('QuinRose PSV ' + (prof.get('title_id') or ''))
    bp.GAME_TITLE_ID = prof.get('title_id') or ''
    bp.PRETRANS_PLAYER = prof.get('player_src') or ''
    bp.PRETRANS_FAMILY = prof.get('family_src') or ''
    bp.PRETRANS_PLAYER_CN = prof.get('player_cn')
    bp.PRETRANS_FAMILY_CN = prof.get('family_cn')
    bp.PRETRANS_PREFIX_MODE = prof.get('prefix_mode') or 'auto'
    bp.PRETRANS_NAME_MAP_FILE = name_map_path or (HERE / 'profiles' / '__no_name_map__.json')
    bp.PRETRANS_NORMALIZE_PUNCT = bool(prof.get('normalize_punct', False))
    bp.PRETRANS_NAMEPLATE_MODE = nm_mode
    bp.PRETRANS_NAMEPLATE_GLOSSARY = glossary or {}
    bp.FONT_UNIFY = bool(prof.get('font_unify', True)) and not args.no_unify_fonts
    bp.FONT_OVERRIDES = font_cfg
    bp.ALLOW_PATCHED_SOURCE = bool(args.allow_patched_source)
    pt.MANUAL_FIRSTNAME_FIXES = {}
    for fx in prof.get('placeholder_fixes', []):
        key = (fx['script'], int(fx['ordinal']))
        find, repl = fx['find'], fx['replace']
        pt.MANUAL_FIRSTNAME_FIXES[key] = (lambda t, find=find, repl=repl: t.replace(find, repl, 1))

    print('=== QuinRose PSV pretranslation patcher ===')
    print('profile:', prof.get('_profile_file') or prof.get('_name') or prof.get('name'), '| title_id:', bp.GAME_TITLE_ID)
    print('player:', bp.PRETRANS_PLAYER, '->', bp.PRETRANS_PLAYER_CN, '| family:', bp.PRETRANS_FAMILY, '->', bp.PRETRANS_FAMILY_CN, '| prefix_mode:', bp.PRETRANS_PREFIX_MODE, '| name_map:', name_map_path, '| nameplate:', nm_mode)
    if font_cfg:
        print('fonts:', {k: Path(v).name for k, v in sorted(font_cfg.items())})
    t0 = time.time()
    meta = bp.build(pc_jp='', pc_cn='', psv=str(args.psv), out=str(out), pretrans=str(args.pretrans), progress=print, scene_writer=scene_writer)
    vr = vp.verify(psv=str(args.psv), build=str(out))
    (out / 'reports' / 'verify-report.json').write_text(json.dumps(vr, ensure_ascii=False, indent=2), encoding='utf-8')
    if args.install:
        install(out, args.psv, log=print)
    m = meta.get('mapping', {})
    l = meta.get('layout', {})
    print('=== DONE in %.1fs ===' % (time.time() - t0))
    print('messages: %d / %d (%.2f%%)' % (m.get('matched', 0), m.get('psv_messages', 0), 100.0 * m.get('matched', 0) / max(1, m.get('psv_messages', 0))))
    print('word selects: %d / %d' % (m.get('selects_matched', 0), m.get('psv_selects_total', 0)))
    nm_map = (meta.get('pretrans') or {}).get('name_map') or {}
    print('name map entries: %d' % len(nm_map))
    if not nm_map:
        print('[warn] no name_map supplied and DB has no speaker prefixes: name attributes were NOT translated (Japanese).')
    print('layout ok=%s failures=%s' % (l.get('ok'), meta.get('layout_failures')))
    print('verify:', vr['checks_passed'])
    for n in ('KS.QPI', 'KS.QPK', 'GOF.QPI', 'GOF.QPK'):
        p = out / 'DATA' / n
        print('  %s %s %d' % (n, sha256(p)[:16], p.stat().st_size))
    print('out:', out)
    return 0


def gui_settings_path():
    base = os.environ.get('APPDATA') or str(Path.home() / 'AppData' / 'Roaming')
    return Path(base) / 'QuinRosePSVPatcher' / 'settings.json'


def load_gui_settings():
    try:
        p = gui_settings_path()
        if p.exists():
            data = json.loads(p.read_text(encoding='utf-8'))
            if isinstance(data, dict):
                return data
    except Exception:
        pass
    return {}


def save_gui_settings(data):
    try:
        p = gui_settings_path()
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    except Exception:
        pass


def run_gui():
    """Small tkinter front-end used when the exe is double-clicked."""
    import io
    import queue
    import threading
    import traceback
    import tkinter as tk
    from tkinter import filedialog, messagebox, scrolledtext, ttk

    root = tk.Tk()
    root.title('QuinRose PSV 预翻译补丁生成器')
    root.geometry('900x780')
    root.minsize(760, 600)

    settings = load_gui_settings()
    history = settings.get('history') if isinstance(settings.get('history'), dict) else {}
    psv_var = tk.StringVar(value=settings.get('psv', ''))
    db_var = tk.StringVar(value=settings.get('pretrans', ''))
    out_var = tk.StringVar(value=settings.get('out', ''))
    prof_var = tk.StringVar(value=settings.get('profile', 'auto'))
    install_var = tk.BooleanVar(value=bool(settings.get('install', True)))
    nameplate_var = tk.StringVar(value=settings.get('nameplate', '按 profile 设置'))
    name_map_var = tk.StringVar(value=settings.get('name_map', ''))
    unify_var = tk.BooleanVar(value=bool(settings.get('unify', True)))
    font_cfg_var = tk.StringVar(value=settings.get('font_config', ''))
    tga_defaults = settings.get('tga_unpack') if isinstance(settings.get('tga_unpack'), dict) else {}

    frm = ttk.Frame(root, padding=10)
    frm.pack(fill='both', expand=True)
    frm.columnconfigure(1, weight=1)

    def add_path_row(row, label, var, kind, hist_key):
        ttk.Label(frm, text=label).grid(row=row, column=0, sticky='w', pady=4)
        box = ttk.Combobox(frm, textvariable=var)
        box['values'] = list(history.get(hist_key, []) or [])
        box.grid(row=row, column=1, sticky='ew', padx=4, pady=4)
        def browse():
            if kind == 'dir':
                p = filedialog.askdirectory(title=label)
            else:
                p = filedialog.askopenfilename(title=label, filetypes=[('SQLite', '*.sqlite'), ('SQLite DB', '*.db'), ('All', '*.*')])
            if p:
                var.set(p)
        ttk.Button(frm, text='浏览…', command=browse).grid(row=row, column=2, padx=4, pady=4)

    add_path_row(0, 'PSV 游戏目录（PCSGxxxxx）', psv_var, 'dir', 'psv')
    add_path_row(1, '预翻译 sqlite', db_var, 'file', 'pretrans')
    add_path_row(2, '输出目录', out_var, 'dir', 'out')
    ttk.Label(frm, text='Profile（auto = 自动识别）').grid(row=3, column=0, sticky='w', pady=4)
    profiles = ['auto']
    try:
        idx = json.loads((HERE / 'profiles' / 'index.json').read_text(encoding='utf-8'))
        profiles += sorted(set(idx.values()))
    except Exception:
        profiles += ['crimson_empire', 'mahou_tsukai', 'alice', 'peterpan', '12ji']
    if prof_var.get() not in profiles:
        prof_var.set('auto')
    prof_box = ttk.Combobox(frm, textvariable=prof_var, values=profiles, state='readonly')
    prof_box.grid(row=3, column=1, sticky='ew', padx=4, pady=4)

    def autofill_psv(*_):
        if psv_var.get().strip():
            return
        try:
            idx = json.loads((HERE / 'profiles' / 'index.json').read_text(encoding='utf-8'))
            rev = {v: k for k, v in idx.items()}
            tid = rev.get(prof_var.get())
            if tid:
                cand = Path(os.environ.get('APPDATA', str(Path.home()))) / 'Vita3K' / 'Vita3K' / 'ux0' / 'app' / tid
                if cand.exists():
                    psv_var.set(str(cand))
        except Exception:
            pass
    prof_box.bind('<<ComboboxSelected>>', autofill_psv)
    ttk.Label(frm, text='姓名牌处理（低置信选项）').grid(row=4, column=0, sticky='w', pady=4)
    np_box = ttk.Combobox(frm, textvariable=nameplate_var, state='readonly',
                          values=['按 profile 设置', '仅高置信候选', '含低置信候选', '关闭'])
    np_box.grid(row=4, column=1, sticky='ew', padx=4, pady=4)
    ttk.Label(frm, text='姓名表 JSON（可选）').grid(row=5, column=0, sticky='w', pady=4)
    ttk.Entry(frm, textvariable=name_map_var).grid(row=5, column=1, sticky='ew', padx=4, pady=4)
    nm_btns = ttk.Frame(frm)
    nm_btns.grid(row=5, column=2, padx=4, pady=4)
    ttk.Button(nm_btns, text='浏览…', command=lambda: None, width=7).pack(side='left')
    ttk.Button(nm_btns, text='管理姓名牌…', width=12).pack(side='left', padx=(2, 0))
    ttk.Checkbutton(frm, text='统一中文字体（重绘译文用字）', variable=unify_var).grid(row=6, column=0, sticky='w', padx=4, pady=2)
    ttk.Checkbutton(frm, text='生成后安装到 PSV 目录（自动备份原版 KS/GOF）', variable=install_var).grid(row=6, column=1, sticky='w', padx=4, pady=2)
    trans_btns = ttk.Frame(frm)
    trans_btns.grid(row=7, column=0, columnspan=3, sticky='w', padx=4, pady=2)
    ttk.Label(trans_btns, text='CSV 编辑：').pack(side='left')
    ttk.Button(trans_btns, text='导出翻译 CSV…', command=lambda: export_trans_csv()).pack(side='left', padx=3)
    ttk.Button(trans_btns, text='导入翻译 CSV…', command=lambda: import_trans_csv()).pack(side='left', padx=3)
    ttk.Button(trans_btns, text='导出场景 CSV…', command=lambda: export_scene_csv_gui()).pack(side='left', padx=3)
    ttk.Button(trans_btns, text='导入场景 CSV…', command=lambda: import_scene_csv_gui()).pack(side='left', padx=3)

    asset_btns = ttk.Frame(frm)
    asset_btns.grid(row=8, column=0, columnspan=3, sticky='w', padx=4, pady=2)
    ttk.Label(asset_btns, text='资源工具：').pack(side='left')
    unpack_btn = ttk.Button(asset_btns, text='解包 TGA 资源…', command=lambda: open_tga_unpack())
    unpack_btn.pack(side='left', padx=3)
    restore_btn = ttk.Button(asset_btns, text='还原日版…', command=lambda: restore_jp_gui())
    restore_btn.pack(side='left', padx=3)

    ttk.Label(frm, text='仅使用日版 PSV + 预翻译 sqlite；不包含/不分发游戏数据与翻译 DB。姓名牌、选项、攻略未选分支是否翻译取决于 DB/profile。', wraplength=780, foreground='#555').grid(row=9, column=0, columnspan=3, sticky='w', pady=(4, 6))

    log = scrolledtext.ScrolledText(frm, height=20, wrap='word', font=('Consolas', 9))
    log.grid(row=11, column=0, columnspan=3, sticky='nsew', pady=6)
    frm.rowconfigure(11, weight=1)

    status_var = tk.StringVar(value='就绪')
    ttk.Label(frm, textvariable=status_var).grid(row=10, column=0, columnspan=2, sticky='w')

    q = queue.Queue()
    busy = {'v': False}

    def append_log(text):
        log.insert('end', text)
        log.see('end')

    def poll_queue():
        try:
            while True:
                kind, payload = q.get_nowait()
                if kind == 'log':
                    append_log(payload)
                elif kind == 'done':
                    rc, text, err = payload
                    append_log(text)
                    busy['v'] = False
                    start_btn.config(state='normal')
                    unpack_btn.config(state='normal')
                    restore_btn.config(state='normal')
                    status_var.set('完成' if rc == 0 else '失败')
                    if rc == 0:
                        messagebox.showinfo('完成', '补丁生成成功：\n' + out_var.get())
                    else:
                        messagebox.showerror('失败', err or ('生成失败，退出码 %s\n请查看日志。' % rc))
                elif kind == 'done_unpack':
                    rc, text, err, target = payload
                    append_log(text)
                    busy['v'] = False
                    start_btn.config(state='normal')
                    unpack_btn.config(state='normal')
                    restore_btn.config(state='normal')
                    status_var.set('TGA 解包完成' if rc == 0 else 'TGA 解包失败')
                    if rc == 0:
                        messagebox.showinfo('完成', 'TGA 资源已解包：\n' + target + '\n\n详情见日志/输出目录。')
                    else:
                        messagebox.showerror('失败', err or ('TGA 解包失败，退出码 %s\n请查看日志。' % rc))
        except queue.Empty:
            pass
        root.after(100, poll_queue)

    def unpack_worker(argv, target):
        buf = io.StringIO()
        old = sys.stdout
        sys.stdout = buf
        rc = 0
        err = None
        try:
            import tga_unpack
            rc = tga_unpack.main(argv) or 0
        except SystemExit as e:
            rc = e.code if isinstance(e.code, int) else 1
        except Exception as e:
            rc = 1
            err = traceback.format_exc()
            buf.write('\n' + err)
        finally:
            sys.stdout = old
            q.put(('done_unpack', (rc, buf.getvalue(), err, target)))

    def worker(argv):
        buf = io.StringIO()
        old = sys.stdout
        sys.stdout = buf
        rc = 0
        err = None
        try:
            rc = main(argv)
        except SystemExit as e:
            rc = e.code if isinstance(e.code, int) else 1
        except Exception as e:
            rc = 1
            err = traceback.format_exc()
            buf.write('\n' + err)
        finally:
            sys.stdout = old
            q.put(('done', (rc, buf.getvalue(), err)))

    def collect_history():
        h = {k: list(history.get(k, []) or []) for k in ('psv', 'pretrans', 'out')}
        for k, val in (('psv', psv_var.get().strip()), ('pretrans', db_var.get().strip()), ('out', out_var.get().strip())):
            if val:
                h[k] = [val] + [x for x in h.get(k, []) if x != val]
                h[k] = h[k][:8]
        return h

    def persist_settings():
        save_gui_settings({
            'psv': psv_var.get().strip(),
            'pretrans': db_var.get().strip(),
            'out': out_var.get().strip(),
            'profile': prof_var.get(),
            'nameplate': nameplate_var.get(),
            'name_map': name_map_var.get().strip(),
            'font_config': font_cfg_var.get().strip(),
            'install': bool(install_var.get()),
            'unify': bool(unify_var.get()),
            'history': collect_history(),
            'tga_unpack': tga_defaults,
        })

    def restore_jp_gui():
        if busy['v']:
            messagebox.showinfo('正在处理', '当前有任务在运行，请稍候。')
            return
        psv = psv_var.get().strip()
        if not psv or not Path(psv).exists():
            messagebox.showwarning('缺少参数', '请先填写存在的 PSV 游戏目录。')
            return
        target = out_var.get().strip()
        backup = (Path(target) / 'backup_original') if target else None
        if not backup or not backup.is_dir():
            msg = '在输出目录下没有找到 backup_original：\n%s\n\n请手动选择原版备份文件夹。' % (backup if backup else '(输出目录未填写)')
            messagebox.showinfo('选择原版备份', msg)
            picked = filedialog.askdirectory(title='选择 backup_original 文件夹', parent=root)
            if not picked:
                return
            backup = Path(picked)
        missing = [n for n in ('KS.QPI', 'KS.QPK', 'GOF.QPI', 'GOF.QPK') if not (backup / n).is_file()]
        if missing:
            messagebox.showerror('备份不完整', '备份目录缺少：' + '、'.join(missing))
            return
        if not messagebox.askyesno('确认还原日版', '将从以下备份恢复原版 KS/GOF：\n%s\n\n目标 PSV 目录：\n%s\n\n当前游戏目录中的 KS/GOF 将被覆盖。继续？' % (backup, psv)):
            return
        try:
            logs = []
            restore_originals(backup, psv, log=lambda m: logs.append(m))
            append_log('\n'.join(logs) + '\n')
            status_var.set('已还原日版 KS/GOF')
            messagebox.showinfo('还原完成', '已用原版备份恢复 KS/GOF：\n' + psv)
        except Exception as e:
            messagebox.showerror('还原失败', str(e))

    def open_tga_unpack():
        if busy['v']:
            messagebox.showinfo('正在处理', '当前有任务在运行，请稍候。')
            return
        win = tk.Toplevel(root)
        win.title('解包 TGA 资源')
        win.transient(root)
        win.resizable(False, False)
        wf = ttk.Frame(win, padding=10)
        wf.pack(fill='both', expand=True)
        wf.columnconfigure(1, weight=1)

        psv2 = tk.StringVar(value=psv_var.get().strip() or str(tga_defaults.get('psv', '')))
        default_out = ''
        if out_var.get().strip():
            default_out = str(Path(out_var.get().strip()) / 'tga_assets')
        out2 = tk.StringVar(value=str(tga_defaults.get('out', '') or default_out))
        groups = ['全部资源', '图标 / UI', 'CG', '图标 + CG', '仅背景', 'CG 缩略图', '存档 / 回忆缩略图', '其他']
        grp2 = tk.StringVar(value=str(tga_defaults.get('groups', '全部资源')))
        if grp2.get() not in groups:
            grp2.set('全部资源')
        png2 = tk.BooleanVar(value=bool(tga_defaults.get('png', True)))
        cont2 = tk.BooleanVar(value=bool(tga_defaults.get('contact', False)))

        ttk.Label(wf, text='PSV 游戏目录（PCSGxxxxx）').grid(row=0, column=0, sticky='w', pady=4)
        ttk.Entry(wf, textvariable=psv2, width=54).grid(row=0, column=1, sticky='ew', padx=4, pady=4)
        def browse_psv2():
            p = filedialog.askdirectory(title='选择 PSV 游戏目录', parent=win)
            if p:
                psv2.set(p)
        ttk.Button(wf, text='浏览…', command=browse_psv2).grid(row=0, column=2, padx=2, pady=4)

        ttk.Label(wf, text='输出目录').grid(row=1, column=0, sticky='w', pady=4)
        ttk.Entry(wf, textvariable=out2, width=54).grid(row=1, column=1, sticky='ew', padx=4, pady=4)
        def browse_out2():
            p = filedialog.askdirectory(title='选择 TGA 输出目录', parent=win)
            if p:
                out2.set(p)
        ttk.Button(wf, text='浏览…', command=browse_out2).grid(row=1, column=2, padx=2, pady=4)

        ttk.Label(wf, text='解包范围').grid(row=2, column=0, sticky='w', pady=4)
        ttk.Combobox(wf, textvariable=grp2, values=groups, state='readonly').grid(row=2, column=1, sticky='ew', padx=4, pady=4)
        ttk.Checkbutton(wf, text='同时转换 PNG', variable=png2).grid(row=3, column=1, sticky='w', padx=4, pady=2)
        ttk.Checkbutton(wf, text='生成 contact sheet（每分类总览）', variable=cont2).grid(row=4, column=1, sticky='w', padx=4, pady=2)
        ttk.Label(wf, text='TGA 来源：DATA/TGA.QPI/QPK + IDX/DATA0.HKT；CG/图标按分类输出。', foreground='#555').grid(row=5, column=0, columnspan=3, sticky='w', pady=(6, 4))

        def start_unpack():
            psv = psv2.get().strip()
            target = out2.get().strip()
            if not psv or not Path(psv).exists():
                messagebox.showwarning('缺少参数', '请填写存在的 PSV 游戏目录。', parent=win)
                return
            if not (Path(psv) / 'DATA' / 'TGA.QPI').exists() or not (Path(psv) / 'DATA' / 'TGA.QPK').exists() or not (Path(psv) / 'IDX' / 'DATA0.HKT').exists():
                messagebox.showwarning('资源不完整', '该目录下没有找到 DATA/TGA.QPI、DATA/TGA.QPK 或 IDX/DATA0.HKT。', parent=win)
                return
            if not target:
                messagebox.showwarning('缺少参数', '请填写 TGA 输出目录。', parent=win)
                return
            group_map = {
                '全部资源': 'all', '图标 / UI': 'icons_ui', 'CG': 'cg',
                '图标 + CG': 'icons_ui,cg', '仅背景': 'backgrounds',
                'CG 缩略图': 'cg_thumbnails', '存档 / 回忆缩略图': 'memory', '其他': 'other',
            }
            argv = ['--game-dir', psv, '--out', target, '--groups', group_map.get(grp2.get(), 'all')]
            if not png2.get():
                argv.append('--no-png')
            if cont2.get():
                argv.append('--contact')
            tga_defaults.update({'psv': psv, 'out': target, 'groups': grp2.get(), 'png': bool(png2.get()), 'contact': bool(cont2.get())})
            persist_settings()
            win.destroy()
            busy['v'] = True
            start_btn.config(state='disabled')
            unpack_btn.config(state='disabled')
            restore_btn.config(state='disabled')
            status_var.set('TGA 解包中…')
            log.delete('1.0', 'end')
            threading.Thread(target=unpack_worker, args=(argv, target), daemon=True).start()

        wbar = ttk.Frame(wf)
        wbar.grid(row=6, column=0, columnspan=3, sticky='e', pady=(6, 0))
        ttk.Button(wbar, text='取消', command=win.destroy).pack(side='right', padx=2)
        ttk.Button(wbar, text='开始解包', command=start_unpack).pack(side='right', padx=2)

    def start():
        if busy['v']:
            return
        psv = psv_var.get().strip()
        db = db_var.get().strip()
        out = out_var.get().strip()
        if not psv or not db or not out:
            messagebox.showwarning('缺少参数', '请填写 PSV 游戏目录、预翻译 sqlite 和输出目录。')
            return
        argv = ['--psv', psv, '--pretrans', db, '--out', out, '--profile', prof_var.get()]
        np_sel = {'仅高置信候选': 'auto', '含低置信候选': 'low', '关闭': 'off'}.get(nameplate_var.get())
        if np_sel:
            argv += ['--nameplate', np_sel]
        if name_map_var.get().strip():
            argv += ['--name-map', name_map_var.get().strip()]
        if font_cfg_var.get().strip():
            argv += ['--font-config', font_cfg_var.get().strip()]
        if not unify_var.get():
            argv.append('--no-unify-fonts')
        if install_var.get():
            argv.append('--install')
        persist_settings()
        busy['v'] = True
        start_btn.config(state='disabled')
        unpack_btn.config(state='disabled')
        restore_btn.config(state='disabled')
        status_var.set('生成中…（完整构建通常 1–2 分钟）')
        log.delete('1.0', 'end')
        threading.Thread(target=worker, args=(argv,), daemon=True).start()

    def browse_name_map():
        p = filedialog.askopenfilename(title='选择姓名表 JSON', filetypes=[('JSON', '*.json'), ('All', '*.*')])
        if p:
            name_map_var.set(p)

    def open_nameplates():
        psv = psv_var.get().strip()
        db = db_var.get().strip()
        if not psv or not db:
            messagebox.showwarning('缺少参数', '请先填写 PSV 游戏目录和预翻译 sqlite。')
            return
        out = out_var.get().strip()
        target = name_map_var.get().strip()
        if not target:
            fname = 'name_map_%s.json' % prof_var.get()
            if out:
                target = str(Path(out) / fname)
            else:
                target = str(Path(os.environ.get('APPDATA', str(Path.home()))) / 'QuinRosePSVPatcher' / 'name_maps' / fname)
        cmd = [sys.executable] if getattr(sys, 'frozen', False) else [sys.executable, str(Path(__file__).resolve())]
        cmd += ['--psv', psv, '--pretrans', db, '--profile', prof_var.get(), '--manage-names', '--name-map', target]
        np_sel = {'仅高置信候选': 'auto', '含低置信候选': 'low', '关闭': 'off'}.get(nameplate_var.get())
        if np_sel:
            cmd += ['--nameplate', np_sel]
        subprocess.run(cmd)
        if Path(target).exists():
            name_map_var.set(target)
            status_var.set('姓名表已更新: ' + target)

    nm_btns.winfo_children()[0].config(command=browse_name_map)
    nm_btns.winfo_children()[1].config(command=open_nameplates)
    def run_main_capture(argv):
        buf = io.StringIO()
        old = sys.stdout
        sys.stdout = buf
        err = None
        try:
            rc = main(argv)
        except SystemExit as e:
            rc = e.code if isinstance(e.code, int) else 1
        except Exception:
            rc = 1
            err = traceback.format_exc()
            buf.write('\n' + err)
        finally:
            sys.stdout = old
        return rc, buf.getvalue(), err

    def export_trans_csv():
        db = db_var.get().strip()
        if not db or not Path(db).exists():
            messagebox.showwarning('缺少预翻译 sqlite', '请先选择预翻译 sqlite。')
            return
        import db_csv
        init = Path(db).with_name(Path(db).stem + '_translations.csv')
        p = filedialog.asksaveasfilename(title='导出翻译 CSV', initialdir=str(init.parent),
                                         initialfile=init.name, defaultextension='.csv',
                                         filetypes=[('CSV', '*.csv')])
        if not p:
            return
        try:
            n = db_csv.export_db_csv(db, p)
            status_var.set('已导出翻译 CSV: %s（%d 行）' % (p, n))
            messagebox.showinfo('导出完成', '已导出 %d 行翻译表：\n%s\n\n修改 translation 列后，可用“导入翻译 CSV”写回 DB。' % (n, p))
        except Exception as e:
            messagebox.showerror('导出失败', str(e))

    def import_trans_csv():
        db = db_var.get().strip()
        if not db or not Path(db).exists():
            messagebox.showwarning('缺少预翻译 sqlite', '请先选择预翻译 sqlite。')
            return
        p = filedialog.askopenfilename(title='导入翻译 CSV', filetypes=[('CSV', '*.csv'), ('All', '*.*')])
        if not p:
            return
        if not messagebox.askyesno('确认写回', '将把 CSV 的 translation 写回预翻译 sqlite：\n%s\n\n导入前会自动备份原 DB。继续？' % db):
            return
        import db_csv
        try:
            rep = db_csv.import_db_csv(p, db, backup=True)
        except Exception as e:
            messagebox.showerror('导入失败', str(e))
            return
        msg = '更新 %d 行，未变 %d 行；CSV 缺失于 DB %d 行；DB 中未在 CSV %d 行；重复 id %d；无效行 %d。' % (
            rep['updated'], rep['unchanged'], rep['missing_in_db'], rep['db_not_in_csv'],
            rep['duplicate_ids'], rep['invalid_rows'])
        if rep.get('backup'):
            msg += '\n备份: ' + rep['backup']
        status_var.set('翻译 CSV 已写回 DB（更新 %d 行）' % rep['updated'])
        messagebox.showinfo('导入完成', msg)

    def export_scene_csv_gui():
        psv = psv_var.get().strip()
        db = db_var.get().strip()
        if not psv or not Path(psv).exists() or not db or not Path(db).exists():
            messagebox.showwarning('缺少路径', '请先选择 PSV 游戏目录和预翻译 sqlite。')
            return
        init = Path(db).with_name(Path(db).stem + '_scene.csv')
        p = filedialog.asksaveasfilename(title='导出场景脚本 CSV', initialdir=str(init.parent),
                                         initialfile=init.name, defaultextension='.csv',
                                         filetypes=[('CSV', '*.csv')])
        if not p:
            return
        argv = ['--psv', psv, '--pretrans', db, '--profile', prof_var.get(), '--export-scene-csv', p]
        rc, out, err = run_main_capture(argv)
        append_log(out)
        if rc == 0:
            status_var.set('已导出场景 CSV: ' + p)
            messagebox.showinfo('导出完成', out[-2500:])
        else:
            status_var.set('场景 CSV 导出失败')
            messagebox.showerror('导出失败', err or out[-2500:])

    def import_scene_csv_gui():
        db = db_var.get().strip()
        if not db or not Path(db).exists():
            messagebox.showwarning('缺少预翻译 sqlite', '请先选择预翻译 sqlite。')
            return
        p = filedialog.askopenfilename(title='导入场景脚本 CSV', filetypes=[('CSV', '*.csv'), ('All', '*.*')])
        if not p:
            return
        if not messagebox.askyesno('确认写回', '将把场景 CSV 的修改写回预翻译 sqlite：\n%s\n\n已匹配行按 db_id 更新；未匹配但填了译文的行会新增 DB 行；导入前自动备份。继续？' % db):
            return
        argv = ['--pretrans', db, '--import-scene-csv', p]
        rc, out, err = run_main_capture(argv)
        append_log(out)
        if rc == 0:
            status_var.set('场景 CSV 已写回 DB')
            messagebox.showinfo('导入完成', out[-2500:])
        else:
            status_var.set('场景 CSV 写回失败')
            messagebox.showerror('导入失败', err or out[-2500:])

    def choose_fonts():
        import font_picker
        p = font_picker.open_dialog(root, current_path=font_cfg_var.get().strip() or None,
                                    default_dir=out_var.get().strip() or None)
        if p:
            font_cfg_var.set(p)
            status_var.set('字体配置已保存: ' + p)
    ttk.Button(frm, text='字体选择…', command=choose_fonts).grid(row=6, column=2, sticky='e', padx=4, pady=2)
    start_btn = ttk.Button(frm, text='开始生成', command=start, width=18)
    start_btn.grid(row=10, column=2, sticky='e', padx=4, pady=4)

    def on_close():
        if busy['v']:
            if not messagebox.askyesno('正在生成', '还在生成中，确定关闭吗？'):
                return
        persist_settings()
        root.destroy()
    root.protocol('WM_DELETE_WINDOW', on_close)
    poll_queue()
    root.mainloop()


if __name__ == '__main__':
    if len(sys.argv) == 1:
        run_gui()
    else:
        sys.exit(main())
